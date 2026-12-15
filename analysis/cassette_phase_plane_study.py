"""R133-R135. Which observable, when, and at what cost per verified ID?"""

import argparse
import json
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_crossing import sources as prior_sources
from analysis.cassette_draft_decode import propose
from analysis.cassette_early_read import TIME, coverage, examine, lines, replay_trials
from analysis.cassette_event_bank import ports
from analysis.cassette_event_service import cached
from analysis.cassette_exception import COUNT, ROOT, SIZE, frozen
from analysis.cassette_exception_cost import events, price
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_joint_rom import STRESSES
from analysis.cassette_magnitude import estimate
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_opposed import resources
from analysis.cassette_phase_plane import (
    BLOCKED, MAGNITUDE, OUTPUT, PRIOR, collisions, layout_rows, replay_witnesses, saved_launch, snapshot,
)
from analysis.cassette_phase_window import CENTERS, screen
from analysis.cassette_rom_service import bill, direct as digital_map, replay, verify
from simulations.cassette_crossing import DWELL
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, WINDOW
from simulations.cassette_phase_plane import aperture, observe, plane


def phase_bill(row, parts, path, qualify):
    if path not in ('aperture', 'awake') or row['method'] not in ('early', 'radius_equal_work'):
        raise ValueError('unexpected service')
    paired = row['method'] == 'radius_equal_work'
    count = parts['pickups']
    meters = count * (2 if paired else 1)
    levels = parts['references']
    slots = row['attempts'] + (SIZE if qualify else 0)
    counts = events(dict(row, path='phase', stage=-1))
    counts['helper_bytes'] += (parts['straps'] + 7) // 8 + 2 * levels
    counts['operations'] += slots * (3 + 4 + levels + 1) + row['attempts']
    counts['setup_ms'] += 1000 * SLOT * slots
    budget = price(row, counts)
    drive = 3 * DRIVE * 1000 * slots
    acquisition = meters * (DWELL if path == 'aperture' else WINDOW) * 1000 * slots
    routing = .001 * slots * (parts['plates'] + parts['contacts'] + meters + 3 * parts['opposed'])
    logic = .001 * slots * (4 * count + levels if paired else count + 2 * parts['opposed'])
    total = budget['other_nj'] + drive + acquisition + routing + logic
    return dict(method=row['method'], path=path, qualify=qualify, slots=slots, meters=meters, levels=levels,
                helper_bytes=counts['helper_bytes'], control_ops=counts['operations'], idle_nj=budget['standing_nj'],
                drive_nj=drive, acquisition_nj=acquisition, routing_nj=routing, logic_nj=logic, support_nj=total,
                per_id_1_5_nj=(1000 * row['singles'] + 1500 * row['attempts'] + total) / row['tokens'],
                per_id_2_nj=(1000 * row['singles'] + 2000 * row['attempts'] + total) / row['tokens'])


def service(alphabet, rom, dense, indexed, layout, selected, early):
    base = np.tile(rom['direct2'], SIZE)
    entries = rom['sparse']
    kept = entries[early[entries[:, 0]] != base[entries[:, 0]]]
    wired = base.copy()
    wired[kept[:, 0]] = kept[:, 1]
    np.testing.assert_array_equal(early, wired)
    partial_bank = resources([layout[index] for index in selected], kept)
    complete_bank = resources(layout, entries)
    partial_bank['references'] = 4
    complete_bank['comparisons'] = complete_bank['pickups']
    expected = dict(base=base, sparse=dense, dense=dense, indexed=dense, early=wired)
    readers = dict(base=lambda triples: propose(rom, 'direct2', triples),
                   sparse=lambda triples: propose(rom, 'sparse', triples), dense=partial(cached, dense),
                   indexed=lambda triples: indexed.query(triples)[0], early=partial(cached, early))
    quality, prompts = replay(alphabet, rom, readers, expected)
    verified = list(verify(rom, readers, prompts, indexed))
    calls = {row['method']: row for row in verified}
    tokens = calls['early']['tokens']
    serial = dict(method='serial', tokens=tokens, singles=tokens, attempts=0, wrong=0, windows=tokens, discarded=0)
    direct = [bill(serial, 'serial')]
    for name in ('base', 'sparse', 'dense', 'indexed'):
        baseline, = rows(PRIOR / 'verification.csv', method=name)
        if any(int(baseline[key]) != value for key, value in calls[name].items() if key != 'method'):
            raise ValueError(f'changed verification: {name}')
        direct.append(bill(calls[name], name, dict(rows=len(entries))))
    matched = [estimate(calls['early'], partial_bank, 'wired', False),
               estimate(dict(calls['dense'], method='full'), complete_bank, 'wired', False)]
    costs, hardware = [], []
    for row, parts in ((calls['early'], partial_bank), (dict(calls['dense'], method='radius_equal_work'), complete_bank)):
        hardware.append(dict(method=row['method'], **parts))
        costs.extend(phase_bill(row, parts, path, cold) for path, cold in product(('aperture', 'awake'), (False, True)))
    return dict(replay=quality, verification=verified, direct=direct, wired=matched, costs=costs, resources=hardware)


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R132 dependency: {name}')
    return [inventory, MAGNITUDE / 'hybrid_layout.csv', Path(__file__), ROOT / 'analysis/cassette_phase_plane.py',
            ROOT / 'analysis/cassette_phase_window.py', ROOT / 'analysis/cassette_early_read.py',
            ROOT / 'simulations/cassette_phase_plane.py', ROOT / 'tests/test_cassette_phase_plane.py',
            ROOT / 'docs/CASSETTE_PHASE_PLANE_PROTOCOL.md', ROOT / 'docs/CASSETTE_PHASE_WINDOW_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_EARLY_READ_PROTOCOL.md']


