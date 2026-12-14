"""Post-hoc blockwise phase-reference sensitivity and the R22-R25 decision figure."""

from __future__ import annotations

import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_tracking_signed import assess, balanced, ternary
from analysis.cassette_tracking_study import OUTPUT
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_challenge import signal
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import REPEATS, WARMUP
from simulations.cassette_preflight import ROOT
from simulations.cassette_similarity import BLOCK, WORD, frames, taps
from simulations.cassette_tracking import SEED


ROTATIONS = (0, 5, 15, 30, 60, 90)


def phase_inputs(template, config):
    streams = [frames(template['frequency'], template['test_noise'], SEED + 300 + repeat,
                      blocks=256, uniform=True) for repeat in range(REPEATS)]
    nominal = taps(dict(template, test=template['train']), config['command'], config['poles'][0], 2500, 1.)[0]
    amplitude = abs(nominal[0] @ WORD)
    for index, profile in enumerate(template['test_captures']):
        for shift, scale in product(('captured', 'drift'), (1., 1.5)):
            plant = perturbed(template, profile, shift, config['poles'])
            path = taps(plant, config['command'], config['poles'][0], 2500, scale)[0]
            for repeat, traffic in enumerate(streams):
                truth = ((len(WORD) - traffic.signs @ WORD) / 2).astype(int)
                glass = signal(path, traffic.inputs, len(traffic.other_noise))
                electronic = traffic.inputs[WARMUP:] @ WORD * (amplitude / len(WORD))
                seed = SEED + 300 + repeat
                polarity = np.random.default_rng(seed + 900).choice([-1., 1.], len(traffic.pilots))
                block_sign = np.repeat(polarity, BLOCK)
                for name, field in [('bridge', glass), ('electronic', electronic)]:
                    rx = field + traffic.noise[0]
                    reference = np.repeat(rx[traffic.pilots], BLOCK)
                    labels = dict(capture=index, condition=shift, tail=scale, seed=seed, arm=name)
                    yield labels, truth, rx[traffic.unknown], reference, block_sign


def phase_stress(template, config):
    for labels, truth, field, reference, signs in phase_inputs(template, config):
        for degrees in ROTATIONS:
            value = balanced(field, reference, degrees * signs, .02)
            record, _, _ = assess(truth, value)
            yield dict(labels, degrees=degrees, **record)


def imbalance_control(template, config):
    distances = np.arange(9)
    expected = ternary(1 - distances / 4)
    for labels, truth, field, reference, signs in phase_inputs(template, config):
        for bias in (-.02, 0., .02):
            value = balanced(field, reference, 30 * signs, bias)
            record, _, coarse = assess(truth, value)
            recall = coarse[distances, expected] / coarse.sum(axis=1)
            by_distance = {f'recall_{distance}': score for distance, score in enumerate(recall)}
            yield dict(labels, degrees=30, imbalance=bias, **record, **by_distance)


def aggregate(rows):
    for name, angle in product(('bridge', 'electronic'), ROTATIONS):
        values = [row for row in rows if row['arm'] == name and row['degrees'] == angle]
        yield dict(arm=name, degrees=angle, cases=len(values),
                   sign=sum(row['sign_ok'] for row in values), nine=sum(row['distance_ok'] for row in values),
                   three=sum(row['weakest_three'] >= .95 for row in values),
                   worst_sign=min(row['non_tie_sign'] for row in values),
                   max_tie_error=max(row['tie_error'] for row in values),
                   median_nine=np.median([row['macro_nine'] for row in values]),
                   median_three=np.median([row['macro_three'] for row in values]))


def rotations(base):
    templates, _ = grounded_templates(ROOT)
    config = design(templates)[0]
    template = templates[config['window']]
    rows = list(phase_stress(template, config))
    summary = list(aggregate(rows))
    for name, records in (('rotation.csv', rows), ('rotation_summary.csv', summary),
                          ('imbalance.csv', list(imbalance_control(template, config)))):
        destination = base / 'tracking_signed_20261213' / name
        if destination.exists():
            if table(destination) != [{key: str(value) for key, value in row.items()} for row in records]:
                raise ValueError(f'{destination} differs from replay; use a fresh output directory')
        else:
            write_table(destination, records)
    for row in summary:
        print(row['arm'], row['degrees'], row['sign'], row['nine'], row['three'],
              round(row['median_nine'], 4), round(row['median_three'], 4))


