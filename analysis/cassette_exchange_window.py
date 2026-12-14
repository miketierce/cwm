"""Post-hoc joint operating window: can strong links isolate when commanded shut?

Keep the 200 us lag, nominal R9 simultaneous timing and R10 level tolerances.
No tuning to the test gains. Count delivery separately from a closure advantage
over both leaving the link shut and opening at the same instant without closing.
"""

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_exchange_study import save_rows
from simulations.cassette_exchange import (
    AFTER, ENDS, GAIN_PAIRS, MISMATCH, OLD, PHASES, TARGET, calibrate, evolve, gates,
    preparation, track, trajectory,
)
from simulations.cassette_preflight import ROOT, native, select
from simulations.coupled_cassette import load_evidence


OUTPUT = ROOT / 'data/results/coupled_cassette/exchange_window_20261212'
STRENGTHS = (3., 4., 5., 6., 8., 10.)
FLOORS = (0., .005, .01, .02, .05, .10)


def commands(calibration, full):
    """Solve only the two measured end-to-end phasors. B has no independent source."""
    response = -np.linalg.inv(calibration['closed'])[np.ix_(ENDS, ENDS)]
    targets = np.sqrt([np.ones(2), OLD, TARGET])[:, None, :] * full
    phase = np.ones((len(PHASES), 2), complex)
    phase[:, 1] = np.exp(1j * np.deg2rad(PHASES))
    commands = np.zeros((3, len(PHASES), 3), complex)
    commands[:, :, ENDS] = (targets * phase) @ np.linalg.inv(response).T
    return commands


def maintain(modes, full, drives):
    """Retain R10's full reference even if a requested source reaches its limit."""
    bounded = drives / np.maximum(abs(drives), 1.)
    filled = evolve(modes['closed'], np.zeros((len(PHASES), 3)), bounded[0], 8.)
    ready = evolve(modes['closed'], filled, bounded[1], 8.)
    path, _ = trajectory(modes, [('closed', 10.)], ready, bounded[2])
    _, held = track(path, full)
    filled_ok = (abs(abs(filled[:, ENDS] / full) ** 2 - 1) <= .05).all(axis=1)
    ready_ok = (abs(abs(ready[:, ENDS] / full) ** 2 - OLD) <= .05).all(axis=1)
    return int(np.sum(filled_ok & ready_ok & held))


def launch(modes, command_tau, lag):
    """Fill each donor in turn. Do not clear any residual field at the mute edge."""
    drives = np.eye(3, dtype=complex)[ENDS]
    quiet = np.zeros_like(drives)
    filled = evolve(modes['closed'], quiet, drives, 8.)
    initial = filled / np.linalg.norm(filled, axis=1, keepdims=True)
    ready = evolve(modes['closed'], initial, quiet, lag)
    sent = evolve(modes['open'], ready, quiet, command_tau)
    captured = evolve(modes['closed'], sent, quiet, AFTER)
    delayed = evolve(modes['open'], sent, quiet, AFTER)
    shut = evolve(modes['closed'], ready, quiet, command_tau + AFTER)
    always = evolve(modes['open'], initial, quiet, lag + command_tau + AFTER)

    def receiver(state):
        return abs(state[[0, 1], [2, 0]]) ** 2

    purity = np.min(abs(initial[[0, 1], ENDS]) ** 2)
    received = receiver(captured)
    gain = received - np.maximum.reduce([receiver(shut), receiver(delayed), receiver(always)])
    clean = purity >= .95
    delivered = clean and received.min() >= .10
    return dict(donor_fraction=purity, initial_rx=receiver(initial).max(), min_received=received.min(),
                min_gain=gain.min(), clean=clean, delivered=delivered, closure=delivered and gain.min() >= .05)


def sweep(anchors):
    records = []
    for anchor, coupling, mismatch in product(anchors, STRENGTHS, MISMATCH):
        nominal = gates(anchor, coupling, mismatch)
        full = preparation(nominal, nominal)[0]
        duration = calibrate(nominal)['simultaneous']
        isolated = commands(nominal, full)
        for floor in FLOORS:
            calibrated = commands(gates(anchor, coupling, mismatch, floor), full)
            requested = np.max(abs(calibrated))
            for gains in GAIN_PAIRS:
                modes = gates(anchor, coupling, mismatch, floor, gains, shifted=True)
                trial = launch(modes, duration, .0002 / anchor['tau_s'])
                naive = maintain(modes, full, isolated)
                compensated = maintain(modes, full, calibrated)
                records.append(dict(window=anchor['window'], coupling=coupling, mismatch=mismatch,
                                    floor=floor, left_gain=gains[0], right_gain=gains[1],
                                    pulse_tau=duration, requested_peak=requested,
                                    isolated_phases=naive, compensated_phases=compensated,
                                    isolated_joint=naive == 4 and trial['delivered'],
                                    calibrated_joint=compensated == 4 and trial['delivered'],
                                    calibrated_closure=compensated == 4 and trial['closure'], **trial))
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    output = parser.parse_args().output
    anchors = load_evidence(ROOT)['termination']['gates']
    rows = sweep(anchors)
    fields = ('clean', 'delivered', 'closure', 'isolated_joint', 'calibrated_joint', 'calibrated_closure')
    summary = dict(anchors=anchors, lag_us=200, cases=len(rows),
                   hashes={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                           for path in (Path(__file__), ROOT / 'simulations/cassette_exchange.py')})
    for name, levels in [('coupling', STRENGTHS), ('floor', FLOORS)]:
        summary[name] = {}
        for level in levels:
            subset = select(rows, **{name: level})
            summary[name][level] = {field: sum(int(row[field]) for row in subset) for field in fields}
    output.mkdir(parents=True, exist_ok=False)
    save_rows(output, 'window', rows)
    (output / 'summary.json').write_text(json.dumps(summary, default=native, allow_nan=False, indent=2) + '\n')
    print('Each row: 216 geometry and timing settings. Columns:', fields)
    for key in ('coupling', 'floor'):
        for value, entry in summary[key].items():
            print(key, value, *entry.values())


if __name__ == '__main__':
    main()