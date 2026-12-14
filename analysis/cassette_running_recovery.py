"""R49. Inject a fault every 16th byte; a separate validity indication, never arithmetic truth, requests retry.

Use three fresh 512-word streams, rotating arithmetic and the running source
comparison. Alternate the bit under test. A launch failure drops one of the
three pulses, a reference fault turns the read by 90 degrees and an overdue
decision inhibits the carry pulse. Mark the full word invalid. Reissue once
with no new fault. Withhold every fourth fault tag as an adverse control.
"""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import BASE, ROOT, load, save
from analysis.cassette_execution_study import operands
from analysis.cassette_running_programs import JITTER, RunningField, program_sources, tables
from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_four_level import decode
from simulations.cassette_gate import HISTORY


ARMS = ('restart', 'center_periodic', 'center_polarity')
FAULTS = ('missing', 'reference', 'deadline')
SEEDS = (20267114, 20267115, 20267116)
POLICIES = ('blind', 'retry', 'idle_retry', 'miss_one_in_four')
BITS = 8


def attempt(field, digits, fault=None, event=0):
    left, right, carry = digits
    word = np.zeros(field.shape, np.uint16)
    failure_bit = 1 + event % (BITS - 1) if fault == 'deadline' else event % BITS
    for bit in range(BITS):
        scheduled = bit == failure_bit
        drop = None
        reference = 1.
        if scheduled and fault == 'missing':
            drop = event % 3
        if scheduled and fault == 'deadline':
            drop = 2
        if scheduled and fault == 'reference':
            reference = 1j
        level = field.read((left >> bit & 1, right >> bit & 1, carry), drop, reference)
        total, carry = decode(level)
        word |= total.astype(np.uint16) << bit
    return word | (carry.astype(np.uint16) << BITS)


