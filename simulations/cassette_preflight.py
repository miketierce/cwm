"""Offline PR 18/19 design screens. All unbuilt hardware terms are scenarios."""

from __future__ import annotations

import argparse
import csv
import hashlib
from itertools import combinations, product
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from simulations.coupled_cassette import input_manifest, load_evidence, make_chain, replay_historical_scores


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / 'docs/CASSETTE_PREFLIGHT_PROTOCOL.md'
SEED = 20261212
SIZES = (3, 4, 8)
COUPLINGS = (0, .03, .1, .3, 1, 3, 10, 30)
LOSSES = (0, .3, 1, 3)
MISMATCH = (0, .3, 1, 3, 10)
FLOORS = (.001, .01, .1)
RESISTANCES = (22, 47, 100, 150, 220, 330, 470)
BAND = np.linspace(-.5, .5, 41)


def drive(frequency_hz, terminal_nf, resistance_ohm, peak_v=1.65):
    """Series source impedance into a static capacitance; not a driver rating."""
    susceptance = 2 * np.pi * frequency_hz * terminal_nf * 1e-9
    transfer = 1 / (1 + 1j * resistance_ohm * susceptance)
    return {
        'loss_db': -20 * np.log10(abs(transfer)),
        'lag_deg': -np.angle(transfer, deg=True),
        'current_ma': peak_v * susceptance * abs(transfer) * 1000,
        'step_initial_ma': 2 * peak_v * 1000 / resistance_ohm,
        'step_1pct_us': np.log(100) * resistance_ohm * terminal_nf * .001,
    }


def receive(frequency_hz, terminal_nf, load_ohm, stray_pf, mutual_pf=0):
    """Charge source with parallel C, resistive input and capacitive TX injection."""
    angular = 2j * np.pi * frequency_hz
    denominator = 1 / load_ohm + angular * (terminal_nf * 1e-9 + (stray_pf + mutual_pf) * 1e-12)
    return angular * terminal_nf * 1e-9 / denominator, angular * mutual_pf * 1e-12 / denominator


def board_sweep(evidence):
    anchor_nf = evidence['terminal_capacitance_nF']
    frequencies = [entry['frequency_hz'] for entry in evidence['gates']] + [50000, 150000, 200000, 255000, 350000]
    rows = {'tx': [], 'rx': [], 'skew': [], 'leakage': []}
    for frequency in frequencies:
        for delay_ns in (10, 50, 100, 250, 500, 1280):
            degrees = 360 * delay_ns * 1e-9 * frequency
            rows['skew'].append(dict(hz=frequency, ns=delay_ns, degrees=degrees,
                                     limit_ns=5e9 / (360 * frequency), ok=degrees <= 5))
        for capacitance in (1.2, anchor_nf, 6.8, 10, 20):
            for resistance in RESISTANCES:
                trial = drive(frequency, capacitance, resistance)
                rows['tx'].append(dict(hz=frequency, nf=capacitance, ohm=resistance, **trial,
                                       ok=trial['loss_db'] <= 1 and trial['current_ma'] <= 10))
            for load, stray in product((4700, 10000, 100000, 1000000), (10, 100, 300, 1000)):
                transfer, _ = receive(frequency, capacitance, load, stray)
                loss = -20 * np.log10(abs(transfer))
                rows['rx'].append(dict(hz=frequency, nf=capacitance, ohm=load, pf=stray,
                                       loss_db=loss, phase_deg=np.angle(transfer, deg=True), ok=loss <= 1))
            for mutual, ratio in product((.01, .1, 1, 5, 10, 30), (1, 1.1, 2.5)):
                leakage = [receive(frequency, capacitance, 1e6, 100, mutual * scale)[1]
                           for scale in (1, ratio)]
                contrast = 20 * np.log10(abs(leakage[1] / leakage[0]))
                rows['leakage'].append(dict(hz=frequency, nf=capacitance, mutual_pf=mutual,
                                            ratio=ratio, initial_uv=1.65e6 * abs(leakage[0]),
                                            altered_uv=1.65e6 * abs(leakage[1]),
                                            apparent_db=contrast, false_contrast=contrast >= 6))
    return rows


