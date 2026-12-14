"""R25: offline candidate rejection proxy on the frozen November small-SIFT split."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_study import OUTPUT as SIMILARITY
from analysis.cassette_tracking_study import OUTPUT, PROTOCOL
from analysis.vector_lookup_baseline import evaluate_neighbors, load_sift_small, workload_protocol
from simulations.cassette_preflight import ROOT, native


SIFT = ROOT / 'data/raw/vector_lookup/siftsmall.tar.gz'
SIFT_HASH = 'b8f1e59b20319ac44279d5251706909dd3a5b8ca5ce2a11ddb1e73902252770e'
NOVEMBER = ROOT / 'data/results/vector_lookup/sift_small_20261123/protocol.json'
SIZES = (10, 25, 50, 100, 250, 500, 1000, 2000, 5000, 10000)
BLOCKS = (1, 8, 32)
SEEDS = (20261123, 20261124, 20261125)
METHODS = ('hamming', 'folded', 'ternary', 'near_vote', 'confusion')
WEIGHT = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1).sum(axis=1).astype(np.uint8)


def error_model(path):
    """Marginal sensitivity only. Collapse 2, 3 and 4 into the same reject indicator."""
    counts = np.zeros((5, 5), int)
    with gzip.open(path, 'rt', newline='') as stream:
        for row in csv.DictReader(stream):
            if row['arm'] == 'alternating_equal' and row['gap_us'] == '0' and row['readout'] == '3bit':
                counts += np.array([[int(row[f'd{actual}_as{guess}']) for guess in range(5)] for actual in range(5)])
    if not np.all(counts.sum(axis=1)):
        raise ValueError('incomplete R21 confusion data')
    three = np.column_stack([counts[:, :2], counts[:, 2:].sum(axis=1)])
    return three / three.sum(axis=1, keepdims=True)


def fingerprints(base, queries, seed):
    random = np.random.default_rng(seed)
    center = base.mean(axis=0, dtype=np.float64)
    planes = random.standard_normal((base.shape[1], 8 * max(BLOCKS)))
    return tuple(np.packbits((vectors - center) @ planes >= 0, axis=1) for vectors in (base, queries))


def prefix_scores(base, queries, seed, confusion, held_out=False):
    """Evaluate nested block counts on exactly the same projection bits and error draws."""
    database, inputs = fingerprints(base, queries, seed)
    random = np.random.default_rng(seed + (3000 if held_out else 1000))
    totals = {name: np.zeros((len(queries), len(base)), np.uint16) for name in METHODS}
    cumulative = confusion.cumsum(axis=1)
    for index in range(max(BLOCKS)):
        bits = WEIGHT[inputs[:, index, None] ^ database[None, :, index]]
        folded = np.minimum(bits, 8 - bits)
        draw = random.random(bits.shape)
        totals['hamming'] += bits
        totals['folded'] += folded
        totals['near_vote'] += folded > 1
        totals['ternary'] += np.minimum(2, folded)
        totals['confusion'] += (draw >= cumulative[folded, 0]).astype(np.uint8) + (draw >= cumulative[folded, 1])
        if index + 1 in BLOCKS:
            for name, score in totals.items():
                yield index + 1, name, score


def order_candidates(scores, seed):
    """Break equal scores with a seeded ID permutation independent of all distances."""
    order = np.random.default_rng(seed + 2000).permutation(scores.shape[1])
    return order[np.argsort(scores[:, order], axis=1, kind='stable')]


def rerank(base, queries, candidates, count, top=10):
    winners = []
    for query, order in zip(queries, candidates):
        retained = order[:count]
        squared = np.sum((base[retained] - query) ** 2, axis=1)
        winners.append(retained[np.lexsort((retained, squared))[:top]])
    return np.stack(winners)


def select_budgets(validation_scores):
    choices = {}
    for blocks in BLOCKS:
        for method in METHODS:
            for count in SIZES:
                if min(validation_scores[blocks, method, count, seed] for seed in SEEDS) >= .95:
                    choices[blocks, method] = count
                    break
            else:
                raise ValueError('full scan failed to recover ground truth')
    return choices


def sweep(data, protocol, confusion):
    base, queries, truth = data['base'], data['queries'], data['groundtruth'][:, :10]
    validation = np.array(protocol['validation_query_ids'])
    held = np.array(protocol['test_query_ids'])
    validation_scores = {}
    for seed in SEEDS:
        for blocks, method, scores in prefix_scores(base, queries[validation], seed, confusion):
            order = order_candidates(scores, seed)
            for count in SIZES:
                predicted = rerank(base, queries[validation], order, count)
                score = evaluate_neighbors(base, queries[validation], truth[validation], predicted)
                validation_scores[blocks, method, count, seed] = score['mean']
    choices = select_budgets(validation_scores)
    records, per_query = [], []
    for seed in SEEDS:
        for blocks, method, scores in prefix_scores(base, queries[held], seed, confusion, held_out=True):
            count = choices[blocks, method]
            order = order_candidates(scores, seed)
            predicted = rerank(base, queries[held], order, count)
            result = evaluate_neighbors(base, queries[held], truth[held], predicted)
            boundary = np.take_along_axis(scores, order[:, count - 1:count], axis=1)
            ties = np.sum(scores == boundary, axis=1)
            labels = dict(seed=seed, blocks=blocks, method=method, shortlist=count)
            records.append(dict(**labels, recall=result['mean'], rejection=1 - count / len(base),
                                tie_aware=result['distance_tie_aware_recall'], cutoff_ties=np.median(ties),
                                lower=result['query_bootstrap_95'][0], upper=result['query_bootstrap_95'][1],
                                block_scores=blocks * len(base), exact_components=count * base.shape[1],
                                passed=result['mean'] >= .95 and count <= len(base) * .1))
            for index, recall, tied in zip(held, result['per_query'], ties):
                per_query.append(dict(**labels, query_id=index, recall=recall, cutoff_ties=tied))
    return records, per_query, validation_scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_lookup_20261213')
    output = parser.parse_args().output
    protocol = json.loads(NOVEMBER.read_text())
    if hashlib.sha256(SIFT.read_bytes()).hexdigest() != SIFT_HASH or protocol != workload_protocol():
        raise ValueError('November dataset or protocol differs')
    data = load_sift_small(SIFT)
    source = SIMILARITY / 'cases.csv.gz'
    confusion = error_model(source)
    records, queries, validation = sweep(data, protocol, confusion)
    paths = [Path(__file__), PROTOCOL, SIFT, NOVEMBER, source, Path(__file__).with_name('vector_lookup_baseline.py')]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'summary.csv', records)
    write_table(output / 'queries.csv', queries)
    write_table(output / 'validation.csv', [dict(blocks=blocks, method=method, count=count, seed=seed, recall=value)
                for (blocks, method, count, seed), value in validation.items()])
    (output / 'manifest.json').write_text(json.dumps(dict(hashes=hashes, protocol=protocol, seeds=SEEDS,
                                                        confusion=confusion.tolist()), default=native,
                                                    indent=2, allow_nan=False) + '\n')
    for blocks in BLOCKS:
        for method in METHODS:
            group = [row for row in records if row['blocks'] == blocks and row['method'] == method]
            print(blocks, method, group[0]['shortlist'], [round(100 * row['recall'], 2) for row in group])


if __name__ == '__main__':
    main()