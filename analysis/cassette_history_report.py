"""Render the history study and optionally verify independent output directories."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analysis.cassette_history_study import OUTPUT
from simulations.cassette_preflight import ROOT


BASE = OUTPUT.parent
STUDIES = ('history', 'history_challenge', 'word', 'word_challenge', 'word_carriers', 'word_replay')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(replay):
    """Keep the original provenance, and bind the byte-identical rerun to current sources."""
    identical, inputs, changed = {}, {}, set()
    for name in STUDIES:
        folder = f'{name}_20261213'
        if (replay / folder).resolve() == (BASE / folder).resolve():
            raise ValueError('must supply a separate replay')
        for original in (BASE / folder).iterdir():
            if original.suffix not in ('.csv', '.json') or original.name == 'verification.json':
                continue
            copy = replay / folder / original.name
            if original.name == 'manifest.json':
                old, new = json.loads(original.read_text()), json.loads(copy.read_text())
                key = 'input_hashes' if 'input_hashes' in old else 'hashes'
                before, after = old.pop(key), new.pop(key)
                if old != new or before.keys() != after.keys():
                    raise ValueError('replay metadata changed: ' + folder)
                for relative, value in after.items():
                    if digest(ROOT / relative) != value:
                        raise ValueError('changed input: ' + relative)
                    if before[relative] != value:
                        changed.add(relative)
                    inputs[relative] = value
            else:
                if original.read_bytes() != copy.read_bytes():
                    raise ValueError('different output: ' + str(original))
                identical[str(original.relative_to(ROOT))] = digest(original)
    if len(identical) != 18:
        raise ValueError('incomplete run')
    for name in ('cassette_history_tail', 'cassette_word_challenge', 'cassette_history_report'):
        path = Path(__file__).with_name(name + '.py')
        inputs[str(path.relative_to(ROOT))] = digest(path)
    report = dict(byte_identical=identical, replay_inputs=inputs, changes_since_original=sorted(changed))
    (OUTPUT / 'verification.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print('Matched', len(identical), 'outputs. Replayed changes:', sorted(changed))


def table(name, filename):
    with (BASE / f'{name}_20261213' / filename).open(newline='') as stream:
        return list(csv.DictReader(stream))


def plot():
    ink, teal, orange, grey = '#152f37', '#00796b', '#c2471f', '#677786'
    chart, panels = plt.subplots(2, 2, figsize=(13, 8.2), layout='constrained')
    (spatial, tails), (detection, false) = panels
    for axis in panels.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color='#dbe5e5')
    slots = [row for row in table('history', 'launches.csv') if row['lag'] == '7' and row['probe'] == 'coded']
    slots.reverse()
    values = [float(row['held_mv']) for row in slots]
    bars = spatial.bar(range(1, 9), values, color=[teal] + [grey] * 6 + [teal], width=.65)
    spatial.bar_label(bars, fmt='%.1f', padding=3, fontsize=9)
    spatial.set(xlabel='Symbol in launch order', ylabel='Predicted contribution at tick (mV)', ylim=(0, 50))
    spatial.set_title('A   Two-port timing selects a pair, not the word', loc='left')
    cases = [row for row in table('history_challenge', 'tails.csv') if row['lag'] == '7']
    for name, color, marker, label in [('coded', teal, '-o', 'All eight launched'), ('blank', grey, '--s', 'Middle six silent')]:
        guards = [0, 1000, 2500, 5000]
        scores = [min(float(row['worst_ba']) for row in cases if row['probe'] == name
                      and int(row['guard_us']) == guard) for guard in guards]
        tails.plot(np.array(guards) / 1000, 100 * np.array(scores), marker, label=label, color=color, linewidth=2)
    tails.axhline(95, color=orange, linestyle=':', label='95% screen')
    tails.set(ylim=(85, 102), ylabel='Worst balanced accuracy (%)', xlabel='Added gap between frames (ms)')
    tails.set_title('B   Old waves matter at the next tick', loc='left')
    tails.legend(loc='lower right', fontsize=9, frameon=False)
    results = table('word_replay', 'summary.csv')
    arms = ['clock', 'rx_pilot', 'word_pilot', 'accumulator']
    for offset, condition, color, label in [(-.18, 'captured', teal, 'Later profiles'),
                                            (.18, 'drift', orange, 'Added drift')]:
        counts = [int(next(row['passes'] for row in results if row['condition'] == condition
                           and row['guard_us'] == '2500' and row['arm'] == name)) for name in arms]
        bars = detection.bar(np.arange(4) + offset, counts, .33, color=color, label=label)
        detection.bar_label(bars, padding=3, fontsize=9)
    detection.set_xticks(range(4), ['Clock only', 'RX pilot', 'Known word', 'Electronic\naccumulator'])
    detection.set(ylabel='All-symbol cases passing / 144', ylim=(0, 192))
    detection.set_title('C   Eight-symbol detection at 73.7 kHz, 2.5 ms gap', loc='left')
    detection.legend(loc='upper left', ncol=2, frameon=False, fontsize=9)
    traffic = table('word_replay', 'traffic.csv')
    for condition, color, name in [('captured', teal, 'Later profiles'), ('drift', orange, 'Added drift')]:
        misses = sorted(int(row['false']) for row in traffic if row['condition'] == condition
                        and row['arm'] == 'glass_model')
        false.step(range(1, 17), misses, where='mid', color=color, marker='o', label=name, linewidth=2)
    false.axhline(0, color=ink, linestyle=':', label='Electronic accumulator')
    false.set(ylim=(-1, 21), xlabel='Response and tail settings, sorted within condition',
              ylabel='False alarms / 34,816 frames')
    false.set_xticks([1, 4, 8, 12, 16])
    false.set_title('D   Every false alarm was one sign away', loc='left')
    false.legend(fontsize=9, frameon=False, loc='upper left')
    chart.suptitle('Clocked phase comparisons   /   Simulations using archived plate responses',
                   fontsize=16, fontweight='bold', color=ink)
    chart.savefig(OUTPUT / 'history.png', dpi=150)
    plt.close(chart)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-replay', type=Path)
    args = parser.parse_args()
    if args.verify_replay:
        verify(args.verify_replay)
    plot()