"""R84. One read intervention followed by sixteen uncorrected transitions on matched fields."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_phase_study import BASE, CYCLE, JITTER, PHASE, experiment, prepare, rings, save, sources, summarize, walk
from simulations.cassette_phase_ring import FAULTS, successor, unpack


SEED = 20269114
LENGTH = 16


def predict(start, slot, wire):
    next_code = int(successor(start, fault=(slot, wire)))
    return (PHASE[next_code] - PHASE[start] - 1) % 8


def comparisons(receiver, paths, bounded):
    results, examples = [], []
    for start in np.random.default_rng(SEED).permutation(8):
        initial = prepare(receiver, unpack(start))
        before = receiver.fork()
        baseline, _ = walk(receiver, initial, LENGTH)
        desired = CYCLE[(PHASE[start] + np.arange(1, LENGTH + 1)) % 8]
        for slot, wire in product(range(2), FAULTS):
            trial, _ = walk(before.fork(), initial, LENGTH, fault=(slot, wire))
            np.testing.assert_array_equal(baseline[0], trial[0])
            delta = predict(start, slot, wire)
            offset = (PHASE[trial[1:]] - PHASE[baseline[1:]]) % 8
            wrong = offset != delta
            expected = CYCLE[(PHASE[desired] + delta) % 8]
            for path, subset in paths.items():
                for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                    point = (slice(None), jitter, subset)
                    missed = wrong[point]
                    relative = offset[point]
                    results.append(dict(path=path, regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                                        start=start, phase=PHASE[start], slot=slot, wire=wire, shift=delta,
                                        runs=int(subset.sum()), steps=missed.size,
                                        prep_errors=(baseline[0, jitter, subset] != start).sum(),
                                        baseline_errors=(baseline[1:][point] != desired[:, None]).sum(),
                                        intervention_errors=(trial[1:][point] != expected[:, None]).sum(),
                                        immediate_errors=missed[0].sum(), offset_errors=missed.sum(),
                                        drifted=(relative != relative[:1]).any(axis=0).sum(),
                                        failed=missed.any(axis=0).sum(), final_errors=missed[-1].sum()))
            if bounded and 'plate' in paths and wire == 'both':
                for index in range(LENGTH):
                    examples.append(dict(start=start, phase=PHASE[start], slot=slot, step=index + 1,
                                         normal=baseline[index + 1, 0, 0], changed=trial[index + 1, 0, 0],
                                         expected_shift=delta, actual_shift=offset[index, 0, 0]))
    return results, examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'slip')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, examples = [], []
    for bounded in (True, False):
        for receiver, paths in rings(bank, samples, rate, clocks, gaps, 8 * (3 + 2 * LENGTH), SEED, bounded):
            records, traces = comparisons(receiver, paths, bounded)
            cases.extend(records)
            examples.extend(traces)
    totals = list(summarize([{key: value for key, value in row.items() if key not in ('start', 'phase', 'shift')}
                             for row in cases], ('path', 'regime', 'rms_us', 'slot', 'wire')))
    files = {'cases.csv': cases, 'summary.csv': totals, 'traces.csv': examples}
    save(output, files, hashes, sources() + [Path(__file__)], seed=SEED, length=LENGTH, arm='joint')
    for row in totals:
        if row['path'] == 'plate':
            print(row['rms_us'] or 'bounded', row['slot'], row['wire'], 'runs/immediate/offset/drifted/final',
                  *[row[key] for key in ('runs', 'immediate_errors', 'offset_errors', 'drifted', 'final_errors')])


if __name__ == '__main__':
    main()