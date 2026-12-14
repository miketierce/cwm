"""Post-hoc transfer of overnight drift to the separate, modeled October 29 detector."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_challenge import analog_flags
from analysis.cassette_tracking_study import OUTPUT
from analysis.cassette_tracking_zoom import CALIBRATION, evaluate as evaluate_zoom, load_sweeps
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_challenge import signal
from simulations.cassette_history import WARMUP
from simulations.cassette_preflight import ROOT
from simulations.cassette_similarity import (
    BASE_US, PERIOD_US, READ_US, WIDTH_US, WORD, calibrated, distance, frames, taps,
)
from simulations.cassette_tracking import REJECT, SEED, evaluate


def trajectory(window):
    saved, sweeps, hashes = load_sweeps()
    settings, decisions = evaluate_zoom(saved, sweeps)
    calibration = settings[window]
    center = np.argmin(abs(sweeps[0][window][0] - calibration['calibration_hz']))
    values = np.array([cycle[window][1][center] for cycle in sweeps])
    relative = values / np.mean(values[:CALIBRATION])
    rows = []
    for entry in decisions:
        if entry['window'] != window or entry['method'] != 'two_probes':
            continue
        cycle = entry['cycle']
        fit = saved['fits'][window][str(cycle)]
        rows.append(dict(cycle=cycle, actual=relative[cycle - 1], previous=relative[cycle - 2],
                         df=fit['f0'] - calibration['calibration_hz'],
                         forecast=entry['prediction_hz'] - calibration['calibration_hz'],
                         decay_change=np.pi * (fit['f0'] / fit['Q'] - calibration['linewidth_hz'])))
    return rows, hashes


def wake(paths, item):
    """Hypothetical pole perturbation at each chip midpoint, including the old frames."""
    age_us = READ_US + WIDTH_US / 2 + PERIOD_US * np.arange(len(WORD))
    elapsed = age_us[None, :] + (BASE_US + 2500) * np.arange(len(paths))[:, None]
    pole = 2j * np.pi * item['df'] - item['decay_change']
    actual = paths * item['actual'] * np.exp(pole * elapsed * 1e-6)
    adjusted = actual * np.exp(-2j * np.pi * item['forecast'] * age_us * 1e-6)
    return actual, adjusted


def experiment(template, config, history):
    seed = SEED + 500
    stream = frames(template['frequency'], template['test_noise'], seed, blocks=128)
    truth = distance(stream.signs)
    size = len(stream.other_noise)
    command = config['command']
    nominal = taps(dict(template, test=template['train']), command, config['poles'][0], 2500, 1.)[0]
    accumulator = stream.inputs[WARMUP:] @ WORD * abs(nominal[0] @ WORD) / len(WORD)
    verification = analog_flags(calibrated(abs(accumulator + stream.other_noise) ** 2, stream))
    for index, capture in enumerate(template['test_captures']):
        held = dict(template, test=capture)
        for scale in (1., 1.5):
            paths = taps(held, command, config['poles'][0], 2500, scale)[0]
            pilots = abs(signal(paths, stream.inputs, size)[stream.pilots] + stream.noise[0, stream.pilots]) ** 2
            initial = np.repeat(pilots, len(truth) // len(pilots))
            for item in history:
                actual, adjusted = wake(paths, item)
                previous = abs(item['previous']) ** 2
                current = abs(item['actual']) ** 2
                raw = abs(signal(actual, stream.inputs, size) + stream.noise[0]) ** 2
                trimmed = abs(signal(adjusted, stream.inputs, size) + stream.noise[0]) ** 2
                first = raw[stream.unknown] / initial
                corrected = trimmed[stream.unknown] / initial
                alert = abs(abs(item['actual'] / item['previous']) - 1) > .03
                choices = dict(frozen=first, phase_only=corrected, previous_gain=first / previous,
                               previous_both=corrected / previous, refreshed=corrected / current,
                               word=calibrated(raw, stream), word_phase=calibrated(trimmed, stream),
                               watch=corrected / previous)
                for name, level in choices.items():
                    suspect = name == 'watch' and alert
                    verify = (level >= REJECT) | suspect
                    prediction = np.where(verify, verification, 2)
                    stats = evaluate(truth, prediction, verify, ~verify)
                    first_pass = evaluate(truth, analog_flags(level))
                    yield dict(cycle=item['cycle'], capture=index, tail=scale, policy=name,
                               alert=alert, direct=first_pass['joint'], final=stats['joint'],
                               forwarded=stats['forwarded'], lost=stats['lost_exact'] + stats['lost_one'],
                               survival=stats['min_survival'], misses=stats['near_misses'],
                               false=stats['near_false'], early_misses=first_pass['near_misses'],
                               early_false=first_pass['near_false'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_watch_20261213')
    output = parser.parse_args().output
    templates, source = grounded_templates(ROOT)
    config = design(templates)[0]
    history, hashes = trajectory(config['window'])
    rows = list(experiment(templates[config['window']], config, history))
    summary = []
    for name in dict.fromkeys(row['policy'] for row in rows):
        cases = [row for row in rows if row['policy'] == name]
        summary.append(dict(policy=name, cases=len(cases), direct=sum(row['direct'] for row in cases),
                            final=sum(row['final'] for row in cases), mean_load=np.mean([row['forwarded'] for row in cases]),
                            worst_load=max(row['forwarded'] for row in cases),
                            min_survival=min(row['survival'] for row in cases),
                            worst_lost=max(row['lost'] for row in cases),
                            worst_misses=max(row['misses'] for row in cases)))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'cases.csv', rows)
    write_table(output / 'summary.csv', summary)
    source.update(hashes)
    source[str(Path(__file__).relative_to(ROOT))] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    write_table(output / 'sources.csv', [dict(path=key, sha256=value) for key, value in source.items()])
    print('Policy | cases, direct, final, mean load, worst load, min survival, worst lost, worst misses')
    for entry in summary:
        print(entry['policy'], *(round(number, 5) for number in list(entry.values())[1:]))
    print('Alerts:', sorted({row['cycle'] for row in rows if row['alert']}))


if __name__ == '__main__':
    main()