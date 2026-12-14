"""R63-R64. Screen the frozen R62 schedule against receiver uncertainties."""

import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_aperture import DELAY, METHOD, ROOT, SHIFTS, load, pair
from analysis.cassette_difference import BASE as PREVIOUS, check, difference_sources, labels, save
from analysis.cassette_execution_report import rows
from simulations.cassette_receiver import Receiver, budget


BASE = ROOT / 'data/results/coupled_cassette/receiver_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_RECEIVER_PROTOCOL.md'
REFERENCE = PREVIOUS / 'difference/bounds.csv'
PHASE = dict(common_deg=1., slip_deg=1.)
HOLD = dict(tau_ms=10., error_mv=1.)
WINDOWS = dict(nominal=dict(tolerance=0.), weight={}, exact_joint=dict(tolerance=0., **PHASE, **HOLD),
               joint=dict(**PHASE, **HOLD))
CENTER = dict(common=dict(common_deg=1.), slip=dict(slip_deg=1.), phase=PHASE, hold=HOLD,
              phase_stress=dict(common_deg=5., slip_deg=5.), hold_stress=dict(tau_ms=1., error_mv=1.))
LIMIT = .25


def sources():
    return difference_sources() + [Path(__file__), PROTOCOL, REFERENCE, ROOT / 'analysis/cassette_aperture.py',
                                   ROOT / 'analysis/cassette_execution_report.py', ROOT / 'analysis/cassette_history_study.py',
                                   ROOT / 'analysis/cassette_tail_archive.py', ROOT / 'simulations/cassette_receiver.py']


def hold_ms(frequency, rate, early, late):
    return 1000 * (DELAY / frequency + (late - early) / rate)


def verify_center(cases):
    reference = {(row['edge'], int(row['capture']), float(row['tail']), row['mode']): row
                 for row in rows(REFERENCE, idle=1, delay=DELAY, limit_us=LIMIT)}
    matched = 0
    for row in cases:
        if row['early'] or row['late'] or row['mode'] not in ('nominal', 'weight'):
            continue
        modes = ('mean',) if row['mode'] == 'nominal' else ('low', 'high')
        controls = [reference[row['edge'], row['capture'], row['tail'], mode] for mode in modes]
        for field in ('early_mv', 'late_mv'):
            np.testing.assert_allclose(row[field], min(float(old[field]) for old in controls), rtol=0, atol=1e-8)
        matched += len(controls)
    if matched != 62 * 3:
        raise ValueError('incomplete R62 controls')
    return matched


def screen(bank, samples, methods, rate, clocks):
    gates = {path: check(program[METHOD], bank.timing['wait'], True, 32, LIMIT) for path, program in methods.items()}
    cases, examples = [], {}
    for early, late in product(SHIFTS, repeat=2):
        modes = WINDOWS if early or late else {**WINDOWS, **CENTER}
        duration = hold_ms(bank.frequency, rate, early, late)
        for sample, clock in zip(samples, clocks):
            path = 'filter' if sample.edge == 'filter' else 'plate'
            gate = gates[path]
            shifted = pair(clock, early, late)
            for mode, settings in modes.items():
                result, bits, drives = budget(shifted, bank.frequency, bank.quiet, sample.lane.cutoff,
                                              duration, Receiver(**settings), LIMIT)
                case = dict(case=len(cases), path=path, **labels(sample), mode=mode, early=early, late=late,
                            spare_ticks=gate['spare_ticks'], shared_ok=gate['shared_ok'], **result,
                            eligible=bool(gate['shared_ok'] and result['lower_mv'] > 0))
                cases.append(case)
                key = path, mode, early, late
                if key not in examples or result['replay_mv'] < examples[key][0]['replay_mv']:
                    examples[key] = case, bits, drives
    histories = [dict(case=row['case'], index=index, code=code @ [4, 2, 1],
                      **{f'gain_{slot}': abs(value) for slot, value in enumerate(drive)},
                      **{f'phase_{slot}': np.angle(value) for slot, value in enumerate(drive)})
                 for row, bits, drives in examples.values() for index, (code, drive) in enumerate(zip(bits, drives))]
    return cases, histories


def summarize(cases, by_window):
    fields = ('path', 'mode', 'early', 'late') if by_window else ('path', 'mode')
    groups = defaultdict(list)
    for case in cases:
        groups[tuple(case[key] for key in fields)].append(case)
    for key, group in groups.items():
        models = defaultdict(list)
        for row in group:
            models[row['edge'], row['capture'], row['tail']].append(row)
        eligible = sum(all(row['eligible'] for row in model) for model in models.values())
        wrong = sum(any(row['wrong'] for row in model) for model in models.values())
        unresolved = sum(min(row['lower_mv'] for row in model) <= 0 and not any(row['wrong'] for row in model)
                         for model in models.values())
        margins = {field: min(row[field] for row in group) for field in ('lower_mv', 'replay_mv', 'early_mv', 'late_mv')}
        corner = min(group, key=lambda row: row['replay_mv'])
        yield dict(zip(fields, key), models=len(models), eligible=eligible, wrong=wrong, unresolved=unresolved,
                   **margins, **{name: corner[name] for name in ('case', 'edge', 'capture', 'tail', 'turn', 'triple')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'bounds')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    cases, histories = screen(bank, samples, methods, rate, clocks)
    matched = verify_center(cases)
    windows = list(summarize(cases, True))
    summary = list(summarize(cases, False))
    files = {'cases.csv': cases, 'witnesses.csv': histories, 'windows.csv': windows, 'summary.csv': summary}
    save(output, files, hashes, sources(), controls=matched, frequency_hz=bank.frequency, sample_rate_hz=rate,
         placements=SHIFTS, all_windows=WINDOWS, center_only=CENTER, limit_us=LIMIT, quiet_mv=bank.quiet)
    for row in summary + [item for item in windows if item['mode'] == 'joint']:
        print(row['path'], row['mode'], row.get('early', '*'), row.get('late', '*'), 'eligible', row['eligible'],
              '/', row['models'], 'wrong', row['wrong'], 'bound/replay mV', round(row['lower_mv'], 4),
              round(row['replay_mv'], 4), 'case', row['case'])


if __name__ == '__main__':
    main()