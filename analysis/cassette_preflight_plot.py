"""Render the preflight decision figure from the three saved sweep summaries."""

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


BASE = Path(__file__).resolve().parents[1] / 'data/results/coupled_cassette'


def summary(name):
    return json.loads((BASE / f'{name}_20261212/summary.json').read_text())


def main():
    primary, shunts, challenge = map(summary, ('preflight', 'shunts', 'challenge'))
    teal, orange, dark = '#087970', '#c05222', '#182e37'
    figure, panels = plt.subplots(2, 2, figsize=(12, 8), layout='constrained')
    transmission, loading, resonance, challenge_panel = panels.flat
    for panel in panels.flat:
        panel.spines[['top', 'right']].set_visible(False)
        panel.set_axisbelow(True)
        panel.grid(axis='y', color='#dfe7e7')
        panel.set_ylim(0, 105)
        panel.title.set_color(dark)
    sizes = [3, 4, 8]
    for offset, condition, label, color in [(-.18, 'fixed', 'Same mount', teal), (.18, 'handling', 'Handling stress', orange)]:
        trials = [primary['transfer'][f'{size}/{condition}/0.01'] for size in sizes]
        bars = transmission.bar(np.arange(3) + offset, [100 * case['g2'] / case['cases'] for case in trials],
                                width=.34, label=label, color=color)
        transmission.bar_label(bars, fmt='%.0f%%', padding=3)
    transmission.set_xticks(range(3), [f'{size} slides' for size in sizes])
    transmission.set_title('A   Detectable transmission at a 1% floor')
    transmission.set_ylabel('Grid passing G2 (%)')
    transmission.legend(frameon=False)
    points = sorted(primary['tx_220'], key=lambda item: item['hz'])
    loading.plot([item['hz'] / 1000 for item in points], [item['loss_db'] for item in points],
                 'o-', color=teal, label='220 ohm, 4.12 nF')
    loading.axhline(1, linestyle='--', color=orange, label='1 dB budget')
    loading.set_ylim(0, 8)
    loading.set_title('B   Drive loss from terminal capacitance')
    loading.set_xlabel('Frequency (kHz)')
    loading.set_ylabel('Sinusoidal attenuation (dB)')
    loading.legend(frameon=False)
    for offset, field, label, color in [(-.18, 'g4', 'Nominal', teal), (.18, 'robust_g4', 'All C corners', orange)]:
        rates = []
        for inductance in (470, 680, 1000):
            cases = [value for key, value in shunts['screens'].items() if key.startswith(f'L{inductance}u_R22/')]
            rates.append(100 * sum(item[field] for item in cases) / sum(item['cases'] for item in cases))
        bars = resonance.bar(np.arange(3) + offset, rates, width=.34, label=label, color=color)
        resonance.bar_label(bars, fmt='%.1f%%', padding=3)
    resonance.set_xticks(range(3), ['470 uH', '680 uH', '1 mH'])
    resonance.set_ylabel('Grid passing G4 (%)')
    resonance.set_title('C   Resonant shunts, 22 ohm series loss')
    resonance.legend(frameon=False)
    trials = [challenge['strength'][key] for key in ('1.0', '0.5', '0.25')]
    bars = challenge_panel.bar(range(3), [100 * trial['g4'] / trial['cases'] for trial in trials],
                               color=[teal, orange, orange], width=.55)
    challenge_panel.bar_label(bars, labels=[f"{trial['g4']:,} / {trial['cases']:,}" for trial in trials], padding=4)
    challenge_panel.set_xticks(range(3), ['Full', 'Half', 'Quarter'])
    challenge_panel.set_xlabel('Assumed boundary strength')
    challenge_panel.set_ylabel('Selected trials passing G4 (%)')
    challenge_panel.set_title('D   470 uH survivors with board pickup')
    figure.suptitle('Cassette preflight   /   Simulation grids, not hardware success probabilities',
                    color=dark, fontsize=15, fontweight='bold')
    figure.savefig(BASE / 'preflight_20261212/decision.png', dpi=140)
    plt.close(figure)


if __name__ == '__main__':
    main()