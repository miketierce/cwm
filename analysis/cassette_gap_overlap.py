"""R70. Check whether the wrong branch and wrong delayed sign can share one launch history."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gap_study import BASE, LIMIT, PRIOR, READ, ROOT, SHIFTS, assemble, labels, load, save, sources
from analysis.cassette_linked import JOINT, hold_ms, pair, rows, transitions
from simulations.cassette_adder import projected_range
from simulations.cassette_gap_read import MIXED, OFFSET, SLOTS, TRIPLES, adverse_factors, arc, branch, extremes
from simulations.cassette_receiver import corners


PROTOCOL = ROOT / 'docs/CASSETTE_GAP_OVERLAP_PROTOCOL.md'


def shared(clock, gap, shift, angle, quiet, level, duration, previous, current, side):
    """Lower bound on half the sum of the two slacks, not a receiver voltage."""
    common, slip, weight, retain, _ = corners(JOINT, duration)
    gap_axes = np.array(arc(JOINT.slip_deg))
    sign = 2 * int(TRIPLES[current, 2]) - 1

    def together(name):
        taps = getattr(clock, name)
        delayed = slip[:, None, None, None] * taps[1] - (weight * retain)[:, None, None, None] * taps[0]
        pre = gap_axes[:, None, None, None] * getattr(gap, name)[shift]
        return common[:, None, None, None, None] * (sign * delayed[:, None] - side * pre[None])

    def minimum(values, code):
        return projected_range(values[..., SLOTS, TRIPLES[code]], angle)[0].sum(axis=-1)

    total = minimum(together('current'), current)
    if previous != 8:
        total += minimum(together('first'), previous)
        ratio = abs(gap.ratio)
        total -= 1.1 * abs(together('fitted')).max(axis=-1).sum(axis=-1) * ratio / (1 - ratio)
    extra = weight * (retain * 3 * quiet + JOINT.error_mv)
    return (total + level - 2 * (3 * quiet + OFFSET * level) - extra[:, None, None]).min() / 2


def screen(bank, samples, rate, clocks, gaps):
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    cases, overlap = [], []
    for sample, clock, gap in zip(samples, clocks, gaps):
        level = sample.lane.cutoff
        path = 'filter' if sample.edge == 'filter' else 'plate'
        guard = 3 * bank.quiet + OFFSET * level
        low, high = extremes(gap, angle, arc(2.), True)
        inside = level - guard + np.stack((low.min(axis=(0, 2)), -high.max(axis=(0, 2))))
        outside = (np.maximum(low, -high) - level - guard)[..., ~MIXED].min()
        required, optional = [], []
        for early, late in product(SHIFTS, repeat=2):
            fixed = pair(clock, early, late)
            duration = hold_ms(bank.frequency, rate, early, late)
            start, absolute, _ = transitions(fixed, bank.frequency, bank.quiet, level, duration)
            update, delayed = np.concatenate((absolute, start[:, None]), axis=1)
            required.append(min(update.min(), delayed[:, ~MIXED].min(), outside))
            safe = np.maximum(inside, delayed)
            for polarity, shift, previous, current in np.argwhere((safe <= 0) & MIXED):
                side = int(2 * polarity - 1)
                result = shared(fixed, gap, shift, angle, bank.quiet, level, duration, previous, current, side)
                overlap.append(dict(path=path, **labels(sample), early=early, late=late, gap=SHIFTS[shift],
                                    previous=previous, current=current, side=side,
                                    gap_mv=inside[polarity, shift, previous, current], delayed_mv=delayed[previous, current],
                                    certificate_mv=result))
                safe[polarity, shift, previous, current] = result
            optional.append(safe[..., MIXED].min())
        cases.append(dict(path=path, **labels(sample), required_mv=min(required), mixed_check_mv=min(optional),
                          certified=bool(min(required + optional) > 0)))
    return cases, overlap


def joint_drive(bank, clock, gap, turn):
    """From rest, eight 000 inputs followed by 011. Minimize delayed slack plus half the gap slack."""
    def launches(current, first, degrees):
        past = first[turn, SLOTS, TRIPLES[0]] * gap.ratio ** np.arange(7, -1, -1)[:, None]
        last = current[turn, SLOTS, TRIPLES[3]]
        return np.vstack((past, last)) * np.exp(1j * np.deg2rad(degrees))

    probe = launches(gap.current[2], gap.fitted[2], -2.)
    early = launches(clock.current[0, 0], clock.fitted[0, 0], -1.)
    late = launches(clock.current[2, 1], clock.fitted[2, 1], -2.)
    return adverse_factors(.35 * early - late - .5 * probe, 2 * np.pi * bank.frequency * LIMIT * 1e-6)


def launch_values(terms, turn, code, drive):
    return terms[:, turn][:, SLOTS, TRIPLES[code]] @ drive


def two_steps(base, bank, samples, gaps, clocks):
    """Challenge both choices of C on the same misclassified R68 gap launch."""
    from itertools import groupby

    cases = rows(base / 'gap/cases.csv')
    models = {(sample.edge, sample.capture, sample.tail): (sample, gap, clock)
              for sample, gap, clock in zip(samples, gaps, clocks)}
    traces = rows(base / 'gap/witnesses.csv', wrong=True)
    for key, group in groupby(traces, key=lambda row: (int(row['case']), row['mixed'])):
        case, history = cases[key[0]], list(group)
        record = history[-1]
        sample, gap, clock = models[case['edge'], int(case['capture']), float(case['tail'])]
        previous, turn = int(record['previous']), int(record['turn'])
        drives = np.array([[float(item[f'gain_{slot}']) * np.exp(1j * float(item[f'phase_{slot}']))
                            for slot in range(3)] for item in history])
        phase = float(record['phase_deg'])
        fixed = pair(clock, -1, 1)
        for carry in (0, 1):
            code = int(record['current']) // 2 * 2 + carry
            def total(model):
                value = launch_values(model.current, turn, code, drives[-1])
                if previous != 8:
                    value += launch_values(model.first, turn, previous, drives[-2])
                return value

            raw = (total(gap)[int(record['shift']) + 1] * np.exp(1j * np.deg2rad(phase))).real
            np.testing.assert_allclose(raw, float(record['raw_mv']), atol=1e-8)
            mixed = branch(raw + float(record['noise_mv']), float(record['threshold_mv']))
            early, late = (total(fixed) * np.exp(1j * np.deg2rad([phase / 2, phase]))).real
            sign = 2 * carry - 1
            guard = 3 * bank.quiet
            held = early + sign * (guard + 1.)
            result = (early - sign * guard if mixed else late - sign * guard - .35 * held) - sign * OFFSET * sample.lane.cutoff
            yield dict(case=key[0], previous=previous, current=code, gap_raw_mv=raw, predicted_mixed=mixed,
                       decision_mv=result, target=carry, wrong=bool((result > 0) != carry))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases, overlap = screen(bank, samples, rate, clocks, gaps)
    examples = list(two_steps(base, bank, samples, gaps, clocks))
    tables = {'cases.csv': cases, 'overlap.csv': overlap, 'challenges.csv': examples}
    save(base / 'overlap', tables, hashes, sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_linked.py'],
         earlier='gap/witnesses.csv', limit_us=LIMIT)
    for path in ('plate', 'filter'):
        group = [row for row in cases if row['path'] == path]
        shared_rows = [row for row in overlap if row['path'] == path]
        print(path, 'certified', sum(row['certified'] for row in group), '/', len(group), 'shared checks', len(shared_rows),
              'nonpositive', sum(row['certificate_mv'] <= 0 for row in shared_rows))
    print('wrong choices and both carries', len(examples), 'wrong signs', sum(row['wrong'] for row in examples))


if __name__ == '__main__':
    main()