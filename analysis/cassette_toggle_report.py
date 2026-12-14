"""Verify R77-R89 and show how an incomplete reversal became a state-setting operation."""

import argparse
import json
from itertools import groupby
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import MIXER
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_home import BASE, HOME, PHASE, ROOT
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_toggle_audit import failures


STAGES = ('bounds', 'programs', 'faults', 'pairs', 'routes', 'ring', 'slip', 'readout', 'home', 'write')


def inventory(base):
    inputs, outputs = {}, {}
    schedule = str((MIXER / 'tail/timing.csv').relative_to(ROOT))
    for stage in STAGES:
        folder = base / stage
        manifest = folder / 'manifest.json'
        data = json.loads(manifest.read_text())
        hashes = {**data['hashes'], **data['captures'], schedule: data['schedule_sha256']}
        for name, digest in hashes.items():
            if name not in inputs:
                inputs[name] = file_hash(ROOT / name)
            if inputs[name] != digest:
                raise ValueError(f'{stage} input changed: {name}')
        for name, count in data['files'].items():
            if len(rows(folder / name)) != count:
                raise ValueError(f'wrong record count: {stage}/{name}')
            outputs[str((folder / name).relative_to(base))] = file_hash(folder / name)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), ROOT / 'analysis/cassette_toggle_audit.py', ROOT / 'tests/test_cassette_toggle.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs, outputs=outputs)


def verify_graph(base):
    records = rows(base / 'home/graph.csv')
    for alphabet, group in groupby(records, key=lambda row: row['alphabet']):
        graph = {row['subset']: row for row in group}
        for key, row in graph.items():
            current = '01234567'
            for command in row['path']:
                current = graph[current][command]
            if current != key or len(row['path']) != int(row['length']):
                raise ValueError('wrong recorded path')
            for symbol in alphabet:
                after = row[symbol]
                if int(graph[after]['length']) > int(row['length']) + 1:
                    raise ValueError('nonminimal path')
                if 'S' in alphabet:
                    expected = ''.join(sorted({graph[state][symbol] for state in key}))
                    if after != expected:
                        raise ValueError('edge does not match the single-state images')
        if 'S' not in alphabet:
            if min(map(len, graph)) != 4:
                raise ValueError('unexpected convergence without S')
        elif min(int(row['length']) for key, row in graph.items() if len(key) == 1) != len(HOME):
            raise ValueError('wrong shortest program length')
    traces = rows(base / 'home/traces.csv', mode='home')
    widths = [len({row['phase'] for row in traces if int(row['index']) == index}) for index in range(len(HOME) + 1)]
    if widths != [8, 4, 4, 4, 3, 3, 3, 2, 2, 1]:
        raise ValueError('unmatched convergence')
    return widths


