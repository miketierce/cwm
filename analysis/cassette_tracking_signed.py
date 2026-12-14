"""Post-hoc differential phase readout for a signed, not polarity-folded, score."""

from __future__ import annotations

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_tracking_lookup import (
    NOVEMBER, SEEDS, SIFT, SIFT_HASH, SIZES, WEIGHT, fingerprints, order_candidates, rerank,
)
from analysis.cassette_tracking_study import OUTPUT
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_challenge import signal
from analysis.cassette_word_replay import perturbed
from analysis.vector_lookup_baseline import evaluate_neighbors, load_sift_small
from simulations.cassette_history import REPEATS, WARMUP
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_similarity import BLOCK, WORD, frames, taps
from simulations.cassette_tracking import SEED


def balanced(field, pilot, offset=0., imbalance=0.):
    """Difference at two complementary power detectors, scaled by the held pilot power."""
    reference = pilot * np.exp(1j * np.deg2rad(offset))
    positive = (1 + imbalance) * abs(field + reference) ** 2
    negative = (1 - imbalance) * abs(field - reference) ** 2
    return (positive - negative) / (4 * abs(pilot) ** 2)


def ternary(value):
    return (value < .125).astype(int) + (value < -.125)


def assess(truth, value):
    scalar = np.clip(np.rint(4 * (1 - value)), 0, 8).astype(int)
    classes = ternary(value)
    exact = np.bincount(9 * truth + scalar, minlength=81).reshape(9, 9)
    coarse = np.bincount(3 * truth + classes, minlength=27).reshape(9, 3)
    correct = np.arange(9)
    tie = truth == 4
    orientation = np.mean((value[~tie] > 0) == (truth[~tie] < 4))
    recall = exact.diagonal() / exact.sum(axis=1)
    three = coarse[correct, ternary(1 - correct / 4)] / coarse.sum(axis=1)
    return dict(non_tie_sign=orientation, tie_error=np.mean(classes[tie] != 1),
                macro_nine=np.mean(recall), macro_three=np.mean(three),
                weakest_three=min(three), sign_ok=bool(orientation >= .99),
                distance_ok=bool(np.mean(recall) >= .95)), exact, coarse


def measurements(template, config):
    streams = [frames(template['frequency'], template['test_noise'], SEED + 200 + repeat, blocks=128)
               for repeat in range(REPEATS)]
    command = config['command']
    poles = config['poles']
    nominal = taps(dict(template, test=template['train']), command, poles[0], 2500, 1.)[0]
    amplitude = abs(nominal[0] @ WORD)
    rows, counts = [], {}
    for index, capture in enumerate(template['test_captures']):
        for condition, scale in product(('captured', 'drift'), (1., 1.5)):
            path = taps(perturbed(template, capture, condition, poles), command, poles[0], 2500, scale)[0]
            for repeat, stream in enumerate(streams):
                truth = ((len(WORD) - stream.signs @ WORD) / 2).astype(int)
                field = signal(path, stream.inputs, len(stream.other_noise)) + stream.noise[0]
                electronic = stream.inputs[WARMUP:] @ WORD * amplitude / len(WORD) + stream.noise[0]
                for name, output, phase, error in (('bridge', field, 0., 0.), ('offset', field, 5., .02),
                                                   ('electronic', electronic, 0., 0.)):
                    reference = np.repeat(output[stream.pilots], BLOCK)
                    value = balanced(output[stream.unknown], reference, phase, error)
                    if name != 'offset':
                        np.testing.assert_allclose(value, (output[stream.unknown] / reference).real, atol=1e-12)
                    metrics, exact, three = assess(truth, value)
                    rows.append(dict(arm=name, capture=index, condition=condition, scale=scale,
                                     seed=SEED + 200 + repeat, **metrics))
                    for key, matrix in [(name + '_nine', exact), (name + '_three', three)]:
                        counts[key] = counts.get(key, 0) + matrix
    return rows, {name: matrix / matrix.sum(axis=1, keepdims=True) for name, matrix in counts.items()}


