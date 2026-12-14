"""Post-hoc comparison of transmit echo nulling and a hypothetical RX-side pilot."""

from __future__ import annotations

import argparse
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_archive import load_archive
from analysis.cassette_history_study import write_table
from analysis.cassette_history_tail import GUARDS, TAIL_SCALES, estimate, extended
from analysis.cassette_word_study import OUTPUT
from simulations.cassette_history import REPEATS, SEED, project
from simulations.cassette_preflight import ROOT, native, select
from simulations.cassette_relational import phasor_noise
from simulations.cassette_word import WORD, detector, errors, patterns, sequence


def suppress_echo(training):
    """Zero the next-frame coefficient at each launch; equalize the current frame."""
    echo = training[1]
    nulls = np.column_stack([-echo[:, 1], echo[:, 0]]) / np.linalg.norm(echo, axis=1)[:, None]
    available = np.sum(training[0] * nulls, axis=1)
    if np.min(abs(available)) < 1e-9:
        raise ValueError('no usable transmit direction after echo rejection')
    return nulls * (WORD * np.min(abs(available)) / available)[:, None]


def signal(taps, inputs, size):
    field = np.zeros(size, complex)
    for previous, row in enumerate(taps):
        field += inputs[len(inputs) - size - previous:len(inputs) - previous] @ row
    return field


def pilot_trial(training, testing, weights, template, seed):
    """The pilot estimates receiver gain, not word energy or symbol amplitudes."""
    truth, labels = sequence(seed)
    random = np.random.default_rng(seed + 100)
    amplitude = random.uniform(.9, 1.1, truth.shape)
    phase = random.normal(size=truth.shape) * 2 * np.pi * template['frequency'] * .5e-6
    inputs = truth * amplitude * np.exp(1j * phase)
    quiet = phasor_noise(random, len(labels), template['noise'])
    taps = project(testing, weights, error=True)
    nominal = project(training, weights)
    _, threshold, _ = detector(nominal[0])
    field = signal(taps, inputs, len(labels))
    common_noise = random.standard_normal(len(labels))
    for gain, uncertainty in product((.92, 1., 1.08), (None, 0., .01, .03)):
        estimate = 1. if uncertainty is None else gain * (1 + uncertainty * common_noise)
        accepted = abs(gain * field + quiet) ** 2 >= threshold * estimate ** 2
        score = errors(accepted, labels, truth[-len(labels):])
        passed = (score['sensitivity'] >= .95 and score['flip'] <= .01 and score['permutation'] <= .01
                  and score['rest'] <= .01 and score['worst_slot'] <= .05)
        yield dict(seed=seed, gain=gain, pilot_rms='off' if uncertainty is None else uncertainty,
                   threshold_mv2=threshold, effort=np.sum(abs(weights) ** 2),
                   echo_ratio=np.linalg.norm(taps[1]) / np.linalg.norm(taps[0]),
                   passed=passed, **score)


def sweep(template):
    rows = []
    poles, _ = estimate(template)
    for guard in GUARDS:
        _, nominal = extended(template, 250, 7, poles, guard, 1.)
        table = patterns(nominal['train'][0])
        table['suppress'] = suppress_echo(nominal['train'])
        for scale in TAIL_SCALES:
            period, paths = extended(template, 250, 7, poles, guard, scale)
            for name, repeat in product(('both', 'second', 'suppress'), range(REPEATS)):
                cases = pilot_trial(nominal['train'], paths['test'], table[name], template, SEED + 300000 + repeat)
                rows.extend(dict(guard_us=guard, frame_us=period, tail_scale=scale, probe=name, **entry)
                            for entry in cases)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'word_challenge_20261213')
    output = parser.parse_args().output
    templates, _, _ = load_archive(ROOT)
    rows = sweep(templates['90615'])
    report = []
    for name, guard, pilot in product(('both', 'second', 'suppress'), GUARDS, ('off', 0., .01, .03)):
        cases = select(rows, probe=name, guard_us=guard, pilot_rms=pilot)
        report.append(dict(probe=name, guard_us=guard, pilot_rms=pilot, trials=len(cases),
                           passes=sum(bool(row['passed']) for row in cases),
                           min_sensitivity=min(row['sensitivity'] for row in cases),
                           max_flip=max(row['flip'] for row in cases),
                           min_precision=min(row['precision'] for row in cases),
                           max_echo_ratio=max(row['echo_ratio'] for row in cases)))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'pilot.csv', rows)
    (output / 'summary.json').write_text(json.dumps(report, default=native, allow_nan=False, indent=2) + '\n')
    for row in report:
        if row['pilot_rms'] in ('off', .01):
            print(row['probe'], row['guard_us'], row['pilot_rms'], row['passes'],
                  *[f'{row[key]:.4f}' for key in ('min_sensitivity', 'max_flip', 'min_precision', 'max_echo_ratio')])


if __name__ == '__main__':
    main()