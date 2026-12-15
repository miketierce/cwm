"""R212. Synchronous local timing of exact, cold-start document repair."""

from collections import defaultdict
from time import perf_counter_ns

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_expiry import match, span
from analysis.cassette_expiry_alarm import WIDTH, pack, unpack
from analysis.cassette_expiry_lazy import CAP, LITERAL_ROWS, SEEN, request, switch_request, zip_request
from analysis.cassette_expiry_service import FULL, schedules


READERS = ('fresh', 'literal256', 'lazy', 'active_zip', 'switch', 'memo', 'flat')
SIZES = dict(fresh=0, literal256=CAP, lazy=CAP, active_zip=CAP, switch=CAP,
             memo=SEEN + FULL, flat=SEEN + WIDTH * CONTEXT)
SLOTS = (8, 26, 44, 62)
ROUNDS = 3
REQUESTS = 128


def row_cache(state, rank, evaluate, name):
    if name == 'literal256':
        stride = 1 + FULL // WIDTH
        item = next((position for position in range(LITERAL_ROWS) if state[position * stride] == rank + 1), None)
        if item is None:
            result = evaluate()
            header = bytes([rank + 1]) + pack(result, 7)
            return result, header + state[:-stride], 'insert'
        start = item * stride
        row = state[start:start + stride]
        return unpack(row[1:], 7, CONTEXT), row + state[:start] + state[start + stride:], 'hit'
    byte, bit = divmod(rank, 8)
    stride = CONTEXT if name == 'flat' else FULL // WIDTH
    start = SEEN + stride * rank
    if state[byte] & (1 << bit):
        data = state[start:start + stride]
        result = np.frombuffer(data, np.uint8) if name == 'flat' else unpack(data, 7, CONTEXT)
        return result, state, 'hit'
    result = evaluate()
    state[byte] |= 1 << bit
    state[start:start + stride] = result.tobytes() if name == 'flat' else pack(result, 7)
    return result, state, 'insert'


def serve(template, current, defaults, state, reader, predict):
    rank = match(template, current)

    def evaluate():
        ids = np.frombuffer(current, np.uint8)
        windows = np.lib.stride_tricks.sliding_window_view(ids, CONTEXT).astype(np.int64)
        return predict(windows).astype(np.uint8)

    if reader == 'fresh' or rank is None:
        return evaluate(), state, 'fresh'
    if rank == -1:
        return defaults.copy(), state, 'hit'
    if reader == 'lazy':
        return request(state, rank, defaults, evaluate)
    if reader == 'switch':
        return switch_request(state, rank, defaults, evaluate)
    if reader == 'active_zip':
        return zip_request(state, rank, defaults, evaluate, reader)
    if reader in ('literal256', 'memo', 'flat'):
        return row_cache(state, rank, evaluate, reader)
    raise ValueError('unknown reader')


def timed(template, defaults, inputs, reader, predict):
    answers = np.empty((len(inputs), CONTEXT), np.uint8)
    actions = []
    durations = np.empty(len(inputs), np.int64)
    start = perf_counter_ns()
    state = bytearray(SIZES[reader])
    transition = 0
    for index, current in enumerate(inputs):
        tick = perf_counter_ns()
        result, updated, action = serve(template, current, defaults, state, reader, predict)
        if reader == 'switch' and updated[0] != state[0]:
            transition = index + 1
        state = updated
        answers[index] = result
        actions.append(action)
        durations[index] = perf_counter_ns() - tick
    elapsed = perf_counter_ns() - start
    if len(state) != SIZES[reader]:
        raise ValueError('wrong persistent slot size')
    return answers, elapsed, durations, np.asarray(actions), transition


def sessions(sample, paths, labels, overflow):
    for cohort, indices in (('systematic', SLOTS), ('overflow', overflow)):
        for index in indices:
            block = paths.blocks[index]
            template = span(paths.original[index])
            traffic = schedules(block)
            for name in (('eight', 'uniform', 'sweep') if cohort == 'systematic' else ('sweep',)):
                ranks = traffic[name][:REQUESTS]
                strings = [template[:CONTEXT - 1] + bytes([int(paths.after[index, rank])]) + template[CONTEXT:]
                           for rank in ranks]
                key = dict(sample=sample, cohort=cohort, block=int(block), traffic=name)
                yield key, template, paths.defaults[index], strings, labels[index, ranks]


def benchmark(cases, predict, expected):
    _, template, defaults, inputs, truth = cases[0]
    for reader in READERS:
        output = timed(template, defaults, inputs[:8], reader, predict)
        np.testing.assert_array_equal(output[0], truth[:8])
    trials, traces = [], []
    for run in range(ROUNDS):
        for index, (key, template, defaults, inputs, truth) in enumerate(cases):
            pivot = (index + run) % len(READERS)
            for reader in READERS[pivot:] + READERS[:pivot]:
                answers, elapsed, durations, actions, transition = timed(template, defaults, inputs, reader, predict)
                np.testing.assert_array_equal(answers, truth)
                paid = actions != 'hit'
                windows = int(paid.sum()) * CONTEXT
                lookup = key['sample'], key['block'], key['traffic'], 'memo' if reader == 'flat' else reader
                if (windows, transition) != expected[lookup]:
                    raise ValueError(f'unexpected host work: {lookup}')
                label = dict(**key, run=run + 1, reader=reader)
                trials.append(dict(**label, size=SIZES[reader], requests=len(inputs), elapsed_ns=elapsed,
                                   windows=windows, transition=transition, bypass=(actions == 'bypass').sum(),
                                   p95_ns=np.quantile(durations, .95)))
                traces.append(dict(**label, actions=' '.join(actions), ns=' '.join(map(str, durations))))
    return trials, traces


def summary(trials, traces):
    groups = defaultdict(list)
    for trial, trace in zip(trials, traces):
        key = trial['cohort'], trial['traffic'], trial['reader']
        groups[key].append((trial, trace))
    for (cohort, traffic, reader), records in groups.items():
        elapsed = defaultdict(list)
        for trial, _ in records:
            elapsed[trial['sample'], trial['block']].append(trial['elapsed_ns'])
        if any(len(times) != ROUNDS for times in elapsed.values()):
            raise ValueError('incomplete timing rounds')
        durations = np.array([np.fromstring(trace['ns'], dtype=np.int64, sep=' ') for _, trace in records])
        misses = np.array([trace['actions'].split() for _, trace in records]) != 'hit'
        count = len(elapsed) * REQUESTS
        totals = [sum(row['elapsed_ns'] for row, _ in records if row['run'] == run) for run in range(1, ROUNDS + 1)]
        yield dict(cohort=cohort, traffic=traffic, reader=reader, size=SIZES[reader], sessions=len(elapsed),
                   requests=count, windows=sum(row['windows'] for row, _ in records if row['run'] == 1),
                   mean_us=sum(np.median(times) for times in elapsed.values()) / count / 1000,
                   fastest_us=min(totals) / count / 1000, slowest_us=max(totals) / count / 1000,
                   p95_us=np.quantile(durations, .95) / 1000,
                   hit_us=durations[~misses].mean() / 1000 if (~misses).any() else None,
                   miss_us=durations[misses].mean() / 1000 if misses.any() else None,
                   first_us=durations[:, :WIDTH].mean() / 1000, second_us=durations[:, WIDTH:].mean() / 1000)