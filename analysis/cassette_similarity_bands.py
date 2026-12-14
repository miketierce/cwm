"""Post-hoc alternating-frequency test. Off-band observations are not measured burst taps."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_history_archive import READ_US, WIDTH_US
from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_challenge import analog_flags, dual_pilots
from analysis.cassette_similarity_study import OUTPUT
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import WARMUP
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_similarity import (
    BASE_US, BLOCK, PERIOD_US, SEED, WORD, distance, frames, rms, score, taps,
)
from simulations.coupled_cassette import NULL_DIRECTORY, TERM_DIRECTORY, _offline_module, run_entries


def relative_release(scorer, rx, tx, stop, source, receiver, sample_rate):
    """Reference an RX-band envelope to source phase at the actual stop, not block start."""
    end = int((stop - scorer.PRE_END_S) * sample_rate)
    reference = scorer.rc.demod(tx[:end], source, sample_rate)
    phase = np.angle(reference) + 2 * np.pi * (source - receiver) * stop
    times = np.arange(len(rx)) / sample_rate
    measured = scorer.sr.envelope(rx, receiver, sample_rate) * np.exp(-1j * phase)
    return np.interp(stop + scorer.T_GRID, times, measured)


def off_band(templates, configs):
    """Check each original in-band estimate, and measure the alternate band and quiet level."""
    entry = next(item for item in run_entries(ROOT, TERM_DIRECTORY) if item['run_id'] == 'F2_20261029_221306')
    scorer = _offline_module(ROOT / NULL_DIRECTORY / 'score_null.py', 'similarity_band_reference')
    sample_rate = entry['settings']['sample_rate_hz']
    responses, observations = {}, []
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        def channel(key):
            counts = raw['ring_' + key]
            return counts.astype(float) * (256 if counts.dtype == np.int8 else 1) * float(raw['mv_per_count_' + key])

        rx, tx = channel('A'), channel('B')
        good = (meta['status'] == 'ok') & (meta['kind'] == 'down') & (meta['cond'] == 'grounded')
        good &= (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
        for side, config in enumerate(configs):
            source = templates[config['window']]
            receiver = templates[configs[1 - side]['window']]
            cross = []
            for index, row in enumerate(np.flatnonzero(good & (meta['target'] == config['window']))):
                parameters = (scorer, rx[row], tx[row], meta['edge_s'][row], source['frequency'])
                in_band = relative_release(*parameters, source['frequency'], sample_rate)
                np.testing.assert_allclose(in_band, source['test_captures'][index, :, 0], atol=1e-8)
                other = relative_release(*parameters, receiver['frequency'], sample_rate)
                cross.append(other)
                observations.append(dict(source_hz=source['frequency'], receiver_hz=receiver['frequency'],
                                         capture=index, same_mv=rms(in_band), other_mv=rms(other),
                                         quiet_mv=receiver['test_noise'], other_over_quiet=rms(other) / receiver['test_noise']))
            responses[side] = np.array(cross)
    return responses, observations


def off_taps(source, receiver, command, receiver_pole, trace, scale, period):
    """Clock-continuous burst at another carrier. Past frames only, extrapolated after 2.5 ms."""
    difference = 2j * np.pi * (source['frequency'] - receiver['frequency']) * 1e-6
    ages = READ_US + PERIOD_US * np.arange(len(WORD)) + period * np.arange(1, WARMUP + 1)[:, None]
    if ages.min() <= source['times'][-1]:
        raise ValueError('expected previous-frame ages beyond the original scorer grid')
    pole = receiver_pole.real / scale + 1j * receiver_pole.imag
    late = trace[-1] * np.exp((ages - source['times'][-1]) * pole)
    end = WIDTH_US + PERIOD_US * np.arange(len(WORD))[::-1]
    relative = np.exp(difference * end) * (1 - np.exp((pole - difference) * WIDTH_US))
    return late * relative * command


def separate(streams, profiles, configs, cross, templates, condition, scale, gap):
    """One drive and a receiver tuned to the current carrier. Keep the previous occurrences."""
    period = BASE_US + gap
    sources = [templates[cfg['window']] for cfg in configs]
    size = len(streams[0].other_noise)
    for side, item in enumerate(profiles):
        config = configs[side]
        response = sources[side]['test_captures'][item]
        template = perturbed(sources[side], response, condition, config['poles'])
        source, receiver = sources[side], sources[1 - side]
        other_pole = configs[1 - side]['poles'][0]
        units = taps(template, config['command'], config['poles'][0], gap, scale)[0]
        leak = off_taps(source, receiver, config['command'], other_pole, cross[side][item], scale, period)
        difference = 2j * np.pi * (source['frequency'] - receiver['frequency']) * 1e-6
        clock = np.exp(difference * period * np.arange(-WARMUP, size))
        inside, outside = np.zeros((2, size // 2), complex)
        for age in range(WARMUP + 1):
            start = WARMUP + side - age + age % 2 * (1 - 2 * side)
            symbols = streams[side].inputs[start:start + size:2]
            if age % 2 == 0:
                inside += symbols @ units[age]
            else:
                outside += (symbols @ leak[age - 1]) * clock[start:start + size:2]
        yield inside, outside


def band_scores(templates, configs, cross, blocks=256):
    for repeat in range(3):
        seed = SEED + 500 + repeat
        streams = [dual_pilots(frames(templates[config['window']]['frequency'],
                                     templates[config['window']]['test_noise'], seed, blocks, uniform=True))
                   for config in configs]
        np.testing.assert_array_equal(streams[0].signs, streams[1].signs)
        truth = distance(streams[0].signs)
        for condition, scale, gap in product(('captured', 'drift'), (1., 1.5), (0, 1000)):
            cache = {}
            for index in range(max(len(cross[0]), len(cross[1]))):
                pair = (index % len(cross[0]), index % len(cross[1]))
                for side, fields in enumerate(separate(streams, pair, configs, cross, templates, condition, scale, gap)):
                    cache[side, pair[side]] = fields
            for left, right in product(range(len(cross[0])), range(len(cross[1]))):
                for factor in (0., 1., 3.):
                    for side, profile in enumerate((left, right)):
                        own = cache[side, profile][0]
                        pickup = cache[1 - side, (right, left)[side]][1] * factor
                        field = own + pickup + streams[side].noise[0, side::2]
                        level = abs(field.reshape(-1, BLOCK + 1)) ** 2
                        normal = (level[:, 1:] / np.maximum(level[:, :1], 1e-20)).ravel()
                        labels = truth[side::2]
                        detected = analog_flags(normal)
                        stats = score(labels, detected)
                        yield dict(seed=seed, condition=condition, tail_scale=scale, gap_us=gap,
                                   left=left, right=right, factor=factor, band=configs[side]['window'],
                                   pickup_mv=rms(pickup), rx_mv=rms(own),
                                   **{name: stats[name] for name in ('exact_ok', 'near_ok', 'three_ok',
                                      'near0', 'near1', 'near_precision', 'near_worst_fp', 'near_false', 'near_misses')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'similarity_bands_20261213')
    output = parser.parse_args().output
    templates, hashes = grounded_templates(ROOT)
    configs = design(templates)[:2]
    cross, measured = off_band(templates, configs)
    scores = list(band_scores(templates, configs, cross))
    summary = []
    for gap, factor in product((0, 1000), (0., 1., 3.)):
        subset = [row for row in scores if row['gap_us'] == gap and row['factor'] == factor]
        pairs = list(zip(subset[::2], subset[1::2]))
        summary.append(dict(gap_us=gap, factor=factor, cases=len(pairs),
                            first_near=sum(left['near_ok'] for left, _ in pairs),
                            second_near=sum(right['near_ok'] for _, right in pairs),
                            joint_near=sum(left['near_ok'] and right['near_ok'] for left, right in pairs),
                            joint_exact=sum(left['exact_ok'] and right['exact_ok'] for left, right in pairs),
                            joint_three=sum(left['three_ok'] and right['three_ok'] for left, right in pairs),
                            median_pickup_mv=np.median([row['pickup_mv'] for row in subset])))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'observations.csv', measured)
    write_table(output / 'summary.csv', summary)
    with gzip.open(output / 'cases.csv.gz', 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(scores[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(scores)
    for path in (Path(__file__), Path(__file__).with_name('cassette_similarity_challenge.py'),
                 ROOT / 'simulations/cassette_similarity.py'):
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    metadata = dict(hashes=hashes, seed=SEED + 500, blocks=256, cases=len(scores))
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, default=native) + '\n')
    for row in summary:
        print(row)


if __name__ == '__main__':
    main()