def replay(bank, observations, model, digits, fault, policy, seed):
    if fault not in FAULTS or policy not in POLICIES:
        raise ValueError('unknown fault or recovery policy')
    deadline_us = 1e6 * (bank.timing['frame'] - bank.timing['probe']) / bank.frequency
    if not 200 < deadline_us < 2500:
        raise ValueError('expected a missed 2500 us and legal 200 us response')
    faults = np.arange(len(digits)) % 16 == 0
    retry = faults.copy()
    if policy == 'blind':
        retry[:] = False
    elif policy == 'miss_one_in_four':
        retry[::64] = False
    idle = int(policy == 'idle_retry')
    frames = BITS * len(digits) + (BITS + idle) * int(retry.sum())
    field = RunningField(bank, observations, model, BITS * len(digits) + (BITS + 1) * int(faults.sum()), seed)
    # Allocate paired draws by word and attempt, then play them in physical clock order.
    order = list(range(HISTORY))
    extra = HISTORY + BITS * len(digits)
    for index, repeat in enumerate(retry):
        start = HISTORY + BITS * index
        order.extend(range(start, start + BITS))
        if repeat:
            offset = extra + (BITS + 1) * (index // 16)
            order.extend(range(offset + 1 - idle, offset + BITS + 1))
    field.drive = field.drive[order]
    field.noise = field.noise[order]
    first = np.empty((len(digits), *field.shape), np.uint16)
    delivered = np.empty_like(first)
    for index, item in enumerate(digits):
        first[index] = attempt(field, item, fault if faults[index] else None, index // 16)
        if retry[index]:
            if idle:
                field.idle()
            delivered[index] = attempt(field, item)
        else:
            delivered[index] = first[index]
    if field.tick != HISTORY + frames:
        raise ValueError('recovery schedule and cost ledger disagree')
    return first, delivered, faults, retry, frames


def evaluate(bank, observations, model, seed, fault, policy):
    digits = operands('add', seed)
    first, final, invalid, retried, frames = replay(bank, observations, model, digits, fault, policy, seed + 10000)
    target = digits.sum(axis=1)[:, None, None, None]
    initial_errors = first != target
    final_errors = final != target
    detected = invalid & retried
    unreported = invalid & ~retried
    counts = dict(first_wrong=initial_errors[invalid].sum(axis=0), retry_wrong=final_errors[detected].sum(axis=0),
                  undetected_wrong=final_errors[unreported].sum(axis=0), errors=final_errors.sum(axis=0),
                  unaffected_wrong=final_errors[~invalid].sum(axis=0))
    for point in np.ndindex(first.shape[1:]):
        jitter, arm, index = point
        sample = observations[index]
        wrong = counts['errors'][point]
        yield dict(window=bank.window, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                   rms_us=JITTER[jitter], seed=seed, arm=ARMS[arm], fault=fault, policy=policy,
                   issued=len(digits), injected=int(invalid.sum()), retries=int(retried.sum()),
                   unreported=int(unreported.sum()), frames=frames, total_ms=1000 * frames * bank.timing['frame'] / bank.frequency,
                   passed=bool(not unreported.any() and wrong / len(digits) <= .01),
                   **{name: values[point] for name, values in counts.items()})


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        path = 'filter' if row['edge'] == 'filter' else 'plate'
        groups[row['window'], path, row['rms_us'], row['arm'], row['fault'], row['policy']].append(row)
    for (window, path, rms, arm, fault, policy), cases in groups.items():
        sums = {key: sum(row[key] for row in cases) for key in ('issued', 'injected', 'retries', 'unreported',
                'first_wrong', 'retry_wrong', 'undetected_wrong', 'unaffected_wrong', 'errors')}
        yield dict(window=window, path=path, rms_us=rms, arm=arm, fault=fault, policy=policy,
                   cases=len(cases), passes=sum(row['passed'] for row in cases),
                   worst_exact=1 - max(row['errors'] / row['issued'] for row in cases),
                   ms_per_word=cases[0]['total_ms'] / cases[0]['issued'], **sums)


def costs(bank, methods):
    for path, clocks in methods.items():
        commands = [row for row in bank.commands if row['path'] == path]
        for method in ARMS:
            clock = clocks.get(method)
            duty_ticks = 0.
            for row in commands:
                cycles, high, delay, period = (row[key] for key in ('cycles', 'high', 'delay', 'period'))
                if method == 'restart':
                    offset = delay - 1
                    length = high + offset + (cycles - 2) * high + min(high, period - offset) + max(0, -offset)
                else:
                    length = cycles * high
                duty_ticks += length / 8
            unique = set(zip(clock.width.ravel(), clock.delay.ravel())) if clock else set()
            source_ticks = sum(width for width, _ in unique) * bank.timing['frame'] if clock else duty_ticks
            frame_us = bank.timing['frame'] * 1e6 / bank.frequency
            for policy, retry, idle in [('clean', 0., 0.), ('retry', 1 / 16, 0.),
                                        ('idle_retry', 1 / 16, 1 / 16), ('gap', 0., BITS)]:
                active = BITS * (1 + retry)
                running = active + idle if clock else active
                yield dict(window=bank.window, path=path, method=method, policy=policy, source_trains=len(unique),
                           frame_us=frame_us, frames=active + idle, idle=idle, latency_ms=frame_us * (active + idle) / 1000,
                           launches=3 * active, restarts=3 * active if not clock else 0,
                           drive_high_us=active * duty_ticks / TICKS_PER_US,
                           all_source_high_us=running * source_ticks / TICKS_PER_US,
                           windows=active, integrated_cycles=4 * active, comparisons=3 * active,
                           carry_writes=active, buffer_bits=17 if retry else 0, bipolar=bool(clock and clock.bipolar))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'recovery')
    output = parser.parse_args().output
    paths, hashes = load()
    rows, ledger = [], []
    for bank, observations, methods in paths:
        model = tables(observations, ARMS)
        ledger.extend(costs(bank, methods))
        for seed in SEEDS:
            for policy in POLICIES:
                for fault in FAULTS:
                    rows.extend(evaluate(bank, observations, model, seed, fault, policy))
    summary = list(summarize(rows))
    save(output, {'cases.csv': rows, 'summary.csv': summary, 'costs.csv': ledger}, hashes,
         program_sources() + [Path(__file__)], seeds=SEEDS, protocol=__doc__)
    for row in summary:
        if row['path'] == 'plate' and row['arm'] == 'center_periodic' and row['rms_us'] == .5:
            print(row['window'], row['fault'], row['policy'], row['passes'], '/', row['cases'],
                  'injected', row['injected'], 'wrong before/after', row['first_wrong'], row['retry_wrong'],
                  'undetected', row['undetected_wrong'], 'all wrong', row['errors'])


if __name__ == '__main__':
    main()