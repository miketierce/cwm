"""Post-hoc checks for R19-R21. Neither echo shape nor isolation is a board spec."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_archive import READ_US, WIDTH_US
from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_study import OUTPUT
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_challenge import signal
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import WARMUP
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_similarity import BASE_US, BLOCK, PERIOD_US, SEED, WORD, decode, distance, frames, score, taps
from simulations.coupled_cassette import NULL_DIRECTORY, TERM_DIRECTORY, _offline_module, run_entries


def late_measurements(template, config):
    """Check only full pulse differences with both Hann apertures inside the old raw record."""
    entry = next(item for item in run_entries(ROOT, TERM_DIRECTORY) if item['run_id'] == 'F2_20261029_221306')
    scorer = _offline_module(ROOT / NULL_DIRECTORY / 'score_null.py', 'similarity_null_scorer')
    sample_rate = entry['settings']['sample_rate_hz']
    times = np.arange(entry['settings']['n_ring']) / sample_rate
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        keep = (meta['target'] == config['window']) & (meta['cond'] == 'grounded') & (meta['kind'] == 'down')
        keep &= (meta['status'] == 'ok') & (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
        edges = meta['edge_s'][keep]

        def channel(key):
            counts = raw['ring_' + key][keep]
            return counts.astype(float) * (256 if counts.dtype == np.int8 else 1) * float(raw['mv_per_count_' + key])

        rx, tx = channel('A'), channel('B')
    if len(edges) != template['test_n']:
        raise ValueError('capture selection changed')
    rows = []
    for index, edge in enumerate(edges):
        frequency = template['frequency']
        limit = int((edge - scorer.PRE_END_S) * sample_rate)
        phase = np.angle(scorer.rc.demod(tx[index, :limit], frequency, sample_rate))
        envelope = scorer.sr.envelope(rx[index], frequency, sample_rate) * np.exp(-1j * phase)
        original = np.interp(edge + scorer.T_GRID, times, envelope)
        np.testing.assert_allclose(original, template['test_captures'][index, :, 0], atol=1e-8)
        held = dict(template, test=template['test_captures'][index])
        for slot, weight in enumerate(config['command']):
            age = BASE_US + READ_US + slot * PERIOD_US
            sample_times = edge + np.array([age, age + WIDTH_US]) * 1e-6
            if sample_times[1] + scorer.sr.ENV_WIN_S / 2 > times[-1]:
                continue
            measured = -np.diff(np.interp(sample_times, times, envelope))[0] * weight
            for scale in (1., 1.5):
                forecast = taps(held, config['command'], config['poles'][0], 0, scale)[0, 1, slot]
                rows.append(dict(capture=index, slot_from_end=slot, age_us=age, tail_scale=scale,
                                 derived_mv=abs(measured), model_mv=abs(forecast),
                                 phase_error_deg=np.angle(measured * forecast.conjugate(), deg=True),
                                 error_mv=abs(measured - forecast), measured_re=measured.real,
                                 measured_im=measured.imag))
    return rows


def predictor(nominal):
    """Minimize old activity after subtracting a scaled previous complex reading."""
    return np.vdot(nominal[:-1], nominal[1:]) / np.vdot(nominal[:-1], nominal[:-1])


def route_pair(first, second, traffic, mixing, alternate_code):
    """Two distinguishable lanes; reciprocal post-channel pickup with bounded mixing norm."""
    relative = (-1.) ** np.arange(len(traffic.inputs))
    if alternate_code:
        left = np.ones(len(relative)) / np.sqrt(2)
        right = relative / np.sqrt(2)
    else:
        left = (relative > 0).astype(float)
        right = 1. - left
    size = len(traffic.other_noise)
    left_field = signal(first, traffic.inputs * left[:, None], size)
    right_field = signal(second, traffic.inputs * right[:, None], size)
    left_rx = (left_field + mixing * right_field) / (1 + mixing) + traffic.noise[0]
    right_rx = (right_field + mixing * left_field) / (1 + mixing) + traffic.other_noise
    return left[WARMUP:] * left_rx + right[WARMUP:] * right_rx


def dual_pilots(traffic):
    """Use two adjacent pilot words per 136 unknowns, one per lane/phase."""
    cycles = len(traffic.pilots) // 2
    if len(traffic.pilots) != 2 * cycles:
        raise ValueError('expected paired pilot blocks')
    order = np.column_stack([traffic.pilots.reshape(cycles, 2), traffic.unknown.reshape(cycles, -1)])
    samples = np.concatenate([np.arange(WARMUP), WARMUP + order.ravel()])
    addresses = np.arange(len(traffic.other_noise)).reshape(cycles, -1)
    return type(traffic)(traffic.inputs[samples], traffic.signs, addresses[:, :2].ravel(),
                         addresses[:, 2:].ravel(), traffic.noise, traffic.other_noise)


def ratio(field, traffic):
    pilot = abs(field[traffic.pilots]) ** 2
    reference = np.tile(pilot.reshape(-1, 2), (1, BLOCK)).ravel()
    return abs(field[traffic.unknown]) ** 2 / np.maximum(1e-20, reference)


def challenge_fields(first, second, traffic, nominal, coefficient):
    size = len(traffic.other_noise)
    wave = signal(first, traffic.inputs, size) + traffic.noise[0]
    warm = np.sum(traffic.inputs[WARMUP - 1::-1] * first[:WARMUP]) + traffic.other_noise[0]
    previous = np.r_[warm, wave[:-1]]
    outputs = dict(single=wave, predictor=wave - coefficient * previous)
    phase = (-1.) ** np.arange(len(traffic.inputs))
    outputs['single_code'] = (signal(first, traffic.inputs * phase[:, None], size) + traffic.noise[0]) * phase[WARMUP:]
    ideal = traffic.inputs[WARMUP:] @ WORD * abs(nominal[0] @ WORD) / len(WORD)
    outputs['accumulator'] = ideal + traffic.noise[0]
    for fraction in (0., .05, .2):
        for encoded in (True, False):
            name = 'coded' if encoded else 'routed'
            outputs[f'{name}_{int(fraction * 100)}'] = route_pair(first, second, traffic, fraction, encoded)
    return outputs


def analog_flags(level, offset=0.):
    """The two actual input transitions of the primary three-bit decision, without an ADC."""
    return np.where(level >= 1.25 * 4.5 / 7 + offset, 0,
                    np.where(level >= 1.25 * 2.5 / 7 + offset, 1, 2))


def replace_supported(path, index, samples):
    result = path.copy()
    for row in samples:
        if row['capture'] == index and row['tail_scale'] == 1.:
            result[1, row['slot_from_end']] = complex(row['measured_re'], row['measured_im'])
    return result


def trials(template, config, late):
    command = config['command']
    poles = config['poles']
    nominal = taps(dict(template, test=template['train']), command, poles[0], 0, 1.)[0]
    coefficient = predictor(nominal)
    streams = [dual_pilots(frames(template['frequency'], template['test_noise'], SEED + 100 + repeat,
                                 blocks=512, uniform=True)) for repeat in range(3)]
    captures = template['test_captures']
    available = sorted({row['capture'] for row in late})
    for variant, indices in [('modeled', list(range(len(captures)))), ('partial_raw', available)]:
        for position, index in enumerate(indices):
            partner = indices[(position + 1) % len(indices)]
            conditions = ('captured', 'drift') if variant == 'modeled' else ('captured',)
            for condition, scale in product(conditions, (1., 1.5)):
                first = taps(perturbed(template, captures[index], condition, poles), command, poles[0], 0, scale)[0]
                second = taps(dict(template, test=captures[partner]), command, poles[0], 0, 2.5 - scale)[0]
                if variant == 'partial_raw':
                    first = replace_supported(first, index, late)
                    second = replace_supported(second, partner, late)
                second = second * (1.05 * np.exp(1j * np.deg2rad(5)))
                for repeat, stream in enumerate(streams):
                    truth = distance(stream.signs)
                    fields = challenge_fields(first, second, stream, nominal, coefficient)
                    for name, field in fields.items():
                        level = ratio(field, stream)
                        exact = analog_flags(level)
                        np.testing.assert_array_equal(exact, np.minimum(2, decode(level, bits=3)))
                        decisions = {'original': decode(level), 'analog': exact,
                                     'minus': analog_flags(level, -.02), 'plus': analog_flags(level, .02)}
                        for readout, result in decisions.items():
                            yield dict(variant=variant, capture=index, partner=partner, condition=condition,
                                       scale=scale, seed=SEED + 100 + repeat, arm=name, readout=readout,
                                       **score(truth, result))


def summarize(rows):
    groups = {}
    for row in rows:
        key = row['variant'], row['arm'], row['readout']
        groups.setdefault(key, []).append(row)
    for (variant, arm, readout), cases in groups.items():
        yield dict(variant=variant, arm=arm, readout=readout, cases=len(cases),
                   exact=sum(row['exact_ok'] for row in cases), near=sum(row['near_ok'] for row in cases),
                   three=sum(row['three_ok'] for row in cases),
                   both=sum(row['near_ok'] and row['exact_ok'] for row in cases),
                   worst_near_recall=min(min(row['near0'], row['near1']) for row in cases),
                   worst_precision=min(row['near_precision'] for row in cases),
                   worst_fp=max(row['near_worst_fp'] for row in cases),
                   min_false=min(row['near_false'] for row in cases), max_false=max(row['near_false'] for row in cases),
                   max_misses=max(row['near_misses'] for row in cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'similarity_challenge_20261213')
    output = parser.parse_args().output
    templates, hashes = grounded_templates(ROOT)
    config = design(templates)[0]
    template = templates[config['window']]
    late = late_measurements(template, config)
    rows = list(trials(template, config, late))
    summary = list(summarize(rows))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'late.csv', late)
    write_table(output / 'summary.csv', summary)
    with gzip.open(output / 'cases.csv.gz', 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    for path in (Path(__file__), ROOT / 'simulations/cassette_similarity.py'):
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    nominal = taps(dict(template, test=template['train']), config['command'], config['poles'][0], 0, 1.)[0]
    coefficient = predictor(nominal)
    metadata = dict(hashes=hashes, seed=SEED + 100, cases=len(rows), coefficient=[coefficient.real, coefficient.imag],
                    thresholds=[1.25 * 4.5 / 7, 1.25 * 2.5 / 7], supported=len(late) // 2)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, allow_nan=False, default=native) + '\n')
    print('variant arm readout | exact, near, both, ternary / cases, min near recall, min precision')
    for row in summary:
        if row['readout'] in ('analog', 'original'):
            print(row['variant'], row['arm'], row['readout'], row['exact'], row['near'], row['both'], row['three'],
                  '/', row['cases'], round(row['worst_near_recall'], 4), round(row['worst_precision'], 4))


if __name__ == '__main__':
    main()