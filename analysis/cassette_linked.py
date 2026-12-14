"""R66. Separate true carry feedback from a fresh preset at the next word."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_receiver_study import (
    BASE, LIMIT, ROOT, SHIFTS, WINDOWS, hold_ms, labels, load, pair, rows, save, sources,
)
from simulations.cassette_adder import projected_range
from simulations.cassette_receiver import Receiver, corners, transform
from simulations.cassette_timed_logic import MAJORITY, OFFSET, SLOTS, TRIPLES, intervals


PROTOCOL = ROOT / 'docs/CASSETTE_LINKED_PROTOCOL.md'
OPERATIONS = ('update', 'keep')
CARRY = TRIPLES[:, 2].astype(bool)
LINKED = (MAJORITY[:, None] == CARRY) | (CARRY[:, None] == CARRY)
JOINT = Receiver(**WINDOWS['joint'])


def transitions(clock, frequency, quiet, cutoff, duration):
    """Index by operation, preceding triple and current triple; bound all earlier signs."""
    common, slip, weight, retain, _ = corners(JOINT, duration)
    count = len(weight)
    combined = transform(clock, common, slip, weight * retain)
    angle = 2 * np.pi * frequency * LIMIT * 1e-6
    target = np.repeat(np.stack((MAJORITY, CARRY)), count, axis=0)
    extra = weight * (retain * 3 * quiet + JOINT.error_mv)
    guard = 3 * quiet + OFFSET * cutoff + np.concatenate((np.zeros(count), extra))

    def ranges(taps):
        low, high = projected_range(taps, angle)
        return low[..., SLOTS, TRIPLES].sum(axis=-1), high[..., SLOTS, TRIPLES].sum(axis=-1)

    low, high = ranges(combined.current)
    start = np.where(target[:, None], low, -high) - guard[:, None, None]
    low, high = ranges(combined.first)
    previous = np.where(target[:, None, None], low[..., None], -high[..., None])
    ratio = abs(clock.ratio)
    prefix = 1.1 * abs(combined.fitted).max(axis=-1).sum(axis=-1) * ratio / (1 - ratio)
    absolute = start[:, :, None] + previous - prefix[:, :, None, None]

    scores, _ = intervals(combined, frequency, LIMIT, quiet, cutoff, 2)
    unrestricted = np.concatenate((scores[0, :count], scores[1, count:] - extra[:, None, None]))
    signed = unrestricted[:, :, None] + (previous - previous.min(axis=2, keepdims=True))
    if (absolute > signed + 1e-8).any():
        raise ValueError('absolute history was not conservative')

    def minimum(values):
        return values.reshape(2, count, 4, 8, 8).min(axis=(1, 2))

    return start.reshape(2, count, 4, 8).min(axis=(1, 2)), minimum(absolute), minimum(signed)


def screen(bank, samples, rate, clocks, controls):
    cases = []
    minima = {path: np.full((2, 2, 8, 8), np.inf) for path in ('plate', 'filter')}
    for sample, clock in zip(samples, clocks):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        for early, late in product(SHIFTS, repeat=2):
            control = controls[sample.edge, sample.capture, sample.tail, early, late]
            duration = hold_ms(bank.frequency, rate, early, late)
            start, absolute, signed = transitions(pair(clock, early, late), bank.frequency, bank.quiet,
                                                  sample.lane.cutoff, duration)
            np.testing.assert_allclose(signed.min(axis=(1, 2)), [float(control[key]) for key in ('early_mv', 'late_mv')],
                                       rtol=0, atol=1e-8)
            minima[path] = np.minimum(minima[path], np.stack((absolute, signed)))
            for index, operation in enumerate(OPERATIONS):
                linked = np.where(LINKED, absolute[index], np.inf)
                before, current = np.unravel_index(linked.argmin(), linked.shape)
                cases.append(dict(path=path, **labels(sample), early=early, late=late, operation=operation,
                                  shared_ok=control['shared_ok'] == 'True', start_mv=start[index].min(),
                                  linked_mv=linked.min(), previous=before, current=current,
                                  linked_signed_mv=signed[index][LINKED].min(), preset_mv=absolute[index].min(),
                                  preset_signed_mv=signed[index].min()))
    pairs = [dict(path=path, operation=OPERATIONS[index], previous=before, current=current,
                  after_update=MAJORITY[before] == CARRY[current], after_keep=CARRY[before] == CARRY[current],
                  linked=LINKED[before, current], absolute_mv=values[0, index, before, current],
                  signed_mv=values[1, index, before, current])
             for path, values in minima.items() for index, before, current in np.ndindex(2, 8, 8)]
    return cases, pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, _, hashes, rate, clocks = load()
    table = base / 'bounds/cases.csv'
    controls = {(row['edge'], int(row['capture']), float(row['tail']), int(row['early']), int(row['late'])): row
                for row in rows(table, mode='joint')}
    cases, pairs = screen(bank, samples, rate, clocks, controls)
    if len(cases) != len(controls) * 2 or not all(row['shared_ok'] for row in cases):
        raise ValueError('incomplete R64 comparison or failed switching')
    save(base / 'linked', {'cases.csv': cases, 'pairs.csv': pairs}, hashes, sources() + [Path(__file__), PROTOCOL],
         linked=int(LINKED.sum()), limit_us=LIMIT, verified_windows=len(controls))
    for path, operation in product(('plate', 'filter'), OPERATIONS):
        group = [row for row in cases if row['path'] == path and row['operation'] == operation]
        for field in ('start_mv', 'linked_mv', 'linked_signed_mv', 'preset_mv', 'preset_signed_mv'):
            worst = min(group, key=lambda item: item[field])
            print(path, operation, field, round(worst[field], 5), worst['edge'], worst['capture'], worst['tail'],
                  'windows', worst['early'], worst['late'])
        failed = [row for row in pairs if row['operation'] == operation and row['path'] == path and row['absolute_mv'] <= 0]
        print('nonpositive linked/preset-only pairs', sum(row['linked'] for row in failed),
              sum(not row['linked'] for row in failed))


if __name__ == '__main__':
    main()