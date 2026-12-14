"""Post-hoc digital prefix screen. Count and time only actually scored survivors."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from threadpoolctl import threadpool_limits

from analysis.cassette_history_study import write_table
from analysis.cassette_tracking_lookup import NOVEMBER, SEEDS, SIFT, SIFT_HASH, WEIGHT
from analysis.cassette_tracking_study import OUTPUT
from analysis.vector_lookup_baseline import evaluate_neighbors, load_sift_small
from simulations.cassette_preflight import native


FIRST = (1000, 2000, 3500, 5000, 6500, 8000, 10000)
FINAL = 1000
PREFIX = 8


def build(base, seed):
    center = base.mean(axis=0, dtype=np.float64)
    planes = np.random.default_rng(seed).standard_normal((base.shape[1], 256))
    order = np.random.default_rng(seed + 2000).permutation(len(base))
    keys = np.packbits((base[order] - center) @ planes >= 0, axis=1)
    return center, planes, order, keys


def select_prefix(scores, limit):
    """Lowest scores; keep the pre-shuffled base order at the selection boundary."""
    if limit == len(scores):
        return np.arange(limit)
    cutoff = np.partition(scores, limit - 1)[limit - 1]
    smaller = np.flatnonzero(scores < cutoff)
    equal = np.flatnonzero(scores == cutoff)
    return np.sort(np.concatenate([smaller, equal[:limit - len(smaller)]]))


def search(base, query, index, table, count):
    center, planes, order, keys = index
    centered = query - center
    short = np.packbits(centered @ planes[:, :8 * PREFIX] >= 0)
    prior = table[keys[:, :PREFIX] ^ short].sum(axis=1, dtype=np.uint16)
    retained = select_prefix(prior, count)
    if count > FINAL:
        rest = np.packbits(centered @ planes[:, 8 * PREFIX:] >= 0)
        scores = prior[retained] + table[keys[retained, PREFIX:] ^ rest].sum(axis=1, dtype=np.uint16)
        retained = retained[select_prefix(scores, FINAL)]
    candidates = order[retained]
    squared = np.sum((base[candidates] - query) ** 2, axis=1)
    return candidates[np.lexsort((candidates, squared))[:10]]


def run(data, protocol):
    base, queries = data['base'], data['queries']
    truth = data['groundtruth'][:, :10]
    validation, held = [np.array(protocol[key]) for key in ('validation_query_ids', 'test_query_ids')]
    indexes = [build(base, seed) for seed in SEEDS]
    folded = np.minimum(WEIGHT, 8 - WEIGHT)
    tables = dict(hamming=WEIGHT, folded=folded, ternary=np.minimum(folded, 2), near=(folded > 1).astype(np.uint8))
    records, validation_rows = [], []
    for method, table in tables.items():
        for budget in FIRST:
            recalls = []
            for seed, index in zip(SEEDS, indexes):
                ids = np.array([search(base, query, index, table, budget) for query in queries[validation]])
                metric = evaluate_neighbors(base, queries[validation], truth[validation], ids)
                recalls.append(metric['mean'])
                validation_rows.append(dict(method=method, count=budget, seed=seed, recall=metric['mean']))
            if min(recalls) >= .95:
                break
        else:
            raise ValueError('no validation budget met target')
        for seed, index in zip(SEEDS, indexes):
            timings = []
            predictions = []
            for repeat in range(5):
                for query in queries[held]:
                    start = perf_counter_ns()
                    prediction = search(base, query, index, table, budget)
                    timings.append((perf_counter_ns() - start) / 1000)
                    if repeat == 0:
                        predictions.append(prediction)
            result = evaluate_neighbors(base, queries[held], truth[held], np.asarray(predictions))
            work = PREFIX * len(base) + (32 - PREFIX) * budget * (budget > FINAL)
            records.append(dict(method=method, seed=seed, first=budget, final=FINAL,
                                recall=result['mean'], block_evaluations=work,
                                median_us=np.median(timings), p95_us=np.percentile(timings, 95),
                                per_query=result['per_query'], timing_samples_us=timings))
    return records, validation_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_progressive_20261213')
    output = parser.parse_args().output
    if hashlib.sha256(SIFT.read_bytes()).hexdigest() != SIFT_HASH:
        raise ValueError('wrong SIFT-small archive')
    protocol = json.loads(NOVEMBER.read_text())
    with threadpool_limits(limits=1):
        rows, validation = run(load_sift_small(SIFT), protocol)
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'validation.csv', validation)
    (output / 'results.json').write_text(json.dumps(dict(source_sha256=SIFT_HASH, records=rows),
                                                       default=native, allow_nan=False, indent=2) + '\n')
    for row in rows:
        print(row['method'], row['seed'], row['first'], row['block_evaluations'], row['recall'],
              'p95 us:', round(row['p95_us'], 1))


if __name__ == '__main__':
    main()