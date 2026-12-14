"""Post-hoc checks for guard separation and the passive one-sample comparison.

R12 initially required closure by the tick. Allow a later exit, with no
further packet added. Enumerate a single or double exposure as before;
any nominal winner is checked against drift, gains and all five corners.
"""

import argparse
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np
from scipy.linalg import expm

from analysis.cassette_deadline_study import OUTPUT, group, write_table
from simulations.cassette_deadline import (
    CORNERS, DEADLINES, FLOORS, GAP_US, GRID_US, GUARD_US, MIN_LEVEL, OFFSET_US,
    SEED, STRENGTHS, WAIT_US, WARMUP, Plan, balanced, labels, levels, packet_train, propagators, slot,
)
from simulations.cassette_exchange import ENDS, GAIN_PAIRS, MISMATCH, gates
from simulations.cassette_preflight import native


SCENARIOS = ('fresh', 'amplitude', 'stronger', 'weaker', 'detuned', 'combined')
REPEATS = 3


def best_guard(maps, deadline, mode):
    """Batch the same clock products as slot, but allow closing by the late guard."""
    stages = 1 if mode == 'simultaneous' else 2
    latest = deadline + GUARD_US
    start, width = np.array([(start, width) for start in range(WAIT_US, deadline, GRID_US)
                             for width in range(GRID_US, (latest - start - (stages - 1) * WAIT_US)
                                                // stages + 1, GRID_US)]).T[:, :, None]
    samples = np.array([deadline - GUARD_US, deadline, deadline + GUARD_US])
    def piece(name, lower, span):
        grid = np.minimum(np.maximum(samples - lower, 0), span) // GRID_US
        return maps[name][grid]

    initial = piece('closed', 0, start)
    if stages == 1:
        whole = piece('closed', start + width, latest) @ piece('open', start, width) @ initial
        signals = np.stack([whole[:, :, 2, 0], whole[:, :, 0, 2]], axis=1)
    else:
        gap = piece('closed', start + width, WAIT_US)
        second = start + width + WAIT_US
        final = piece('closed', second + width, latest)
        outputs = []
        for donor, receiver, first_link, next_link in ((0, 2, 'left', 'right'), (2, 0, 'right', 'left')):
            chain = final @ piece(next_link, second, width) @ gap @ piece(first_link, start, width) @ initial
            outputs.append(chain[:, :, receiver, donor])
        signals = np.stack(outputs, axis=1)
    intensity = abs(signals) ** 2
    margins = guard_margin(intensity)
    winner = int(np.argmax(margins))
    plan = Plan(mode, int(start[winner, 0]), int(width[winner, 0]))
    direct = levels(slot(maps, plan, deadline, CORNERS[:1]))[0]
    np.testing.assert_allclose(direct, intensity[winner], atol=1e-12)
    return plan, margins[winner]


def guard_margin(intensity):
    tick = intensity[..., 1]
    neighbor = np.maximum(intensity[..., 0], intensity[..., 2])
    return np.minimum(tick - MIN_LEVEL, tick - 2 * neighbor).min(axis=-1)


def guard_sweep(anchors):
    for anchor, strength, mismatch, floor in product(anchors, STRENGTHS, MISMATCH, FLOORS):
        nominal = propagators(anchor, strength, mismatch, floor)
        trials = [propagators(anchor, strength, mismatch, floor, gains) for gains in GAIN_PAIRS]
        for deadline, mode in product(DEADLINES, ('simultaneous', 'staged')):
            plan, margin = best_guard(nominal, deadline, mode)
            scores = np.array([guard_margin(levels(slot(maps, plan, deadline))) for maps in trials])
            yield dict(window=anchor['window'], coupling=strength, mismatch=mismatch, floor=floor,
                       deadline_us=deadline, policy=mode, start_us=plan.start, width_us=plan.width,
                       nominal_margin=margin, held_no_jitter=scores[:, 0].min(), held_worst=scores.min())


def taps(matrix, tau, deadline, tap):
    """Passive LTI check independent of the scheduled, slot-by-slot state recursion."""
    elapsed = (tap + np.arange(WARMUP) * (deadline + GAP_US)) * 1e-6 / tau
    decay = -np.linalg.eigvalsh(matrix.real).max()
    period = (deadline + GAP_US) * 1e-6 / tau
    tail_bound = 1.1 * np.exp(-decay * period * WARMUP) / (1 - np.exp(-decay * period))
    if tail_bound > 1e-10:
        raise ValueError('impulse history too short')
    poles, vectors = np.linalg.eig(matrix)
    responses = (vectors * np.exp(np.outer(elapsed, poles))[:, None, :]) @ np.linalg.inv(vectors)
    np.testing.assert_allclose(responses[0], expm(elapsed[0] * matrix), atol=1e-11)
    indices = np.arange(WARMUP)
    return np.stack([responses[indices, receiver, np.where(indices % 2, receiver, donor)]
                     for donor, receiver in (ENDS, ENDS[::-1])])


def compare(train, clock_hz, nominal, actual, frozen, amplitudes):
    """Independent decoder: compare magnitude to a retained sample and a two-tap I/Q template."""
    source = amplitudes * np.exp(2j * np.pi * clock_hz * 1e-6 * OFFSET_US * train.clock)
    kicks = train.signs * source
    sign = np.empty(len(kicks), bool)
    samples = []
    for side in range(2):
        field = np.convolve(kicks, actual[side])[:len(kicks)] + train.noise
        sign[side::2] = (field[side::2] * nominal[side, 0].conjugate()).real >= 0
        samples.append(field)
    scores = []
    for side, prefix in enumerate(('lr', 'rl')):
        indices, _, equal = labels(train, side)
        field = samples[side][indices]
        threshold = float(frozen['threshold_' + prefix])
        high = frozen['high_' + prefix] == 'True'
        intensity = (abs(field) ** 2 > threshold) == high
        newest = kicks[indices] * actual[side, 0] + train.noise[indices]
        two = newest + kicks[indices - 1] * actual[side, 1]
        summed = np.convolve(abs(source) ** 2, abs(actual[side]) ** 2)[indices]
        incoherent = (abs(np.sqrt(summed) + train.noise[indices]) ** 2 > threshold) == high
        same, opposite = nominal[side, 0] + nominal[side, 1], nominal[side, 0] - nominal[side, 1]
        distance_same = np.minimum(abs(field - same), abs(field + same))
        distance_opposite = np.minimum(abs(field - opposite), abs(field + opposite))
        scores.append(dict(intensity=balanced(intensity, equal),
                           iq=balanced(distance_same < distance_opposite, equal),
                           stored=balanced(sign[indices] == sign[indices - 1], equal),
                           newest=balanced((abs(newest) ** 2 > threshold) == high, equal),
                           two=balanced((abs(two) ** 2 > threshold) == high, equal),
                           incoherent=balanced(incoherent, equal)))
    worst = {key: min(record[key] for record in scores) for key in scores[0]}
    controls = all(abs(row[key] - .5) <= .05 for row in scores for key in ('incoherent', 'newest'))
    return dict(**worst, controls=controls, passed=worst['intensity'] >= .95 and controls)


def passive_sweep(study, anchors):
    """Recheck the static arms only; closure does not enter an always-open transfer."""
    with gzip.open(study / 'packets.csv.gz', 'rt', newline='') as stream:
        frozen = [row for row in csv.DictReader(stream) if row['policy'] in ('open', 'retained')
                  and row['edges'] == 'True' and float(row['offset_us']) == OFFSET_US
                  and float(row['floor']) == 0 and float(row['left_gain']) == 1]
    with gzip.open(study / 'timing.csv.gz', 'rt', newline='') as stream:
        times = {(row['window'], row['coupling'], row['mismatch'], row['deadline_us']): int(row['read_us'])
                 for row in csv.DictReader(stream) if row['policy'] == 'retained'
                 and float(row['left_gain']) == 1 and float(row['floor']) == 0}
    by_name = {anchor['window']: anchor for anchor in anchors}
    for row in frozen:
        anchor = by_name[row['window']]
        strength, mismatch = float(row['coupling']), float(row['mismatch'])
        deadline = int(row['deadline_us'])
        key = tuple(row[field] for field in ('window', 'coupling', 'mismatch', 'deadline_us'))
        read = times[key] if row['policy'] == 'retained' else deadline
        nominal = taps(gates(anchor, strength, mismatch)['open'], anchor['tau_s'], deadline, read)
        seed = SEED + 10000 + 10 * (int(row['seed']) - SEED)
        trains = [packet_train(seed + repeat) for repeat in range(REPEATS)]
        gains = [np.random.default_rng(seed + 100000 + repeat).uniform(.9, 1.1, len(train.signs))
                 for repeat, train in enumerate(trains)]
        for left, right in GAIN_PAIRS:
            for scenario in SCENARIOS:
                scale = {'stronger': 1.1, 'weaker': .9, 'combined': .9}.get(scenario, 1.)
                detuning = mismatch + (.1 if scenario in ('detuned', 'combined') else 0.)
                links = (left * scale, right * scale)
                matrix = gates(anchor, strength, detuning, gains=links, shifted=True)['open']
                actual = taps(matrix, anchor['tau_s'], deadline, read)
                if scenario == 'fresh' and left == 1.:
                    original = packet_train(int(row['seed']) + 1)
                    check = compare(original, anchor['frequency_hz'], nominal, actual, row, 1.)
                    expected = min(float(row['lr_intensity']), float(row['rl_intensity']))
                    np.testing.assert_allclose(check['intensity'], expected, atol=1e-10)
                for repeat, train in enumerate(trains):
                    amplitude = gains[repeat] if scenario in ('amplitude', 'combined') else 1.
                    outcome = compare(train, anchor['frequency_hz'], nominal, actual, row, amplitude)
                    yield dict(window=anchor['window'], coupling=strength, mismatch=mismatch,
                               deadline_us=deadline, read_us=read, policy=row['policy'], seed=seed + repeat,
                               scenario=scenario, left_gain=left, right_gain=right,
                               min_level=min(abs(actual[:, 0]) ** 2), **outcome)


def summarize(rows):
    designs = group(rows, ('window', 'coupling', 'mismatch', 'deadline_us', 'policy', 'scenario'))
    results = []
    for key, cases in designs.items():
        if len(cases) != len(GAIN_PAIRS) * REPEATS:
            raise ValueError('missing passive repeats')
        weakest = {field: min(row[field] for row in cases)
                   for field in ('min_level', 'intensity', 'stored', 'iq', 'two')}
        results.append(dict(zip(('window', 'coupling', 'mismatch', 'deadline_us', 'policy', 'scenario'), key),
                            **weakest, passed=all(row['passed'] for row in cases),
                            joint=all(row['passed'] and row['min_level'] >= MIN_LEVEL for row in cases)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'deadline_challenge_20261213')
    args = parser.parse_args()
    anchors = json.loads((args.study / 'manifest.json').read_text())['anchors']
    guards = list(guard_sweep(anchors))
    checks = list(passive_sweep(args.study, anchors))
    results = summarize(checks)
    info = {'hashes': {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in
                       (Path(__file__), args.study / 'manifest.json', args.study / 'packets.csv.gz',
                        args.study / 'timing.csv.gz')}, 'guards': {}, 'passive': {}}
    for (mode,), cases in group(guards, ('policy',)).items():
        info['guards'][mode] = dict(designs=len(cases), **{name: sum(int(row[name] >= 0) for row in cases)
                                     for name in ('nominal_margin', 'held_no_jitter', 'held_worst')})
    for (mode, condition), cases in group(results, ('policy', 'scenario')).items():
        info['passive'][f'{mode}/{condition}'] = dict(designs=len(cases), passes=sum(row['passed'] for row in cases),
                                                     joint=sum(row['joint'] for row in cases))
    args.output.mkdir(parents=True, exist_ok=False)
    for name, records in (('guards', guards), ('checks', checks), ('robustness', results)):
        write_table(args.output / f'{name}.csv.gz', records)
    (args.output / 'summary.json').write_text(json.dumps(info, allow_nan=False, indent=2, default=native) + '\n')
    print(json.dumps(info, indent=2, default=native))


if __name__ == '__main__':
    main()