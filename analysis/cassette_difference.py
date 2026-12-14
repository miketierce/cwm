"""R62. Subtract one third of the earlier signed sum to reinforce a delayed minority."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_timed_programs import service
from analysis.cassette_unread import BASE, BITS, LIMITS, METHOD, OFFSET, ROOT, SHORT, TRIPLES, all_slots, check, labels, load, save
from analysis.cassette_window_logic import FAST
from analysis.cassette_window_test import later, nomination, window_sources
from simulations.cassette_timed_logic import MAJORITY, SLOTS, Timing, intervals, timing, witness


PROTOCOL = ROOT / 'docs/CASSETTE_DIFFERENCE_PROTOCOL.md'
WEIGHTS = {'plain': 0., 'opposite': -1 / 3, 'mean': 1 / 3, 'low': .95 / 3, 'high': 1.05 / 3}
SEEDS = (20268014, 20268015, 20268016)


def combine(clock, weight):
    def pair(values):
        return np.stack((values[0], values[-1] - weight * values[0]))

    return Timing(pair(clock.current), pair(clock.first), pair(clock.fitted), clock.ratio)


def literal(clock, turn, bits, drives):
    """Sum actual launch ages separately at the two receiver windows."""
    readings = []
    for window in (0, -1):
        terms = clock.fitted[window, turn] * (clock.ratio ** np.arange(len(bits) - 2, -1, -1))[:, None, None]
        terms[-1] = clock.first[window, turn]
        older = terms[np.arange(len(bits) - 1)[:, None], SLOTS, bits[:-1]]
        current = clock.current[window, turn, SLOTS, bits[-1]]
        readings.append((current @ drives[-1] + np.sum(older * drives[:-1])).real)
    return readings


def budget(bank, sample, clock, limit, weight):
    combined = combine(clock, weight)
    cutoff = sample.lane.cutoff
    scores, conservative = intervals(combined, bank.frequency, limit, bank.quiet, cutoff, 2)
    extra = 3 * bank.quiet * abs(weight)
    early, late = scores[0, 0], scores[1, 1] - extra
    keep = int(late.min() < early.min())
    limiting = late if keep else early
    turn, triple = np.unravel_index(limiting.argmin(), limiting.shape)
    target = int(TRIPLES[triple, 2] if keep else MAJORITY[triple])
    bits, drives, raw, shift = witness(combined, bank.frequency, limit, bank.quiet * (1 + keep * abs(weight)),
                                      cutoff, keep, turn, triple, target)
    first, second = literal(clock, turn, bits, drives)
    actual = second - weight * first if keep else first
    sign = 2 * target - 1
    quiet = 3 * bank.quiet
    early_noise = sign * np.sign(weight) * quiet if keep else -sign * quiet
    late_noise = -sign * quiet if keep else 0.
    noisy = second + late_noise - weight * (first + early_noise) if keep else first + early_noise
    realized = sign * noisy - OFFSET * cutoff
    np.testing.assert_allclose([actual, realized, sign * (raw + shift)],
                               [raw, limiting.min(), limiting.min()], atol=1e-8)
    result = dict(early_mv=early.min(), late_mv=late.min(), margin_mv=limiting.min(),
                  absolute_mv=min(conservative[0, 0].min(), conservative[1, 1].min() - extra),
                  turn=turn, triple=triple, keep=keep, expected=target, first_mv=first, second_mv=second,
                  early_noise_mv=early_noise, late_noise_mv=late_noise, offset_mv=-sign * OFFSET * cutoff,
                  realized_mv=realized, wrong=bool((noisy > sign * OFFSET * cutoff) != target))
    return result, bits, drives


def screen(bank, samples, methods, groups):
    cases, examples = [], {}
    switches = {(path, limit): check(clocks[METHOD], bank.timing['wait'], True, 32, limit)
                for path, clocks in methods.items() for limit in LIMITS}
    for (idle, delay), clocks in groups.items():
        for sample, (clock, _) in zip(samples, clocks):
            path = 'filter' if sample.edge == 'filter' else 'plate'
            for limit in LIMITS:
                gate = switches[path, limit]
                for mode, weight in WEIGHTS.items():
                    record, bits, drives = budget(bank, sample, clock, limit, weight)
                    row = dict(path=path, **labels(sample), idle=idle, delay=delay, limit_us=limit, mode=mode,
                               weight=weight, **record, shared_ok=gate['shared_ok'],
                               eligible=bool(gate['shared_ok'] and record['margin_mv'] > 0))
                    cases.append(row)
                    key = path, idle, delay, limit, mode
                    if delay == BITS * SHORT and limit == .25 and (key not in examples
                            or row['margin_mv'] < examples[key][0]['margin_mv']):
                        examples[key] = row, bits, drives
    histories = [dict(**row, index=index, code=4 * code[0] + 2 * code[1] + code[2],
                      **{f'gain_{slot}': abs(value) for slot, value in enumerate(drive)},
                      **{f'phase_{slot}': np.angle(value) for slot, value in enumerate(drive)})
                 for row, bits, drives in examples.values() for index, (code, drive) in enumerate(zip(bits, drives))]
    return cases, histories


def summarize(cases):
    groups = defaultdict(list)
    keys = ('path', 'idle', 'delay', 'limit_us', 'mode')
    for row in cases:
        groups[tuple(row[key] for key in keys)].append(row)
    for key, group in groups.items():
        weakest = min(group, key=lambda row: row['margin_mv'])
        yield dict(zip(keys, key), models=len(group), positive=sum(row['margin_mv'] > 0 for row in group),
                   eligible=sum(row['eligible'] for row in group), wrong=sum(row['wrong'] for row in group),
                   early_mv=min(row['early_mv'] for row in group), late_mv=min(row['late_mv'] for row in group),
                   absolute_mv=min(row['absolute_mv'] for row in group),
                   **{name: weakest[name] for name in ('margin_mv', 'edge', 'capture', 'tail', 'triple', 'turn')})


def original():
    paths, hashes = load()
    (bank, samples, methods), = [args for args in paths if args[0].window == FAST]
    taps = list(all_slots(bank, samples, methods))
    groups = {(idle, BITS * SHORT): [(timing(item, idle), None) for item in taps] for idle in (0, 1)}
    return bank, samples, methods, hashes, groups


def difference_sources():
    return window_sources() + [Path(__file__), PROTOCOL]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    center, digest = nomination(base / 'nomination')
    bank, samples, methods, hashes, groups = original()
    _, _, _, inputs, stress = later(center)
    if inputs != hashes:
        raise ValueError('changed archive')
    cases, histories = screen(bank, samples, methods, {**groups, **stress})
    summary = list(summarize(cases))
    files = {'bounds.csv': cases, 'summary.csv': summary, 'witnesses.csv': histories}
    save(base / 'difference', files, hashes, difference_sources(), weights=WEIGHTS,
         nomination_sha256=digest, limits_us=LIMITS)
    for row in summary:
        if row['limit_us'] == .25 and row['path'] == 'plate' and (row['delay'] == BITS * SHORT or row['mode'] == 'mean'):
            print(row['idle'], row['delay'], row['mode'], row['eligible'], '/', row['models'],
                  'early/late/absolute mV', *[round(row[key], 3) for key in ('early_mv', 'late_mv', 'absolute_mv')])


if __name__ == '__main__':
    main()