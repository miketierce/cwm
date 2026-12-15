"""R142. Local synchronous CPU controls, separate from modeled device timing."""

from bisect import bisect_left
from time import perf_counter_ns

import numpy as np

from analysis.cassette_exception import COUNT, OUTPUT as TEXT
from analysis.cassette_exception_holdout import LENGTH, fresh
from analysis.cassette_phrase import compile_words
from analysis.cassette_phrase_decode import replay_target
from analysis.cassette_reuse import Route, generate
from analysis.cassette_rom_service import address


def readers(rom, bank):
    ordinary, special = compile_words(rom, 8)
    base = tuple(map(bytes, ordinary))
    overrides = tuple(map(bytes, special))
    keys = tuple(map(int, rom['sparse'][:, 0]))
    table = dict(zip(keys, overrides))
    dense = bank.tobytes()

    def scan(key):
        try:
            return overrides[keys.index(key)]
        except ValueError:
            return base[key % len(base)]

    def binary(key):
        position = bisect_left(keys, key)
        if position < len(keys) and keys[position] == key:
            return overrides[position]
        return base[key % len(base)]

    def indexed(key):
        return table.get(key, base[key % len(base)])

    def direct(key):
        start = 8 * key
        return dense[start:start + 8]

    return dict(scan=scan, binary=binary, indexed=indexed, direct=direct)


def lookup_times(methods, alphabet, bank):
    for key in range(COUNT):
        expected = bytes(bank[key])
        if any(read(key) != expected for read in methods.values()):
            raise ValueError('different host word')
    visible, _, _ = fresh(alphabet)
    pairs = np.load(TEXT / 'service/greedy_pairs.npy', allow_pickle=False).astype(int)
    keys = address(np.column_stack((visible[:, -2:], pairs[:, 0]))).tolist()
    labels = list(methods.items()) + [('floor', lambda key: key)]
    readings = {name: [] for name, _ in labels}
    for turn in range(5):
        for name, read in labels[turn:] + labels[:turn]:
            elapsed = np.empty(len(keys), dtype=np.int64)
            for position, key in enumerate(keys):
                start = perf_counter_ns()
                result = read(key)
                elapsed[position] = perf_counter_ns() - start
                if name != 'floor' and result != bytes(bank[key]):
                    raise ValueError('timed lookup changed the answer')
            readings[name].append(elapsed)
    for name, times in readings.items():
        for number, elapsed in enumerate([np.concatenate(times), *times]):
            yield dict(method=name, run=number, calls=len(elapsed), median_ns=np.median(elapsed),
                       p95_ns=np.quantile(elapsed, .95), mean_ns=elapsed.mean())


def greedy(prompt, predict):
    width = prompt.shape[1]
    history = np.empty((1, width + LENGTH), dtype=int)
    history[:, :width] = prompt
    for offset in range(LENGTH):
        history[:, width + offset] = predict(history[:, offset:offset + width])
    return history[:, width:]


def host_routes():
    return [Route(0, bank=False), Route(0, state='parallel', bank=False),
            Route(8, state='parallel', recent='parallel', bank=False), Route(8), Route(8, store='last'),
            Route(8, store='last', state='parallel'), Route(8, state='serial', recent='serial'),
            Route(8, state='parallel', recent='parallel')]


def generation_times(alphabet, indexed, records):
    prompts, reference, predict = replay_target(alphabet)
    earlier = {(row['route'], row['prompt']): row for row in records}

    def load(key, depth):
        return np.frombuffer(indexed(key), dtype=np.uint8, count=depth)

    plans = [None, *host_routes()]
    for plan in plans:
        if plan is None:
            greedy(prompts[:1], predict)
        else:
            generate(prompts[:1], LENGTH, predict, plan, load)
    timings = []
    for turn in range(3):
        for prompt, expected in enumerate(reference):
            current = prompts[prompt:prompt + 1]
            pivot = (prompt + turn) % len(plans)
            for plan in plans[pivot:] + plans[:pivot]:
                if plan is None:
                    start = perf_counter_ns()
                    actual = greedy(current, predict)
                    elapsed = perf_counter_ns() - start
                    name, rounds, windows = 'greedy', LENGTH, LENGTH
                else:
                    start = perf_counter_ns()
                    actual, (work,), _ = generate(current, LENGTH, predict, plan, load)
                    elapsed = perf_counter_ns() - start
                    name = plan.name
                    rounds, windows = work['rounds'], work['windows']
                    prior = earlier[name, prompt]
                    if rounds != prior['rounds'] or windows != prior['windows']:
                        raise ValueError('batched and single-prompt schedules disagree')
                np.testing.assert_array_equal(actual[0], expected)
                timings.append(dict(route=name, prompt=prompt, run=turn + 1, elapsed_ns=elapsed, rounds=rounds, windows=windows))
    return timings


def summarize(timings):
    for name in dict.fromkeys(item['route'] for item in timings):
        records = [item for item in timings if item['route'] == name]
        first = [item for item in records if item['run'] == 1]
        elapsed = np.array([item['elapsed_ns'] for item in records]).reshape(3, len(first))
        typical = np.median(elapsed, axis=0) / 1e6
        yield dict(route=name, prompts=len(first), runs=3, rounds=sum(item['rounds'] for item in first),
                   windows=sum(item['windows'] for item in first), summed_ms=typical.sum(),
                   median_prompt_ms=np.median(typical), p95_prompt_ms=np.quantile(typical, .95),
                   ms_per_id=typical.mean() / LENGTH)


def benchmark(alphabet, rom, bank, records):
    methods = readers(rom, bank)
    lookup = list(lookup_times(methods, alphabet, bank))
    timings = generation_times(alphabet, methods['indexed'], records)
    return dict(cpu_lookup=lookup, cpu_prompts=timings, cpu_summary=list(summarize(timings)))