"""R33. Post-hoc attribution test after the R32 miss at 116.45 kHz.

Use the original pulse lengths. Change only the earlier calibration: original,
projected midpoint, phase match, amplitude match, or both (attenuation only).
Freeze both corrections for the other carriers and adverse controls. Use new
operand seeds, both nonzero decay cases, both clock laws and the R32 gates.
For the failing band also test the rotating, long-tail combined recipe with
gain/phase corners, wrong older phasors and a doubled old field. No test fit.
"""

import argparse
from itertools import product
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_release_study import triple
from analysis.cassette_tail_archive import archive, calibration, clock_inputs, estimate, execute, extrapolate
from analysis.cassette_tail_study import measure
from simulations.cassette_gate import HISTORY


TARGET_BAND = 'F2:116500'
SEEDS = (20264514, 20264515, 20264516)
RECIPES = ('original', 'axis', 'phase', 'amplitude', 'both')


def program(train, recipe):
    first, second = train[:2]
    if recipe not in RECIPES or min(abs(first), abs(second)) == 0:
        raise ValueError('unknown recipe or unobservable operand')
    weights = np.ones(2, complex)
    if recipe in ('phase', 'both'):
        weights[1] = np.exp(1j * np.angle(first / second))
    if recipe in ('amplitude', 'both'):
        weights *= min(abs(train[:2])) / abs(train[:2])
    adjusted = weights * train[:2]
    axis, cutoff = calibration(adjusted)
    if recipe != 'original':
        projected = (axis * adjusted).real
        cutoff = (abs(projected.sum()) + abs(projected[0] - projected[1])) / 2
    return weights, axis, cutoff


def variations(stress):
    yield 'base', 1., 1.
    if stress:
        for gain, degrees in product((.92, 1.08), (-5, 5)):
            yield f'gain_{gain}_phase_{degrees}', gain * np.exp(1j * np.deg2rad(degrees)), 1.
        for name, multiplier in [('old_plus90', 1j), ('old_minus90', -1j), ('old_reverse', -1.), ('old_twice', 2.)]:
            yield name, 1., multiplier


def separate(taps, stimuli, latch, axis, threshold):
    """Remove the cross-term at the final decision, including the same recorded latch bits."""
    inputs, rotation, noise = stimuli
    driven = inputs.copy()
    driven[1, HISTORY + 1::2] *= np.where(latch, 1., -1.)
    power = np.zeros(len(noise))
    for index in (0, 1):
        field = lfilter(taps[:, index], [1.], driven[index]) + noise / 2
        power += (field * axis * rotation.conj()).real ** 2
    return power[HISTORY + 1::2] > threshold ** 2


def score(taps, stimuli, streams, axis, threshold):
    predictions = [execute(taps, signal, axis, threshold) for signal in stimuli]
    for index, (latch, output) in enumerate(predictions):
        trial = streams[index]
        signal = stimuli[index]
        _, erased = execute(taps, signal, axis, threshold, erased=True)
        _, replay = execute(taps, signal, axis, threshold, replay=predictions[(index + 1) % len(streams)][0])
        incoherent = separate(taps, signal, latch, axis, threshold)
        controls = [measure(trial, answer)['balanced'] for answer in (erased, replay, incoherent)]
        yield dict(seed=trial.seed, first_errors=int((latch != trial.gate.truth).sum()),
                   erased=controls[0], replay=controls[1], incoherent=controls[2],
                   null_deviation=max(abs(value - .5) for value in controls), **measure(trial, output))


def one_pole(timing, frequency, pole, reference, lifetime):
    """Equal weaker-tap amplitude, single exponential electronic delay comparator."""
    frame, probe, wait = (timing[name] for name in ('frame', 'probe', 'wait'))
    rate = pole * 1e6 / frequency
    first = np.exp(rate * (wait + probe)) - np.exp(rate * frame)
    second = 1 - np.exp(rate * probe)
    scale = min(abs(reference[:2])) / min(abs(first), abs(second))
    coefficients = scale * np.array([first, second, np.exp(rate * frame)])
    weights, axis, threshold = program(coefficients, 'both')
    taps = extrapolate(coefficients[:2], coefficients[2], timing, frequency, pole, lifetime)
    return weights * taps, axis, threshold


