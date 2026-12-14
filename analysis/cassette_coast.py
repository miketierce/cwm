"""R98. Follow one unread C sign into the next ordinary clock slot."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_residual_study import (
    BASE, LIMIT, METHOD, ROOT, SEEDS, SHIFTS, TERM_DIRECTORY, archived, experiment, gates, labels, packet_sources,
    run_entries, save,
)
from simulations.cassette_adder import projected_range
from simulations.cassette_gate import HISTORY
from simulations.cassette_residual import OFFSET, adverse_factors, arc


PROTOCOL = ROOT / 'docs/CASSETTE_COAST_PROTOCOL.md'
DELAYS = np.unique(np.r_[np.arange(4, 285, 4), 61])
PRIMARY = 260


def taps(bank, samples, methods, rate, clocks):
    frame, width = bank.timing['frame'], bank.timing['probe']
    offsets = np.array(SHIFTS) / rate
    ages = np.stack((DELAYS + width, DELAYS), axis=1)[:, :, None]
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    archive = archived(entry, bank, ages, offsets)
    nominal = next(sample.lane.decay for sample in samples if sample.tail == 1.)
    for sample, clock in zip(samples, clocks):
        if sample.edge == 'filter':
            elapsed = (DELAYS[:, None] + offsets * bank.frequency) / frame
            newest = (nominal ** elapsed)[:, :, None, None] * clock.current[1, 0, :, 2]
        else:
            axis = (sample.lane.axis * (-1j) ** np.arange(4))[:, None]
            command = methods['plate'][METHOD].phasor[:, 2] * axis
            response = archive[sample.edge, sample.capture][:, :, 0].T
            newest = response[:, :, None, None] * command
        if not np.isfinite(newest).all():
            raise ValueError('unsupported newest release')
        np.testing.assert_allclose(newest[DELAYS == 32][0], clock.current[:, 1, :, 2], rtol=0, atol=1e-8)
        older = (sample.lane.decay ** (DELAYS / frame))[:, None, None, None] * clock.fitted[:, 0, :, 2]
        yield newest, older, clock.ratio


def budgets(newest, older, ratio, angle, guard, rotations):
    axes = np.array(rotations)[:, None, None, None, None]
    low, high = projected_range(newest * axes, angle)
    sign = np.array([-1., 1.])
    charged = 1.1 * abs(axes * older).max(axis=-1, keepdims=True) / (1 - abs(ratio))
    normal = np.where(sign > 0, low, -high) - guard
    reverse = np.where(sign > 0, -high, low) - guard
    return normal, normal - charged, reverse - charged


def replay(newest, older, ratio, angle, guard, index):
    phases = np.array([-2., 0., 2.])
    axes = np.exp(1j * np.deg2rad(phases))
    rest, conservative, _ = budgets(newest, older, ratio, angle, guard, axes)
    ref, place, turn, bit = np.unravel_index(conservative[:, index].argmin(), conservative[:, index].shape)
    sign = 2 * int(bit) - 1
    axis = axes[ref]
    past = older[index, place, turn] * (ratio ** np.arange(HISTORY - 1, -1, -1))[:, None]
    factors = adverse_factors(-sign * axis * past, angle)
    choices = (sign * axis * past * factors).real.argmin(axis=1)
    drives = factors[np.arange(HISTORY), choices]
    history = 0j
    for selected, drive in zip(choices, drives):
        history = history * ratio + older[index, place, turn, selected] * drive
    current = newest[index, place, turn, bit]
    launch = adverse_factors(-sign * axis * current, angle)
    raw = sign * (current * axis * launch).real - guard
    np.testing.assert_allclose(raw, rest[ref, index, place, turn, bit], rtol=0, atol=1e-8)
    realized = raw + sign * (axis * history).real
    if realized < conservative[ref, index, place, turn, bit] - 1e-8:
        raise ValueError('coast replay exceeded budget')
    return dict(delay=int(DELAYS[index]), shift=SHIFTS[place], turn=turn, bit=bit, angle_deg=phases[ref],
                rest_mv=raw, history_mv=realized - raw, replay_mv=realized, wrong=bool((sign * realized > 0) != bit),
                prior_signs=''.join(map(str, choices)), gain=abs(launch), phase=np.angle(launch))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'coast')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, _ = experiment()
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    switches = gates(bank, methods)
    cases, histories, summary = [], [], []
    for sample, terms in zip(samples, taps(bank, samples, methods, rate, clocks)):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        common = dict(path=path, **labels(sample))
        guard = 3 * bank.quiet + OFFSET * sample.lane.cutoff
        rest, normal, reverse = budgets(*terms, angle, guard, arc(2.))
        for index, delay in enumerate(DELAYS):
            minimum = normal[:, index].min()
            cases.append(dict(**common, delay=delay, rest_mv=rest[:, index].min(), normal_mv=minimum,
                              reverse_mv=reverse[:, index].min(), passed=bool(minimum > 0 and switches[path]['shared_ok'])))
            if delay in (61, PRIMARY):
                histories.append(dict(**common, **replay(*terms, angle, guard, index)))
    for path in ('plate', 'filter'):
        for delay in DELAYS:
            group = [row for row in cases if row['path'] == path and row['delay'] == delay]
            summary.append(dict(path=path, delay=delay, us=delay * 1e6 / bank.frequency, models=len(group),
                                passed=sum(row['passed'] for row in group), reverse=sum(row['reverse_mv'] > 0 for row in group),
                                **{field: min(row[field] for row in group) for field in ('rest_mv', 'normal_mv', 'reverse_mv')}))
    files = {'cases.csv': cases, 'summary.csv': summary, 'histories.csv': histories}
    save(output, files, hashes, packet_sources() + [Path(__file__), PROTOCOL], primary=PRIMARY, launch_us=LIMIT)
    for path in ('plate', 'filter'):
        valid = [int(row['delay']) for row in summary if row['path'] == path and row['passed'] == row['models']]
        print(path, 'passing ages', valid)
        for delay in (61, PRIMARY):
            group = [row for row in histories if row['path'] == path and row['delay'] == delay]
            print(next(row for row in summary if row['path'] == path and row['delay'] == delay))
            print('finite replay wrong', sum(row['wrong'] for row in group), 'min mV', min(row['replay_mv'] for row in group))


if __name__ == '__main__':
    main()