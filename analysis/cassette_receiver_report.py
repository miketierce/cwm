"""Audit R63-R67 and show the difference between a preset and a linked carry."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import MIXER
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_receiver_study import BASE, ROOT, rows


STAGES = ('bounds', 'programs', 'linked', 'replay', 'selector')
POLICIES = ('original', 'boundary', 'mixed')


def inventory(base):
    inputs, outputs = {}, {}
    schedule = str((MIXER / 'tail/timing.csv').relative_to(ROOT))
    for stage in STAGES:
        folder = base / stage
        manifest = folder / 'manifest.json'
        data = json.loads(manifest.read_text())
        expected = {**data['hashes'], **data['captures'], schedule: data['schedule_sha256']}
        for name, digest in expected.items():
            if name not in inputs:
                inputs[name] = file_hash(ROOT / name)
            if inputs[name] != digest:
                raise ValueError(f'{stage} input changed: {name}')
        for name, count in data['files'].items():
            table = folder / name
            if len(rows(table)) != count:
                raise ValueError(f'wrong count: {stage}/{name}')
            outputs[str(table.relative_to(base))] = file_hash(table)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), ROOT / 'tests/test_cassette_receiver.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs, outputs=outputs)


def audit(base):
    pairs = rows(base / 'linked/pairs.csv', path='plate', operation='keep')
    unsafe, legal, observed = set(), set(), set()
    for row in pairs:
        previous, current = int(row['previous']), int(row['current'])
        majority = sum(int(bit) for bit in f'{previous:03b}') >> 1
        linked = current & 1 in (previous & 1, majority)
        if linked != (row['linked'] == 'True'):
            raise ValueError('bad transition mask')
        if linked:
            legal.add((previous, current))
        if float(row['absolute_mv']) <= 0:
            unsafe.add((previous, current))
    program = rows(base / 'replay/words.csv')
    for index in range(0, len(program), 16):
        trial = program[index:index + 16]
        for step, row in enumerate(trial):
            incoming, observed_bit = int(row['incoming']), int(row['observed'])
            if step % 8 == 0:
                expected = incoming
            elif incoming != int(trial[step - 1]['observed']):
                raise ValueError('feedback did not use the preceding decision')
            if row['update'] == 'True':
                expected = (int(row['first']) + int(row['second']) + expected) >> 1
            if int(row['expected']) != expected or observed_bit != (float(row['decision_mv']) > 0):
                raise ValueError('inconsistent decision')
            if (row['wrong'] == 'True') != (observed_bit != expected):
                raise ValueError('bad error flag')
        if trial[8]['mode'] == 'joint' and trial[8]['shifted'] == 'True' and trial[8]['wrong'] == 'True':
            observed.add(tuple(4 * int(item['first']) + 2 * int(item['second']) + int(item['incoming'])
                               for item in trial[7:9]))
    if len(legal) != 40 or len(unsafe) != 6 or unsafe & legal or observed != unsafe:
        raise ValueError('failed presets do not match the transition analysis')
    paired = rows(base / 'selector/replay.csv')
    for policy in POLICIES:
        cases = [row for row in paired if row['policy'] == policy]
        totals = [sum(int(row[key]) for row in cases) for key in ('stage_errors', 'final_error')]
        if len(cases) != len(program) // 16 or totals != ([64, 8] if policy == 'original' else [0, 0]):
            raise ValueError('bad matched replay')
    for row in rows(base / 'selector/costs.csv'):
        selected = int(row['stages']) + int(row['holds'])
        if int(row['projections']) != selected or int(row['counter_ticks']) != 480 * 1199:
            raise ValueError('wrong projection or clock cost')
    summary = rows(base / 'selector/summary.csv')
    for row in summary:
        if int(row['update_errors']) + int(row['keep_errors']) != int(row['stage_errors']):
            raise ValueError('missing stage errors')
        if not 0 <= int(row['final_errors']) <= int(row['wrong_words']) <= int(row['stage_errors']):
            raise ValueError('bad word counts')
        if row['rms_us'] == '0.25':
            passing = row['path'] == 'plate' and row['policy'] != 'always'
            if passing != (int(row['table_errors']) == int(row['stage_errors']) == 0):
                raise ValueError('primary controls changed')
    return dict(legal=len(legal), unsafe_presets=len(unsafe), realized=len(observed), replay_steps=len(program),
                paired_programs=len(paired), selector_groups=len(summary))


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    ink, teal, rust, pale, gold = '#173d40', '#00756c', '#ad402a', '#dee6e6', '#ce8924'
    figure, panels = plt.subplots(2, 2, figsize=(13.6, 9.1), layout='constrained')
    figure.suptitle('When a new carry conflicts with the old field   |   105.09 kHz offline models', fontsize=17, color=ink)
    for axis in panels.ravel():
        axis.spines[['right', 'top']].set_visible(False)
        axis.tick_params(colors=ink)
    axis = panels[0, 0]
    margins = np.full((3, 3), np.nan)
    for row in rows(base / 'bounds/windows.csv', path='plate', mode='joint'):
        margins[int(row['early']) + 1, int(row['late']) + 1] = float(row['lower_mv'])
    axis.imshow(margins > 0, cmap=ListedColormap([rust, teal]), aspect='auto')
    for early, late in np.ndindex(margins.shape):
        axis.text(late, early, f'{margins[early, late]:+.2f}', ha='center', va='center', color='white', fontsize=14)
    axis.set(xticks=range(3), yticks=range(3), xticklabels=(-1, 0, 1), yticklabels=(-1, 0, 1),
             xlabel='L shift (samples of 1.28 us)', ylabel='E shift (samples)')
    axis.set_title('A   Original receiver: worst joint margin (mV)', loc='left', color=ink)

    axis = panels[0, 1]
    cells = np.zeros((8, 8), int)
    for row in rows(base / 'linked/pairs.csv', path='plate', operation='keep'):
        before, current = int(row['previous']), int(row['current'])
        cells[before, current] = 2 if float(row['absolute_mv']) <= 0 else int(row['linked'] == 'True')
    colors = (pale, teal, rust)
    axis.imshow(cells, cmap=ListedColormap(colors), aspect='auto')
    labels = [f'{number:03b}' for number in range(8)]
    axis.set(xticks=range(8), yticks=range(8), xticklabels=labels, yticklabels=labels,
             xlabel='Current KEEP inputs (A B C)', ylabel='Previous inputs')
    axis.legend(handles=[Patch(color=color, label=label) for color, label in
                         zip(colors, ('Other preset', 'Linked', 'Failing preset'))], loc='upper center',
                bbox_to_anchor=(.5, -.15), ncol=3, frameon=False)
    axis.set_title('B   Only six joins fail; all need a new preset', loc='left', color=ink)

    names = ['Original', 'Boundary only', 'Every stage']
    axis = panels[1, 0]
    limits = [min(float(row['minimum_mv']) for row in rows(base / 'selector/bounds.csv', path='plate', policy=policy))
              for policy in POLICIES]
    bars = axis.bar(names, limits, color=[rust, gold, teal], width=.62)
    axis.axhline(0, color=ink, lw=1)
    axis.bar_label(bars, fmt='%+.2f', padding=5, color=ink, fontsize=11)
    axis.set(ylim=(-25, 62), ylabel='Worst margin with absolute older history (mV)', xlabel='Use E for mixed pairs on KEEP')
    axis.set_title('C   Bounded launch phase: +/-0.25 us', loc='left', color=ink)

    axis = panels[1, 1]
    for offset, metric, color, label in ((-.18, 'stage_errors', rust, 'Stage / 368,640'), (.18, 'final_errors', teal, 'Final / 46,080')):
        counts = []
        for policy in POLICIES:
            row, = rows(base / 'selector/summary.csv', path='plate', policy=policy, arm='joint', rms_us=.5)
            counts.append(int(row[metric]))
        bars = axis.bar(np.arange(3) + offset, counts, width=.35, label=label, color=color)
        axis.bar_label(bars, padding=4, color=ink)
    axis.set(xticks=range(3), xticklabels=names, ylim=(0, 480), ylabel='Errors on shared draws', xlabel='Use E for mixed pairs on KEEP')
    axis.legend(frameon=False, loc='upper right', ncol=2)
    axis.set_title('D   Higher scatter still fails: 0.5 us RMS', loc='left', color=ink)
    figure.savefig(base / 'receiver.png', dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    for name in ('inventory.json', 'receiver.png'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    record['audit'] = audit(base)
    plot(base)
    record['outputs']['receiver.png'] = file_hash(base / 'receiver.png')
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()