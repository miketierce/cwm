"""R176-R182. One force and many model-specific spatial decisions."""

import argparse
import json
from math import comb
from pathlib import Path

import numpy as np

from analysis.cassette_chord import PRIOR as ROM, STRESSES
from analysis.cassette_chord_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_exception import ROOT, SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_spatial import (
    DESIGNS, LENGTHS, PREFIXES, columns, logical, screen, shifted, split_readers, truth_columns,
)
from analysis.cassette_spatial_cost import FRAMES, inventory, matched, prices
from analysis.cassette_spatial_replay import (
    READERS, SEED, collision, direct_example, integration, replay, schedule, stress_words,
)
from simulations.cassette_chord import LIMIT
from simulations.cassette_fixed_rom import ALLOWANCE, TONES


OUTPUT = PRIOR.parent / 'spatial_20261215'
PROTOCOLS = ('', '_HUB', '_SPLIT', '_REPLAY', '_LEDGER', '_STRESS', '_FACE')


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R175 dependency: {name}')
    return [manifest, PRIOR / 'domain.csv', ROM / 'images.npz', ROOT / 'analysis/cassette_run_gate.py',
            ROOT / 'analysis/cassette_native.py', ROOT / 'analysis/cassette_native_service.py',
            ROOT / 'analysis/cassette_spatial.py', ROOT / 'analysis/cassette_spatial_cost.py',
            ROOT / 'analysis/cassette_spatial_replay.py', Path(__file__), ROOT / 'simulations/cassette_spatial.py',
            ROOT / 'tests/test_cassette_spatial.py',
            *(ROOT / f'docs/CASSETTE_SPATIAL{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def coverage(pickups, divided):
    for name in DESIGNS + ('split', 'strict', 'circuit'):
        records = pickups if name in DESIGNS else divided
        group = [row for row in records if row['design'] == name]
        options = ('native', 'fixed', 'restored', 'noisy') if name in DESIGNS else ('margin', 'noisy')
        for condition in options:
            failed = {row['last'] for row in group if row[condition] <= 0}
            yield dict(design=name, condition=condition, reads=len(group),
                       pooled=sum(row['size'] > 1 for row in group),
                       peak=np.bincount([row['last'] for row in group]).max(),
                       passes=sum(row[condition] > 0 for row in group), complete=SIZE - len(failed),
                       min_margin=min(row[condition] for row in group))


def stress_summary(files):
    for name in ('nominal', *STRESSES):
        probes = [row for row in files['stress_words'] if row['condition'] == name]
        bounds = [row for row in files['shifted'] if row['condition'] == name]
        if name == 'nominal':
            failed = {row['last'] for row in files['pickups'] if row['design'] == 'quarter' and row['restored'] <= 0}
        else:
            failed = {row['last'] for row in bounds if row['margin'] <= 0}
        if any(row['wrong'] and row['last'] not in failed for row in probes):
            raise ValueError('word error outside the uncertainty set')
        yield dict(condition=name, certified=SIZE - len(failed), affected=sum(row['wrong'] > 0 for row in probes),
                   words=sum(row['words'] for row in probes), wrong=sum(row['wrong'] for row in probes),
                   without_offset=sum(row['without_offset'] for row in probes))


def reconcile(files):
    prior = rows(PRIOR / 'domain.csv')
    single, = [row for row in prior if int(row['size']) == 1]
    if sum(row['sets'] for row in files['domain']) * LENGTHS != sum(int(row['sets']) for row in prior):
        raise ValueError('different admissible predecessor domain')
    if sum(row['vetoes'] for row in files['domain']) != int(single['veto']):
        raise ValueError('wrong number of frozen single-tone vetoes')
    for row in files['pivots']:
        if row['clear_word'] ^ row['veto_word'] != 1 << (row['length'] - 1):
            raise ValueError('not an isolated bit change')
    if max(row['fixed_error'] for row in files['collision']) > ALLOWANCE:
        raise ValueError('witness outside fixed-gain allowance')
    expected = dict(balanced=FRAMES, reachable=sum(row['words'] for row in files['domain']),
                    pivot=2 * len(files['pivots']))
    for reader in READERS:
        for stressed in (False, True):
            trials = [row for row in files['replay'] if row['reader'] == reader and row['stressed'] == stressed
                      and not row['offset_hz']]
            if {row['stage']: row['words'] for row in trials} != expected or any(row['word_errors'] for row in trials):
                raise ValueError('incomplete replay')
    for row in files['costs']:
        total = 1000 + sum(row[field] for field in ('common_nj', 'route_nj', 'sensor_nj', 'local_nj', 'idle_nj'))
        np.testing.assert_allclose(total, row['total_nj'], rtol=0, atol=1e-7)
        if row['words'] != FRAMES or row['active'] != FRAMES:
            raise ValueError('unequal word schedules')


def study():
    tables, oracle = columns(), truth_columns()
    np.testing.assert_array_equal(tables, oracle)
    files = dict(domain=[], prefixes=[], pivots=[])
    for last, table in enumerate(oracle):
        summary, widths, witnesses = logical(table, last)
        full = widths[-1]
        sets = sum(comb(SIZE - 1, size) for size in range(1, LIMIT + 1))
        vetoes = sum(bin(int(value)).count('1') for value in table)
        files['domain'].append(dict(**summary, sets=sets, vetoes=vetoes, distinct=full['distinct'],
                                    min_reads=full['min_binary_reads']))
        files['prefixes'].extend(widths)
        files['pivots'].extend(witnesses)
    pickups, divided = list(screen(tables)), list(split_readers(tables))
    files.update(pickups=pickups, divided=divided, coverage=list(coverage(pickups, divided)),
                 integration=list(integration()), collision=collision(tables, pickups, files['pivots']),
                 example=list(direct_example(oracle[12], pickups)))
    files['shifted'] = [row for label in STRESSES for row in shifted(tables, pickups, label)]
    files['stress_words'] = list(stress_words(oracle, pickups))
    files['stress_summary'] = list(stress_summary(files))
    probes = schedule(oracle)
    files['replay'] = list(replay(probes, tables, pickups + divided))
    files['hardware'] = inventory(tables, pickups + divided)
    files['costs'] = list(prices(tables, probes, files['hardware'], files['prefixes']))
    files['matched'] = list(matched(files['costs']))
    reconcile(files)
    return files


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Rectangle

    fig, axes = plt.subplots(2, 2, figsize=(14, 9), layout='constrained')
    (tile, states), (coverage_axis, energy) = axes
    teal, red, blue, light, ink = '#007567', '#b34724', '#235997', '#e4ebec', '#263738'
    example = [item for item in files['example'] if item['case'] == 'anchored' and item['stressed']]
    ports = [row for row in files['pickups'] if row['last'] == 12 and row['design'] == 'question']
    labels = [f"P{row['pickup'] + 1}" for row in ports]
    centers = np.arange(len(ports)) * 3.4
    tile.set_title('One common force, five local pickups on the ? tile', pad=12)
    tile.set(xlim=(-1.8, centers[-1] + 1.8), ylim=(-1.2, 4.7))
    tile.axis('off')
    tile.plot([-.4, centers[-1] + .4], [3.28, 3.28], color=ink, lw=4, solid_capstyle='round')
    tile.annotate('One mixed burst', (centers[2], 3.32), (centers[2], 4.15), ha='center', color=ink,
                  arrowprops=dict(arrowstyle='-|>', color=ink, lw=1.6))
    for center, label, port in zip(centers, labels, ports):
        tones = np.fromstring(port['ids'], sep=' ', dtype=int)
        color = teal if len(tones) == 1 else blue
        for position, tone in enumerate(tones):
            horizontal = center + (position - (len(tones) - 1) / 2) * 1.02
            tile.plot([horizontal, horizontal], [1.32, 3.28], color=ink, lw=1.2, zorder=0)
            tile.add_patch(Rectangle((horizontal - .47, 1.7), .94, .85, facecolor=light, edgecolor=color))
            tile.text(horizontal, 2.12, str(round(TONES[tone] / 1000)), ha='center', va='center', fontsize=9)
        tile.add_patch(Rectangle((center - len(tones) / 2, 1.13), len(tones), .2, color=color))
        tile.text(center, .78, label, color=color, ha='center', va='center', weight='bold')
        tile.text(center, .32, f"{port['gain']}x", ha='center', va='center', fontsize=9)
    tile.text(centers[2], -.58, 'Plate tone IDs shown in kHz. Gain precedes read error. Schematic only.',
              ha='center', color=ink, fontsize=9)

    flags = np.array([row['wanted'] for row in example]).reshape(-1, len(ports))
    keys = [' + '.join(str(round(TONES[int(tone)] / 1000)) for tone in row['ids'].split())
            for row in example if row['pickup'] == 0]
    colors = np.where(flags, np.where(flags.all(axis=0), 2, 1), 0)
    states.imshow(colors, cmap=ListedColormap([light, teal, blue]), aspect='auto', interpolation='nearest')
    for (vertical, horizontal), bit in np.ndenumerate(flags):
        states.text(horizontal, vertical, str(bit), color='white' if bit else ink, ha='center', va='center')
    states.set(xticks=np.arange(len(ports)), xticklabels=labels, yticks=np.arange(len(keys)), yticklabels=keys,
               ylabel='Simultaneous tones (kHz)', title='P1, P2 and P5 vary independently; P3 and P4 stay high')
    states.tick_params(length=0, labelsize=9, pad=6)
    states.spines[:].set_visible(False)

    counts = {(item['design'], item['condition']): item['complete'] for item in files['coverage']}
    designs = ['question', 'quarter', 'signature', 'sites']
    for shift, condition, name, color in ((-.24, 'fixed', 'Fixed 65x', blue), (0., 'restored', 'Restored', teal),
                                         (.24, 'noisy', 'Restored, noisy taps', red)):
        bars = coverage_axis.barh(np.arange(4) + shift, [counts[design, condition] for design in designs],
                                  height=.22, color=color, label=name)
        coverage_axis.bar_label(bars, padding=3, fontsize=8)
    coverage_axis.set(yticks=range(4), yticklabels=['Direct patches', 'Four groups', 'Signatures', 'Individual sites'],
                      xlim=(0, 73), ylim=(4.35, -.6), xticks=[0, 16, 32, 48, 65], title='Can every bit be trusted?',
                      xlabel='Certified public endings out of 65')
    coverage_axis.legend(loc='lower left', ncol=3, frameon=False, fontsize=9)

    scale = [row for row in files['matched'] if row['design'] == 'quarter' and row['adc_pj'] == row['drive_uw'] == 1.]
    for key, name, color, marker in (('physical_nj', 'Shared plate hub', teal, 'o'),
                                     ('circuit_nj', 'Electrical resonators', red, '^'),
                                     ('sampled_nj', 'One sampled aperture', blue, 's')):
        energy.plot(range(len(scale)), [row[key] for row in scale], marker=marker, color=color, lw=2, label=name)
    energy.set(xticks=range(len(scale)), xticklabels=PREFIXES, ylim=(0, 63), ylabel='Modeled nJ per correct word',
               xlabel='Requested bit positions', title='One burst at every width; all active meters charged')
    energy.legend(frameon=False, loc='lower center', ncol=3, fontsize=8)
    for axis in (coverage_axis, energy):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is coverage_axis else 'y', alpha=.2)
    fig.suptitle('Spatial readout of a frozen model   |   Simulated 4.568 ms slots, 1 pJ/sample, 1 uW shared drive',
                 fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'spatial.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED,
                    numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__, prefixes=PREFIXES)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R175; input/output hashes', len(inputs), len(manifest['outputs']))
    for row in files['matched']:
        if row['design'] == 'quarter' and row['adc_pj'] == row['drive_uw'] == 1.:
            print(row['length'], 'requested, nJ per word: shared hub', round(row['physical_nj'], 5),
                  row['direct'], round(row['direct_nj'], 5))


if __name__ == '__main__':
    main()