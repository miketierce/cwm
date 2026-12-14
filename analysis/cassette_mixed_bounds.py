"""R95. Test ordinary and short operations on one clock without clearing the previous packet."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_linked import JOINT, hold_ms, pair
from analysis.cassette_residual_study import (
    BASE, LIMIT, ROOT, SHIFTS, experiment, gates, labels, packet_sources, packets, save,
)
from simulations.cassette_adder import projected_range
from simulations.cassette_gap_order import MIXED, RATIO, TRIPLES
from simulations.cassette_receiver import OFFSET, arc, corners, transform
from simulations.cassette_residual import PAIRS, SAME, TOLERANCE, adverse_factors


PROTOCOL = ROOT / 'docs/CASSETTE_RESIDUAL_LOAD_PROTOCOL.md'
SEEDS = (20269614, 20269615, 20269616)


def sources():
    return packet_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_linked.py']


def compact_echo(terms, coast):
    return terms[..., 2:3, :] * np.array([coast, 1.])[:, None]


def ranges(current, previous, ratio, angle, coast):
    """Allow either predecessor, bounding each older slot by the larger total magnitude."""
    codes = PAIRS if current.shape[-2] == 2 else TRIPLES

    def limits(taps, signs):
        return [value[..., np.arange(len(signs[0])), signs].sum(axis=-1) for value in projected_range(taps, angle)]

    low, high = limits(current, codes)
    short = compact_echo(previous, coast)
    old, recent = limits(previous, TRIPLES), limits(short, PAIRS)
    maximum = np.maximum(abs(previous).max(axis=-1).sum(axis=-1), abs(short).max(axis=-1).sum(axis=-1))
    older = 1.1 * maximum * abs(ratio) / (1 - abs(ratio))
    bottom = np.concatenate((old[0], recent[0]), axis=-1) - older[..., None]
    top = np.concatenate((old[1], recent[1]), axis=-1) + older[..., None]
    rest = np.zeros_like(bottom[..., :1])
    return (low[..., None, :] + np.concatenate((bottom, rest), axis=-1)[..., None],
            high[..., None, :] + np.concatenate((top, rest), axis=-1)[..., None])


def normal_bounds(bank, sample, rate, clock, gap, angle, coast):
    level = sample.lane.cutoff
    guard = 3 * bank.quiet + OFFSET * level
    axes = np.array(arc(2.))[:, None, None, None, None]
    low, high = ranges(axes * gap.current, axes * gap.first, gap.ratio, angle, coast)
    limit = RATIO * level
    branch = np.where(MIXED, limit - np.maximum(-low, high), np.maximum(low, -high) - limit)
    axes = -1j * np.array(arc(3.))[:, None, None, None, None]
    low, high = ranges(axes * gap.current, axes * gap.first, gap.ratio, angle, coast)
    direction = np.where(TRIPLES[:, 0], low, -high)[..., MIXED]
    delayed = []
    for early, late in product(SHIFTS, repeat=2):
        common, slip, weight, retain, _ = corners(JOINT, hold_ms(bank.frequency, rate, early, late))
        combined = transform(pair(clock, early, late), common, slip, weight * retain)
        low, high = ranges(combined.current[len(weight):], combined.first[len(weight):], clock.ratio, angle, coast)
        extra = weight * (retain * 3 * bank.quiet + JOINT.error_mv)
        delayed.append((np.where(TRIPLES[:, 2], low, -high)[..., ~MIXED] - extra[:, None, None, None]).min())
    return dict(branch_mv=branch.min() - guard - TOLERANCE * limit, order_mv=direction.min() - guard,
                delayed_mv=min(delayed) - guard)


def pair_bounds(bank, sample, clock, packet, angle, coast):
    level = sample.lane.cutoff
    guard = 3 * bank.quiet + (OFFSET + TOLERANCE) * level
    axes = np.array(arc(2.))[:, None, None, None, None]
    previous = clock.fitted[:, 0]
    np.testing.assert_allclose(compact_echo(previous, coast), packet.previous, rtol=0, atol=1e-9)
    low, high = ranges(axes * packet.current, axes * previous, packet.ratio, angle, coast)
    values = np.where(SAME, np.maximum(low, -high) - level, level - np.maximum(-low, high)) - guard
    minimum = values.min(axis=(0, 1, 2))
    first, second, carry = TRIPLES.T
    parity = carry ^ ((first == 0) & (second == 1))
    result = dict(any_mv=minimum.min(), packet_mv=minimum[8:12].min(), triple_mv=minimum[:8].min(),
                  rest_mv=minimum[12].min())
    for invert, mode in enumerate(('equal', 'xor')):
        possible = PAIRS[:, 0] == (parity ^ invert)[:, None]
        restricted = np.where(possible, minimum[:8], np.inf)
        code, pair_code = np.unravel_index(restricted.argmin(), restricted.shape)
        result.update({mode + '_mv': restricted.min(), mode + '_triple': code, mode + '_pair': pair_code})
    return result


def replay(bank, sample, clock, packet, angle, invert, code, pair_code):
    """Realize an adverse full nibble ending in the required producer triple from preset zero."""
    first, second, carry = TRIPLES[code]
    if (carry ^ int(first == 0 and second == 1) ^ invert) != PAIRS[pair_code, 0]:
        raise ValueError('inconsistent producer and packet')
    prefix = [2, 1, 1] if carry else [0, 0, 0]
    codes = TRIPLES[prefix + [code]]
    same = bool(SAME[pair_code])
    level = sample.lane.cutoff
    limit = level * (1 + (TOLERANCE + OFFSET) * (1 if same else -1))
    worst = None
    for shift, turn, phase, direction in product(range(3), range(4), (-2., 0., 2.), (-1, 1)):
        axis = np.exp(1j * np.deg2rad(phase))
        past = clock.fitted[shift, 0, turn, np.arange(3), codes]
        current = packet.current[shift, turn, np.arange(2), PAIRS[pair_code]]
        coefficients = np.r_[(past * packet.ratio ** np.arange(3, -1, -1)[:, None]).ravel(), current]
        drive = adverse_factors(direction * axis * coefficients, angle)
        history = 0j
        for previous, launch in zip(past, drive[:-2].reshape(4, 3)):
            history = history * packet.ratio + previous @ launch
        old = (history * axis).real
        new = (current @ drive[-2:] * axis).real
        measurement = old + new + direction * 3 * bank.quiet
        margin = (abs(measurement) - limit) * (1 if same else -1)
        if worst is None or margin < worst['margin_mv']:
            worst = dict(mode=('equal', 'xor')[invert], triple=code, pair=pair_code, first_three='211' if carry else '000',
                         turn=turn, shift=SHIFTS[shift], axis_deg=phase, direction=direction, older_mv=old, pair_mv=new,
                         observed_mv=measurement, threshold_mv=limit, margin_mv=margin, wrong=bool((abs(measurement) > limit) != same),
                         gains=' '.join(str(float(abs(value))) for value in drive),
                         phases=' '.join(str(float(np.angle(value))) for value in drive))
    return worst


def screen(bank, samples, methods, rate, clocks, gaps, models, wait):
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    switches = gates(bank, methods)
    records, histories = [], []
    for sample, clock, gap, model in zip(samples, clocks, gaps, models):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        coast = sample.lane.decay ** ((bank.timing['probe'] + wait) / bank.timing['frame'])
        common = dict(path=path, **labels(sample))
        normal = normal_bounds(bank, sample, rate, clock, gap, angle, coast)
        short = pair_bounds(bank, sample, clock, model, angle, coast)
        safe = min(normal.values())
        row = dict(**common, **normal, **short, normal_mv=safe, shared_ok=switches[path]['shared_ok'])
        for invert, mode in enumerate(('equal', 'xor')):
            witness = replay(bank, sample, clock, model, angle, invert, short[mode + '_triple'], short[mode + '_pair'])
            if witness['margin_mv'] < short[mode + '_mv'] - 1e-8:
                raise ValueError('replay below mixed-history bound')
            histories.append(dict(**common, **witness))
            row[mode + '_wrong'] = witness['wrong']
            row[mode + '_ok'] = bool(row['shared_ok'] and min(safe, short[mode + '_mv']) > 0)
        records.append(row)
    return records, histories


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'mixed')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, gaps = experiment()
    models = list(packets(bank, samples, methods, rate, clocks))
    cases, histories = screen(bank, samples, methods, rate, clocks, gaps, models, bank.timing['wait'])
    save(output, {'cases.csv': cases, 'histories.csv': histories}, hashes, sources(), seeds=SEEDS, wait=bank.timing['wait'])
    for path in ('plate', 'filter'):
        group = [row for row in cases if row['path'] == path]
        print(path, {key: round(min(row[key] for row in group), 4) for key in cases[0] if key.endswith('_mv')})
        for mode in ('equal', 'xor'):
            print(mode, 'pass / wrong witness', sum(row[mode + '_ok'] for row in group), sum(row[mode + '_wrong'] for row in group))


if __name__ == '__main__':
    main()