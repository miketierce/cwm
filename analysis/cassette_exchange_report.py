"""Post-hoc drive headroom check and figures for the two-chamber study."""

import argparse
import csv
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_exchange_study import OUTPUT, save_rows
from analysis.cassette_exchange_window import FLOORS, STRENGTHS, commands, maintain
from simulations.cassette_exchange import ENDS, PHASES, gates, preparation, schedule, trajectory
from simulations.cassette_preflight import select


def survives_errors(actual, full, calibrated, gain_error, phase_error):
    """Apply opposing residual errors before the command cap, requiring all four signs."""
    for gain_sign, phase_sign in product((-1., 1.), repeat=2):
        sides = np.array([1., -1.])
        drives = calibrated.copy()
        drives[:, :, ENDS] *= (1 + sides * gain_sign * gain_error) * np.exp(
            1j * sides * phase_sign * np.deg2rad(phase_error))
        if maintain(actual, full, drives) < len(PHASES):
            return False
    return True


def headroom(anchors, records):
    """Change the common reference, never increase the drive cap or rescore the packet."""
    by_name = {anchor['window']: anchor for anchor in anchors}
    results = []
    for row in records:
        anchor = by_name[row['window']]
        strength, mismatch, floor, left, right = [float(row[field]) for field in
                                                  ('coupling', 'mismatch', 'floor', 'left_gain', 'right_gain')]
        nominal = gates(anchor, strength, mismatch)
        full = preparation(nominal, nominal)[0]
        calibrated = commands(gates(anchor, strength, mismatch, floor), full)
        actual = gates(anchor, strength, mismatch, floor, (left, right), shifted=True)
        peak = np.max(abs(calibrated))
        if not np.isclose(peak, float(row['requested_peak'])):
            raise ValueError('calibration changed since window sweep')
        isolated = maintain(actual, .9 * full, .9 * commands(nominal, full))
        if isolated != int(row['isolated_phases']):
            raise ValueError('linear isolated-drive control failed to scale')
        modest = maintain(actual, .9 * full, .9 * calibrated)
        reserve = maintain(actual, .8 * full, .8 * calibrated)
        scale = min(1., 1 / peak)
        uncapped = maintain(actual, scale * full, scale * calibrated)
        delivered = row['delivered'] == 'True'
        modest_ok = delivered and modest == len(PHASES)
        results.append(dict(window=row['window'], coupling=strength, mismatch=mismatch, floor=floor,
                            left_gain=left, right_gain=right, scale_squared=scale ** 2,
                            naive=isolated == len(PHASES) and delivered, modest=modest_ok,
                            modest_closure=modest_ok and row['closure'] == 'True',
                            fine=modest_ok and survives_errors(actual, .9 * full, .9 * calibrated, .01, 2),
                            coarse=modest_ok and survives_errors(actual, .9 * full, .9 * calibrated, .03, 5),
                            original=row['calibrated_joint'] == 'True', reserve_phases=reserve,
                            reserve=reserve == len(PHASES) and delivered,
                            reserve_closure=reserve == len(PHASES) and row['closure'] == 'True',
                            cap_free=uncapped == len(PHASES) and delivered))
    return results


