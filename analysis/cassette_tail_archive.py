"""R32. Post-hoc single-path reuse: freeze the R30 pole cycle counts on Plate D's actual drives.

No observed triple bursts. Infer current phasors from an earlier mean release,
then each later grounded release and each separate turn-on. One clock-referenced
quadrature, fixed and quarter-turn schedules, one bit between frames. Calibrate
the bright axis and the midpoint of bright and dark amplitudes on earlier stops
only. Keep a 4:1 nominal power screen. Use the last four cycles, fresh 4096
triple streams (20264414-16), R28 drive scatter and later four-cycle quiet RMS.
Compare absent old frames, 1x and 1.5x old decay. Keep the 99% balanced, 95%
per triple, 5 points from chance for erased and independent-bit controls.
"""

from __future__ import annotations

import argparse
import csv
from itertools import product
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

from analysis.cassette_history_tail import estimate
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_release_study import triple
from analysis.cassette_tail_study import measure
from analysis.cassette_word_carriers import grounded_templates
from simulations.cassette_gate import HISTORY, SYMBOLS
from simulations.cassette_relational import phasor_noise
from simulations.coupled_cassette import TERM_DIRECTORY, run_entries


SEEDS = (20264414, 20264415, 20264416)


def fit(samples, times, frequency):
    angle = 2 * np.pi * frequency * times
    design = np.column_stack((np.cos(angle), -np.sin(angle), np.ones(len(angle))))
    real, imaginary, _ = np.linalg.lstsq(design, samples, rcond=None)[0]
    return real + 1j * imaginary


def four_cycles(samples, times, frequency, end):
    start = end - 4 / frequency
    if start < 0 or end > times[-1]:
        raise ValueError('requested operand outside recorded support')
    window = slice(*np.searchsorted(times, (start, end)))
    return fit(samples[window], times[window], frequency)


def infer(received, drive, times, frequency, edge, rising, frame, probe, wait):
    steady = times >= edge + .00035 if rising else times < edge - .00005
    reference = fit(drive[steady], times[steady], frequency)
    if abs(reference) < 1:
        raise ValueError('missing phase reference')

    def response(cycles):
        end = edge + cycles / frequency
        return four_cycles(received, times, frequency, end) * np.exp(-1j * np.angle(reference))

    final, gap, short = response(frame), response(wait + probe), response(probe)
    if rising:
        return np.array([final - gap, short, 0j])
    previous = response(-np.ceil(frequency * .00005))
    return np.array([gap - final, previous - short, final])


