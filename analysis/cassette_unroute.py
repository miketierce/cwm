"""R81. Undo a route using the actual current state, not an injected correct predecessor."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_exchange_bits import (
    BASE, JITTER, SEEDS, exchange_sources, experiment, ideal, prepare, receivers, route, save, summarize,
)


PAIRS = ((0, 1), (1, 2), (2, 0))
MODES = ('undo', 'same_order', 'live', 'one_flip')
DEPTH = 6
SLOTS = 3 + 4 * DEPTH


def schedules(seed):
    random = np.random.default_rng([seed, 81])
    codes = np.tile(np.arange(8), 16)
    random.shuffle(codes)
    starts = (codes[:, None] >> np.arange(2, -1, -1) & 1).astype(bool)
    for initial in starts:
        sequence = [(PAIRS[0], 2), (PAIRS[1], 2)]
        for _ in range(DEPTH - 2):
            sequence.append((PAIRS[int(random.integers(3))], int(random.integers(4))))
        yield initial, sequence


def expected(initial, sequence):
    state = initial.copy()
    trace = []
    for pair, command in sequence + sequence[::-1]:
        ports = list(pair)
        state[ports] = ideal(command, state[ports])
        trace.append(state.copy())
    np.testing.assert_array_equal(state, initial)
    return np.stack(trace)


def execute(receiver, state, sequence, mode, fault_at):
    if mode not in MODES:
        raise ValueError('unknown route')
    route_back = sequence if mode == 'same_order' else sequence[::-1]
    result, misses = [], []
    state = state.copy()
    for index, (pair, command) in enumerate(sequence + route_back):
        ports = list(pair)
        inject = mode == 'one_flip' and index == fault_at
        values, mixed = route(receiver, command, state[ports], 'live' if mode == 'live' else 'buffer', inject)
        state[ports] = values
        result.append(state.copy())
        misses.append(mixed != (command in (1, 2)))
    return np.stack(result), np.stack(misses)


def trials(receiver, paths, seed, bounded):
    totals, examples = [], []
    for index, (initial, sequence) in enumerate(schedules(seed)):
        prepared = prepare(receiver, initial)
        start = receiver.fork()
        truth = expected(initial, sequence)
        before = np.vstack((initial[None], truth[:-1]))
        fault_at = next((step for step, ((left, right), command) in enumerate(sequence)
                         if command in (1, 2) and before[step, left] != before[step, right]), None)
        for mode in MODES:
            if mode == 'one_flip' and fault_at is None:
                continue
            lane = receiver if mode == 'undo' else start.fork()
            states, branch = execute(lane, prepared, sequence, mode, fault_at)
            wrong = (states != truth[:, :, None, None]).any(axis=1)
            prep = (prepared != initial[:, None, None]).any(axis=0)
            changed = (states[-1] != prepared).sum(axis=0)
            for path, subset in paths.items():
                for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                    flags = wrong[:, jitter, subset]
                    restored = changed[jitter, subset] == 0
                    totals.append(dict(seed=seed, mode=mode, path=path, regime='bounded' if bounded else 'rms',
                                       rms_us=None if bounded else rms, runs=int(subset.sum()), prep_errors=prep[jitter, subset].sum(),
                                       transitions=flags.size, branch_errors=branch[:, :, jitter, subset].sum(),
                                       wrong_states=flags.sum(), bad_midpoint=flags[DEPTH - 1].sum(),
                                       bad_final=flags[-1].sum(), not_restored=(~restored).sum(),
                                       hidden=(flags.any(axis=0) & ~flags[-1]).sum(),
                                       one_bit=(changed[jitter, subset] == 1).sum()))
            if bounded and 'plate' in paths and index < 8:
                for step, ((ports, command), values) in enumerate(zip(sequence + (sequence if mode == 'same_order' else sequence[::-1]), states)):
                    examples.append(dict(seed=seed, index=index, mode=mode, step=step, left=ports[0], right=ports[1],
                                         command=command, inverted=mode == 'one_flip' and step == fault_at,
                                         initial=initial @ [4, 2, 1], actual=values[:, 0, 0] @ [4, 2, 1],
                                         expected=truth[step] @ [4, 2, 1]))
    return list(summarize(totals, ('mode', 'path', 'regime', 'rms_us'))), examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'routes')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, examples = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        length = SLOTS * sum(1 for _ in schedules(seed))
        for receiver, paths in receivers(bank, samples, rate, clocks, gaps, length, seed, bounded):
            records, steps = trials(receiver, paths, seed, bounded)
            cases.extend(dict(row, seed=seed) for row in records)
            examples.extend(steps)
    totals = list(summarize(cases, ('mode', 'path', 'regime', 'rms_us')))
    save(output, {'cases.csv': cases, 'summary.csv': totals, 'traces.csv': examples}, hashes,
         exchange_sources() + [Path(__file__)], depth=DEPTH, seeds=SEEDS, stages=SLOTS)
    for row in totals:
        if row['path'] == 'plate' or row['mode'] == 'undo':
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'runs/prep/branch/states/hidden/final/one',
                  *[row[key] for key in ('runs', 'prep_errors', 'branch_errors', 'wrong_states', 'hidden', 'bad_final', 'one_bit')])


if __name__ == '__main__':
    main()