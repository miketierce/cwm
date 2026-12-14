"""Plot the historical-scale R8 trace, paired sensing and post-hoc source challenge."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analysis.cassette_relational_study import OUTPUT
from simulations.cassette_relational import INTERVALS


def figure(study, challenge):
    with (study / 'traces.csv').open(newline='') as stream:
        example = [row for row in csv.DictReader(stream)
                   if row['kind'] == 'historical' and row['disturbed'] == 'False']
    with (study / 'probes.csv').open(newline='') as stream:
        trials = [row for row in csv.DictReader(stream) if row['shift'] == 'historical'
                  and row['source_varies'] == 'True' and row['repeated'] == 'True']
    correction = json.loads((challenge / 'summary.json').read_text())['source']
    ink, teal, red, grey = '#162f38', '#007972', '#c84a1b', '#617485'
    chart = plt.figure(figsize=(12.8, 8.5), layout='constrained')
    grid = chart.add_gridspec(2, 2, height_ratios=(1.22, 1))
    level = chart.add_subplot(grid[0, :])
    sensing = chart.add_subplot(grid[1, 0])
    correction_plot = chart.add_subplot(grid[1, 1])
    for axis in (level, sensing, correction_plot):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color='#dce4e4')
    level.fill_between([0, 10], 45, 55, color='#e1f0e9')
    level.plot([-8, 0, 0, 10], [100, 100, 50, 50], color=ink, linestyle=':', linewidth=1.7, label='Requested')
    for policy, field, color, style, label in (
            ('door_only', 'total', red, '--', 'B only: whole field'),
            ('door_only', 'local', red, '-', 'B only: receiver C'),
            ('open_loop', 'total', teal, '--', 'Drive backoff: whole field'),
            ('open_loop', 'local', teal, '-', 'Drive backoff: receiver C'),
            ('coast', 'local', grey, ':', 'Drive off: receiver C')):
        trace = [row for row in example if row['policy'] == policy and float(row['tau']) >= 0]
        if policy == 'open_loop' and field == 'local':
            trace = [row for row in example if row['policy'] == policy]
        level.plot([float(row['tau']) for row in trace], [100 * float(row[field]) for row in trace],
                   linestyle=style, color=color, linewidth=2.3, label=label)
    level.set(xlim=(-8, 10), ylim=(0, 125), xlabel='Time from backoff (amplitude lifetimes)',
              ylabel='Activity / calibrated full (%)')
    level.set_title('A    Fill to 100%, then request 50%    |    stable source, 90.6 kHz scenario', loc='left')
    level.legend(loc='center left', bbox_to_anchor=(1.01, .5), frameon=False, fontsize=9)
    level.text(-4.5, 78, 'Fill', color=ink)
    level.text(4.5, 57, 'Target band', color=teal)
    for color, label, fields in ((grey, 'Wire', ('wire',)), (red, 'Best RX control',
            ('receiver', 'self_reference', 'command_residual')), (teal, 'Paired', ('paired',))):
        points = [100 * np.median([max(float(row[key]) for key in fields) for row in trials
                                   if float(row['interval_tau']) == interval]) for interval in INTERVALS]
        sensing.plot(range(3), points, marker='o', color=color, label=label, linewidth=2, markersize=6)
    sensing.axhline(50, color=grey, linestyle=':', linewidth=1)
    sensing.set_xticks(range(3), ['0.2', '1', '5'])
    sensing.set(xlabel='Interval (amplitude lifetimes)', ylabel='Median balanced accuracy (%)', ylim=(40, 105))
    sensing.set_title('B    Detecting the hidden shift at B', loc='left')
    sensing.legend(frameon=False, fontsize=9, loc='upper right')
    for offset, color, mode, name in ((-.24, grey, 'fixed', 'No correction'), (0, teal, 'amplitude', 'Amplitude'),
                                      (.24, red, 'complex', 'Amplitude + phase')):
        passed = [correction[f'{block}/True/{mode}']['both'] for block in (10, 1)]
        bars = correction_plot.bar(np.arange(2) + offset, passed, .22, color=color, label=name)
        correction_plot.bar_label(bars, padding=3, fontsize=9)
    correction_plot.set_xticks([0, 1], ['Every 10 ticks', 'Every tick'])
    correction_plot.set(xlabel='Source change rate', ylabel='Both levels held (out of 432)', ylim=(0, 275))
    correction_plot.set_title('C    Using the previous wire reading', loc='left')
    correction_plot.legend(ncol=3, loc='upper center', fontsize=8, frameon=False, columnspacing=1)
    chart.suptitle('Wire + glass    /    Simulated sensing and regulation', color=ink, fontsize=16, weight='bold')
    chart.savefig(study / 'wire_and_glass.png', dpi=155)
    plt.close(chart)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT)
    parser.add_argument('--challenge', type=Path, default=OUTPUT.parent / 'door_20261212')
    args = parser.parse_args()
    figure(args.study, args.challenge)