def chain_for(anchor, size, coupling, loss, mismatch, shift_hz=0):
    frequency, quality = anchor['frequency_hz'], anchor['quality']
    sites = frequency + np.linspace(-1, 1, size) * mismatch * frequency / quality + shift_hz
    return make_chain(sites, np.full(size, quality), coupling, loss)


def responses(anchor, size, coupling, loss, mismatch, drift_hz, gates):
    """Endpoint transfer at fixed probes. B (index 1) is always the boundary.

    A diagonal change at B is a rank-one update. For a tridiagonal chain
    the end-to-end inverse cofactor is unchanged, so only the determinant
    ratio 1 + delta * H_BB changes. Return [gate, drift, state, frequency].
    """
    frequency, quality = anchor['frequency_hz'], anchor['quality']
    probes = frequency * (1 + BAND / quality)
    states = []
    for displacement in drift_hz:
        chain = chain_for(anchor, size, coupling, loss, mismatch, displacement)
        response = chain.response(probes)
        base = response[:, -1, 0] / quality
        boundary = 1 + np.linspace(-1, 1, size)[1] * mismatch / quality
        changed = []
        for shift, scale in gates:
            delta = (boundary + shift / quality) ** 2 - boundary ** 2
            delta = delta + 1j * probes / chain.reference_hz * boundary * (scale - 1) / quality
            changed.append([base, base / (1 + delta * response[:, 1, 1])])
        states.append(changed)
    return np.stack(states, axis=1)


def score(signal, floor, direct=0j):
    """Last three axes: drift, gate state, probe. Other axes are independent trials."""
    null = np.broadcast_to(direct, signal.shape)
    observed = signal + null
    center = len(BAND) // 2
    carrier = observed[..., center]
    rms = np.sqrt(np.mean(abs(observed) ** 2, axis=-1))
    snr = abs(signal) / np.hypot(abs(null), floor)
    band_snr = np.sqrt(np.mean(abs(signal) ** 2, axis=-1)
                       / (np.mean(abs(null) ** 2, axis=-1) + floor ** 2))
    minimum = np.minimum(snr[..., center], band_snr).min(axis=(-2, -1))
    band_db = 20 * np.log10(np.maximum(rms[..., 1], 1e-30) / np.maximum(rms[..., 0], 1e-30))
    phase = np.angle(carrier[..., 1] * carrier[..., 0].conj(), deg=True)
    robust_db = (band_db * np.sign(band_db[..., :1])).min(axis=-1)
    robust_phase = (phase * np.sign(phase[..., :1])).min(axis=-1)
    drift = abs(carrier - carrier[..., :1, :]).max(axis=(-2, -1))
    change = abs(carrier[..., 1] - carrier[..., 0]).min(axis=-1)
    leakage_change = abs(null[..., 1, center] - null[..., 0, center]).max(axis=-1)
    margin = change / np.maximum(np.maximum(drift, leakage_change), floor)
    visible = minimum >= np.sqrt(10)
    contrast = (robust_db >= 6) | (robust_phase >= 30)
    return dict(min_signal_to_null=minimum, nominal_db=band_db[..., 0], nominal_deg=phase[..., 0],
                signed_consistency_db=robust_db, signed_consistency_deg=robust_phase,
                change_over_nuisance=margin, visible=visible, contrast=contrast,
                candidate=visible & contrast & (margin > 3))


def summarize_windows(inputs, results):
    visible = sum(bool(item['visible']) for item in results)
    candidates = sum(bool(item['candidate']) for item in results)
    return dict(**inputs, visible_bands=visible, candidate_bands=candidates, g2=visible >= 2,
                g4=visible >= 2 and candidates >= 1,
                max_abs_db=max(abs(item['nominal_db']) for item in results),
                max_abs_deg=max(abs(item['nominal_deg']) for item in results),
                max_margin=max(item['change_over_nuisance'] for item in results))


