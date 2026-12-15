"""R146. Synchronous, independent local CPU control with no future-input batches."""

from time import perf_counter_ns

import numpy as np

from analysis.cassette_cursor import Cursor, Policy, issue
from analysis.cassette_exception_holdout import resample
from analysis.cassette_reuse_host import readers


HOST_PLANS = (Policy(), Policy(memo='block'), Policy('word', 1, False), Policy('word', 1),
              Policy('echo8', 1, False), Policy('echo8', 1), Policy('echo8', 1, memo='block'), Policy('echo8', 8))


def timed(contexts, plan, predict, load):
    duration = np.empty(len(contexts), np.int64)
    answers = np.empty(len(contexts), int)
    rounds = submitted = 0
    start = perf_counter_ns()
    controller = Cursor(plan, contexts.shape[1], len(contexts)) if plan.depth else None
    cache = {}
    for index, context in enumerate(contexts):
        tick = perf_counter_ns()
        answer, guesses = None, None
        if controller is not None:
            answer, guesses = controller.request(context, load, {})
        elif plan.memo == 'block':
            tag = context.astype(np.uint8).tobytes()
            answer = cache.get(tag)
        if answer is None:
            rounds += 1
            if guesses is None:
                answer = int(predict(context[None, :])[0])
            else:
                submitted += len(guesses)
                values, _, (path,) = issue(context[None, :], guesses[None, :], predict, plan.keep)
                answer = int(values[0, 0])
                if len(path.answers):
                    controller.pending = path
            if controller is None and plan.memo == 'block':
                cache[tag] = answer
        if controller is not None:
            controller.commit(context, answer)
        answers[index] = answer
        duration[index] = perf_counter_ns() - tick
    elapsed = perf_counter_ns() - start
    return answers, rounds, submitted, elapsed, duration


def benchmark(contexts, truth, predict, rom, bank, records):
    indexed = readers(rom, bank)['indexed']
    audit = {(row['policy'], row['block']): row for row in records}

    def load(key, plan):
        word = np.frombuffer(indexed(key), dtype=np.uint8, count=plan.depth)
        return word, word[0] != rom['direct2'][key % len(rom['direct2'])]

    for plan in HOST_PLANS:
        timed(contexts[0, :16], plan, predict, load)
    blocks = np.arange(5, len(contexts), 6)
    trials = []
    response = {plan.name: [] for plan in HOST_PLANS}
    for run in range(3):
        for rank, block in enumerate(blocks):
            pivot = (rank + run) % len(HOST_PLANS)
            for plan in HOST_PLANS[pivot:] + HOST_PLANS[:pivot]:
                answers, rounds, submitted, elapsed, duration = timed(contexts[block], plan, predict, load)
                np.testing.assert_array_equal(answers, truth[block])
                saved = audit[plan.name, block]
                if rounds != saved['rounds'] or submitted != saved['submitted']:
                    raise ValueError('host work differs from batched simulation')
                trials.append(dict(policy=plan.name, block=block, run=run + 1, elapsed_ns=elapsed,
                                   rounds=rounds, submitted=submitted, p95_ns=np.quantile(duration, .95)))
                response[plan.name].append(duration)
    _, draws = resample(blocks)
    summary, times = [], {}
    for plan in HOST_PLANS:
        group = [row for row in trials if row['policy'] == plan.name]
        times[plan.name] = np.median(np.array([row['elapsed_ns'] for row in group]).reshape(3, -1), axis=0)
    for plan in HOST_PLANS:
        group = [row for row in trials if row['policy'] == plan.name and row['run'] == 1]
        observed = times[plan.name]
        lower, upper = np.quantile((draws @ times['single']) / (draws @ observed), [.025, .975])
        summary.append(dict(policy=plan.name, blocks=len(blocks), requests=len(blocks) * contexts.shape[1],
                            rounds=sum(row['rounds'] for row in group), submitted=sum(row['submitted'] for row in group),
                            ms_per_answer=observed.mean() / contexts.shape[1] / 1e6,
                            p95_ms=np.quantile(np.concatenate(response[plan.name]), .95) / 1e6,
                            speed_ratio=times['single'].sum() / observed.sum(), low=lower, high=upper))
    return dict(cpu_trials=trials, cpu_summary=summary)