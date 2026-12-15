"""R136-R138. Audit a single recognition followed by several speculative IDs."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_exception import COUNT, FROZEN, ROOT, SIZE, frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_phase_plane import MAGNITUDE, OUTPUT as PRIOR, layout_rows
from analysis.cassette_phase_plane_study import sources as prior_sources
from analysis.cassette_phrase import (
    DEPTHS, assembly, compile_words, indexed_words, inspect_bank, verify_words, wire_words, wiring,
)
from analysis.cassette_phrase_cost import comparison, costs, uncertainty
from analysis.cassette_phrase_decode import replay
from analysis.cassette_rom_service import direct


OUTPUT = PRIOR.parent / 'phrase_20261214'


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed phase-plane dependency: {name}')
    return [inventory, MAGNITUDE / 'hybrid_layout.csv', FROZEN / 'draft/rom.npz', FROZEN / 'target/weights.npz',
            Path(__file__), ROOT / 'analysis/cassette_phrase.py', ROOT / 'analysis/cassette_phrase_decode.py',
            ROOT / 'analysis/cassette_phrase_cost.py', ROOT / 'tests/test_cassette_phrase.py',
            ROOT / 'docs/CASSETTE_PHRASE_PROTOCOL.md', ROOT / 'docs/CASSETTE_PHRASE_SERVICE_PROTOCOL.md']


def reconcile(files):
    for item in files['verification']:
        method, depth = item['method'], item['depth']
        lanes = [row for row in files['lanes'] if row['method'] == method and row['depth'] == depth]
        all_lanes = [row for row in lanes if row['source'] == 'all']
        for field in ('submitted', 'accepted'):
            for group in (all_lanes, [row for row in lanes if row['source'] != 'all']):
                if sum(row[field] for row in group) != item[field]:
                    raise ValueError('unreconciled lane work')
        if sum(row['off_path'] + row['rejected'] for row in all_lanes) != item['discarded']:
            raise ValueError('unbilled discarded windows')
        if depth == 1:
            reference = 'indexed' if method == 'full' else 'base'
            prior, = rows(PRIOR / 'verification.csv', method=reference)
            if any(int(value) != item[field] for field, value in prior.items() if field != 'method'):
                raise ValueError('changed one-guess reference')
    for item in files['costs']:
        if item['depth'] == 1 and item['device'] in ('aperture', 'awake', 'wired'):
            old, = rows(MAGNITUDE / 'costs.csv', method='hybrid', path=item['device'], qualify=item['qualify'])
            np.testing.assert_allclose(item['support_nj'], float(old['support_nj']), rtol=0, atol=1e-7)


def study():
    alphabet, rom, _ = frozen()
    dense, _ = direct(rom)
    layout = layout_rows()
    ordinary, special = compile_words(rom, max(DEPTHS))
    expected = ordinary[np.arange(COUNT) % SIZE ** 2]
    expected[rom['sparse'][:, 0]] = special
    outputs = wire_words(rom, layout, special)
    controls, (bank, branch) = inspect_bank(layout, ordinary, outputs, expected)
    hardware = list(wiring(layout, ordinary, special, outputs))
    identity = list(verify_words(rom, dense, bank, ordinary, special, outputs, branch, layout))
    index = indexed_words(rom, ordinary, special)
    files = replay(alphabet, rom, bank, branch, ordinary, index)
    bills = list(costs(files['verification'], hardware))
    files.update(controls=controls, hardware=hardware, identity=identity, costs=bills,
                 limits=list(comparison(files['verification'], bills)),
                 uncertainty=list(uncertainty(files['prompts'], hardware)))
    reconcile(files)
    return files, assembly(layout, ordinary, outputs), alphabet


def plot(path, files, alphabet):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    methods = [row for row in files['verification'] if row['method'] == 'full']
    common = [row for row in files['visits'] if row['population'] == 'modal_key']
    keys = {row['most_common_key'] for row in common}
    label = 'Most frequent key'
    if len(keys) == 1:
        ids = np.array(np.unravel_index(keys.pop(), (SIZE,) * 3))
        label = 'From ' + repr(bytes(alphabet[ids]).decode('ascii'))
    ticks = np.arange(len(DEPTHS))
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 4.5), layout='constrained')
    start = np.zeros(len(methods))
    for name, widths, color in (
        (label, [row['accepted'] for row in common], '#00735d'),
        ('Other keys', [row['accepted'] - main['accepted'] for row, main in zip(methods, common)], '#3f6595'),
        ('Target returns', [row['rounds'] for row in methods], '#79523e'),
    ):
        bars = left.barh(ticks, widths, left=start, height=.62, color=color, label=name)
        left.bar_label(bars, label_type='center', color='white', fontsize=9)
        start += widths
    left.set(xlabel='Greedy output IDs', ylabel='Maximum guesses per launch', xlim=(0, start.max()),
             title='Who supplied each of the 4,608 IDs?')
    reader = {row['depth']: row for row in files['costs'] if row['device'] == 'aperture_code' and not row['qualify']}
    wire = {row['depth']: row for row in files['costs'] if row['device'] == 'wired_code'}
    for source, name, color, shift in ((wire, 'Wired', '#3f6595', -.17), (reader, 'Simulated junction', '#b44929', .17)):
        support = [source[row['depth']]['support_nj'] / row['tokens'] for row in methods]
        bars = right.barh(ticks + shift, support, height=.30, color=color, label=name)
        right.bar_label(bars, fmt='%.2f', padding=3, fontsize=9)
    right.set(xlabel='Support nJ per verified ID, excluding common target work', title='Same phrase dictionary, different selectors')
    right.margins(x=.18)
    for axis in (left, right):
        axis.set_yticks(ticks, DEPTHS)
        axis.invert_yaxis()
        axis.spines[['top', 'right']].set_visible(False)
        axis.legend(frameon=False, loc='upper center', bbox_to_anchor=(.5, -.19), ncol=3)
    fig.suptitle('Frozen proxy, 72 known prompts   |   One request loads one whole word', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    import matplotlib
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    files, image, alphabet = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    np.savez_compressed(folder / 'image.npz', **image)
    plot(folder / 'phrases.png', files, alphabet)
    inventory = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                     outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                     counts={name: len(records) for name, records in files.items()}, addresses=COUNT,
                     numpy=np.__version__, torch=torch.__version__, matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(inventory, indent=2, allow_nan=False) + '\n')
    print('verified R135; new hashes', len(inputs), len(inventory['outputs']))
    for row in files['verification']:
        if row['method'] == 'full':
            print(row['depth'], 'launches / accepted / windows', row['attempts'], row['accepted'], row['windows'])
    for row in files['limits']:
        print(row['extra_nj'], row['depth'], row['device'], round(row['cost'], 3), 'best direct',
              row['best'], row['best_depth'], round(row['best_cost'], 3))


if __name__ == '__main__':
    main()