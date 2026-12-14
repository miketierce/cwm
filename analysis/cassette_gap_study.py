"""R68. Infer the operand relation from the wave before the third launch."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_aperture import METHOD, ROOT, SHIFTS, TERM_DIRECTORY, ages, archived, load, run_entries
from analysis.cassette_commutation import check
from analysis.cassette_receiver_study import BASE as PRIOR, LIMIT, labels, save, sources as receiver_sources
from simulations.cassette_gap_read import MIXED, challenges, margins
from simulations.cassette_timed_logic import Timing


BASE = ROOT / 'data/results/coupled_cassette/gap_read_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_GAP_READ_PROTOCOL.md'
READ = 20
ENDS = tuple(range(5, 22))
SEEDS = (20268314, 20268315, 20268316)


def sources():
    return receiver_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_gap_read.py']


def assemble(bank, samples, methods, rate, clocks, ends):
    frame, wait = bank.timing['frame'], bank.timing['wait']
    widths = np.array([next(row['cycles'] for row in bank.commands if row['path'] == 'plate' and row['slot'] == slot)
                       for slot in range(3)])
    start, stop = ages(widths, wait)
    ends = np.asarray(ends)
    displacement = np.array(SHIFTS) / rate
    cycles = displacement * bank.frequency
    if min(ends) + min(cycles) < 4 or max(ends) + max(cycles) >= wait:
        raise ValueError('projection is not contained in the quiet gap')
    relative = ends - stop[1]
    boundaries = np.stack((start, stop))[:, :2] + relative[:, None, None]
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    if entry['settings']['sample_rate_hz'] != rate:
        raise ValueError('archive sampling rate changed')
    records = archived(entry, bank, boundaries, displacement)
    nominal = next(item.lane.decay for item in samples if item.tail == 1.)
    elapsed = (cycles[:, None] + relative) / frame
    output = {end: [] for end in ends}
    for sample, clock in zip(samples, clocks):
        if sample.edge == 'filter':
            response = nominal ** elapsed
            taps = response[:, :, None, None, None] * clock.current[1, 0, :, :2]
        else:
            axis = (sample.lane.axis * (-1j) ** np.arange(4))[:, None, None]
            command = (methods['plate'][METHOD].phasor * axis)[:, :2]
            taps = records[sample.edge, sample.capture][:, :, None, :, None] * command
        previous = (sample.lane.decay ** elapsed)[:, :, None, None, None] * clock.fitted[1, 0]
        if not np.isfinite(taps).all() or not np.isfinite(previous).all():
            raise ValueError('incomplete gap response')
        for index, end in enumerate(ends):
            current = np.zeros_like(previous[:, index])
            current[:, :, :2] = taps[:, index]
            echo = previous[:, index]
            output[end].append(Timing(current, echo, echo, clock.ratio))
    return output


def electrical(level):
    current = np.ones((len(SHIFTS), 4, 3, 2), complex) * level * [-1., 1.]
    current[:, :, 2] = 0.
    empty = np.zeros_like(current)
    return Timing(current, empty, empty, 0j)


def gates(bank, methods):
    return {path: check(program[METHOD], bank.timing['wait'], True, 32, LIMIT) for path, program in methods.items()}


def evaluate(bank, samples, methods, groups):
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    switches = gates(bank, methods)
    cases, histories, summary = [], [], []
    for end, taps in groups.items():
        models = [(('filter' if item.edge == 'filter' else 'plate'), item, gap) for item, gap in zip(samples, taps)]
        models.append(('sum', samples[0], electrical(samples[0].lane.cutoff)))
        for path, sample, gap in models:
            level = sample.lane.cutoff
            values = margins(gap, angle, bank.quiet, level, level)
            np.testing.assert_array_equal(values[:, ::2], values[:, 1::2])
            identity = labels(sample) if path != 'sum' else dict(edge='sum', capture=0, tail=0, supported_slots=0)
            guard = switches[path]['shared_ok'] if path != 'sum' else True
            previous, current = np.unravel_index(values.argmin(), values.shape)
            row = dict(case=len(cases), end=end, path=path, **identity, equal_mv=values[:, ~MIXED].min(),
                       mixed_mv=values[:, MIXED].min(), initial_mv=values[8].min(), minimum_mv=values.min(),
                       previous=previous, current=current, shared_ok=guard, passed=bool(guard and values.min() > 0),
                       wrong_equal=None, wrong_mixed=None)
            if end == READ:
                for item, drive in challenges(gap, angle, bank.quiet, level, level):
                    if item['realized_mv'] < values[item['previous'], item['current']] - 1e-8:
                        raise ValueError('replay exceeded gap bound')
                    row['wrong_mixed' if item['mixed'] else 'wrong_equal'] = item['wrong']
                    for index, launch in enumerate(drive):
                        histories.append(dict(case=row['case'], **item, lag=len(drive) - index - 1,
                                              **{f'gain_{slot}': abs(value) for slot, value in enumerate(launch)},
                                              **{f'phase_{slot}': np.angle(value) for slot, value in enumerate(launch)}))
            cases.append(row)
        for path in ('plate', 'filter', 'sum'):
            group = [row for row in cases if row['end'] == end and row['path'] == path]
            equal, mixed = (min(row[field] for row in group) for field in ('equal_mv', 'mixed_mv'))
            summary.append(dict(end=end, path=path, models=len(group), passed=sum(row['passed'] for row in group),
                                equal_mv=equal, mixed_mv=mixed, minimum_mv=min(equal, mixed),
                                initial_mv=min(row['initial_mv'] for row in group),
                                below_mv=level - mixed, above_mv=level + equal,
                                wrong_equal=sum(bool(row['wrong_equal']) for row in group) if end == READ else None,
                                wrong_mixed=sum(bool(row['wrong_mixed']) for row in group) if end == READ else None))
    return cases, histories, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'gap')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    groups = assemble(bank, samples, methods, rate, clocks, ENDS)
    cases, histories, summary = evaluate(bank, samples, methods, groups)
    files = {'cases.csv': cases, 'witnesses.csv': histories, 'summary.csv': summary}
    save(output, files, hashes, sources(), primary=READ, ends=ENDS, limit_us=LIMIT, sample_rate_hz=rate,
         frequency_hz=bank.frequency, quiet_mv=bank.quiet, level_mv=samples[0].lane.cutoff)
    for row in summary:
        if row['path'] == 'plate' or row['end'] == READ:
            print(row['end'], row['path'], row['passed'], '/', row['models'], 'equal/mixed/initial mV',
                  *[round(row[key], 3) for key in ('equal_mv', 'mixed_mv', 'initial_mv')],
                  'replay wrong', row['wrong_equal'], row['wrong_mixed'])


if __name__ == '__main__':
    main()