"""R36-R45 decision figure, independent four-level trace and manifest checks."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from analysis.cassette_execution_study import BASE, MIXER, ROOT, operands
from analysis.cassette_four_slots import banks
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_startup import START, VARIANTS, coefficients
from analysis.cassette_tail_archive import archive
from simulations.cassette_gate import HISTORY
from simulations.cassette_quadrature import JITTER
from simulations.cassette_relational import phasor_noise


STAGES = ('clock', 'programs', 'parallel', 'columns', 'packing', 'four', 'compressed', 'bounds', 'startup')
PRIMARY, FAST = 'F2:73500', 'F2:105000'


def rows(filename, **filters):
    with filename.open(newline='') as stream:
        return [row for row in csv.DictReader(stream) if all(row[key] == str(value) for key, value in filters.items())]


def trace(base):
    """Single late turn-on, slower tail, first R45 stream. No batched state recurrence."""
    paths, settings, _ = banks()
    bank, = [item for item in paths if item.window == PRIMARY]
    _, templates, _, _, _ = archive(MIXER)
    indices, tables = coefficients(bank, settings, templates[PRIMARY])
    index, = [position for position in indices if bank.labels[position]['tail'] == 1.5
              and bank.labels[position]['capture'] == 0]
    lane = bank.lanes[index]
    terms = tables[VARIANTS.index('localized'), ..., list(indices).index(index)]
    seed = START['add']
    digits = operands('add', seed)
    count = HISTORY + len(digits) * 8
    random = np.random.default_rng(seed + 10000)
    drive = random.uniform(.9, 1.1, (count, 3)) * np.exp(
        1j * np.pi * bank.frequency * 1e-6 * random.standard_normal((count, 3)))
    noise = phasor_noise(random, count, bank.quiet)
    warm = random.integers(2, size=(HISTORY, 3))
    prior = np.zeros(count, complex)
    decay = lane.decay ** np.arange(HISTORY)
    results = np.zeros(len(digits), int)
    samples = [[] for _ in range(4)]
    for index in range(count):
        word, bit = divmod(index - HISTORY, 8)
        if index < HISTORY:
            bits = warm[index]
        else:
            first, second, initial = digits[word]
            if bit == 0:
                carry = initial
            bits = np.array([first >> bit & 1, second >> bit & 1, carry])
        turn = index % 4
        prior[index] = terms[1, turn, np.arange(3), bits] @ drive[index]
        if index < HISTORY:
            continue
        present = terms[0, turn, np.arange(3), bits] @ drive[index]
        field = present + prior[index - HISTORY:index][::-1] @ decay + noise[index]
        level = (field * lane.axis * (-1j) ** turn).real / lane.cutoff
        samples[sum(bits)].append(level)
        code = np.searchsorted([-2., 0., 2.], level)
        results[word] |= (code & 1) << bit
        carry = code >> 1
        if bit == 7:
            results[word] |= carry << 8
    saved, = rows(base / 'startup/cases.csv', window=PRIMARY, task='add', seed=seed, rms_us=.5,
                  method='localized', capture=0, tail=1.5)
    if np.count_nonzero(results != digits.sum(axis=1)) != int(saved['errors']):
        raise ValueError('plotted literal pulse train disagrees with R45')
    return samples


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, grey = '#143641', '#007869', '#b14420', '#617785'
    chart, axes = plt.subplots(2, 2, figsize=(13.6, 8.3), layout='constrained')
    (levels, costs), (stress, packing) = axes
    for panel in axes.flat:
        panel.set_axisbelow(True)
        panel.grid(axis='y', color='#dae4e3')
        panel.spines[['top', 'right']].set_visible(False)
        panel.tick_params(labelsize=9, colors=ink)
    for count, sample in enumerate(trace(base)):
        levels.hist(sample, bins=np.linspace(-4, 4, 97), color=[grey, teal, '#bf8017', rust][count],
                    label=f'{count} ones' if count != 1 else '1 one')
    for boundary in (-2, 0, 2):
        levels.axvline(boundary, ymax=.87, ls='--', color=ink, lw=1)
    levels.set_ylim(top=levels.get_ylim()[1] * 1.20)
    levels.set(xlabel='Clocked reading / one calibrated contribution', ylabel='Count in 4,096 gate calls')
    levels.set_title('A    One read yields a sum bit and a carry bit', color=ink, loc='left')
    levels.legend(ncol=4, fontsize=8, frameon=False, loc='upper center')

    tasks = ['add', 'subtract', 'multiply', 'matrix', 'branch']
    direct = rows(base / 'programs/summary.csv', window=PRIMARY, path='plate', arm='startup')
    direct += rows(base / 'clock/summary.csv', window=PRIMARY, path='plate', task='add', arm='startup')
    short = rows(base / 'compressed/summary.csv', window=PRIMARY, path='plate', arm='rotating', rms_us=.5)
    short += rows(base / 'four/summary.csv', window=PRIMARY, path='plate', task='add', arm='rotating', rms_us=.5)
    for group, label, color, offset in ((direct, 'Direct program', grey, -.19), (short, 'Four-level program', teal, .19)):
        mapping = {row['task']: int(row['frames']) for row in group}
        bars = costs.bar(np.arange(5) + offset, [mapping[task] for task in tasks], width=.36, label=label, color=color)
        costs.bar_label(bars, fontsize=9, padding=2)
    costs.set_xticks(range(5), ['Add', 'Subtract', 'Product', 'Matrix', 'Branch'])
    costs.set(ylabel='Frames per result', ylim=(0, 495))
    costs.set_title('B    Fixed wiring reduces the serial work', color=ink, loc='left')
    costs.legend(ncol=2, fontsize=9, frameon=False, loc='upper center')

    separate = []
    for window, label, color, shift in ((PRIMARY, '73.73 kHz', teal, -.18), (FAST, '105.09 kHz', rust, .18)):
        tests = rows(base / 'startup/summary.csv', window=window, method='localized')
        lookup = {(row['task'], float(row['rms_us'])): int(row['passes']) for row in tests}
        values = [lookup[task, rms] for rms in (.5, .25) for task in ('add', 'carry', 'matrix')]
        bars = stress.bar(np.arange(6) + shift, values, width=.34, color=color, label=label)
        stress.bar_label(bars, fontsize=8, padding=2)
        for arm in ('packed', 'separate'):
            trials = rows(base / 'packing/summary.csv', window=window, path='plate', arm=arm, degrees=0)
            pairs = {float(row['rms_us']): int(row['passes']) for row in trials}
            values = [pairs[jitter] for jitter in JITTER]
            if arm == 'separate':
                separate.append(values)
            else:
                packing.plot(JITTER, values, color=color, marker='o', label=f'{label}, packed', lw=1.8)
    np.testing.assert_array_equal(*separate)
    packing.plot(JITTER, separate[0], color=grey, ls='--', marker='s', markerfacecolor='none',
                 markersize=9, label='Separate paths, both bands', lw=1.5)
    stress.axvline(2.5, color=grey, lw=.7, ymax=.86)
    stress.set_xticks(range(6), ['Add', 'Carry', 'Matrix'] * 2)
    stress.set(ylabel='Passing cases / 120', ylim=(0, 149),
               xlabel='0.50 us RMS jitter                           0.25 us RMS jitter')
    stress.set_title('C    Weighting the first cycle separately', color=ink, loc='left')
    stress.legend(ncol=2, fontsize=9, frameon=False, loc='upper center')
    packing.set_title('D    Two sums share one carrier only at low jitter', color=ink, loc='left')
    packing.set(xlabel='Launch jitter (us RMS)', ylabel='Passing paired cases / 120', ylim=(-5, 165))
    packing.legend(ncol=2, fontsize=8, frameon=False, loc='upper center')
    chart.suptitle('Clocked arithmetic   /   Simulated execution using Plate D response estimates',
                   color=ink, fontsize=16, weight='bold')
    chart.savefig(base / 'execution.png', dpi=150)
    plt.close(chart)


def inventory(base):
    inputs, outputs = {}, {}
    timing = MIXER / 'tail/timing.csv'
    for stage in STAGES:
        path = base / stage / 'manifest.json'
        data = json.loads(path.read_text())
        for key, digest in {**data['hashes'], **data['captures'], str(timing.relative_to(ROOT)): data['timing_sha256']}.items():
            if key not in inputs:
                inputs[key] = file_hash(ROOT / key)
            if inputs[key] != digest:
                raise ValueError(f'{stage} no longer matches {key}')
        for name, size in data['files'].items():
            file = base / stage / name
            if len(rows(file)) != size:
                raise ValueError(f'wrong row count for {file}')
            outputs[str(file.relative_to(base))] = file_hash(file)
        outputs[str(path.relative_to(base))] = file_hash(path)
    for path in (Path(__file__), ROOT / 'tests/test_cassette_execution.py'):
        inputs[str(path.relative_to(ROOT))] = file_hash(path)
    outputs['execution.png'] = file_hash(base / 'execution.png')
    info = dict(inputs=inputs, outputs=outputs)
    (base / 'inventory.json').write_text(json.dumps(info, indent=2, sort_keys=True) + '\n')
    print(len(inputs), 'input and source hashes;', len(outputs), 'verified outputs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    plot(base)
    inventory(base)


if __name__ == '__main__':
    main()