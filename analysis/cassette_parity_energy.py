"""R110. Matched service, complete illustrative budgets and the cost that must disappear."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from analysis.cassette_complement import OUTPUT, SEEDS, programs, register
from analysis.cassette_continuous_study import MIXER
from analysis.cassette_execution_report import rows
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_return_stress import ROOT, save, setup
from analysis.cassette_stagger import METHOD
from analysis.cassette_time_table import ledger
from simulations.cassette_modal_control import APERTURE
from simulations.cassette_parity_energy import (
    DIRECT, EFFICIENCY, HYBRID, VOLTAGE, activity, branch_cases, costs, crossover, totals,
)


PROTOCOL = ROOT / 'docs/CASSETTE_PARITY_ENERGY_PROTOCOL.md'


def inventory(folder):
    manifest = folder / 'manifest.json'
    record = json.loads(manifest.read_text())
    timing = str((MIXER / 'tail/timing.csv').relative_to(ROOT))
    inputs = {**record['hashes'], **record['captures'], timing: record['schedule_sha256']}
    for name, digest in inputs.items():
        if file_hash(ROOT / name) != digest:
            raise ValueError(f'input changed: {name}')
    outputs = {manifest.name: file_hash(manifest)}
    for name, count in record['files'].items():
        if len(rows(folder / name)) != count:
            raise ValueError(f'incomplete table: {name}')
        outputs[name] = file_hash(folder / name)
    return inputs, {f'{folder.name}/{key}': digest for key, digest in outputs.items()}


def service(folder):
    """Warm entry and wide scatter are separate challenges, not part of the fixed job."""
    summary = rows(folder / 'summary.csv')
    for policy in HYBRID:
        for archive in ('earlier', 'later'):
            margin, = rows(folder / 'margins.csv', policy=policy, scope='service', archive=archive)
            selected = [row for row in summary if row['policy'] == policy and row['archive'] == archive
                        and (row['regime'] == 'clipped' or row['rms_us'] == '0.25')]
            trials = {(row['arm'], row['regime']) for row in selected}
            if len(trials) != 4 or len(selected) != 4 or any(int(row['stages']) != 3 * 512 * 8 * 60 for row in selected):
                raise ValueError('incomplete parity service screen')
            errors = sum(int(row['errors']) for row in selected)
            passed = (int(margin['passed']) == int(margin['models']) == 60 and float(margin['minimum_mv']) > 0
                      and errors == 0 and all(not int(row[key]) for row in selected
                                             for key in ('local', 'lost_preset', 'finals')))
            yield dict(policy=policy, archive=archive, minimum_mv=margin['minimum_mv'], errors=errors,
                       stages=sum(int(row['stages']) for row in selected), logic_passed=passed)


def count_events(workload):
    counts = Counter()
    for seed in SEEDS:
        flips, preset = programs(seed)
        if workload != 'balanced':
            flips.fill(workload == 'flip')
        direct = register(flips, preset)
        for start, results in zip((preset, 1 - preset), direct):
            np.testing.assert_array_equal(results, (start[:, None] + flips.cumsum(axis=1)) % 2)
            counts.update(activity(flips, start, results))
    return dict(counts)


def budgets(branch, samples, gates):
    events, components, bills, sweep = [], [], [], []
    for name in ('balanced', 'hold', 'flip'):
        counts = count_events(name)
        events.append(dict(workload=name, **counts))
        items = list(costs(counts, branch, samples))
        components.extend(dict(workload=name, **item) for item in items)
        modules = {row['path']: row for row in totals(items)}
        best = min(DIRECT, key=lambda path: modules[path]['total_nj'])
        for path, row in modules.items():
            correct = all(gate['logic_passed'] for gate in gates if gate['policy'] == path)
            bills.append(dict(workload=name, **row, best_direct=best, logic_passed=correct,
                              saving_vs_best_nj=modules[best]['total_nj'] - row['total_nj'] if correct else None))
        for path in HYBRID:
            sweep.extend(dict(workload=name, policy=path, **case) for case in crossover(branch, modules[path]))
    return {'activity.csv': events, 'components.csv': components, 'modules.csv': bills, 'crossover.csv': sweep}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    if (base / 'energy').exists() or (base / 'inventory.json').exists():
        parser.error('use a fresh R109 run')
    inputs, outputs = inventory(base / 'logic')
    gates = list(service(base / 'logic'))
    bank, _, methods, hashes, rate, _ = setup()
    timing = ledger(bank, methods, rate)
    clock = methods['plate'][METHOD]
    branches = list(branch_cases(clock, timing['width'], timing['gap']))
    branch = branches[0]
    np.testing.assert_allclose([case['supply_nj'] for case in branches], branch['supply_nj'], rtol=1e-12)
    if (branch['highs'], branch['width_ticks'], clock.period, timing['cycles'], APERTURE) != (78, 120, 1199, 480, 4):
        raise ValueError('changed packet activity')
    samples = int(np.ceil(APERTURE * rate / bank.frequency))
    slack_us = 1e6 * ((timing['cycles'] - timing['late']) / bank.frequency - 1 / rate)
    files = budgets(branch, samples, gates)
    files.update({'service.csv': gates, 'branch.csv': branches})
    sources = [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_parity_energy.py',
               ROOT / 'tests/test_cassette_parity_energy.py', ROOT / 'docs/CASSETTE_PREFLIGHT_RESULTS_20261212.md',
               ROOT / 'docs/lab_diary_20261029.md']
    save(base / 'energy', files, hashes, sources, voltage=VOLTAGE, efficiency=EFFICIENCY, samples=samples,
         slot_ms=timing['stage_ms'], after_read_us=slack_us, earlier=outputs, status='illustrative_not_measured')
    more_inputs, more_outputs = inventory(base / 'energy')
    record = dict(inputs={**inputs, **more_inputs}, outputs={**outputs, **more_outputs})
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print('inputs/outputs', len(record['inputs']), len(record['outputs']), 'samples', samples, 'slack us', slack_us)
    for row in files['modules.csv']:
        print(row['workload'], row['path'], 'gate', row['logic_passed'], 'illustrative input nJ', row['total_nj'])
    for row in files['crossover.csv'][:4]:
        print(row)


if __name__ == '__main__':
    main()