def audit(base):
    programs = rows(base / 'programs/cases.csv')
    for row in programs:
        if int(row['local_errors']) + int(row['inherited']) - int(row['cancelled']) != int(row['errors']):
            raise ValueError('inconsistent local error parity')
    fault_cases = rows(base / 'faults/cases.csv', path='plate', rms_us=.25)
    for row in fault_cases:
        moves = int(row['words']) if row['fault'] == 'both' else int(row['words']) // 2
        expected = moves if row['wiring'] == 'forward' else moves // (2 ** (7 - int(row['slot'])))
        if int(row['finals']) != expected or int(row['misses']) or int(row['at_slot']) != moves:
            raise ValueError('wrong intervention survival')
    truth = rows(base / 'pairs/truth.csv', path='plate', regime='bounded')
    for row in truth:
        command, initial = int(row['command']), int(row['initial'])
        left, right = initial >> 1, initial & 1
        if command in (1, 2):
            left, right = right ^ (command == 1), left ^ (command == 1)
            if row['mode'] == 'live':
                right = left ^ (command == 1)
        elif row['mode'] == 'bad_c':
            right ^= 1
        if int(row[f'out_{2 * left + right}']) != int(row['pairs']):
            raise ValueError('wrong two-port read')
    traces = rows(base / 'ring/traces.csv')
    for row in traces:
        phase = int(PHASE[int(row['state'])])
        expected = (int(PHASE[int(row['start'])]) + int(row['step'])) % 8
        if (phase - expected) % 8 != int(row['phase_error']):
            raise ValueError('incorrect phase trace')
    slips = rows(base / 'slip/cases.csv', path='plate', rms_us=.25)
    if len(slips) != 48 or any(int(row[key]) for row in slips for key in ('offset_errors', 'intervention_errors', 'baseline_errors')):
        raise ValueError('shift intervention changed')
    writes = rows(base / 'write/traces.csv')
    for row in writes:
        expected = bin(int(row['right']) & ~int(row['left'])).count('1') % 2
        if int(row['expected']) != expected or (int(row['last_read']) != expected) != (int(row['wrong_models']) > 0):
            raise ValueError('unexplained final read')
    for row in rows(base / 'write/summary.csv', path='plate', mode='write', regime='rms'):
        lost = sum(int(item['wrong_models']) for item in writes if item['rms_us'] == row['rms_us'])
        if lost != int(row['after_twelve']):
            raise ValueError('inconsistent write failures')
    return dict(program_records=len(programs), interventions=len(fault_cases), pair_truth=len(truth),
                ring_steps=len(traces), phase_interventions=len(slips), convergence=verify_graph(base), writes=len(writes))


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, gold, pale = '#183d40', '#007568', '#b34126', '#9a6509', '#e3edeb'
    figure, panels = plt.subplots(2, 2, figsize=(14.4, 9.1), layout='constrained')
    figure.suptitle('Using a wrong sign to write a running state   |   Offline response models', color=ink, fontsize=17)
    for axis in panels.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.tick_params(colors=ink)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color=pale)
        axis.set(yticks=range(8), ylim=(-.45, 7.52))

    axis = panels[0, 0]
    layouts = rows(base / 'ring/layouts.csv', order='HKT', inversions=2)
    for row in layouts:
        tapped = row['tapped'] == 'True'
        path = [int(value) for value in row['cycles'].split()[0]]
        values = [path[tick % len(path)] for tick in range(9)]
        axis.plot(range(9), values, 'o-' if tapped else 's--', color=teal if tapped else rust,
                  label='Second C inverted' if tapped else 'Unchanged C', lw=2.2)
    axis.set(xticks=range(9), yticklabels=[f'{code:03b}' for code in range(8)], xlabel='Transition from 000', ylabel='Register bits K X Y')
    axis.legend(frameon=False, ncol=2, loc='upper center', bbox_to_anchor=(.5, -.15))
    axis.set_title('A   Same period, different order of the eight states', loc='left', color=ink)

    axis = panels[0, 1]
    axis.axvspan(8.5, 9.5, color=pale)
    for mode, label, color in (('odd', 'Normal odd cycle', teal), ('excursion', 'One inverted vote', rust)):
        track = rows(base / 'readout/traces.csv', mode=mode, start=3)
        track = [row for row in track if 5 <= int(row['step']) <= 14]
        axis.plot([int(row['step']) for row in track], [int(row['actual_phase']) for row in track],
                  'o-' if mode == 'odd' else 's--', label=label, color=color, lw=2.1)
    axis.set(xticks=range(5, 15), xlabel='Transition; forced error entering step 9', ylabel='Cycle position')
    axis.legend(frameon=False, ncol=2, loc='upper center', bbox_to_anchor=(.5, -.15))
    axis.set_title('B   Back on the odd cycle, but at a different position', loc='left', color=ink)

    axis = panels[1, 0]
    records = rows(base / 'home/traces.csv', mode='home')
    for _, group in groupby(records, key=lambda item: item['start']):
        path = [int(row['phase']) for row in group]
        axis.plot(range(len(path)), path, 'o-', color=teal, lw=1.8, alpha=.69, markersize=5)
        axis.plot((8, 9), (path[-2], 0), '--', color=rust, lw=1.5, alpha=.69)
    axis.scatter([9], [0], s=55, color=rust, zorder=4)
    axis.text(9.16, 3, '3', va='center', weight='bold', color=teal)
    axis.text(9.16, 0, '0', va='center', weight='bold', color=rust)
    axis.set(xticks=range(10), xticklabels=['Start', *HOME], xlabel='Command; dashed = reverse the last control',
             ylabel='Cycle position', xlim=(-.32, 9.63))
    axis.set_title('C   One command string, two possible destinations', loc='left', color=ink)

    axis = panels[1, 1]
    for step in (4, 12):
        axis.axvspan(step - .25, step + .25, color=pale)
    for flag, color in ((0, gold), (1, teal)):
        selected = rows(base / 'write/traces.csv', rms_us=.25, vote=flag, expected=flag, wrong_models=0)
        values = [int(PHASE[int(selected[0][key])]) for key in ('written', 'fourth', 'twelfth')]
        predicted = (values[0] + np.arange(13)) % 8
        np.testing.assert_array_equal(predicted[[0, 4, 12]], values)
        axis.plot(range(13), predicted, '--', lw=1.5, color=color, alpha=.8)
        axis.plot([0, 4, 12], values, 'o', ms=7, color=color, label=f'Write {flag}')
        for tick, value in zip((4, 12), values[1:]):
            axis.annotate(f'{int(selected[0]["fourth" if tick == 4 else "twelfth"]):03b}', (tick, value),
                          xytext=(0, -18), textcoords='offset points', ha='center', color=color)
    axis.set(xticks=[0, 4, 12], xticklabels=['Write', 'Read at 4', 'Read at 12'], xlim=(-.5, 12.6),
             ylabel='Cycle position', xlabel='Dashed = predicted motion; dots = sampled state')
    axis.legend(frameon=False, loc='upper center', ncol=2, bbox_to_anchor=(.5, -.15))
    axis.set_title('D   Different phase reads even with both Y bits zero', loc='left', color=ink)
    figure.savefig(base / 'toggle.png', dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    for name in ('inventory.json', 'failures.csv', 'toggle.png'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    record['audit'] = audit(base)
    details = list(failures(base))
    if len(details) != 3 * 57 or any(row['history'] != 65 for row in details):
        raise ValueError('incomplete direct replay')
    record['audit']['direct_slots'] = len(details)
    plot(base)
    write_table(base / 'failures.csv', details)
    for name in ('failures.csv', 'toggle.png'):
        record['outputs'][name] = file_hash(base / name)
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()