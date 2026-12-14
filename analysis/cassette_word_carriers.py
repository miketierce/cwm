"""Separate-session, single-TX carrier check. Different bands were not recorded together."""

from __future__ import annotations

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np
from scipy.linalg import hadamard

from analysis.cassette_history_study import write_table
from analysis.cassette_history_tail import estimate, extended
from analysis.cassette_word_study import OUTPUT
from simulations.cassette_history import REPEATS, SEED, WARMUP, coefficients
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_relational import phasor_noise
from simulations.cassette_word import WORD, errors, sequence, vocabulary
from simulations.coupled_cassette import NULL_DIRECTORY, TERM_DIRECTORY, _offline_module, load_evidence, run_entries


def grounded_templates(root: Path):
    windows = [mode['window'] for mode in load_evidence(root)['termination']['gates']]
    scorer = _offline_module(root / NULL_DIRECTORY / 'score_null.py', 'word_carrier_reference')
    times = np.rint(scorer.T_GRID * 1e6).astype(int)
    results = {window: dict(times=times) for window in windows}
    hashes = {}
    entries = sorted(run_entries(root, TERM_DIRECTORY), key=lambda entry: entry['run_id'])
    if [entry['run_id'] for entry in entries] != ['F2_20261029_215522', 'F2_20261029_221306']:
        raise ValueError('expected the two chronological termination runs')
    for run, (entry, split) in enumerate(zip(entries, ('train', 'test'))):
        for key in ('raw', 'meta'):
            path = entry[key + '_file']
            hashes[path] = hashlib.sha256((root / path).read_bytes()).hexdigest()
            if hashes[path] != entry[key + '_sha256']:
                raise ValueError('historical capture hash mismatch: ' + path)
        with np.load(root / entry['raw_file'], allow_pickle=False) as raw, \
                np.load(root / entry['meta_file'], allow_pickle=False) as record:
            def counts(name):
                values = raw[name]
                return values.astype(np.int32) * (256 if values.dtype == np.int8 else 1)

            rx = counts('ring_A') * float(raw['mv_per_count_A'])
            wire = counts('ring_B')
            scale = float(raw['mv_per_count_B'])
            quiet = counts('quiet_A') * float(raw['mv_per_count_A'])
            meta = {name: record[name] for name in ('cond', 'kind', 'target', 'f_act', 'clipA', 'clipB',
                                                    'ovf', 'quiet_ovf')}
        settings = entry['settings']
        if settings['duty_permille'] != 100 or np.any(meta['quiet_ovf']):
            raise ValueError('unexpected historical range or overflow')
        fs = settings['sample_rate_hz']
        trigger = round(settings['trigger_mV'] / settings['range_mV'] * 32767)
        clean = (meta['kind'] == 'down') & (meta['cond'] == 'grounded')
        clean &= (meta['clipA'] == 0) & (meta['clipB'] == 0) & (meta['ovf'] == 0)
        for window in windows:
            template = results[window]
            rows = np.flatnonzero(clean & (meta['target'] == window))
            frequency = float(meta['f_act'][rows[0]])
            if not np.all(meta['f_act'][rows] == frequency) or (run and frequency != template['frequency']):
                raise ValueError('carrier changed between captures')
            measurements = []
            for index in rows:
                status, stop = scorer.rc.classify_down(wire[index], trigger, fs, frequency)
                if status != 'ok':
                    continue
                if stop + scorer.T_GRID[-1] + .5 * scorer.sr.ENV_WIN_S >= rx.shape[1] / fs:
                    raise ValueError('insufficient measurement support')
                _, tap, response = scorer.capture_metrics(dict(a_mv=rx[index], b_mv=wire[index] * scale,
                                                               edge_s=stop), fs, frequency)
                if abs(tap) < 1:
                    raise ValueError('missing clock reference')
                measurements.append(response * np.exp(-1j * np.angle(tap)))
            if len(measurements) < 5:
                raise ValueError('insufficient grounded traces: ' + window)
            template['frequency'] = frequency
            template[split] = np.mean(measurements, axis=0)[:, None]
            template[split + '_captures'] = np.asarray(measurements)[:, :, None]
            template[split + '_n'] = len(measurements)
            template[split + '_noise'] = scorer.sr.noise_sigma(quiet, frequency, fs)
    return results, hashes


def quantized(commands, frequency):
    """Approximate steady 126 MHz PIO fundamental. Excludes the extended first pulse."""
    ticks = round(126e6 / frequency)
    settings = np.arange(10, 101)
    high = ((ticks - 6) * settings + 500) // 1000 + 3
    magnitude = np.sin(np.pi * high / ticks) / np.sin(np.pi * high[-1] / ticks)
    available = np.flatnonzero(magnitude <= np.max(abs(commands)) + 1e-12)
    nearest = available[np.argmin(abs(abs(commands)[:, None] - magnitude[available]), axis=1)]
    center = np.pi * (high[nearest] - high[-1]) / ticks
    phase = np.rint((-np.angle(commands) - center) * ticks / (2 * np.pi))
    return magnitude[nearest] * np.exp(-1j * (2 * np.pi * phase / ticks + center))


def design(templates):
    configs = []
    for key, template in templates.items():
        response = coefficients(template, 250, 7)[3]['train'][0, :, 0]
        strength = np.min(abs(response))
        ideal = WORD * strength / response
        single = quantized(ideal, template['frequency'])
        split = quantized(ideal / 2, template['frequency'])
        poles, diagnostic = estimate(template)
        configs.append(dict(window=key, train_snr=strength / template['train_noise'],
                            command=single, split=split, poles=poles, diagnostic=diagnostic,
                            max_quantization_error=np.max(abs(ideal - single)),
                            min_requested_abs=np.min(abs(ideal))))
    return sorted(configs, key=lambda item: item['train_snr'], reverse=True)