def table(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    folder = base / OUTPUT.name
    bridge = [row for row in table(folder / 'bridge.csv') if row['uniform'] == 'True' and row['gap_us'] == '2500']
    zoom = table(base / 'tracking_zoom_20261213/cycles.csv')
    signed = table(base / 'tracking_signed_20261213/lookup.csv')
    lookup = table(base / 'tracking_lookup_20261213/summary.csv')
    chart, axes = plt.subplots(2, 2, figsize=(13.6, 8.6), layout='constrained')
    (gain, load), (tracking, shortlist) = axes
    ink, green, orange, grey = '#14313c', '#007968', '#b7481b', '#607685'
    for panel in axes.flat:
        panel.spines[['top', 'right']].set_visible(False)
        panel.set_axisbelow(True)
        panel.grid(axis='y', color='#dbe3e3')
    categories = ['stable', 'down', 'up', 'ramp', 'reference_only']
    for offset, name, label, color in ((-.25, 'held', 'Held pilot', grey), (0, 'refresh', '4x pilots', orange),
                                       (.25, 'other', 'Live bridge', green)):
        rows = {row['stress']: row for row in bridge if row['reference'] == name and row['policy'] == 'direct'}
        values = [int(rows[key]['joint']) for key in categories]
        bars = gain.bar(np.arange(5) + offset, values, width=.23, color=color, label=label)
        gain.bar_label(bars, fontsize=8, padding=2)
    gain.set_xticks(range(5), ['Stable', '-8%', '+8%', 'Ramp', 'Reference\nonly'])
    gain.set(ylim=(0, 125), ylabel='Joint passes / 96')
    gain.set_title('A    Common gain cancels, reference errors do not', loc='left')
    gain.legend(ncol=3, fontsize=8, frameon=False, loc='upper center')

    rows = {row['stress']: row for row in bridge if row['reference'] == 'other' and row['policy'] == 'middle'}
    for offset, field, label, color in ((-.18, 'median_load', 'Median', green), (.18, 'worst_load', 'Maximum', grey)):
        values = [100 * float(rows[key][field]) for key in categories[:4]]
        bars = load.bar(np.arange(4) + offset, values, width=.34, color=color, label=label)
        load.bar_label(bars, fmt='%.1f%%', padding=3, fontsize=9)
    load.set_xticks(range(4), ['Stable', '-8%', '+8%', 'Ramp'])
    load.set(ylim=(0, 13), ylabel='Frames sent to verifier (%)')
    load.set_title('B    Conditional verification still needs a buffer', loc='left')
    load.legend(ncol=2, fontsize=9, frameon=False, loc='upper center')

    for name, label, color, style in [('frozen', 'Frozen', grey, ':'), ('two_probes', 'Two probes', orange, '--'),
                                     ('last_fit', 'Last full fit', green, '-')]:
        cases = [row for row in zoom if row['method'] == name and row['window'] == 'F2:73500']
        tracking.plot([int(row['cycle']) for row in cases], [abs(float(row['error_hz'])) for row in cases],
                      style, color=color, linewidth=2, label=label)
    for cycle in (11, 20):
        tracking.axvline(cycle, linewidth=1, linestyle=':', color=ink)
    tracking.set(xlabel='Overnight sweep (20 min spacing)', ylabel='Absolute error (Hz)', ylim=(0, 13))
    tracking.set_title('C    Next-sweep prediction at 73.73 kHz', loc='left')
    tracking.legend(ncol=3, frameon=False, fontsize=8, loc='upper center')

    comparisons = (('ternary', 'Folded\n3 levels'), ('bridge_three', 'Signed\n3 levels'),
                   ('bridge_nine', 'Signed\n9 levels'), ('hamming', 'Ordinary\nHamming'))
    for offset, count, label, color in [(-.18, 8, '8 blocks', grey), (.18, 32, '32 blocks', green)]:
        values = []
        for name, _ in comparisons:
            matches = {int(row['count']) for row in signed if row['arm'] == name and int(row['blocks']) == count}
            matches.update(int(row['shortlist']) for row in lookup if row['method'] == name and int(row['blocks']) == count)
            value, = matches
            values.append(value)
        bars = shortlist.bar(np.arange(4) + offset, values, width=.34, color=color, label=label)
        shortlist.bar_label(bars, padding=3, fontsize=9)
    shortlist.set_xticks(range(4), [label for _, label in comparisons])
    shortlist.set(ylabel='Candidates kept / 10,000', ylim=(0, 5900))
    shortlist.set_title('D    SIFT-small: keeping the sign cuts the shortlist', loc='left')
    shortlist.legend(frameon=False, ncol=2, fontsize=9)
    chart.suptitle('Reference and rejection   /   Analog simulations, overnight replay and a digital proxy',
                   fontsize=16, color=ink, weight='bold')
    chart.savefig(folder / 'tracking.png', dpi=150)
    plt.close(chart)


def inventory(base):
    directories = [base / f'tracking{suffix}_20261213' for suffix in
                   ('', '_zoom', '_lookup', '_progressive', '_signed', '_echo', '_watch')]
    hashes = {}
    for folder in directories:
        for path in folder.iterdir():
            if path.is_file() and path.name != 'inventory.json':
                hashes[str(path.relative_to(base))] = hashlib.sha256(path.read_bytes()).hexdigest()
    scripts = list((ROOT / 'analysis').glob('cassette_tracking*.py'))
    scripts.extend([ROOT / 'simulations/cassette_tracking.py', ROOT / 'tests/test_cassette_tracking.py'])
    info = dict(outputs=hashes, scripts={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                        for path in scripts})
    (directories[0] / 'inventory.json').write_text(json.dumps(info, indent=2, sort_keys=True) + '\n')
    print('Recorded', len(hashes), 'outputs and', len(scripts), 'source/test files')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT.parent)
    parser.add_argument('--plot-only', action='store_true')
    args = parser.parse_args()
    if not args.plot_only:
        rotations(args.base)
    plot(args.base)
    inventory(args.base)


if __name__ == '__main__':
    main()