def placement(anchor, size, coupling, loss, mismatch):
    """Sign-only flip versus a real change in effective link stiffness."""
    transfer = []
    for scale in (.5, 1, 2):
        chain = chain_for(anchor, size, coupling * scale, loss, mismatch)
        matrix = chain.response([anchor['frequency_hz']])[0] / anchor['quality']
        transfer.append(abs(matrix[-1, 0]))
        if scale == 1:
            signs = np.diag((-1.) ** np.arange(size))
            reflected = signs @ matrix @ signs
            singular = np.linalg.svd(matrix, compute_uv=False)
            error = np.max(abs(singular - np.linalg.svd(reflected, compute_uv=False)))
            endpoint_error = abs(abs(reflected[-1, 0]) - transfer[-1])
            rank = np.sum(singular ** 2) ** 2 / np.sum(singular ** 4)
    return dict(half=transfer[0], base=transfer[1], double=transfer[2], sign_error=endpoint_error,
                singular_error=error, rank=rank, half_advantage=transfer[1] > 0 and transfer[0] >= 1.2 * transfer[1],
                double_advantage=transfer[1] > 0 and transfer[2] >= 1.2 * transfer[1])


def joint_sweep(anchor, terminal_nf, mechanical):
    """Compare an assumed isolated piezo voltage ratio to the TX-to-RX capacitive null."""
    probes = anchor['frequency_hz'] * (1 + BAND / anchor['quality'])
    tx = 1 / (1 + 2j * np.pi * probes * terminal_nf * 1e-9 * 220)
    configs = list(product((.001, .01, .1), (.1, 1, 10), (1, 2.5), (0, 90, 180, 270)))
    gain, mutual, change, degrees = np.array(configs).T
    parasitic = mutual[:, None, None] * np.stack([np.ones_like(change), change], axis=1)[:, :, None]
    rx, leak = receive(probes, terminal_nf, 1e6, 100, parasitic)
    signal = mechanical[None] * (tx * rx)[:, None] * (gain * np.exp(1j * np.deg2rad(degrees)))[:, None, None, None]
    direct = (tx * leak)[:, None]
    metrics = score(signal, 1e-5, direct)
    broken = score(np.zeros_like(signal), 1e-5, direct)
    if broken['visible'].any() or broken['candidate'].any():
        raise ValueError('broken path passed acoustic screen')
    for index, (voltage, stray, ratio, phase) in enumerate(configs):
        entry = {key: value[index] for key, value in metrics.items()}
        entry['candidate'] &= not broken['contrast'][index]
        yield (voltage, stray, ratio, phase), entry


def cassette_sweep(evidence):
    termination = evidence['termination']
    anchors = termination['gates']
    handling = np.median(evidence['e3']['historically_selected_stable']['absolute_drift_fraction'])
    rows = {'cassette': [], 'placement': [], 'joint': [], 'bands': []}
    for size, coupling, loss, mismatch in product(SIZES, COUPLINGS, LOSSES, MISMATCH):
        params = dict(ports=size, coupling=coupling, loss=loss, mismatch=mismatch)
        grouped, joint = {}, {}
        for anchor in anchors:
            same = anchor['between_run_frequency_displacement_hz']
            stress = handling * anchor['frequency_hz']
            gates = {'transferred': (anchor['shift_linewidths'], 1 / anchor['paired_tau_ratio']),
                     'unchanged': (0, 1), 'shift_0.5': (.5, 1), 'shift_1': (1, 1),
                     'shift_3': (3, 1), 'damping_x2': (0, 2), 'damping_x11': (0, 11)}
            response = responses(anchor, size, coupling, loss, mismatch,
                                 [0, same, -same, stress, -stress], gates.values())
            rows['placement'].append(dict(**params, window=anchor['window'],
                                          **placement(anchor, size, coupling, loss, mismatch)))
            for environment, length in [('fixed', 3), ('handling', 5)]:
                for floor in FLOORS:
                    metrics = score(response[:, :length], floor)
                    for index, name in enumerate(gates):
                        entry = {key: value[index] for key, value in metrics.items()}
                        grouped.setdefault((environment, floor, name), []).append(entry)
                        if name == 'transferred' and floor == .01:
                            rows['bands'].append(dict(**params, environment=environment,
                                                      window=anchor['window'], **entry))
            if size <= 4:
                for config, entry in joint_sweep(anchor, termination['terminal_capacitance_nF'], response[0, :3]):
                    joint.setdefault(config, []).append(entry)
        for (environment, floor, name), entries in grouped.items():
            labels = dict(**params, environment=environment, floor=floor, gate=name)
            rows['cassette'].append(summarize_windows(labels, entries))
        for (gain, mutual, change, phase), entries in joint.items():
            labels = dict(**params, isolated_v_per_v=gain, mutual_pf=mutual, switch_ratio=change, phase_deg=phase)
            rows['joint'].append(summarize_windows(labels, entries))
    return rows


