"""R66. Reconstruct stored launches and exercise the word boundary without clearing motion."""

import argparse
from itertools import groupby, product
from pathlib import Path

import numpy as np

from analysis.cassette_linked import BASE, LIMIT, PROTOCOL, load, pair, rows, save, sources
from simulations.cassette_gate import HISTORY
from simulations.cassette_receiver import MAJORITY, OFFSET, TRIPLES, projections


def readings(clock, row, bits, drives, quiet, cutoff, direction):
    """Sum each launch at its actual age, then apply the two reference rotations and hold."""
    first, second = projections(clock, int(row['turn']), np.asarray(bits), drives)
    common, slip = np.exp(1j * np.deg2rad([float(row[name]) for name in ('common_deg', 'slip_deg')]))
    early, late = (first * common).real, (second * common * slip).real
    noise = direction * 3 * quiet
    stored = float(row['retained']) * (early + noise) + direction * abs(float(row['stored_error_mv']))
    offset = direction * OFFSET * cutoff
    return early, late, early - noise - offset, late - noise - float(row['weight']) * stored - offset


def histories(base, bank, samples, clocks):
    records = rows(base / 'bounds/cases.csv')
    traces = rows(base / 'bounds/witnesses.csv')
    models = {(item.edge, item.capture, item.tail): (item, clock) for item, clock in zip(samples, clocks)}
    for case, group in groupby(traces, key=lambda item: int(item['case'])):
        row, history = records[case], list(group)
        if int(row['case']) != case or [int(item['index']) for item in history] != list(range(HISTORY + 1)):
            raise ValueError('missing or misordered launch')
        sample, clock = models[row['edge'], int(row['capture']), float(row['tail'])]
        selected = pair(clock, int(row['early']), int(row['late']))
        digits = np.array([int(item['code']) for item in history])
        bits = TRIPLES[digits]
        drives = np.array([[float(item[f'gain_{slot}']) * np.exp(1j * float(item[f'phase_{slot}']))
                            for slot in range(3)] for item in history])
        if np.max(abs(abs(drives) - 1)) > .1 + 1e-12 or np.max(abs(np.angle(drives))) > 2 * np.pi * bank.frequency * LIMIT * 1e-6 + 1e-12:
            raise ValueError('launch outside bounds')
        keep = int(row['keep'])
        target = int(bits[-1, 2] if keep else MAJORITY[digits[-1]])
        if target != int(row['expected']) or digits[-1] != int(row['triple']):
            raise ValueError('wrong instruction target')
        early, late, update, held = readings(selected, row, bits, drives, bank.quiet, sample.lane.cutoff, 2 * target - 1)
        np.testing.assert_allclose([early, late, held if keep else update],
                                   [float(row[key]) for key in ('early_raw_mv', 'late_raw_mv', 'result_mv')],
                                   rtol=0, atol=1e-8)
        yield row, sample, clock, drives


def words(bank, row, sample, clock, trace, previous, inverted, shifted, boundary_update=False):
    """Seven equal pairs, a known final pair, then a fresh preset followed by eight holds."""
    if float(row['retained']) != 1 or int(row['triple']) != 3 or not int(row['keep']):
        raise ValueError('expected the high-carry, no-droop R64 example')
    shifts = (int(row['early']), int(row['late'])) if shifted else (0, 0)
    selected = pair(clock, *shifts)
    drives = np.vstack((trace[-9:], np.ones((7, 3), complex)))
    prefix = (previous & 1) ^ inverted
    preset = 1 - inverted
    operands = [(prefix, prefix)] * 7 + [((previous >> 2) ^ inverted, (previous >> 1 & 1) ^ inverted)]
    operands += [(inverted, preset)] + [(inverted, inverted)] * 7
    bits = []
    for index, (left, right) in enumerate(operands):
        if index % 8 == 0:
            carry = expected = prefix if index == 0 else preset
        update = index < 7 or (index == 8 and boundary_update)
        if update:
            expected = (left + right + expected) >> 1
        bits.append((left, right, carry))
        early, late, fresh, held = readings(selected, row, bits, drives[:index + 1], bank.quiet if index == 8 else 0.,
                                           sample.lane.cutoff, 2 * preset - 1)
        decision = fresh if update else held
        yield dict(case=row['case'], mode=row['mode'], previous=previous ^ (7 * inverted), inverted=inverted,
                   shifted=shifted, boundary_update=boundary_update, step=index, update=update,
                   first=left, second=right, incoming=carry, early_mv=early, late_mv=late, decision_mv=decision,
                   expected=expected, observed=int(decision > 0), wrong=bool((decision > 0) != expected))
        carry = int(decision > 0)


def boundary(bank, replay, boundary_update=False):
    for mode in ('nominal', 'joint'):
        example = min((item for item in replay if item[0]['path'] == 'plate' and item[0]['mode'] == mode),
                      key=lambda item: float(item[0]['replay_mv']))
        for previous, inverted, shifted in product((0, 2, 4, 1, 7), (0, 1), (False, True)):
            yield from words(bank, *example, previous, inverted, shifted, boundary_update)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, _, hashes, _, clocks = load()
    replay = list(histories(base, bank, samples, clocks))
    if len(replay) != len(rows(base / 'bounds/windows.csv')):
        raise ValueError('missing limiting histories')
    cases = list(boundary(bank, replay))
    save(base / 'replay', {'words.csv': cases}, hashes, sources() + [Path(__file__), PROTOCOL, Path(__file__).with_name('cassette_linked.py')],
         histories=len(replay), history_length=HISTORY + 1)
    print('verified traces', len(replay))
    for mode, shifted in product(('nominal', 'joint'), (False, True)):
        group = [row for row in cases if row['mode'] == mode and row['shifted'] == shifted]
        print(mode, shifted, 'first after preset', [(row['previous'], round(row['decision_mv'], 4))
                                                   for row in group if row['step'] == 8],
              'stage/final errors', sum(row['wrong'] for row in group), sum(row['wrong'] for row in group if row['step'] == 15))


if __name__ == '__main__':
    main()