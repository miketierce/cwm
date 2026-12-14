"""R19-R21 reporting and post-hoc stress for a stale analog pilot reference."""

import argparse
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_challenge import analog_flags, dual_pilots, ratio, route_pair
from analysis.cassette_similarity_study import OUTPUT
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import WARMUP
from simulations.cassette_preflight import ROOT
from simulations.cassette_similarity import SEED, WORD, distance, frames, score, taps


STEPS = (-.08, -.03, -.01, 0., .01, .03, .08)


def pilot_stress(template, config):
    """Post-detection voltage gain step after the two pilots, held over their whole block."""
    command = config['command']
    poles = config['poles']
    nominal = taps(dict(template, test=template['train']), command, poles[0], 0, 1.)[0]
    streams = [dual_pilots(frames(template['frequency'], template['test_noise'], SEED + 100 + repeat,
                                  blocks=512, uniform=True)) for repeat in range(3)]
    captures = template['test_captures']
    for index, condition, scale in product(range(len(captures)), ('captured', 'drift'), (1., 1.5)):
        first = taps(perturbed(template, captures[index], condition, poles), command, poles[0], 0, scale)[0]
        second = taps(dict(template, test=captures[(index + 1) % len(captures)]), command, poles[0], 0, 2.5 - scale)[0]
        second *= 1.05 * np.exp(1j * np.deg2rad(5))
        for repeat, stream in enumerate(streams):
            truth = distance(stream.signs)
            ideal = stream.inputs[WARMUP:] @ WORD * abs(nominal[0] @ WORD) / len(WORD)
            arms = dict(coded_5=route_pair(first, second, stream, .05, True),
                        routed_5=route_pair(first, second, stream, .05, False),
                        accumulator=ideal + stream.noise[0])
            for name, waveform in arms.items():
                levels = ratio(waveform, stream)
                for step in STEPS:
                    result = score(truth, analog_flags(levels * (1 + step) ** 2))
                    yield dict(arm=name, capture=index, condition=condition, scale=scale,
                               seed=SEED + 100 + repeat, step=step, **result)


def verify_zero(rows, reference):
    fields = ('capture', 'condition', 'scale', 'seed', 'arm')
    keys = {tuple(str(row[key]) for key in fields): row for row in rows if row['step'] == 0}
    for saved in reference:
        if saved['variant'] != 'modeled' or saved['readout'] != 'analog':
            continue
        key = tuple(saved[name] for name in fields)
        if key in keys:
            current = keys.pop(key)
            if any(current[name] != int(saved[name]) for name in ('near_false', 'near_hits', 'near_misses')):
                raise ValueError('reference mismatch')
    if keys:
        raise ValueError('missing fixed-gain baseline')


def summarize(rows):
    for arm, step in product(('coded_5', 'routed_5', 'accumulator'), STEPS):
        cases = [row for row in rows if row['arm'] == arm and row['step'] == step]
        yield dict(arm=arm, step=step, cases=len(cases), exact=sum(row['exact_ok'] for row in cases),
                   near=sum(row['near_ok'] for row in cases), three=sum(row['three_ok'] for row in cases),
                   both=sum(row['near_ok'] and row['exact_ok'] for row in cases),
                   max_false=max(row['near_false'] for row in cases), max_misses=max(row['near_misses'] for row in cases))


def read_table(folder, filename='summary.csv'):
    with (folder / filename).open(newline='') as stream:
        return list(csv.DictReader(stream))