def impulse_samples(chain, interval, steps=128):
    """Independent modal expansion and digital recurrence for a unit velocity kick at A."""
    initial = np.zeros(2 * chain.size)
    initial[chain.size] = 1
    sample = np.arange(1, steps + 1) * interval
    poles, vectors = np.linalg.eig(chain.state_matrix * (2 * np.pi * chain.reference_hz))
    modes = np.exp(sample[:, None] * poles) * np.linalg.solve(vectors, initial)
    modal = (modes @ vectors[:chain.size].T).real
    transition = chain.discrete(interval)[0]
    state = initial.copy()
    digital = np.empty_like(modal)
    for index in range(steps):
        state = transition @ state
        digital[index] = state[:chain.size]
    np.testing.assert_allclose(modal, digital, atol=1e-8, rtol=1e-7)
    return modal, digital


def decode(train, test, labels, target):
    weights = np.linalg.lstsq(train, labels, rcond=None)[0]
    return np.mean(np.where(test @ weights >= 0, 1, -1) == target)


def history_sweep(anchors):
    """G5/G6: impulse train on A, independent samples on B through last port."""
    history, dropout = [], []
    warmup, samples = 128, 2048
    for anchor, size, coupling, fraction in product(anchors, (3, 4), (.3, 1, 3, 10), (.2, 1, 5)):
        period = fraction * anchor['tau_s']
        trials = []
        for displacement in (0, anchor['between_run_frequency_displacement_hz']):
            chain = chain_for(anchor, size, coupling, .3, 0, displacement)
            single = chain_for(anchor, 1, 0, 0, 0, displacement)
            modal, electronic = impulse_samples(chain, period, warmup)
            isolated, _ = impulse_samples(single, period, warmup)
            trials.append((modal[:, 1:], electronic[:, 1:], isolated))
        for seed in range(SEED, SEED + 3):
            random = np.random.default_rng(seed)
            sessions = []
            for filters in trials:
                symbols = random.choice([-1., 1.], size=samples + warmup)
                noise = random.normal(size=(samples, size - 1))
                features = [np.column_stack([np.convolve(symbols, taps, 'valid')[1:]
                                              for taps in bank.T]) for bank in filters]
                sessions.append((features, noise, symbols[warmup - 1:-1]))
            (train, train_noise, labels), (test, test_noise, target) = sessions
            for floor in FLOORS:
                params = dict(window=anchor['window'], ports=size, coupling=coupling,
                              interval_tau=fraction, interval_us=period * 1e6, seed=seed, noise=floor)
                train_x = [data + floor * train_noise[:, :data.shape[1]] for data in train]
                test_x = [data + floor * test_noise[:, :data.shape[1]] for data in test]
                physical, digital, reference = [decode(first, second, labels, target)
                                                for first, second in zip(train_x, test_x)]
                delta = physical - max(digital, reference)
                history.append(dict(**params, chain=physical, electronic=digital, single=reference,
                                    advantage_pp=100 * delta, g5=delta >= .1))
                for count in (1, 2):
                    for missing in combinations(range(size - 1), count):
                        enabled = np.ones(size - 1)
                        enabled[list(missing)] = 0
                        frozen = [decode(first, second * enabled, labels, target)
                                  for first, second in zip(train_x[:2], test_x[:2])]
                        dropout.append(dict(**params, missing=''.join('BCD'[index] for index in missing),
                                            baseline=physical, chain=frozen[0], electronic=frozen[1],
                                            delta_pp=100 * (frozen[0] - physical)))
    return {'history': history, 'dropout': dropout}


def select(rows, **filters):
    return [row for row in rows if all(row[key] == value for key, value in filters.items())]


def counts(rows, *fields):
    return {'cases': len(rows), **{field: sum(int(row[field]) for row in rows) for field in fields}}


