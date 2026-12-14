"""Post-hoc R23: can a non-overlapping second reading avoid the input buffer?"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_challenge import analog_flags
from analysis.cassette_tracking_study import OUTPUT, traffic_set
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_challenge import signal
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import WARMUP, sign_table
from simulations.cassette_preflight import ROOT, native, select
from simulations.cassette_similarity import BASE_US, BLOCK, LEVELS, WORD, calibrated, distance, taps
from simulations.cassette_tracking import ACCEPT, REJECT, evaluate
from simulations.coupled_cassette import NULL_DIRECTORY, TERM_DIRECTORY, _offline_module, run_entries


OFFSET_US = 450


def extend_window(template, window):
    """Use the original demodulator and an additional 250 us of raw scope coverage."""
    scorer = _offline_module(ROOT / NULL_DIRECTORY / 'score_null.py', 'tracking_second_reference')
    entries = sorted(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    times = np.arange(300, 2751, 10)
    result = dict(template, times=times)
    for entry, split in zip(entries, ('train', 'test')):
        fs = entry['settings']['sample_rate_hz']
        with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
                np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
            keep = (meta['target'] == window) & (meta['kind'] == 'down') & (meta['cond'] == 'grounded')
            keep &= (meta['status'] == 'ok') & (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
            edges = meta['edge_s'][keep]

            def channel(key):
                counts = raw['ring_' + key][keep]
                return counts.astype(float) * (256 if counts.dtype == np.int8 else 1) * float(raw['mv_per_count_' + key])

            rx, tx = channel('A'), channel('B')
        signals = []
        clock = np.arange(rx.shape[1]) / fs
        for index, stop in enumerate(edges):
            if stop + times[-1] * 1e-6 + .5 * scorer.sr.ENV_WIN_S > clock[-1]:
                raise ValueError('unsupported late aperture')
            cut = int((stop - scorer.PRE_END_S) * fs)
            reference = scorer.rc.demod(tx[index, :cut], template['frequency'], fs)
            envelope = scorer.sr.envelope(rx[index], template['frequency'], fs)
            samples = np.interp(stop + times * 1e-6, clock, envelope) * np.exp(-1j * np.angle(reference))
            signals.append(samples)
        traces = np.array(signals)[:, :, None]
        np.testing.assert_allclose(traces[:, :len(template['times'])], template[split + '_captures'], atol=1e-8)
        result[split + '_captures'] = traces
        result[split] = traces.mean(axis=0)
    return result


def combination(nominal):
    words = sign_table(8)
    training = abs((words @ nominal.T) / (nominal @ WORD)) ** 2
    return np.linalg.lstsq(training, LEVELS[distance(words)], rcond=None)[0]


def conditional(first, second, weights):
    request = (first >= REJECT) & (first < ACCEPT)
    result = analog_flags(first)
    result[request] = analog_flags(weights[0] * first[request] + weights[1] * second[request])
    return result, request


def sweep(template, config):
    observations = []
    command, poles = config['command'], config['poles']
    streams = list(traffic_set(template, True))
    nominal = taps(dict(template, test=template['train']), command, poles[0], 0, 1., (0, OFFSET_US))[:, 0]
    weights = combination(nominal)
    for interval in (BASE_US + OFFSET_US, 5000):
        idle = interval - BASE_US - OFFSET_US
        for index, trace in enumerate(template['test_captures']):
            for condition in ('captured', 'drift'):
                plant = perturbed(template, trace, condition, poles)
                for scale in (1., 1.5):
                    early, late = taps(plant, command, poles[0], idle, scale, (0, OFFSET_US))
                    for seed, traffic, _ in streams:
                        size = len(traffic.inputs) - WARMUP
                        first = calibrated(abs(signal(early, traffic.inputs, size) + traffic.noise[0]) ** 2, traffic)
                        second = calibrated(abs(signal(late, traffic.inputs, size) + traffic.other_noise) ** 2, traffic)
                        truth = distance(traffic.signs)
                        for policy, mix in [('early', [1., 0.]), ('late', [0., 1.]), ('mean', [.5, .5]),
                                            ('trained', weights)]:
                            decision, request = conditional(first, second, mix)
                            if policy == 'early':
                                np.testing.assert_array_equal(decision, analog_flags(first))
                            stats = evaluate(truth, decision)
                            observations.append(dict(interval_us=interval, seed=seed, capture=index,
                                                     condition=condition, scale=scale, policy=policy,
                                                     extra_readings=0 if policy == 'early' else request.sum() + len(traffic.pilots),
                                                     additional_fraction=0. if policy == 'early' else
                                                     (request.mean() + 1 / BLOCK), **stats))
    return weights, observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_echo_20261213')
    output = parser.parse_args().output
    templates, hashes = grounded_templates(ROOT)
    config = design(templates)[0]
    template = extend_window(templates[config['window']], config['window'])
    weights, rows = sweep(template, config)
    hashes[str(Path(__file__).relative_to(ROOT))] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    metadata = dict(window=config['window'], weights=weights.tolist(), offset_us=OFFSET_US, hashes=hashes)
    summary = []
    for interval in (BASE_US + OFFSET_US, 5000):
        for policy in ('early', 'late', 'mean', 'trained'):
            subset = select(rows, interval_us=interval, policy=policy)
            summary.append(dict(period_us=interval, policy=policy, cases=len(subset),
                                joint=sum(row['joint'] for row in subset),
                                misses=sum(row['near_misses'] for row in subset),
                                false=sum(row['near_false'] for row in subset),
                                extra_fraction=np.median([row['additional_fraction'] for row in subset])))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'cases.csv', rows)
    write_table(output / 'summary.csv', summary)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, default=native, allow_nan=False) + '\n')
    print('Training-only weights:', weights)
    for record in summary:
        print(record)


if __name__ == '__main__':
    main()