"""R19-R21: score the frozen code, projection and detector grid without hardware."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from analysis.cassette_history_study import write_table
from analysis.cassette_history_tail import TAIL_SCALES
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import REPEATS, sign_table
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_similarity import (
    BASE_US, BLOCK, GAPS, OFFSETS, SEED, THRESHOLDS, decode, distance, experiment,
    frames, noise_factor, projection_weights, score,
)


OUTPUT = ROOT / 'data/results/coupled_cassette/similarity_20261213'
PROTOCOL = ROOT / 'docs/CASSETTE_SIMILARITY_PROTOCOL.md'
BLOCKS = 256
PRECISION = (2, 3, 4, 6, 8)
FLAGS = ('exact_ok', 'near_ok', 'three_ok', 'five_ok')
NULLS = ('absent', 'newest', 'incoherent')


def count_control():
    """Best balanced binary decision from the number of positive signs alone."""
    signs = sign_table(8)
    counts = (signs == 1).sum(axis=1)
    labels = distance(signs)
    result = {}
    for name, bound in (('exact', 0), ('near', 1)):
        positives = labels <= bound
        high = np.bincount(counts[positives], minlength=9) / positives.sum()
        low = np.bincount(counts[~positives], minlength=9) / (~positives).sum()
        result[name] = dict(ba=.5 * np.maximum(high, low).sum(), accepted_counts=np.flatnonzero(high > low).tolist())
    return result


def compression(arm):
    if arm in ('single', 'accumulator', 'alternating_equal', 'alternating_mismatch', 'three_taps'):
        for bits in PRECISION:
            yield f'{bits}bit', bits, 0.
        for offset in (-.02, .02):
            yield f'offset{offset:+.2f}', None, offset


def evaluate(template, config, weights, traffic, gap, scale):
    readings, echoes = experiment(template, config, traffic, gap, scale, weights)
    truth = distance(traffic.signs)
    baseline = {name: score(truth, decode(level)) for name, level in readings.items()}
    controls = all(abs(baseline[name][metric] - .5) <= .05 for name in NULLS
                   for metric in ('exact_ba', 'near_ba'))
    for name, level in readings.items():
        extra = max(OFFSETS) if name in ('single_slow', 'three_taps') else 0
        interval = BASE_US + gap + extra
        echo = echoes.get(name, dict(old_mv=None, suppression_db=None, prompt_db=None))
        echo_ok = None if name not in echoes else echo['suppression_db'] >= 6 and abs(echo['prompt_db']) <= 1
        for readout, bits, offset in [('ideal', None, 0.), *compression(name)]:
            measures = baseline[name] if readout == 'ideal' else score(truth, decode(level, bits, offset))
            yield dict(arm=name, readout=readout, period_us=interval,
                       unknown_hz=1e6 / interval * BLOCK / (BLOCK + 1), controls=controls,
                       echo_ok=echo_ok, **echo, **measures)


def grid(template, config, weights):
    seeds = range(SEED, SEED + REPEATS)
    streams = [frames(template['frequency'], template['test_noise'], seed, BLOCKS) for seed in seeds]
    for index, trace in enumerate(template['test_captures']):
        print('Later response', index + 1, 'of', template['test_n'], flush=True)
        for condition, scale, gap in product(('captured', 'drift'), TAIL_SCALES, GAPS):
            plant = perturbed(template, trace, condition, config['poles'])
            for seed, stream in zip(seeds, streams):
                for case in evaluate(plant, config, weights, stream, gap, scale):
                    yield dict(capture=index, condition=condition, tail_scale=scale, seed=seed, gap_us=gap, **case)


def aggregate(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row['gap_us'], row['arm'], row['readout']].append(row)
    output = []
    for (gap, arm, readout), cases in groups.items():
        controls = sum(int(row['controls']) for row in cases)
        stats = {flag: sum(int(row[flag] and row['controls']) for row in cases) for flag in FLAGS}
        echo = [row for row in cases if row['echo_ok'] is not None]
        projection = None
        if arm == 'three_taps' and readout == 'ideal':
            equal_time = groups[gap, 'single_slow', 'ideal']
            keys = ('capture', 'condition', 'tail_scale', 'seed')
            if [[row[key] for key in keys] for row in cases] != [[row[key] for key in keys] for row in equal_time]:
                raise ValueError('unpaired timing controls')
            projection = 100 * np.median([left['macro'] - right['macro'] for left, right in zip(cases, equal_time)])
        output.append(dict(gap_us=gap, arm=arm, readout=readout, cases=len(cases), controls=controls,
                           **stats, macro_median=np.median([row['macro'] for row in cases]),
                           projection_gain_pp=projection,
                           min_near_recall=min(min(row['near0'], row['near1']) for row in cases),
                           min_near_precision=min(row['near_precision'] for row in cases),
                           max_near_fp=max(row['near_worst_fp'] for row in cases),
                           median_echo_db=np.median([row['suppression_db'] for row in echo]) if echo else None,
                           worst_echo_db=min((row['suppression_db'] for row in echo), default=None),
                           echo_ok=sum(bool(row['echo_ok']) for row in echo) if echo else None,
                           echo_and_near=sum(int(row['echo_ok'] and row['near_ok'] and row['controls'])
                                             for row in echo) if echo else None,
                           unknown_hz=cases[0]['unknown_hz']))
    return output


def run(output):
    templates, hashes = grounded_templates(ROOT)
    config = design(templates)[0]
    if config['window'] != 'F2:73500' or templates[config['window']]['test_n'] != 8:
        raise ValueError('archive differs from the selected history study')
    template = templates[config['window']]
    weights = projection_weights(template, config['command'], config['poles'][0])
    dependencies = [PROTOCOL, Path(__file__)]
    dependencies += [ROOT / 'analysis' / f'{name}.py' for name in ('cassette_history_archive', 'cassette_history_tail',
                     'cassette_word_carriers', 'cassette_word_challenge', 'cassette_word_replay')]
    dependencies += [ROOT / 'simulations' / f'{name}.py' for name in ('cassette_similarity', 'cassette_history',
                     'cassette_relational', 'cassette_word', 'coupled_cassette')]
    for path in dependencies:
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    metadata = dict(protocol=PROTOCOL.read_text(), hashes=hashes, seed=SEED, blocks=BLOCKS, block_size=BLOCK,
                    repeats=REPEATS, python=platform.python_version(), scipy=scipy.__version__, numpy=np.__version__,
                    window=config['window'], frequency_hz=template['frequency'], noise_mv=template['test_noise'],
                    test_captures=template['test_n'], tail_fit=config['diagnostic'],
                    projection_weights=weights.tolist(), offsets_us=OFFSETS,
                    noise_correlation=(noise_factor() @ noise_factor().T).tolist(), thresholds=THRESHOLDS.tolist(),
                    count_control=count_control(), squared_command=float(np.sum(abs(config['command']) ** 2)))
    output.mkdir(parents=True, exist_ok=False)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, default=native, allow_nan=False) + '\n')
    rows = list(grid(template, config, weights))
    with gzip.open(output / 'cases.csv.gz', 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    summary = aggregate(rows)
    write_table(output / 'summary.csv', summary)
    print(len(rows), 'rows; gap, arm, nulls, exact, near, ternary, five, macro, echo dB, joint echo+near')
    for row in summary:
        if row['readout'] == 'ideal':
            print(*[round(float(row[key]), 4) if key in ('macro_median', 'median_echo_db') and row[key] is not None
                    else row[key] for key in ('gap_us', 'arm', 'controls', *FLAGS, 'macro_median',
                                              'median_echo_db', 'echo_and_near')])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    run(parser.parse_args().output)