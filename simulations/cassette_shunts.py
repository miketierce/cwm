"""Post-hoc stress test: asymmetric bonds, rail bypass and passive shunts.

Use the observed open-vs-220-ohm shift to infer one weak piezo stiffness
coefficient. The independent lifetime ratios test this reduction, not fit it.
Compare all shunts to open at fixed probes. This is not a fitted slide model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from simulations.cassette_preflight import BAND, PROTOCOL, ROOT, SEED, counts, native, score, select, summarize_windows
from simulations.coupled_cassette import input_manifest, load_evidence


def feedback(hz, nf, ohm=0., extra_nf=0., inductance_uh=0.):
    """Complex piezo stiffness fraction j*w*C0*Z / (1+j*w*(C0+Cp)*Z)."""
    angular = 2j * np.pi * hz
    impedance = ohm + angular * inductance_uh * 1e-6
    return angular * nf * 1e-9 * impedance / (1 + angular * (nf + extra_nf) * 1e-9 * impedance)


def shunts(anchor, nf, capacitance_ratio=1.):
    frequency, quality = anchor['frequency_hz'], anchor['quality']
    probes = frequency * (1 + BAND / quality)
    grounded = feedback(frequency, nf, 220)
    span = anchor['shift_linewidths'] / (1 - grounded.real)
    open_damping = 1 - 2 * span * grounded.imag
    if open_damping <= 0:
        raise ValueError('non-passive inferred intrinsic damping')
    nf *= capacitance_ratio
    commands = {'open': np.ones_like(probes), 'short': np.zeros_like(probes)}
    for resistance in (47, 220, 470, 1000, 4700):
        commands[f'R{resistance}'] = feedback(probes, nf, resistance)
    for capacitance in (1, 4.7, 22):
        commands[f'C{capacitance}n'] = np.full_like(probes, nf / (nf + capacitance))
    for inductance, resistance in product((470, 680, 1000), (22, 100)):
        commands[f'L{inductance}u_R{resistance}'] = feedback(probes, nf, resistance, inductance_uh=inductance)
    increments = 2 * span * (np.array(list(commands.values())) / capacitance_ratio - grounded)
    diagnostics = dict(window=anchor['window'], short_to_open_linewidths=span,
                       measured_ratio=anchor['paired_tau_ratio'], predicted_ratio=1 / open_damping,
                       residual=1 / open_damping - anchor['paired_tau_ratio'])
    return list(commands), increments, diagnostics


def network(size, coupling, loss, mismatch, rail, seed):
    random = np.random.default_rng(seed)
    offsets = mismatch * random.uniform(-1, 1, size)
    bonds = random.uniform(.6, 1.4, size - 1)
    incidence = np.diff(np.eye(size), axis=0)
    links = incidence.T @ np.diag(bonds) @ incidence
    outer = np.eye(size)[0] - np.eye(size)[-1]
    stiffness = coupling * links + rail * np.outer(outer, outer)
    return offsets, stiffness, loss * links


def probe_network(anchor, topology, increments):
    """Full matrix with endpoint bypass. A local change at B uses Sherman-Morrison."""
    frequency, quality = anchor['frequency_hz'], anchor['quality']
    mismatch, stiffness, loss = topology
    size = len(mismatch)
    drift = anchor['between_run_frequency_displacement_hz'] / frequency
    sites = 1 + mismatch / quality + np.array([0, drift, -drift])[:, None]
    probe = 1 + BAND / quality
    diagonal = np.eye(size)
    dynamic = stiffness + 1j * probe[:, None, None] * loss
    bare = quality * (sites[:, None, :] ** 2 - probe[None, :, None] ** 2)
    intrinsic = 1j * probe[None, :, None] * sites[:, None, :]
    matrix = dynamic + (bare + intrinsic)[..., None] * diagonal
    response = np.linalg.inv(matrix)
    delta = increments[:, None, :]
    correction = delta * response[..., -1, 1] * response[..., 1, 0] / (1 + delta * response[..., 1, 1])
    return response[..., -1, 0] - correction


def sweep(termination):
    nf = termination['terminal_capacitance_nF']
    calibrated, checks = [], []
    for anchor in termination['gates']:
        labels, increments, diagnostics = shunts(anchor, nf)
        measured = 2 * anchor['shift_linewidths'] + 1j * (1 / anchor['paired_tau_ratio'] - 1)
        increments = np.concatenate([increments, shunts(anchor, nf, .9)[1], shunts(anchor, nf, 1.1)[1],
                         np.full((1, len(BAND)), measured), np.zeros((1, len(BAND)))])
        calibrated.append((anchor, increments))
        checks.append(diagnostics)
    names = labels[1:] + ['transferred', 'unchanged']
    records = []
    for size, coupling, loss, mismatch, rail, seed in product(
            (3, 4), (.3, 1, 3, 10), (0, .3), (0, .3, 1, 3), (0, .1, 1), range(SEED, SEED + 8)):
        topology = network(size, coupling, loss, mismatch, rail, seed)
        windows, corners = [], []
        for anchor, increments in calibrated:
            response = probe_network(anchor, topology, increments)
            scenarios = response[:-2].reshape(3, len(labels), 3, len(BAND))
            reference = np.broadcast_to(scenarios[:, :1], scenarios[:, 1:].shape)
            pairs = np.stack([reference, scenarios[:, 1:]], axis=3)
            transferred = np.stack([response[-1], response[-2]], axis=1)
            unchanged = np.stack([response[-1], response[-1]], axis=1)
            controls = np.stack([transferred, unchanged])
            windows.append(score(np.concatenate([pairs[0], controls]), .01))
            combined = pairs.swapaxes(0, 1).reshape(len(labels) - 1, 9, 2, len(BAND))
            corners.append(score(combined, .01))
        for index, name in enumerate(names):
            results = [{key: value[index] for key, value in item.items()} for item in windows]
            params = dict(ports=size, coupling=coupling, loss=loss, mismatch=mismatch,
                          rail=rail, seed=seed, shunt=name)
            row = summarize_windows(params, results)
            row['robust_g4'] = None
            if index < len(labels) - 1:
                stressed = [{key: value[index] for key, value in item.items()} for item in corners]
                row['robust_g4'] = summarize_windows({}, stressed)['g4']
            records.append(row)
    summary = {'calibration': checks, 'cases': len(records), 'screens': {}}
    for name, rail in product(names, (0, .1, 1)):
        subset = select(records, shunt=name, rail=rail)
        fields = ('g2', 'g4', 'robust_g4') if name in labels else ('g2', 'g4')
        summary['screens'][f'{name}/{rail}'] = counts(subset, *fields)
    return records, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/results/coupled_cassette/shunts_20261212')
    output = parser.parse_args().output
    inputs = input_manifest(ROOT)
    for path in (Path(__file__), Path(__file__).with_name('cassette_preflight.py'), PROTOCOL):
        inputs[str(path.relative_to(ROOT))] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    output.mkdir(parents=True, exist_ok=False)
    rows, summary = sweep(load_evidence(ROOT)['termination'])
    with (output / 'shunts.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2, default=native))
    summary['inputs'] = inputs
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False, default=native) + '\n')


if __name__ == '__main__':
    main()