def summarize(rows, evidence):
    termination = evidence['termination']
    tx = select(rows['tx'], nf=termination['terminal_capacitance_nF'], ohm=220)
    anchors = [entry['frequency_hz'] for entry in termination['gates']]
    passing = [record['tau_ms'] for record in evidence['ringdown_modes'] if record['passed_historical_cut']]
    summary = {
        'counts': {name: len(records) for name, records in rows.items()},
        'board': {name: counts(rows[name], 'ok') for name in ('tx', 'rx', 'skew')},
        'electrical_only': counts(rows['leakage'], 'false_contrast'),
        'tx_220': tx,
        'tx_220_1db_hz': np.sqrt(10 ** .1 - 1) / (2 * np.pi * 220 * termination['terminal_capacitance_nF'] * 1e-9),
        'tx_resistors_passing_all_four': [resistance for resistance in RESISTANCES if all(
            row['ok'] for row in select(rows['tx'], nf=termination['terminal_capacitance_nF'], ohm=resistance)
            if row['hz'] in anchors)],
        'historical_tau_ms': [min(passing), np.median(passing), max(passing)],
        'free_amplitude_at_100ms_max': np.exp(-100 / max(passing)),
        'transfer': {}, 'stronger': {}, 'combined': {}, 'geometry': {}, 'history': {},
        'digital_max_difference': max(abs(row['chain'] - row['electronic'])
                                      for name in ('history', 'dropout') for row in rows[name]),
    }
    for size in SIZES:
        cases = select(rows['cassette'], ports=size)
        for environment, floor in product(('fixed', 'handling'), FLOORS):
            subset = select(cases, environment=environment, floor=floor, gate='transferred')
            detected = select(subset, g2=True)
            summary['transfer'][f'{size}/{environment}/{floor}'] = {
                **counts(subset, 'g2', 'g4'),
                'max_abs_db_any_band_in_detected_cases': max((row['max_abs_db'] for row in detected), default=None),
                'max_abs_deg_any_band_in_detected_cases': max((row['max_abs_deg'] for row in detected), default=None)}
        for gate in sorted({row['gate'] for row in cases}):
            subset = select(cases, environment='fixed', floor=.01, gate=gate)
            summary['stronger'][f'{size}/{gate}'] = counts(subset, 'g2', 'g4')
        placement_rows = [row for row in rows['placement'] if row['ports'] == size and row['base'] > 0]
        summary['geometry'][size] = {**counts(placement_rows, 'half_advantage', 'double_advantage'),
                                     'sign_max_error': max(row['sign_error'] for row in placement_rows),
                                     'singular_max_error': max(row['singular_error'] for row in placement_rows)}
    for gain, mutual in product((.001, .01, .1), (.1, 1, 10)):
        subset = select(rows['joint'], isolated_v_per_v=gain, mutual_pf=mutual)
        summary['combined'][f'{gain}/{mutual}'] = counts(subset, 'g2', 'g4')
    for interval in (.2, 1, 5):
        subset = select(rows['history'], interval_tau=interval)
        summary['history'][interval] = {**counts(subset, 'g5'), **{
            key: float(np.median([record[key] for record in subset])) for key in ('chain', 'single', 'electronic')}}
    return summary


def native(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/results/coupled_cassette/preflight_20261212')
    output = parser.parse_args().output
    manifest = input_manifest(ROOT)
    for path in (Path(__file__), PROTOCOL):
        manifest[str(path.relative_to(ROOT))] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(inputs=manifest, python=platform.python_version(), numpy=np.__version__,
                    scipy=scipy.__version__, seed=SEED, protocol=PROTOCOL.read_text())
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2) + '\n')
    replay = replay_historical_scores(ROOT)
    evidence = load_evidence(ROOT)
    rows = board_sweep(evidence['termination'])
    rows.update(cassette_sweep(evidence))
    rows.update(history_sweep(evidence['termination']['gates']))
    summary = summarize(rows, evidence)
    summary.update(replay=replay, evidence=evidence)
    for name, records in rows.items():
        with (output / (name + '.csv')).open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False, default=native) + '\n')
    print(json.dumps({key: summary[key] for key in ('counts', 'board', 'electrical_only', 'tx_220_1db_hz',
                     'tx_resistors_passing_all_four', 'transfer', 'stronger', 'combined', 'geometry',
                     'history', 'digital_max_difference')}, indent=2, default=native))


if __name__ == '__main__':
    main()