"""Decision figure and provenance for R26-R35, using saved tables only."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT
from analysis.cassette_tail_archive import extrapolate
from analysis.cassette_tail_balance import RECIPES
from simulations.cassette_adder import BITS, HISTORY, SEEDS, Lane, add, decode, workload


def table(base, name, **filters):
    with (base / name).open(newline='') as stream:
        return [row for row in csv.DictReader(stream) if all(row[key] == str(value) for key, value in filters.items())]


def replay(base):
    """Literal impulse convolution of one saved trial, without the accelerated state update."""
    window = 'F2:73500'
    saved, = table(base, 'archive/calibration.csv', window=window)
    raw, = table(base, 'archive/taps.csv', window=window, edge='down', capture=0)
    clock, = table(base, 'tail/timing.csv', window=window, layout='pole')
    recipe, = table(base, 'balance/settings.csv', window=window, recipe='both')
    frequency = float(saved['frequency'])
    early, late, tail = [complex(float(raw[key + '_re']), float(raw[key + '_im']))
                         for key in ('first', 'second', 'tail')]
    weights = np.array([float(recipe['first']), float(recipe['second']) * np.exp(
        1j * np.deg2rad(float(recipe['correction_deg'])))])
    axis = np.exp(1j * np.deg2rad(float(recipe['axis_deg'])))
    level = float(recipe['cutoff_mv'])
    pole = complex(float(saved['pole_re']), float(saved['pole_im']))
    timing = {key: int(clock[key]) for key in ('frame', 'wait', 'probe')}
    taps = weights * extrapolate([early, late], tail, timing, frequency, pole, 1.5)
    decay = np.exp((pole.real / 1.5 + 1j * pole.imag) * 1e6 * timing['frame'] / frequency)
    stream = workload(frequency, float(saved['quiet_mv']), SEEDS[0])
    rotation = 1j ** (np.arange(len(stream.drive)) % 4)
    launches = rotation[:, None] * stream.drive

    def gate(index, first, second):
        launches[index] *= np.where([first, second], 1., -1.)
        history = launches[index - HISTORY:index + 1][::-1]
        result = (history * taps).sum() + stream.noise[index]
        return (axis * result / rotation[index]).real / level

    voltages = [[], [], []]
    outputs = np.zeros(len(stream.left), int)
    index = HISTORY
    for word, (left, right, initial) in enumerate(zip(stream.left, stream.right, stream.initial)):
        carry = initial
        for bit in range(BITS):
            first, second = (left >> bit) & 1, (right >> bit) & 1
            pair = gate(index, first, second)
            voltages[first + second].append(pair)
            total = gate(index + 1, carry, abs(pair) <= 1)
            carry = gate(index + 2, pair > 1, total > 1) >= -1
            outputs[word] |= int(abs(total) <= 1) << bit
            index += 3
        outputs[word] |= int(carry) << BITS
    reference = decode(add(stream, [Lane(taps, decay, axis, level, True)]))[0]
    np.testing.assert_array_equal(outputs, reference)
    errors = np.count_nonzero(outputs != stream.left + stream.right + stream.initial)
    record, = table(base, 'adder/cases.csv', window=window, edge='down', capture=0, seed=SEEDS[0],
                    tail=1.5, rotate=True, arm='live')
    if errors != int(record['errors']):
        raise ValueError('literal convolution disagrees with saved word count')
    return voltages


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, steel = '#16343d', '#007c70', '#ba4c24', '#627988'
    fig, axes = plt.subplots(2, 2, figsize=(13.6, 8.3), layout='constrained')
    (levels, balance), (words, echoes) = axes
    for panel in axes.flat:
        panel.spines[['top', 'right']].set_visible(False)
        panel.set_axisbelow(True)
        panel.grid(axis='y', color='#dce5e4')
        panel.tick_params(colors=ink, labelsize=9)
    bins = np.linspace(-3.3, 3.3, 100)
    for values, name, color in zip(replay(base), ('0 + 0', '0 + 1 or 1 + 0', '1 + 1'), (steel, teal, rust)):
        levels.hist(values, bins=bins, color=color, label=name)
    for boundary in (-1, 1):
        levels.axvline(boundary, ymax=.86, color=ink, lw=1.3, ls='--')
    levels.set_xlim(-3.3, 3.3)
    levels.set_ylim(top=levels.get_ylim()[1] * 1.22)
    levels.set(xlabel='Signed reading / threshold magnitude', ylabel='Bit pairs (4,096 total)')
    levels.set_title('A   Cancellation is the middle result at 73.73 kHz', loc='left', color=ink)
    levels.legend(ncol=3, frameon=False, loc='upper center', fontsize=9)

    labels = ['73.73', '90.58', '105.09', '116.45']
    windows = ['F2:73500', 'F2:90500', 'F2:105000', 'F2:116500']
    for rotate, shift, color, name in ((False, -.18, steel, 'Fixed clock'), (True, .18, teal, 'Quarter turn')):
        recipes = table(base, 'balance/summary.csv', window=windows[-1], test='base', rotate=rotate)
        passing = {row['recipe']: int(row['passes']) for row in recipes}
        bars = balance.bar(np.arange(5) + shift, [passing[key] for key in RECIPES], .34, color=color, label=name)
        balance.bar_label(bars, fontsize=8, padding=3)
        for panel, filename, key, filters in ((words, 'adder/summary.csv', 'total_errors', {'arm': 'live'}),
                                               (echoes, 'echo/summary.csv', 'max_errors', {'source': 'edge'})):
            selected = table(base, filename, rotate=rotate, **filters)
            scores = {row['window']: int(row[key]) for row in selected}
            bars = panel.bar(np.arange(4) + shift, [scores[window] for window in windows], .34, color=color, label=name)
            panel.bar_label(bars, fontsize=9, padding=3)
    balance.set_title('B   Correcting the failed 116.45 kHz parity gate', loc='left', color=ink)
    balance.set_xticks(range(5), ['Original', 'Cutoff\nonly', 'Phase', 'Amplitude', 'Both'])
    balance.set(ylabel='Passing cases / 180', ylim=(0, 225))
    words.set_title('C   Eight-bit addition: errors depend on clock and band', loc='left', color=ink)
    words.set(ylabel='Incorrect sums across cases', ylim=(0, 570))
    echoes.set_title('D   Substituting recorded first-echo differences', loc='left', color=ink)
    echoes.set(ylabel='Worst incorrect sums / 512', ylim=(0, 14))
    echoes.axhline(.01 * 512, linewidth=1.4, color=rust, linestyle='--')
    echoes.text(-.43, 5.45, '1% limit', color=rust, fontsize=9)
    for panel in (words, echoes):
        panel.set_xticks(range(4), labels)
        panel.set_xlabel('Archived drive frequency (kHz)')
    for panel in (balance, words, echoes):
        panel.legend(frameon=False, loc='upper center', ncol=2, fontsize=9)
    fig.suptitle('One path, two pulses, three levels   /   Simulations from archived Plate D responses',
                 fontsize=16, color=ink, weight='bold')
    fig.savefig(base / 'arithmetic.png', dpi=150)
    plt.close(fig)


def inventory(base):
    inputs, outputs = {}, {}
    for stage in ('timing', 'challenge', 'geometry', 'logic', 'release', 'tail', 'rotation', 'archive',
                  'balance', 'adder', 'echo'):
        manifest = base / stage / 'manifest.json'
        data = json.loads(manifest.read_text())
        for key in ('hashes', 'captures'):
            for name, digest in data.get(key, {}).items():
                if inputs.get(name) != digest:
                    if file_hash(ROOT / name) != digest:
                        raise ValueError(f'input differs from {stage}: {name}')
                    inputs[name] = digest
        for key, name in [('designs_sha256', 'geometry/designs.csv'), ('timing_sha256',
                          'timing/timing.csv' if stage == 'challenge' else 'tail/timing.csv')]:
            if key in data and file_hash(base / name) != data[key]:
                raise ValueError(f'changed selection: {name}')
        for name in [*data['files'], 'manifest.json']:
            outputs[f'{stage}/{name}'] = file_hash(base / stage / name)
    for path in (Path(__file__), ROOT / 'tests/test_cassette_mixer.py'):
        inputs[str(path.relative_to(ROOT))] = file_hash(path)
    outputs['arithmetic.png'] = file_hash(base / 'arithmetic.png')
    info = dict(inputs=inputs, outputs=outputs)
    (base / 'inventory.json').write_text(json.dumps(info, sort_keys=True, indent=2) + '\n')
    print(len(inputs), 'source/test/input hashes;', len(outputs), 'outputs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    plot(base)
    inventory(base)


if __name__ == '__main__':
    main()