def sweep(base):
    programs, templates, hashes, early, late = archive(base)
    cases, settings, control = [], [], []
    for key, timing in programs.items():
        frequency = templates[key]['frequency']
        pole = estimate(templates[key])[0][0]
        train = early[key]['down'].mean(axis=0)
        recipes = RECIPES if key == TARGET_BAND else ('both',)
        streams = [triple({'frequency_hz': frequency}, seed) for seed in SEEDS]
        signals = {rotate: [clock_inputs(trial, frequency, late[key]['quiet'], rotate) for trial in streams]
                   for rotate in (False, True)}
        for recipe in recipes:
            weights, axis, threshold = program(train, recipe)
            settings.append(dict(window=key, recipe=recipe, first=abs(weights[0]), second=abs(weights[1]),
                                 correction_deg=np.angle(weights[1], deg=True), axis_deg=np.angle(axis, deg=True),
                                 cutoff_mv=threshold))
        for lifetime, rotate in product((1., 1.5), (False, True)):
            comparison, axis, threshold = one_pole(timing, frequency, pole, train, lifetime)
            for stats in score(comparison, signals[rotate], streams, axis, threshold):
                control.append(dict(window=key, tail=lifetime, rotate=rotate, **stats))
            for kind in ('down', 'up'):
                for capture, values in enumerate(late[key][kind]):
                    boundary = values[2] if kind == 'down' else late[key]['down'][:, 2].mean()
                    raw = extrapolate(values[:2], boundary, timing, frequency, pole, lifetime)
                    for recipe in recipes:
                        weights, axis, threshold = program(train, recipe)
                        stress = key == TARGET_BAND and rotate and lifetime == 1.5 and recipe == 'both'
                        for test, change, tail in variations(stress):
                            taps = change * weights * raw
                            taps[1:] *= tail
                            for stats in score(taps, signals[rotate], streams, axis, threshold):
                                cases.append(dict(window=key, recipe=recipe, test=test, rotate=rotate, tail=lifetime,
                                                  edge=kind, capture=capture, **stats))
    return cases, settings, control, hashes


def summarize(cases):
    groups = {}
    for row in cases:
        key = tuple(row[name] for name in ('window', 'recipe', 'test', 'rotate'))
        groups.setdefault(key, []).append(row)
    for (window, recipe, test, rotate), rows in groups.items():
        yield dict(window=window, recipe=recipe, test=test, rotate=rotate, cases=len(rows),
                   passes=sum(row['passed'] and row['null_deviation'] <= .05 for row in rows),
                   worst_balanced=min(row['balanced'] for row in rows), weakest=min(row['least'] for row in rows),
                   max_errors=max(row['errors'] for row in rows), max_null=max(row['null_deviation'] for row in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    cases, settings, control, hashes = sweep(base)
    summary = list(summarize(cases))
    paths = [Path(__file__), ROOT / 'analysis/cassette_tail_archive.py', ROOT / 'analysis/cassette_history_tail.py',
             ROOT / 'analysis/cassette_release_study.py', ROOT / 'analysis/cassette_word_carriers.py',
             ROOT / 'analysis/cassette_tail_study.py', ROOT / 'simulations/cassette_gate.py']
    save_run(base / 'balance', {'cases.csv': cases, 'settings.csv': settings, 'electronic.csv': control,
                                'summary.csv': summary}, paths, captures=hashes, protocol=__doc__, seeds=SEEDS,
             timing_sha256=file_hash(base / 'tail/timing.csv'))
    for row in summary:
        print(row['window'], row['recipe'], row['test'], row['rotate'], row['passes'], '/', row['cases'],
              round(row['worst_balanced'], 5), round(row['weakest'], 5), row['max_errors'])
    print('One-pole passes', sum(row['passed'] and row['null_deviation'] <= .05 for row in control), '/', len(control))


if __name__ == '__main__':
    main()