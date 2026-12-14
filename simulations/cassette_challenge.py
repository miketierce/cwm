"""Post-selection falsification, not validation: challenge the surviving 470 uH cases."""

from __future__ import annotations

import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from simulations.cassette_preflight import BAND, ROOT, counts, score, select, summarize_windows
from simulations.cassette_shunts import network, probe_network, shunts
from simulations.coupled_cassette import load_evidence


def pickup(probes, nf, ratio, mutual_pf):
    """2-node nodal solve. A couples to B and RX, B also couples to RX.

    Both B and RX have a piezo capacitance. Only B switches. Return pickup per
    volt on A and RX gain for a Norton source normalized to unloaded voltage.
    """
    angular = 2j * np.pi * probes
    mutual = angular * mutual_pf * 1e-12
    terminal = angular * nf * 1e-9
    shunt = np.stack([np.zeros_like(angular), 1 / (22 + angular * 470e-6)])
    boundary = terminal * ratio + 2 * mutual + shunt
    receiver = terminal + 1e-6 + angular * 100e-12 + 2 * mutual
    determinant = boundary * receiver - mutual ** 2
    return mutual * (boundary + mutual) / determinant, terminal * boundary / determinant


def challenge(termination, survivors):
    nf = termination['terminal_capacitance_nF']
    gains = (.001, .01, .1)
    mutual_levels = (.1, 1, 10)
    phases = (0, 90, 180, 270)
    settings = list(product(gains, mutual_levels, phases))
    gain, coupling_pf, phase = np.array(settings).T
    voltage = (gain * np.exp(1j * np.deg2rad(phase)))[:, None, None, None]
    bands = []
    for anchor in termination['gates']:
        probes = anchor['frequency_hz'] * (1 + BAND / anchor['quality'])
        changes, direct, electrical = [], [], []
        for ratio in (1., .9, 1.1):
            labels, increments, _ = shunts(anchor, nf, ratio)
            changes.extend(increments[[0, labels.index('L470u_R22')]])
            leak, rx = pickup(probes, nf, ratio, coupling_pf[:, None, None])
            direct.append(leak)
            electrical.append(rx)
        tx = 1 / (1 + 2j * np.pi * probes * 220 * nf * 1e-9)
        null = tx * np.repeat(np.stack(direct, axis=1), 3, axis=1)
        gain_rx = tx * np.repeat(np.stack(electrical, axis=1), 3, axis=1)
        broken = score(np.zeros_like(null), 1e-5, null)
        if broken['visible'].any():
            raise ValueError('electrical control labeled observable')
        bands.append((anchor, np.array(changes), null, gain_rx, broken['contrast']))

    for row in survivors:
        topology = network(int(row['ports']), float(row['coupling']), float(row['loss']),
                           float(row['mismatch']), float(row['rail']), int(row['seed']))
        for strength in (1., .5, .25):
            windows = []
            for anchor, changes, null, gain_rx, false_contrast in bands:
                response = probe_network(anchor, topology, strength * changes)
                mechanical = response.reshape(3, 2, 3, len(BAND)).transpose(0, 2, 1, 3).reshape(9, 2, len(BAND))
                metrics = score(mechanical * voltage * gain_rx, 1e-5, null)
                metrics['candidate'] &= ~false_contrast
                windows.append(metrics)
            for index, (gain_value, mutual, angle) in enumerate(settings):
                results = [{key: value[index] for key, value in item.items()} for item in windows]
                params = {key: row[key] for key in ('ports', 'coupling', 'loss', 'mismatch', 'rail', 'seed')}
                params.update(strength=strength, isolated_v_per_v=gain_value, mutual_pf=mutual, phase_deg=angle)
                yield summarize_windows(params, results)


def main():
    base = ROOT / 'data/results/coupled_cassette'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=base / 'shunts_20261212/shunts.csv')
    parser.add_argument('--output', type=Path, default=base / 'challenge_20261212')
    args = parser.parse_args()
    with args.source.open(newline='') as stream:
        survivors = [row for row in csv.DictReader(stream)
                     if row['shunt'] == 'L470u_R22' and row['robust_g4'] == 'True']
    if not survivors:
        raise ValueError('no candidate rows in follow-up input')
    records = list(challenge(load_evidence(ROOT)['termination'], survivors))
    summary = {'selected_designs': len(survivors), 'cases': len(records), 'strength': {}, 'budget': {},
               'input_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
               'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    for strength in (1., .5, .25):
        subset = select(records, strength=strength)
        summary['strength'][strength] = counts(subset, 'g2', 'g4')
        for voltage, mutual in product((.001, .01, .1), (.1, 1, 10)):
            trial = select(subset, isolated_v_per_v=voltage, mutual_pf=mutual)
            summary['budget'][f'{strength}/{voltage}/{mutual}'] = counts(trial, 'g2', 'g4')
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / 'challenge.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()