def calibrated_bank(templates, configs, guard, scale):
    """Four virtual bands. Halve each complex command, then enforce a joint norm cap."""
    reference, actual = [], []
    for config in configs:
        template = templates[config['window']]
        _, response = extended(template, 250, 7, config['poles'], guard, scale)
        reference.append(response['train'][0, :, 0])
        actual.append(response['test'][:, :, 0])
    reference = np.array(reference)
    actual = np.array(actual)
    single = np.stack([config['command'] for config in configs])
    split = np.stack([config['split'] for config in configs])
    overshoot = np.max(np.linalg.norm(split, axis=0))
    if overshoot > 1. + 1e-10:
        raise ValueError('quantized carrier bank exceeds the joint drive budget')
    patterns = np.tile(hadamard(4), (1, 2))
    return reference, actual, single, split, patterns


def response_packet(inputs, actual, weights, noise):
    amplitude = np.zeros_like(noise)
    for previous in range(actual.shape[1]):
        packet = inputs[:, WARMUP - previous:inputs.shape[1] - previous]
        amplitude += np.einsum('bij,bj->bi', packet, actual[:, previous] * weights)
    return amplitude


def readouts(reference, actual, single, split, patterns, inputs, noise, gain, pilot):
    words, labels = vocabulary()
    for name, weights in [('single', single), ('vote', split), ('reference', patterns * split)]:
        cal = abs((reference * weights) @ words.T) ** 2
        full = np.sum(abs(reference * weights), axis=1)[:, None] ** 2
        field = response_packet(inputs, actual, weights, noise)
        observed = abs(gain * field + noise) ** 2
        if name == 'single':
            for index in range(4):
                yield str(index), cal[index], observed[index], np.sum(abs(weights[index]) ** 2)
                if index == 0:
                    yield 'single_pilot', cal[index], observed[index] / pilot ** 2, np.sum(abs(weights[index]) ** 2)
        elif name == 'vote':
            yield name, np.mean(cal / full, axis=0), np.mean(observed / full, axis=0), np.sum(abs(weights) ** 2)
        else:
            yield name, contrast(cal / full), contrast(observed / full), np.sum(abs(weights) ** 2)


def contrast(intensities):
    return intensities[0] / np.maximum(intensities.sum(axis=0), 1e-18)


def run_cases(templates, configs):
    keys = [item['window'] for item in configs]
    frequencies = np.array([templates[key]['frequency'] for key in keys])
    rms = np.array([templates[key]['test_noise'] for key in keys])
    _, groups = vocabulary()
    for gap, scale in product((0, 2500, 5000), (1., 1.5)):
        bank = calibrated_bank(templates, configs, gap, scale)
        for repeat in range(REPEATS):
            seed = SEED + 400000 + repeat
            truth, labels = sequence(seed)
            random = np.random.default_rng(seed + 700)
            gains = random.uniform(.9, 1.1, truth.shape)
            offsets = random.standard_normal(truth.shape) * .5e-6
            inputs = truth * gains * np.exp(2j * np.pi * frequencies[:, None, None] * offsets)
            noise = phasor_noise(random, (len(keys), len(labels)), rms[:, None])
            relative = 1 + random.normal(scale=.01, size=len(labels))
            for gain in (.92, 1., 1.08):
                for mode, ideal, observed, effort in readouts(*bank, inputs, noise, gain, relative * gain):
                    positive = ideal[groups == 'target'].min()
                    negative = ideal[groups != 'target'].max()
                    threshold = (positive + negative) / 2
                    score = errors(observed >= threshold, labels, truth[WARMUP:])
                    good = (score['sensitivity'] >= .95 and score['worst_slot'] <= .05
                            and max(score['flip'], score['permutation'], score['rest']) <= .01)
                    yield dict(arm=keys[int(mode)] if mode.isdigit() else mode, gap_us=gap, tail_scale=scale,
                               seed=seed, gain=gain, effort=effort, threshold=threshold,
                               ideal_margin=positive - negative, passed=good, **score)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'word_carriers_20261213')
    output = parser.parse_args().output
    templates, hashes = grounded_templates(ROOT)
    configs = design(templates)
    rows = list(run_cases(templates, configs))
    summary = []
    for name, gap in product(sorted({row['arm'] for row in rows}), (0, 2500, 5000)):
        subset = [row for row in rows if row['arm'] == name and row['gap_us'] == gap]
        summary.append(dict(arm=name, gap_us=gap, passes=sum(int(row['passed']) for row in subset),
                            nominal_passes=sum(int(row['passed']) for row in subset if row['gain'] == 1.),
                            min_sensitivity=min(row['sensitivity'] for row in subset),
                            max_flip=max(row['flip'] for row in subset), min_precision=min(row['precision'] for row in subset),
                            margin=subset[0]['ideal_margin'], effort=subset[0]['effort']))
    hashes[str(Path(__file__).relative_to(ROOT))] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    metadata = dict(hashes=hashes, ranking=[item['window'] for item in configs],
                    signals={key: {name: value for name, value in template.items() if not isinstance(value, np.ndarray)}
                             for key, template in templates.items()},
                    settings=[{name: value for name, value in item.items() if not isinstance(value, np.ndarray)}
                              for item in configs])
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'scores.csv', rows)
    write_table(output / 'summary.csv', summary)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, default=native, allow_nan=False) + '\n')
    print('Training rank by weakest calibrated chip / noise:', metadata['ranking'])
    for row in summary:
        print(row['arm'], row['gap_us'], row['passes'], row['nominal_passes'],
              *[f'{row[key]:.4f}' for key in ('min_sensitivity', 'max_flip', 'min_precision', 'margin', 'effort')])


if __name__ == '__main__':
    main()