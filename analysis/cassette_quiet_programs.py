"""R57. Execute carry-out and unsigned comparison with one final projection per input."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_quiet_study import BASE, PAIRS, ROOT, SHORT, labels, load, quiet_sources, responses, save
from simulations.cassette_field_carry import BITS, METHOD
from simulations.cassette_quiet_carry import HOLD, QuietField, encode
from simulations.cassette_relational import phasor_noise


SEEDS = (20267614, 20267615, 20267616)
JITTER = (.25, .5)
WORDS = 512
ARMS = ('field', 'no_history', 'no_current', 'disconnected', 'one_lost', 'write_lost')


def commands(seed):
    random = np.random.default_rng(seed)
    left, right = random.integers(256, size=(2, WORDS))
    initial = random.integers(2, size=WORDS)
    even = 2 * random.integers(128, size=WORDS)
    parity = np.arange(WORDS) % 2
    toggles = np.where(parity, 0x55, 0xaa)
    yield 'add', left, right, initial
    yield 'compare', left, 255 - right, np.ones(WORDS, int)
    yield 'lsb', even + parity, 255 - (even + 1 - parity), np.ones(WORDS, int)
    yield 'equal', left, 255 - left, np.ones(WORDS, int)
    yield 'preset', left, 255 - left, parity
    yield 'overwrite', toggles, toggles, parity


def digital_check():
    left, right = np.indices((256, 256))
    stream = encode(left, 255 - right, 1)
    carry = stream[..., 0]
    for code in np.moveaxis(stream[..., 1:], -1, 0):
        carry = np.where(code == HOLD, carry, code)
    np.testing.assert_array_equal(carry, left >= right)
    return carry.size


def play(bank, taps, codes, seed, turn=0):
    """Draws are indexed by request and command, not elapsed time. Never read a carry in flight."""
    random = np.random.default_rng(seed + 10000)
    size = (*codes.shape, 1, 2)
    amplitude = random.uniform(.9, 1.1, size)
    phase = 2j * np.pi * bank.frequency * 1e-6 * random.standard_normal(size)
    drive = amplitude * np.exp(phase * np.array(JITTER)[:, None])
    noise = phasor_noise(random, len(codes), bank.quiet).real
    count = len(JITTER)
    field = QuietField(taps, 3 * count, turn)
    result = np.empty((len(codes), len(ARMS), count, len(taps)))
    for index, word in enumerate(codes):
        current = np.zeros((count, len(taps)))
        for position, code in enumerate(word):
            pulse = np.tile(drive[index, position], (3, 1))
            if position == BITS and code != HOLD:
                current = (pulse[:count] @ field.last[0, :, code]).real
                pulse[count:2 * count, index % 2] = 0.
                pulse[2 * count:] = 0.
            field.advance(code, pulse)
        actual, partial, missing = np.split(field.read(), 3)
        result[index] = np.stack((actual, current, actual - current, np.zeros_like(current), partial, missing))
    return result + noise[:, None, None, None]


def score(bank, samples, cycles, codes, target, readings, seed, task):
    previous = np.flatnonzero(codes[:, -1] != HOLD)
    suffix = (codes[:, ::-1] != HOLD).argmax(axis=1)
    wrong = (readings > 0) != target[:, None, None, None]
    signed = readings * (2 * target[:, None, None, None] - 1)
    total = wrong.sum(axis=0)
    failures = wrong[previous].sum(axis=0)
    minima = signed.min(axis=0)
    for arm, jitter, index in np.ndindex(total.shape):
        point = arm, jitter, index
        item = samples[index]
        path = 'filter' if item.edge == 'filter' else 'plate'
        yield dict(window=bank.window, path=path, **labels(item), cycles=cycles, task=task, seed=seed,
                   arm=ARMS[arm], rms_us=JITTER[jitter], words=len(codes), writes=len(previous),
                   errors=total[point], write_errors=failures[point], hold_errors=total[point] - failures[point],
                   minimum_mv=minima[point], max_suffix=int(suffix.max()), passed=bool(not total[point]))


def costs(bank, codes, seed, task, cycles):
    writes = (codes != HOLD).sum(axis=1)
    holds = len(codes[0]) - writes
    elapsed = writes * bank.timing['frame'] + holds * cycles
    ms = elapsed * 1000 / bank.frequency
    ticks = int(round(126e6 / bank.frequency))
    rows = [row for row in bank.commands if row['path'] == 'plate' and row['turn'] == 0 and row['bit'] == 1
            and row['slot'] in PAIRS[bank.window]]
    if len(rows) != 2:
        raise ValueError('missing command timings')
    return dict(window=bank.window, cycles=cycles, task=task, seed=seed, words=len(codes),
                mean_writes=writes.mean(), mean_holds=holds.mean(), selections=2 * writes.mean(),
                driven_cycles=sum(row['cycles'] for row in rows) * writes.mean(),
                counter_ticks=elapsed.mean() * ticks, mean_ms=ms.mean(), min_ms=ms.min(), max_ms=ms.max(),
                pair_decodes=BITS, projections=1, comparisons=1)


def summarize(cases):
    keys = ('window', 'path', 'cycles', 'task', 'arm', 'rms_us')
    groups = defaultdict(list)
    for row in cases:
        groups[tuple(row[name] for name in keys)].append(row)
    for key, group in groups.items():
        totals = {name: sum(row[name] for row in group) for name in ('words', 'writes', 'errors', 'write_errors', 'hold_errors')}
        yield dict(zip(keys, key), cases=len(group), passed=sum(row['passed'] for row in group), **totals,
                   minimum_mv=min(row['minimum_mv'] for row in group))


def program_sources():
    return quiet_sources() + [Path(__file__), ROOT / 'simulations/cassette_quiet_carry.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'programs')
    output = parser.parse_args().output
    checked = digital_check()
    paths, hashes = load()
    cases, ledger = [], []
    for bank, samples, methods in paths:
        records = list(responses(bank, samples, methods))
        for cycles in (bank.timing['frame'], SHORT):
            taps = [item for _, _, wait, item in records if wait == cycles]
            for seed in SEEDS:
                for task, left, right, initial in commands(seed):
                    codes = encode(left, right, initial)
                    readings = play(bank, taps, codes, seed)
                    target = (left + right + initial) >> BITS
                    cases.extend(score(bank, samples, cycles, codes, target, readings, seed, task))
                    ledger.append(costs(bank, codes, seed, task, cycles))
    summary = list(summarize(cases))
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'costs.csv': ledger}, hashes, program_sources(),
         seeds=SEEDS, words=WORDS, jitter_us=JITTER, arms=ARMS, digital_comparisons=checked)
    for row in summary:
        if row['path'] == 'plate' and row['rms_us'] == .25 and row['arm'] == 'field':
            print(row['window'], row['cycles'], row['task'], row['passed'], '/', row['cases'],
                  'errors', row['errors'], '/', row['words'], 'minimum mV', round(row['minimum_mv'], 3))


if __name__ == '__main__':
    main()