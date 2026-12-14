"""R41. One four-phase pulse vs two separate two-phase paths at equal squared drive."""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from analysis.cassette_columns import PROTOCOL
from analysis.cassette_execution_study import BASE, ROOT, banks, operands, record
from analysis.cassette_parallel import pair_order
from simulations.cassette_clock import fundamental
from simulations.cassette_execution import Condition, Stream, execute
from simulations.cassette_gate import HISTORY
from simulations.cassette_program import compile_task
from simulations.cassette_quadrature import SETTINGS, packed, quadrature_program, scatter


SEEDS = (20265814, 20265815, 20265816)


def tables(bank):
    """Undo the stored normalizer to recover the same early training weights for the diagonal phases."""
    codes = {}
    for index, label in enumerate(bank.labels):
        kind = label['path']
        if kind in codes:
            continue
        slots = [row for row in bank.commands if row['turn'] == 0 and row['bit'] == 1 and row['path'] == kind]
        voltages = np.array([fundamental(row['period'], row['high'], row['delay']) for row in slots])
        weights = voltages / bank.drives[index]['rounded'][0, :, 1]
        codes[kind] = quadrature_program(bank.frequency, bank.timing, weights)
    return [codes[row['path']] for row in bank.labels]


def separate(bank, plan, values, seed, settings):
    count = HISTORY + len(values) * len(plan.gates)
    random = np.random.default_rng(seed + 1000)
    waves = []
    for channel in (0, 1):
        drive, noise = scatter(count, bank.frequency, bank.quiet, seed + 2000 + channel,
                               [jitter for jitter, _ in settings])
        drive[:HISTORY] *= random.choice([-1, 1], size=(HISTORY, 2, 1))
        waves.append((drive, noise))
    for variant, (_, angle) in enumerate(settings):
        streams = [Stream(values[:, index], drives[:, :, variant], noise)
                   for index, (drives, noise) in enumerate(waves)]
        lanes = [replace(lane, axis=lane.axis * np.exp(-1j * np.deg2rad(angle))) for lane in bank.lanes]
        result = execute(plan, streams, lanes, bank.drives, [Condition('separate', amplitude=1 / np.sqrt(2.))],
                         bank.frequency, bank.timing, partners=pair_order(bank))
        yield result.words[:, :, :, 0]


def observations(bank, target, predicted, arm, settings, seed):
    errors = predicted != target[:, :, :, None, None]
    individual = errors.any(axis=1).sum(axis=0)
    both = errors.any(axis=(1, 2)).sum(axis=0)
    for variant, (jitter, angle) in enumerate(settings):
        for index, label in enumerate(bank.labels):
            wrong = both[variant, index]
            yield dict(window=bank.window, seed=seed, arm=arm, rms_us=jitter, degrees=angle, **label,
                       pairs=len(target), first=individual[0, variant, index], second=individual[1, variant, index],
                       wrong=wrong, exact=1 - wrong / len(target), passed=bool(wrong / len(target) <= .01))


def sweep(bank):
    plan = compile_task('add')
    codes = tables(bank)
    for seed in SEEDS:
        values = np.stack([operands('add', number) for number in (seed, seed + 100)], axis=1)
        inputs = plan, values, bank.lanes, codes, bank.frequency, bank.quiet, seed + 10000
        joined = packed(*inputs)
        isolated = np.stack(list(separate(bank, plan, values, seed, SETTINGS)), axis=3)
        missing = packed(*inputs, settings=((0., 0),), drop_q=True)
        target = values.sum(axis=2)[:, None, :]
        yield from observations(bank, target, joined, 'packed', SETTINGS, seed)
        yield from observations(bank, target, isolated, 'separate', SETTINGS, seed)
        yield from observations(bank, target, missing, 'without_q', ((0., 0),), seed)


def summarize(cases):
    groups = {}
    for row in cases:
        groups.setdefault(tuple(row[name] for name in ('window', 'arm', 'path', 'rms_us', 'degrees')), []).append(row)
    for (window, arm, path, jitter, angle), group in groups.items():
        yield dict(window=window, arm=arm, path=path, rms_us=jitter, degrees=angle, cases=len(group),
                   passes=sum(row['passed'] for row in group), pairs=sum(row['pairs'] for row in group),
                   errors=sum(row['wrong'] for row in group), worst_exact=min(row['exact'] for row in group),
                   mean_exact=np.mean([row['exact'] for row in group]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'packing')
    output = parser.parse_args().output
    paths, hashes = banks()
    rows = [row for bank in paths for row in sweep(bank)]
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary}, hashes, seeds=SEEDS, settings=SETTINGS,
           extra=[Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_quadrature.py',
                  ROOT / 'analysis/cassette_columns.py', ROOT / 'analysis/cassette_parallel.py'])
    for row in summary:
        if row['path'] == 'plate' and (row['arm'] != 'separate' or not row['degrees']):
            print(row['window'], row['arm'], row['rms_us'], row['degrees'], row['passes'],
                  row['errors'], round(row['worst_exact'], 5))


if __name__ == '__main__':
    main()