def plot(study, challenge, templates, config, gain_table):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    teal, red, ink, grey, gold = '#007667', '#bd421d', '#193140', '#627783', '#a67a09'
    figure, panels = plt.subplots(2, 2, figsize=(13.4, 8.6), layout='constrained')
    (echo, near), (classes, drift) = panels
    for axis in panels.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color='#dce5e5')
    primary = [row for row in read_table(study) if row['readout'] == 'ideal']
    arms = [('golay_equal', 'Golay pair', grey), ('alternating_equal', 'Alternating, matched', teal),
            ('alternating_mismatch', 'Alternating, mismatch', red)]
    for name, label, color in arms:
        points = [row for row in primary if row['arm'] == name]
        echo.plot([float(row['gap_us']) / 1000 for row in points], [float(row['median_echo_db']) for row in points],
                  label=label, color=color, marker='o', linewidth=2.2)
    echo.axhline(6, color=ink, linestyle=':', label='6 dB screen')
    echo.set(xlabel='Extra idle time (ms)', ylabel='Median old-field reduction (dB)', ylim=(0, 32))
    echo.set_xticks([0, 1, 2.5])
    echo.set_title('A   Same drive budget, different code', loc='left')
    echo.legend(frameon=False, fontsize=8, loc='upper left')
    choices = [('single', 'Single'), ('golay_equal', 'Golay'), ('alternating_equal', 'Alternating'),
               ('accumulator', 'Electronic')]
    for index, (gap, color) in enumerate([(0, teal), (2500, grey)]):
        counts = [int(next(row['near_ok'] for row in primary if row['arm'] == name and int(row['gap_us']) == gap))
                  for name, _ in choices]
        bars = near.bar(np.arange(4) + (index - .5) * .34, counts, width=.34, color=color,
                        label=f'{gap / 1000:g} ms extra idle')
        near.bar_label(bars, padding=3, fontsize=9)
    near.set_xticks(range(4), [label for _, label in choices])
    near.set(ylabel='Near-match cases passing / 96', ylim=(0, 125))
    near.set_title('B   Original near-match threshold', loc='left')
    near.legend(frameon=False, fontsize=9, ncol=2, loc='upper center')

    template = templates[config['window']]
    stream = dual_pilots(frames(template['frequency'], template['test_noise'], SEED + 100, blocks=512, uniform=True))
    pole, captures = config['poles'], template['test_captures']
    first = taps(perturbed(template, captures[0], 'drift', pole), config['command'], pole[0], 0, 1.)[0]
    second = taps(dict(template, test=captures[1]), config['command'], pole[0], 0, 1.5)[0]
    second *= 1.05 * np.exp(1j * np.deg2rad(5))
    levels = ratio(route_pair(first, second, stream, .05, True), stream)
    truth = distance(stream.signs)
    check = score(truth, analog_flags(levels))
    with gzip.open(challenge / 'cases.csv.gz', 'rt', newline='') as stream_file:
        record = next(row for row in csv.DictReader(stream_file) if row['arm'] == 'coded_5' and row['capture'] == '0'
                      and row['variant'] == 'modeled' and row['readout'] == 'analog' and row['condition'] == 'drift'
                      and float(row['scale']) == 1. and int(row['seed']) == SEED + 100)
    for key in ('near_false', 'near_hits', 'near_misses'):
        if check[key] != int(record[key]):
            raise ValueError('illustrated data differ from archived trial')
    for value, color in enumerate((teal, gold, red, grey, ink)):
        subset = levels[truth == value]
        classes.hist(subset, bins=np.linspace(0, max(levels) * 1.01, 95), weights=np.full(len(subset), 100 / len(subset)),
                     label=f'{value} away', color=color, alpha=.82, histtype='step', linewidth=1.8)
    for threshold in (4.5 * 1.25 / 7, 2.5 * 1.25 / 7):
        classes.axvline(threshold, color=ink, linestyle='--', linewidth=1)
    classes.set(xlabel='Intensity / preceding pilot intensity', ylabel='Within-class fraction per bin (%)')
    classes.set_yscale('log')
    classes.set_ylim(.1, 130)
    classes.set_title('C   One reading, two boundaries (fresh stream)', loc='left')
    classes.legend(frameon=False, fontsize=8, ncol=3, loc='upper right')
    for name, label, color, style in [('accumulator', 'Electronic', ink, '--s'), ('coded_5', 'Coded', teal, '-o'),
                                      ('routed_5', 'Routed', red, ':^')]:
        data = [row for row in gain_table if row['arm'] == name]
        drift.plot([100 * row['step'] for row in data], [row['both'] for row in data], style,
                   color=color, label=label, linewidth=2, markersize=5)
    drift.set(xlabel='Voltage change after pilot (%)', ylabel='Both decisions passing / 96', ylim=(-5, 108))
    drift.set_xticks([-8, -3, -1, 1, 3, 8])
    drift.set_title('D   A stale reference changes the decision', loc='left')
    drift.legend(frameon=False, fontsize=9, loc='lower center')
    figure.suptitle('Clocked similarity   /   Modeled decisions, not hardware performance',
                    fontsize=16, color=ink, fontweight='bold')
    figure.savefig(study / 'similarity.png', dpi=155)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT)
    parser.add_argument('--challenge', type=Path, default=OUTPUT.parent / 'similarity_challenge_20261213')
    args = parser.parse_args()

    templates, _ = grounded_templates(ROOT)
    config = design(templates)[0]
    rows = list(pilot_stress(templates[config['window']], config))
    folder = args.challenge
    with gzip.open(folder / 'cases.csv.gz', 'rt', newline='') as stream:
        verify_zero(rows, csv.DictReader(stream))
    report = list(summarize(rows))
    write_table(folder / 'gain.csv', report)
    plot(args.study, folder, templates, config, report)
    hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in
              (Path(__file__), folder / 'cases.csv.gz', folder / 'gain.csv', args.study / 'summary.csv')}
    (folder / 'gain_hashes.json').write_text(json.dumps(hashes, indent=2) + '\n')
    for row in report:
        print(*(row[key] for key in ('arm', 'step', 'exact', 'near', 'three', 'both', 'max_false', 'max_misses')))


if __name__ == '__main__':
    main()