def hash_scores(base, queries, seed, confusion, held):
    """The same random number couples ideal/stressed counterfactuals, never train and test."""
    keys, inputs = fingerprints(base, queries, seed)
    random = np.random.default_rng(seed + (4000 if held else 5000))
    cumulative = {name: table.cumsum(axis=1) for name, table in confusion.items()}
    totals = {name: np.zeros((len(queries), len(base)), np.uint16) for name in cumulative}
    for index in range(32):
        bits = WEIGHT[inputs[:, index, None] ^ keys[None, :, index]]
        draw = random.random(bits.shape)
        for name, model in cumulative.items():
            for actual in range(9):
                where = bits == actual
                totals[name][where] += np.searchsorted(model[actual, :-1], draw[where]).astype(np.uint16)
        if index + 1 in (8, 32):
            for name, total in totals.items():
                yield index + 1, name, total


def compare_lookup(data, protocol, confusion):
    base, queries, truth = data['base'], data['queries'], data['groundtruth'][:, :10]
    validation, results, selected = [], [], {}
    for held in (False, True):
        ids = np.asarray(protocol['test_query_ids' if held else 'validation_query_ids'])
        for seed in SEEDS:
            for blocks, name, scores in hash_scores(base, queries[ids], seed, confusion, held):
                ordered = order_candidates(scores, seed)
                choices = [selected[blocks, name]] if held else SIZES
                for count in choices:
                    predicted = rerank(base, queries[ids], ordered, count)
                    accuracy = evaluate_neighbors(base, queries[ids], truth[ids], predicted)
                    record = dict(blocks=blocks, arm=name, count=count, seed=seed, recall=accuracy['mean'],
                                  tie_aware=accuracy['distance_tie_aware_recall'])
                    if held:
                        results.append(record)
                    else:
                        validation.append(record)
        if not held:
            for blocks, name in product((8, 32), confusion):
                for count in SIZES:
                    values = [row['recall'] for row in validation if row['blocks'] == blocks and row['arm'] == name
                              and row['count'] == count]
                    if len(values) == len(SEEDS) and min(values) >= .95:
                        selected[blocks, name] = count
                        break
    return validation, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_signed_20261213')
    output = parser.parse_args().output
    if hashlib.sha256(SIFT.read_bytes()).hexdigest() != SIFT_HASH:
        raise ValueError('archive differs from frozen lookup data')
    templates, hashes = grounded_templates(ROOT)
    config = design(templates)[0]
    scores, confusion = measurements(templates[config['window']], config)
    lookup = {name: table for name, table in confusion.items() if not name.startswith('electronic')}
    lookup['perfect_three'] = np.eye(3)[ternary(1 - np.arange(9) / 4)]
    validation, results = compare_lookup(load_sift_small(SIFT), json.loads(NOVEMBER.read_text()), lookup)
    paths = (Path(__file__), ROOT / 'docs/CASSETTE_SIGNED_FOLLOWUP.md', NOVEMBER, SIFT,
             Path(__file__).with_name('cassette_tracking_lookup.py'))
    for path in paths:
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'scores.csv', scores)
    write_table(output / 'validation.csv', validation)
    write_table(output / 'lookup.csv', results)
    metadata = dict(hashes=hashes, seed=SEED + 200, confusion={name: table.tolist() for name, table in confusion.items()})
    (output / 'manifest.json').write_text(json.dumps(metadata, default=native, allow_nan=False, indent=2) + '\n')
    for name in ('bridge', 'offset', 'electronic'):
        group = [row for row in scores if row['arm'] == name]
        print(name, 'sign passes', sum(row['sign_ok'] for row in group), 'nine passes',
              sum(row['distance_ok'] for row in group), 'worst sign, tie error, macro9, macro3',
              min(row['non_tie_sign'] for row in group), max(row['tie_error'] for row in group),
              min(row['macro_nine'] for row in group), min(row['macro_three'] for row in group))
    for blocks, name in product((8, 32), lookup):
        group = [row for row in results if row['blocks'] == blocks and row['arm'] == name]
        print(blocks, name, group[0]['count'], [round(row['recall'], 4) for row in group])


if __name__ == '__main__':
    main()