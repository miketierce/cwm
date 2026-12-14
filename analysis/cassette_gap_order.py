"""R71. Use the sign of the orthogonal residue for GREATER and LESS."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gap_replay import programs, replay, replay_sources
from analysis.cassette_gap_study import BASE, LIMIT, READ, ROOT, SHIFTS, assemble, electrical, gates, labels, load, save
from analysis.cassette_linked import hold_ms, pair, rows, transitions
from simulations.cassette_gap_order import (
    MIXED, OPERATIONS, RATIO, TOLERANCE, components, digital_check, electrical_pair, preconditions,
)
from simulations.cassette_timed_logic import Timing


PROTOCOL = ROOT / 'docs/CASSETTE_GAP_ORDER_PROTOCOL.md'
FACTORS = {'original': 1., 'low': RATIO * (1 - TOLERANCE), 'center': RATIO, 'high': RATIO * (1 + TOLERANCE)}
SEEDS = (20268414, 20268415, 20268416)


def sources():
    return replay_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_gap_order.py']


def compare_electrical(bank, level):
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    total, coupled = electrical(level), electrical_pair(level)
    difference = Timing(1j * coupled.current.imag, total.first, total.fitted, 0j)
    for name, real, imaginary in (('sum', total, total), ('coupled_iq', coupled, coupled), ('split', total, difference)):
        relation = preconditions(real, angle, bank.quiet, level)[0]
        order = preconditions(imaginary, angle, bank.quiet, level)[1]
        yield dict(path=name, equal_mv=relation[:, ~MIXED].min(), mixed_mv=relation[:, MIXED].min(),
                   order_mv=order[:, MIXED].min(), comparison_mv=min(relation.min(), order[:, MIXED].min()),
                   electronic_tie_latch=True)


def screen(bank, samples, methods, rate, clocks, gaps):
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    switches = gates(bank, methods)
    cases = []
    pairs = {name: np.full((4, 9, 8), np.inf) for name in switches}
    for sample, clock, gap in zip(samples, clocks, gaps):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        relation, order = preconditions(gap, angle, bank.quiet, sample.lane.cutoff)
        windows = []
        for early, late in product(SHIFTS, repeat=2):
            duration = hold_ms(bank.frequency, rate, early, late)
            start, absolute, _ = transitions(pair(clock, early, late), bank.frequency, bank.quiet,
                                              sample.lane.cutoff, duration)
            windows.append(np.concatenate((absolute, start[:, None]), axis=1))
        update, delayed = np.min(windows, axis=0)
        bounds = components(relation, order, update, delayed)
        pairs[path] = np.minimum(pairs[path], bounds)
        op, previous, current = np.unravel_index(bounds.argmin(), bounds.shape)
        gate = switches[path]
        cases.append(dict(path=path, **labels(sample), equal_mv=relation[:, ~MIXED].min(), mixed_mv=relation[:, MIXED].min(),
                          order_mv=order[:, MIXED].min(), delayed_equal_mv=delayed[:, ~MIXED].min(),
                          **{name + '_mv': values.min() for name, values in zip(OPERATIONS, bounds)},
                          minimum_mv=bounds.min(), from_rest_mv=bounds[:, 8].min(), operation=OPERATIONS[op],
                          previous=previous, current=current, spare_ticks=gate['spare_ticks'], shared_ok=gate['shared_ok'],
                          passed=bool(gate['shared_ok'] and bounds.min() > 0)))
    transitions_table = [dict(path=path, operation=OPERATIONS[op], previous=previous, current=current,
                              minimum_mv=values[op, previous, current])
                         for path, values in pairs.items() for op, previous, current in np.ndindex(values.shape)]
    return cases, transitions_table


def replays(bank, samples, clocks, gaps):
    for program in programs(bank, samples, clocks, gaps):
        for mode, factor in FACTORS.items():
            steps = list(replay(bank, program, 'wave', factor))
            crossing = steps[8]
            yield dict(mode=mode, **{key: crossing[key] for key in ('source', 'case', 'previous', 'inverted',
                                                                    'shifted', 'turn', 'inside_mv', 'decision_mv')},
                       branch_errors=sum(item['branch_wrong'] for item in steps),
                       stage_errors=sum(item['wrong'] for item in steps), final_error=steps[-1]['wrong'])


def witnesses(base, level):
    for row in rows(base / 'gap/witnesses.csv', lag=0):
        inside = row['mixed'] == 'True'
        observed = abs(float(row['raw_mv']) + float(row['noise_mv']))
        for mode, factor in FACTORS.items():
            limit = float(row['threshold_mv']) + (factor - 1) * level
            wrong = (observed < limit) != inside
            if mode == 'original' and wrong != (row['wrong'] == 'True'):
                raise ValueError('changed original threshold decision')
            yield dict(case=row['case'], mode=mode, mixed=inside, observed_mv=observed, threshold_mv=limit, wrong=wrong)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    verified = digital_check()
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases, pairs = screen(bank, samples, methods, rate, clocks, gaps)
    ledger = list(replays(bank, samples, clocks, gaps))
    level = samples[0].lane.cutoff
    controls = list(compare_electrical(bank, level))
    saved = list(witnesses(base, level))
    files = {'cases.csv': cases, 'pairs.csv': pairs, 'electrical.csv': controls, 'replay.csv': ledger, 'branches.csv': saved}
    save(base / 'order', files, hashes, sources(), factors=FACTORS, digital_cases=verified, gap=READ, limit_us=LIMIT)
    for path in ('plate', 'filter'):
        group = [row for row in cases if row['path'] == path]
        print(path, 'joint', sum(row['passed'] for row in group), '/', len(group))
        print({field: round(min(row[field] for row in group), 5) for field in cases[0] if field.endswith('_mv')})
    for mode in FACTORS:
        group = [row for row in ledger if row['mode'] == mode]
        print(mode, 'wrong branch witnesses', sum(row['wrong'] for row in saved if row['mode'] == mode),
              'adverse branch/stage/finals', *[sum(row[key] for row in group)
                                               for key in ('branch_errors', 'stage_errors', 'final_error')])
    for row in controls:
        print(row['path'], 'comparison with latch', round(row['comparison_mv'], 5))


if __name__ == '__main__':
    main()