def extract(entry, programs, templates):
    rate = entry['settings']['sample_rate_hz']
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        def millivolts(key):
            values = raw[key]
            factor = 256 if values.dtype == np.int8 else 1
            return values.astype(float) * factor * float(raw['mv_per_count_' + key[-1]])

        received, drive, quiet = (millivolts(key) for key in ('ring_A', 'ring_B', 'quiet_A'))
        times = np.arange(received.shape[1]) / rate
        valid = (meta['status'] == 'ok') & (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
        if np.any(meta['quiet_ovf']):
            raise ValueError('quiet capture overflow')
        results = {}
        for key, timing in programs.items():
            frequency = templates[key]['frequency']
            active = valid & (meta['target'] == key)
            if not np.allclose(meta['f_act'][active], frequency, atol=.001, rtol=0):
                raise ValueError('different carrier across records')
            samples = np.stack([four_cycles(quiet.T, times, frequency, end)
                                for end in np.arange(4, times[-1] * frequency, 4) / frequency])
            results[key] = dict(quiet=float(np.sqrt(np.mean(abs(samples) ** 2))))
            for kind in ('down', 'up'):
                keep = active & (meta['kind'] == kind)
                if kind == 'down':
                    keep &= meta['cond'] == 'grounded'
                results[key][kind] = np.array([infer(received[index], drive[index], times, frequency,
                                                    meta['edge_s'][index], kind == 'up', **timing)
                                               for index in np.flatnonzero(keep)])
    return results


def archive(base):
    with (base / 'tail/timing.csv').open(newline='') as stream:
        programs = {row['window']: {name: int(row[name]) for name in ('frame', 'probe', 'wait')}
                    for row in csv.DictReader(stream) if row['layout'] == 'pole'}
    templates, hashes = grounded_templates(ROOT)
    entries = sorted(run_entries(ROOT, TERM_DIRECTORY), key=lambda entry: entry['run_id'])
    early, late = (extract(entry, programs, templates) for entry in entries)
    for key, template in templates.items():
        if len(early[key]['down']) != template['train_n'] or len(late[key]['down']) != template['test_n']:
            raise ValueError('release selection changed')
    return programs, templates, hashes, early, late


def extrapolate(current, boundary, timing, frequency, pole, lifetime):
    """Every current-frame coefficient is recorded; only older frames use the fitted pole."""
    result = np.zeros((HISTORY + 1, 2), complex)
    result[0] = current
    if lifetime:
        rate = (pole.real / lifetime + 1j * pole.imag) * 1e6 / frequency
        frame, probe, wait = (timing[name] for name in ('frame', 'probe', 'wait'))
        prior = boundary * np.exp(rate * frame * np.arange(HISTORY))
        result[1:, 0] = prior * (np.exp(rate * (probe + wait)) - np.exp(rate * frame))
        result[1:, 1] = prior * (1 - np.exp(rate * probe))
    return result


def clock_inputs(trial, frequency, noise_rms, rotate):
    random = np.random.default_rng(trial.seed + 800)
    count = HISTORY + 2 * SYMBOLS
    drive = random.uniform(.9, 1.1, (2, count)) * np.exp(
        1j * np.pi * frequency * 1e-6 * random.standard_normal((2, count)))
    drive[:, :HISTORY] *= trial.gate.signs[:, :HISTORY]
    drive[:, HISTORY::2] *= trial.gate.signs[:, HISTORY:]
    drive[0, HISTORY + 1::2] *= trial.signs
    rotation = (1j if rotate else 1.) ** (np.arange(count) % 4)
    noise = phasor_noise(random, count, noise_rms)
    return drive * rotation, rotation, noise


def calibration(mean):
    bright, dark = mean[0] + mean[1], mean[0] - mean[1]
    if abs(bright) < 2 * abs(dark) or not abs(bright):
        raise ValueError('training pulses do not clear the bright/dark screen')
    return np.exp(-1j * np.angle(bright)), (abs(bright) + abs(dark)) / 2


def execute(taps, stimuli, axis, threshold, replay=None, erased=False):
    """Each odd frame uses only the bit decided at the preceding even frame."""
    inputs, rotation, noise = stimuli
    first, second = inputs.copy()
    start = HISTORY + 1
    if erased:
        first[start::2] = 0.
    commands = second[start::2].copy()
    second[start::2] = 0. if replay is None else commands * np.where(replay, 1., -1.)
    trace = lfilter(taps[:, 0], [1.], first) + lfilter(taps[:, 1], [1.], second) + noise
    projected = np.pad((trace * axis * rotation.conj()).real, (0, len(taps)))
    if replay is None:
        offsets = (1j if rotation[1] == 1j else 1.) ** (-np.arange(len(taps)) % 4)
        kernel = taps[:, 1] * offsets
        pulses = axis * rotation[start::2].conj() * commands
        for index, pulse in enumerate(pulses):
            frame = start + 2 * index
            sign = 1 if abs(projected[frame - 1]) > threshold else -1
            projected[frame:frame + len(kernel)] += (sign * pulse * kernel).real
    bits = abs(projected[HISTORY:len(trace)]) > threshold
    return bits[::2], bits[1::2]


def replay_window(template, timing, early, late):
    frequency = template['frequency']
    pole = estimate(template)[0][0]
    average = early['down'].mean(axis=0)
    axis, threshold = calibration(average)
    stop = late['down'].mean(axis=0)
    rise = late['up'].mean(axis=0)
    trials = [triple({'frequency_hz': frequency}, seed) for seed in SEEDS]
    signals = {rotate: [clock_inputs(trial, frequency, late['quiet'], rotate) for trial in trials]
               for rotate in (False, True)}
    rows, coefficients = [], []
    for kind in ('down', 'up'):
        for capture, values in enumerate(late[kind]):
            boundary = values[2] if kind == 'down' else stop[2]
            coefficients.append(dict(edge=kind, capture=capture, first_re=values[0].real, first_im=values[0].imag,
                                     second_re=values[1].real, second_im=values[1].imag,
                                     tail_re=boundary.real, tail_im=boundary.imag))
            for lifetime, rotate in product((0., 1., 1.5), (False, True)):
                taps = extrapolate(values[:2], boundary, timing, frequency, pole, lifetime)
                scores = [execute(taps, inputs, axis, threshold) for inputs in signals[rotate]]
                for index, (action, decoded) in enumerate(scores):
                    trial = trials[index]
                    inputs = signals[rotate][index]
                    _, erased = execute(taps, inputs, axis, threshold, erased=True)
                    _, replayed = execute(taps, inputs, axis, threshold, replay=scores[(index + 1) % len(scores)][0])
                    null = max(abs(measure(trial, control)['balanced'] - .5) for control in (erased, replayed))
                    rows.append(dict(edge=kind, capture=capture, tail=lifetime, rotate=rotate, seed=trial.seed,
                                     first_errors=int((action != trial.gate.truth).sum()), null_deviation=null,
                                     **measure(trial, decoded)))
    diagnostics = dict(frequency=frequency, train=len(early['down']), stops=len(late['down']), starts=len(late['up']),
                       quiet_mv=late['quiet'], bright_mv=abs(average[0] + average[1]), dark_mv=abs(average[0] - average[1]),
                       threshold_mv=threshold, axis_deg=np.angle(axis, deg=True),
                       discrepancy=np.linalg.norm(stop[:2] - rise[:2]) / np.linalg.norm(rise[:2]),
                       pole_re=pole.real, pole_im=pole.imag, frame_us=1e6 * timing['frame'] / frequency)
    return diagnostics, coefficients, rows


def summarize(rows):
    for kind, lifetime, rotate in product(('down', 'up'), (0., 1., 1.5), (False, True)):
        group = [row for row in rows if (row['edge'], row['tail'], row['rotate']) == (kind, lifetime, rotate)]
        yield dict(edge=kind, tail=lifetime, rotate=rotate, cases=len(group),
                   passes=sum(row['passed'] and row['null_deviation'] <= .05 for row in group),
                   balanced=min(row['balanced'] for row in group), least=min(row['least'] for row in group),
                   max_first=max(row['first_errors'] for row in group), max_errors=max(row['errors'] for row in group),
                   null_deviation=max(row['null_deviation'] for row in group))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    programs, templates, hashes, early, late = archive(base)
    tables = {name + '.csv': [] for name in ('calibration', 'taps', 'cases', 'summary')}
    for key, timing in programs.items():
        diagnostics, coefficients, cases = replay_window(templates[key], timing, early[key], late[key])
        tables['calibration.csv'].append(dict(window=key, **diagnostics))
        for table, rows in [('taps', coefficients), ('cases', cases), ('summary', summarize(cases))]:
            tables[table + '.csv'].extend(dict(window=key, **row) for row in rows)
    paths = [Path(__file__), ROOT / 'analysis/cassette_history_tail.py', ROOT / 'analysis/cassette_word_carriers.py',
             ROOT / 'analysis/cassette_release_study.py', ROOT / 'analysis/cassette_tail_study.py',
             ROOT / 'simulations/cassette_gate.py', ROOT / 'simulations/coupled_cassette.py',
             ROOT / TERM_DIRECTORY / 'log.jsonl']
    save_run(base / 'archive', tables, paths, seeds=SEEDS, protocol=__doc__, captures=hashes,
             timing_sha256=file_hash(base / 'tail/timing.csv'))
    for key, rotate in product(programs, (False, True)):
        group = [row for row in tables['summary.csv'] if row['window'] == key and row['rotate'] == rotate]
        print(key, 'rotating' if rotate else 'fixed', 'stop then start, truncated/normal/long:',
              [(int(row['passes']), row['cases']) for row in group], 'worst',
              round(min(row['balanced'] for row in group), 5), round(min(row['least'] for row in group), 5),
              'control departure', round(max(row['null_deviation'] for row in group), 4))


if __name__ == '__main__':
    main()