def plot(study, rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    anchor = json.loads((study / 'manifest.json').read_text())['anchors'][1]
    with (study / 'packets.csv').open(newline='') as stream:
        example = {item['policy']: item for item in csv.DictReader(stream)
                   if item['window'] == anchor['window'] and item['reverse'] == 'False'
                   and float(item['coupling']) == 10 and float(item['mismatch']) == 0
                   and float(item['left_gain']) == 1 and float(item['floor']) == 0 and int(item['delay_us']) == 0}
    with (study / 'powered.csv').open(newline='') as stream:
        flows = {int(item['phase']): float(item['into_receiver']) for item in csv.DictReader(stream)
                 if item['window'] == anchor['window'] and item['policy'] == 'assist'
                 and float(item['coupling']) == 10 and float(item['mismatch']) == 0
                 and float(item['left_gain']) == 1 and float(item['floor']) == 0}
    teal, red, grey, ink = '#007971', '#c24920', '#637487', '#182f3a'
    chart, panels = plt.subplots(2, 2, figsize=(13, 8.5), layout='constrained')
    (pulse, direction), (window, reserve) = panels
    for axis in (pulse, direction, reserve):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color='#dce4e4')
    modes = gates(anchor, 10., 0., shifted=True)
    initial = np.array([[1., 0., 0.]])
    samples = np.linspace(0, 1, 401)
    for name, label, color in [('open', 'Always open', grey), ('simultaneous', 'Together', teal),
                               ('staged', 'In sequence', red)]:
        record = example[name]
        plan = [('open', 1.)]
        if name != 'open':
            span = float(record['command_tau'])
            plan = schedule(name, span, 0.)[:-1] + [('closed', 1 - span)]
        path, _ = trajectory(modes, plan, initial, np.zeros_like(initial), samples[1:])
        power = np.r_[0., abs(path[:, 0, 2]) ** 2]
        marker = np.argmin(abs(samples - float(record['elapsed_tau'])))
        np.testing.assert_allclose(power[marker], float(record['received']), atol=1e-10)
        pulse.plot(samples, 100 * power, label=label, linewidth=2.3, color=color)
        pulse.scatter(samples[marker], 100 * power[marker], color=color, s=44, zorder=4)
    pulse.set(xlabel='Time from mute (amplitude lifetimes)', ylabel='At right / total at mute (%)', ylim=(0, 52))
    pulse.set_title('A   Stored wave: timing changes the answer', loc='left')
    pulse.legend(fontsize=9, frameon=False)
    direction.axhline(0, color=ink, linewidth=.8)
    values = [flows[phase] for phase in PHASES]
    bars = direction.bar(range(len(PHASES)), values, color=[teal if value > 0 else red for value in values], width=.6)
    direction.bar_label(bars, fmt='%+.2f', padding=3)
    direction.set_xticks(range(4), [str(phase) for phase in PHASES])
    direction.set(xlabel='Relative phase (degrees)', ylabel='Net flow into right / full level', ylim=(-.2, .68))
    direction.set_title('B   Driven swap: phase can reverse flow', loc='left')
    grid = np.array([[sum(int(row['modest']) for row in select(rows, coupling=strength, floor=floor))
                      for floor in FLOORS] for strength in STRENGTHS])
    window.imshow(grid, vmin=0, vmax=36, cmap='GnBu', aspect='auto', origin='lower')
    for (vertical, horizontal), count in np.ndenumerate(grid):
        window.text(horizontal, vertical, str(count), va='center', ha='center',
                    color='white' if count >= 25 else ink, fontweight='bold')
    window.set_xticks(range(len(FLOORS)), [f'{100 * value:g}' for value in FLOORS])
    window.set_yticks(range(len(STRENGTHS)), [f'{value:g}' for value in STRENGTHS])
    window.set(xlabel='Residual link when shut (%)', ylabel='Open coupling / linewidth')
    window.set_title('C   Delivery and independent levels, out of 36', loc='left')
    for field, label, color, style in [('original', 'Full amplitude', grey, '--o'),
                                       ('modest', '90% amplitude', teal, '-o'),
                                       ('fine', '90% + small errors', red, ':s'),
                                       ('modest_closure', '90% + closure benefit', ink, '-^')]:
        counts = [sum(int(row[field]) for row in select(rows, floor=floor)) for floor in FLOORS]
        reserve.plot(range(len(counts)), counts, style, label=label, color=color, linewidth=2, markersize=5)
    reserve.set_xticks(range(len(FLOORS)), [f'{100 * value:g}' for value in FLOORS])
    reserve.set(xlabel='Residual link when shut (%)', ylabel='Passes out of 216', ylim=(-5, 167))
    reserve.set_title('D   Calibration needs drive headroom', loc='left')
    reserve.legend(ncol=2, fontsize=8, frameon=False, loc='upper center')
    chart.suptitle('Two chambers   /   Simulated exchange, not measured coupling', color=ink,
                   fontsize=16, fontweight='bold')
    chart.savefig(study / 'exchange.png', dpi=155)
    plt.close(chart)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT)
    parser.add_argument('--window', type=Path, default=OUTPUT.parent / 'exchange_window_20261212')
    args = parser.parse_args()
    metadata = json.loads((args.window / 'summary.json').read_text())
    with (args.window / 'window.csv').open(newline='') as stream:
        rows = headroom(metadata['anchors'], csv.DictReader(stream))
    save_rows(args.window, 'headroom', rows)
    plot(args.study, rows)
    for floor in FLOORS:
        subset = select(rows, floor=floor)
        print(floor, {name: sum(int(row[name]) for row in subset)
                      for name in ('naive', 'original', 'modest', 'reserve', 'modest_closure', 'fine', 'coarse')})


if __name__ == '__main__':
    main()