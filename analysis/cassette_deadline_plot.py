"""Render fixed-clock delivery and one-reading comparison results from the saved study."""

import argparse
import csv
from dataclasses import replace
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analysis.cassette_deadline_bursts import burst_taps, train_threshold
from analysis.cassette_deadline_challenge import compare
from analysis.cassette_deadline_study import OUTPUT
from simulations.cassette_deadline import DEADLINES, NOISE, OFFSET_US, labels, packet_train
from simulations.cassette_exchange import gates


def example(study, challenge):
    anchors = json.loads((study / 'manifest.json').read_text())['anchors']
    anchor = next(item for item in anchors if item['window'] == 'F2:73500')
    with gzip.open(challenge / 'noise.csv.gz', 'rt', newline='') as stream:
        sample = next(row for row in csv.DictReader(stream) if row['window'] == anchor['window']
                      and row['scenario'] == 'fresh' and float(row['noise_rms']) == .005
                      and float(row['left_gain']) == 1.)
    seed = int(sample['seed'])
    args = anchor['tau_s'], int(sample['deadline_us']), int(sample['width_us']), 'bounded'
    nominal = burst_taps(gates(anchor, 3., 0.)['open'], *args)[0]
    actual = burst_taps(gates(anchor, 3., 0., shifted=True)['open'], *args)[0]
    calibration = train_threshold(nominal, packet_train(seed - 1))
    train = packet_train(seed)
    train = replace(train, noise=train.noise * float(sample['noise_rms']) / NOISE)
    scores = compare(train, anchor['frequency_hz'], nominal, actual, calibration, 1.)
    np.testing.assert_allclose(scores['intensity'], float(sample['intensity']), atol=1e-12)
    phase = 2 * np.pi * anchor['frequency_hz'] * OFFSET_US * 1e-6 * train.clock
    arrivals = np.convolve(train.signs * np.exp(1j * phase), actual[0])[:len(train.signs)] + train.noise
    indices, _, equal = labels(train, 0)
    return abs(arrivals[indices]) ** 2 * 1000, equal, calibration['threshold_lr'] * 1000


def plot(study, challenge):
    report = json.loads((study / 'summary.json').read_text())
    burst = json.loads((challenge / 'bursts.json').read_text())
    ink, teal, red, grey = '#17303b', '#027567', '#c64721', '#667786'
    figure, panels = plt.subplots(2, 2, figsize=(13.4, 8.5), layout='constrained')
    (delivery, comparison), (distribution, noise) = panels
    for axis in panels.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color='#dce3e3')
    for name, label, color, marker in [('retained', 'Earlier reading held', grey, '--s'),
                                        ('open', 'Always open', ink, '-o'),
                                        ('simultaneous', 'Open together', teal, '-D'),
                                        ('staged', 'In sequence', red, '-^')]:
        totals = [report['timing'][f'{name}/{tick}']['counts']['delivered'] for tick in DEADLINES]
        delivery.plot(DEADLINES, totals, marker, color=color, label=label, linewidth=2, markersize=5)
    delivery.set_xticks(DEADLINES)
    delivery.set(xlabel='Deadline from launch (microseconds)', ylabel='Passing cases / 432', ylim=(-10, 395))
    delivery.set_title('A   Delivery across all switch timing tests', loc='left')
    delivery.legend(loc='upper right', fontsize=9, frameon=False, ncol=2)
    names = ('open', 'simultaneous', 'staged')
    for index, (regime, label, color) in enumerate([('0/0.0', 'Locked', ink), ('1/0.0', 'Gate jitter', teal),
                                                       ('0/0.5', 'Phase jitter', grey), ('1/0.5', 'Both', red)]):
        totals = [report['streams'][f'{name}/{regime}']['counts']['relation_ok'] for name in names]
        bars = comparison.bar(np.arange(3) + (index - 1.5) * .2, totals, .18, color=color, label=label)
        comparison.bar_label(bars, padding=3, fontsize=8)
    comparison.set_xticks(range(3), ['Always open', 'Open together', 'In sequence'])
    comparison.set(ylabel='Passing cases / 1,728', ylim=(0, 725))
    comparison.set_title('B   Same or opposite from one intensity reading', loc='left')
    comparison.legend(loc='upper center', fontsize=8, frameon=False, ncol=4, columnspacing=1.3)
    values, equal, threshold = example(study, challenge)
    bins = np.linspace(0, values.max() * 1.02, 60)
    for keep, label, color in [(equal, 'Same', teal), (~equal, 'Opposite', red)]:
        distribution.hist(values[keep], bins=bins, alpha=.78, label=label, color=color)
    distribution.axvline(threshold, color=ink, linestyle='--', linewidth=1.8, label='Frozen threshold')
    distribution.set(xlabel='Normalized intensity x 1,000', ylabel='Packets per bin')
    distribution.set_title('C   Selected 73.74 kHz example, 400 us burst', loc='left')
    distribution.legend(fontsize=8, frameon=False, loc='upper right')
    records = sorted(burst['noise_challenge'], key=lambda item: item['noise_rms'], reverse=True)
    bars = noise.bar(np.arange(4), [row['passes'] for row in records], color=[red, teal, teal, grey], width=.6)
    noise.bar_label(bars, labels=[f"{row['passes']} / 216" for row in records], padding=4, fontsize=9)
    noise.set_xticks(range(4), [str(row['noise_rms']) for row in records])
    noise.set(xlabel='Receiver noise (normalized complex RMS)', ylabel='Passing cases', ylim=(0, 230))
    noise.set_title('D   Bounded drive, four selected passive designs', loc='left')
    figure.suptitle('Wire clock + glass   /   Fixed deadlines and interference in simulation',
                    color=ink, fontsize=16, weight='bold')
    figure.savefig(study / 'deadline.png', dpi=155)
    plt.close(figure)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT)
    parser.add_argument('--challenge', type=Path, default=OUTPUT.parent / 'deadline_challenge_20261213')
    args = parser.parse_args()
    plot(args.study, args.challenge)