"""Post-selection sensitivity: do the four passive comparisons require ideal kicks?"""

import argparse
import csv
from dataclasses import replace
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np
from scipy.linalg import expm

from analysis.cassette_deadline_challenge import REPEATS, SCENARIOS, compare
from analysis.cassette_deadline_study import OUTPUT, group, write_table
from simulations.cassette_deadline import GAP_US, NOISE, SEED, WARMUP, labels, packet_train
from simulations.cassette_exchange import ENDS, GAIN_PAIRS, evolve, gates
from simulations.cassette_preflight import native


WIDTHS = (50, 100, 200, 400)
NOISE_FACTORS = (1., .5, .25, 0.)


def burst_taps(matrix, tau, deadline, width, mode):
    """Constant carrier-envelope drive from slot start; measure on the original tick."""
    if mode not in ('area', 'bounded') or not 0 < width < deadline:
        raise ValueError('expected a finite rectangular launch shorter than the slot deadline')
    duration = width * 1e-6 / tau
    amplitude = 1. / duration if mode == 'area' else .9
    source = np.eye(3, dtype=complex)[ENDS] * amplitude
    released = evolve(matrix, np.zeros_like(source), source, duration)
    tap = expm(matrix * ((deadline - width) * 1e-6 / tau))
    advance = expm(matrix * ((deadline + GAP_US) * 1e-6 / tau))
    state = released @ tap.T
    result = np.empty((2, WARMUP), complex)
    for lag in range(WARMUP):
        for side in range(2):
            result[side, lag] = state[(side + lag) % 2, ENDS[1 - side]]
        state = state @ advance.T
    return result, amplitude


def train_threshold(taps, train):
    frozen = {}
    for side, prefix in enumerate(('lr', 'rl')):
        indices, _, equal = labels(train, side)
        signal = np.convolve(train.signs, taps[side])[:len(train.signs)]
        level = abs((signal + train.noise)[indices]) ** 2
        positive, negative = level[equal].mean(), level[~equal].mean()
        frozen['threshold_' + prefix] = (positive + negative) / 2
        frozen['high_' + prefix] = str(positive > negative)
    return frozen


def selected(source):
    with gzip.open(source, 'rt', newline='') as stream:
        rows = [row for row in csv.DictReader(stream) if row['policy'] == 'open']
    for keys, trials in group(rows, ('window', 'coupling', 'mismatch', 'deadline_us')).items():
        if len(trials) == len(SCENARIOS) and all(row['passed'] == 'True' for row in trials):
            yield keys


def trials(anchors, candidates):
    by_window = {item['window']: item for item in anchors}
    for index, (window, strength, mismatch, target) in enumerate(candidates):
        anchor = by_window[window]
        strength, mismatch, deadline = float(strength), float(mismatch), int(target)
        seed = SEED + 30000 + 10 * index
        training = packet_train(seed)
        held = [packet_train(seed + repeat + 1) for repeat in range(REPEATS)]
        gains = [np.random.default_rng(seed + 5000 + repeat).uniform(.9, 1.1, len(train.signs))
                 for repeat, train in enumerate(held)]
        base = gates(anchor, strength, mismatch)['open']
        for width, mode in product(WIDTHS, ('area', 'bounded')):
            nominal, peak = burst_taps(base, anchor['tau_s'], deadline, width, mode)
            threshold = train_threshold(nominal, training)
            for (left, right), scenario in product(GAIN_PAIRS, SCENARIOS):
                scale = {'stronger': 1.1, 'weaker': .9, 'combined': .9}.get(scenario, 1.)
                spread = mismatch + (.1 if scenario in ('detuned', 'combined') else 0.)
                matrix = gates(anchor, strength, spread, gains=(left * scale, right * scale), shifted=True)['open']
                actual, _ = burst_taps(matrix, anchor['tau_s'], deadline, width, mode)
                for repeat, train in enumerate(held):
                    amplitude = gains[repeat] if scenario in ('amplitude', 'combined') else 1.
                    factors = NOISE_FACTORS if mode == 'bounded' and width == 400 else (1.,)
                    for factor in factors:
                        observed = replace(train, noise=train.noise * factor)
                        scores = compare(observed, anchor['frequency_hz'], nominal, actual, threshold, amplitude)
                        yield dict(window=window, coupling=strength, mismatch=mismatch, deadline_us=deadline,
                                   mode=mode, width_us=width, peak=peak, seed=seed + repeat + 1,
                                   left_gain=left, right_gain=right, scenario=scenario, noise_rms=NOISE * factor,
                                   **scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT)
    parser.add_argument('--challenge', type=Path, default=OUTPUT.parent / 'deadline_challenge_20261213')
    args = parser.parse_args()
    source = args.challenge / 'robustness.csv.gz'
    anchors = json.loads((args.study / 'manifest.json').read_text())['anchors']
    candidates = list(selected(source))
    rows = list(trials(anchors, candidates))
    if not rows:
        raise ValueError('no qualifying passive candidates')
    baseline = [row for row in rows if row['noise_rms'] == NOISE]
    summary = dict(candidates=candidates, trials=len(baseline), screens=[], noise_challenge=[],
                   hashes={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in
                           (Path(__file__), source, args.study / 'manifest.json',
                            Path(__file__).with_name('cassette_deadline_challenge.py'))})
    for (mode, width), cases in group(baseline, ('mode', 'width_us')).items():
        designs = group(cases, ('window', 'coupling', 'mismatch', 'deadline_us'))
        passes = sum(all(row['passed'] for row in subset) for subset in designs.values())
        medians = {name: np.median([row[name] for row in cases]) for name in ('intensity', 'stored', 'two')}
        summary['screens'].append(dict(mode=mode, width_us=width, robust=passes,
                                       passes=sum(row['passed'] for row in cases), medians=medians))
    noise = [row for row in rows if row['mode'] == 'bounded' and row['width_us'] == 400]
    for (rms,), cases in group(noise, ('noise_rms',)).items():
        designs = group(cases, ('window', 'coupling', 'mismatch', 'deadline_us'))
        summary['noise_challenge'].append(dict(noise_rms=rms, cases=len(cases),
                                              median=np.median([row['intensity'] for row in cases]),
                                              passes=sum(row['passed'] for row in cases),
                                              robust=sum(all(row['passed'] for row in subset)
                                                         for subset in designs.values())))
    write_table(args.challenge / 'bursts.csv.gz', baseline)
    write_table(args.challenge / 'noise.csv.gz', noise)
    (args.challenge / 'bursts.json').write_text(json.dumps(summary, indent=2, default=native, allow_nan=False) + '\n')
    print(json.dumps(summary, indent=2, default=native))


if __name__ == '__main__':
    main()