"""R39. Concurrent operations in two virtual response paths with reciprocal readout leakage."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_execution_study import BASE, banks, record, streams, truth
from simulations.cassette_execution import Condition, execute, stimulus


MIXING = (0., .01, .05, .1, .2, .5)
PHASES = (0, 90, 180, 270)


def pair_order(bank):
    lookup = {(row['path'], row['tail'], row['capture']): index for index, row in enumerate(bank.labels)}
    return np.array([lookup['plate', label['tail'], (label['capture'] + 1) % 20]
                     if label['path'] == 'plate' else index for index, label in enumerate(bank.labels)])


def settings():
    for split, fraction in product((False, True), MIXING):
        for degrees in PHASES if fraction else (0,):
            mixing = fraction * 1j ** (degrees // 90)
            yield (split, fraction, degrees), Condition('live', mix=mixing, amplitude=1 / np.sqrt(2.) if split else 1.)


def sweep(bank):
    partners = pair_order(bank)
    options, conditions = zip(*settings())
    for plan, seed, first in streams(bank, 'parallel'):
        random = np.random.default_rng(seed + 1000)
        values = random.integers([256, 256, 2], size=(len(first.operands), 3))
        second = stimulus(values, len(plan.gates), bank.frequency, bank.quiet, seed + 11000)
        result = execute(plan, [first, second], bank.lanes, bank.drives, conditions, bank.frequency,
                         bank.timing, partners=partners)
        target = np.column_stack([truth('parallel', stream.operands) for stream in (first, second)])
        errors = result.words[:, 0] != target[:, :, None, None]
        counts = errors.sum(axis=0)
        joint = errors.any(axis=1).sum(axis=0)
        for index, (split, fraction, degrees) in enumerate(options):
            for path, label in enumerate(bank.labels):
                wrong = joint[index, path]
                yield dict(window=bank.window, seed=seed, **label, partner=bank.labels[partners[path]]['capture'],
                           fixed_total=split, mixing=fraction, degrees=degrees, words=len(errors),
                           first=counts[0, index, path], second=counts[1, index, path], wrong=wrong,
                           exact=1 - wrong / len(errors), passed=bool(wrong / len(errors) <= .01),
                           pair_ms=1000 * len(plan.gates) * bank.timing['frame'] / bank.frequency)


def summarize(rows):
    groups = {}
    for row in rows:
        key = tuple(row[name] for name in ('window', 'path', 'fixed_total', 'mixing'))
        groups.setdefault(key, []).append(row)
    for (window, path, split, mixing), group in groups.items():
        pairs = {}
        for row in group:
            pairs.setdefault((row['seed'], row['tail'], row['capture']), []).append(row['passed'])
        if not all(len(checks) == (len(PHASES) if mixing else 1) for checks in pairs.values()):
            raise ValueError('incomplete phase set')
        worst = min(group, key=lambda row: row['exact'])
        yield dict(window=window, path=path, fixed_total=split, mixing=mixing, cases=len(pairs),
                   all_phases=sum(all(checks) for checks in pairs.values()), trials=len(group),
                   passes=sum(row['passed'] for row in group), errors=sum(row['wrong'] for row in group),
                   worst_exact=worst['exact'], worst_phase=worst['degrees'], pair_ms=worst['pair_ms'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'parallel')
    output = parser.parse_args().output
    paths, hashes = banks()
    rows = [row for bank in paths for row in sweep(bank)]
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary}, hashes, extra=[Path(__file__)])
    print('window, budget, mixing: passes all phases / 120, worst pair accuracy')
    for row in summary:
        if row['path'] == 'plate':
            print(row['window'], 'total' if row['fixed_total'] else 'per path', row['mixing'],
                  row['all_phases'], round(row['worst_exact'], 5))


if __name__ == '__main__':
    main()