def study(layout):
    alphabet, rom, _ = frozen()
    dense, indexed = digital_map(rom)
    base = np.tile(rom['direct2'], SIZE)
    peaks, intervals = replay_witnesses(layout)
    pairs = list(collisions(layout, base, dense))
    controls = dict(junction={}, electronic=dict(spring=0.), disconnected=dict(disconnect_negative=True), **STRESSES)
    midpoint = [dict(control=name, **record) for name, options in controls.items() for index in BLOCKED
                for record in snapshot(layout[index][0], index, **options)]
    windows = [record for index, name in product(BLOCKED, ('junction', 'electronic'))
               for record in screen(index, layout[index][0], name)]
    result, bounds, selected, early = examine(layout, base, dense)
    cases = [dict(control='junction', **result)]
    for name, options in controls.items():
        if name != 'junction':
            cases.append(dict(control=name, **examine(layout, base, dense, audited=False, **options)[0]))
    for rule in ('symmetric', 'single'):
        cases.append(dict(control='junction', **examine(layout, base, dense, rule, audited=False)[0]))
    trials = list(replay_trials(layout, pairs))
    if len(trials) != 258 or any(row['margin'] <= 0 for row in trials):
        raise ValueError('archive mismatch on the blocked rows')
    files = dict(witnesses=peaks, intervals=intervals, collisions=pairs, midpoint=midpoint, windows=windows,
                 bounds=bounds, coverage=list(coverage(layout, bounds)), controls=cases, trials=trials)
    files.update(service(alphabet, rom, dense, indexed, layout, selected, early))
    return files


def plot(path, layout, pairs):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8), width_ratios=[1, 1.7], layout='constrained')
    times = np.linspace(CENTERS[8], 0., 449)
    for index, (left, right), names in zip(BLOCKED, axes, [('t? + space', 'u? + space'), ('t-l', 's-l')]):
        parts = layout[index][0]
        records = [row for row in pairs if row['row'] == index and row['mode'] == 'mean']
        field = observe(aperture(plane(parts, *ports(parts))), times)
        for record, color, label in zip(records, ('#007664', '#b14c26'), names):
            center = np.array([record['raw_d'], record['raw_v']])
            left.add_patch(Rectangle(center - ALLOWANCE, 2 * ALLOWANCE, 2 * ALLOWANCE,
                                     facecolor=color + '26', edgecolor=color, linewidth=1.6))
            left.plot(*center, 'o', color=color, ms=5)
            trace, _ = saved_launch(dict(record, offset=record['offset_v']), field)
            right.plot(times * 1e6, -trace[1], color=color, label=label, lw=2.3)
        common = np.array([records[0]['measured_d'], records[0]['measured_v']])
        left.plot(*common, 'x', ms=10, mew=2.4, color='#222222')
        left.set(xlim=common[0] + np.array([-.047, .047]), ylim=common[1] + np.array([-.047, .047]),
                 xlabel='Scaled displacement', ylabel='Velocity', aspect='equal', title=f'Row {index}   |   Midpoint')
        threshold = next(lines(len(parts)))[1]
        right.axvline(TIME * 1e6, color='#42464b', ls=':', label='Earlier read')
        right.axhline(threshold, color='#42464b', ls='--', label='Threshold')
        right.set(xlabel='Time from gate center (us)', ylabel='Negative velocity / monitor',
                  title=f'Row {index}   |   Same launches, earlier sign test')
        right.legend(frameon=False, ncol=2, loc='lower left')
        for axis in (left, right):
            axis.grid(alpha=.16)
            axis.spines[['top', 'right']].set_visible(False)
    fig.suptitle('Simulated 0.25 us averages   |   Overlapping meter errors at center (x), separable earlier', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    import matplotlib
    import scipy
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    layout = layout_rows()
    files = study(layout)
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'phase_plane.png', layout, files['collisions'])
    inventory = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                     outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                     counts={name: len(records) for name, records in files.items()}, addresses=COUNT,
                     numpy=np.__version__, torch=torch.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(inventory, indent=2, allow_nan=False) + '\n')
    print('verified R132, new hashes', len(inputs), len(inventory['outputs']))
    for stage in ('guarded', 'jitter', 'loss5'):
        selected = [row for row in files['coverage'] if row[stage] > 0]
        print(stage, 'rows / keys', len(selected), sum(row['keys'] for row in selected))
    for row in files['costs']:
        if not row['qualify']:
            print(row['method'], row['path'], 'conditional nJ per ID', round(row['per_id_1_5_nj'], 3),
                  round(row['per_id_2_nj'], 3))


if __name__ == '__main__':
    main()