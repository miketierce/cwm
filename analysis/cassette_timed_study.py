"""R59. A drive-invariant choice between carry update and carry keep."""

import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_unread import (
    BASE, BITS, LIMITS, PAIRS, ROOT, SHORT, TRIPLES, all_slots, check, labels, load, save, unread_sources,
)
from simulations.cassette_timed_logic import MAJORITY, intervals, timing, witness


PROTOCOL = ROOT / 'docs/CASSETTE_TIMED_LOGIC_PROTOCOL.md'
MODELS = ('recorded', 'fitted', 'isolated')
GROUP = ('window', 'path', 'idle', 'model', 'limit_us')


def timed_sources():
    return unread_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_timed_logic.py']


def challenge(params, slot, targets):
    early, late = targets
    mode = int(late.min() < early.min())
    delay = BITS * mode
    score = targets[mode]
    turn, triple = np.unravel_index(score.argmin(), score.shape)
    expected = TRIPLES[triple, slot] if mode else MAJORITY[triple]
    bits, drives, raw, shift = witness(*params, delay, turn, triple, expected)
    clearance = (2 * int(expected) - 1) * (raw + shift)
    np.testing.assert_allclose(clearance, score.min(), atol=1e-8)
    metadata = dict(read_cycles=delay * SHORT, turn=turn, triple=triple, expected=int(expected),
                    actual=int(raw + shift > 0), raw_mv=raw, shift_mv=shift, realized_mv=clearance)
    return metadata, bits, drives


def sweep(bank, samples, methods, taps):
    slot = PAIRS[bank.window][1]
    cases, minima, worst = [], {}, {}
    for path, idle, model, limit in product(methods, (0, 1), MODELS, LIMITS):
        identity = dict(window=bank.window, path=path, idle=idle, model=model, limit_us=limit)
        gate = check(methods[path]['center_periodic'], bank.timing['wait'], True, 32, limit)
        group = tuple(identity.values())
        for sample, response in zip(samples, taps):
            if (sample.edge == 'filter') != (path == 'filter'):
                continue
            params = timing(response, idle, model), bank.frequency, limit, bank.quiet, sample.lane.cutoff
            scores, absolute = intervals(*params, slot)
            early, late = scores[0, 0], scores[1, BITS]
            slack = min(early.min(), late.min())
            corner, bits, drives = challenge(params, slot, (early, late))
            row = dict(**identity, **labels(sample), early_mv=early.min(), late_mv=late.min(), slack_mv=slack,
                       absolute_mv=min(absolute[0, 0].min(), absolute[1, BITS].min()),
                       shared_ok=gate['shared_ok'], eligible=bool(slack > 0 and gate['shared_ok']), **corner)
            cases.append(row)
            if model == 'recorded' and (group not in worst or worst[group][0]['slack_mv'] > slack):
                worst[group] = row, bits, drives
            limit_curve = scores.min(axis=(2, 3))
            minima[group] = np.minimum(minima.get(group, limit_curve), limit_curve)
    curves = [dict(zip(GROUP, group), cycles=SHORT * index, update_mv=update, keep_mv=keep)
              for group, curve in minima.items() for index, (update, keep) in enumerate(curve.T)]
    examples = [dict(**row, frame=frame, code=4 * code[0] + 2 * code[1] + code[2],
                     **{f'gain_{slot}': abs(value) for slot, value in enumerate(drive)},
                     **{f'phase_{slot}': np.angle(value) for slot, value in enumerate(drive)})
                for row, bits, drives in worst.values() for frame, (code, drive) in enumerate(zip(bits, drives))]
    return cases, curves, examples


def summarize(cases):
    groups = defaultdict(list)
    for row in cases:
        groups[tuple(row[name] for name in GROUP)].append(row)
    for key, group in groups.items():
        yield dict(zip(GROUP, key), models=len(group), early_mv=min(row['early_mv'] for row in group),
                   late_mv=min(row['late_mv'] for row in group), absolute_mv=min(row['absolute_mv'] for row in group),
                   joint=sum(row['slack_mv'] > 0 for row in group), wrong=sum(row['actual'] != row['expected'] for row in group),
                   shared_ok=group[0]['shared_ok'], eligible=sum(row['eligible'] for row in group))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'timing')
    output = parser.parse_args().output
    paths, hashes = load()
    cases, curves, examples = [], [], []
    for args in paths:
        records, minima, witnesses = sweep(*args, list(all_slots(*args)))
        cases.extend(records)
        curves.extend(minima)
        examples.extend(witnesses)
    summary = list(summarize(cases))
    files = {'cases.csv': cases, 'summary.csv': summary, 'curves.csv': curves, 'witnesses.csv': examples}
    save(output, files, hashes, timed_sources(), limits_us=LIMITS, read_cycles=[0, BITS * SHORT])
    for row in summary:
        if row['model'] == 'recorded' and row['limit_us'] == .25:
            print(row['window'], row['path'], row['idle'], 'joint', row['joint'], '/', row['models'],
                  'worst mV', round(row['early_mv'], 3), round(row['late_mv'], 3), 'wrong', row['wrong'])


if __name__ == '__main__':
    main()