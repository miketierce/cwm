"""R245. Matched prepared and installed costs of independent first-ID requests."""

from collections import defaultdict
from hashlib import sha256
from time import perf_counter_ns

import numpy as np
import torch

from analysis.cassette_factor import Factors, Service
from analysis.cassette_factor_live import Live, validate
from analysis.cassette_factor_precision import PRIMARY, Quantized, encode
from analysis.cassette_factor_retry import LIMITS, decide
from analysis.cassette_factor_service import BATCH
from analysis.cassette_logit import frozen_model
from analysis.cassette_logit_host import ROUNDS, edit_jobs, revision_jobs


PLANS = ('original', 'last32', 'table32', 'packed32', 'joint', 'scalar', 'fused', f'int{PRIMARY}', 'live20',
         *(f'retry_{name}' for name in LIMITS))


def digest(values):
    return sha256(np.asarray(values, dtype=np.uint8).tobytes()).hexdigest()


def build(model, plan):
    name = plan.removeprefix('retry_')
    if name.startswith('live'):
        return Live(model, name, encode(Factors(model), int(name[-2:])))
    if name == f'int{PRIMARY}':
        return Quantized(model, encode(Factors(model), PRIMARY), PRIMARY)
    return Service(model, name)


def request(reader, tokens, guarded):
    validate(tokens)
    result = torch.empty(len(tokens), dtype=torch.long)
    retries = 0
    for start in range(0, len(tokens), BATCH):
        inputs = tokens[start:start + BATCH]
        scores = reader.predict(inputs)
        if guarded:
            answer, count = decide(reader.model, inputs, scores, LIMITS[reader.name])
            retries += count
        else:
            answer = scores.argmax(-1)
        result[start:start + len(inputs)] = answer
    return result, retries


def execute(reader, batches, guarded):
    answers, durations, retries = [], [], 0
    start = perf_counter_ns()
    for tokens in batches:
        tick = perf_counter_ns()
        result, count = request(reader, tokens, guarded)
        durations.append(perf_counter_ns() - tick)
        answers.append(result)
        retries += count
    values = torch.cat(answers).numpy()
    elapsed = perf_counter_ns() - start
    return values, elapsed, durations, retries


def workloads(model, registered):
    index = {(row['suite'], row['source'], int(row['block'])): row for row in registered}
    workloads = []
    for mode, jobs in (('edits', edit_jobs(model)), ('revisions', revision_jobs(model))):
        for key, _, inputs, truth in jobs:
            batches = [tokens for tokens, _ in inputs] if mode == 'edits' else [inputs[1]]
            saved = index[(mode, *key)]
            if (len(truth) != int(saved['cases']) or digest(truth) != saved['answers']
                    or digest(torch.cat(batches).numpy()) != saved['inputs']):
                raise ValueError('unmatched timing population')
            workloads.append((mode, key, batches, truth))
    return workloads


@torch.inference_mode()
def benchmark(registered):
    model = frozen_model()
    work = workloads(model, registered)
    for plan in PLANS:
        execute(build(model, plan), work[0][2], plan.startswith('retry_'))
    trials, setup = [], []
    for run in range(ROUNDS):
        readers = {}
        for plan in PLANS[run:] + PLANS[:run]:
            start = perf_counter_ns()
            readers[plan] = build(model, plan)
            setup.append(dict(run=run + 1, reader=plan, ns=perf_counter_ns() - start))
        for index, (mode, key, batches, truth) in enumerate(work):
            offset = (index + run) % len(PLANS)
            for plan in PLANS[offset:] + PLANS[:offset]:
                result, elapsed, durations, retries = execute(readers[plan], batches, plan.startswith('retry_'))
                trials.append(dict(mode=mode, source=key[0], block=key[1], run=run + 1, reader=plan,
                                   windows=len(truth), errors=np.count_nonzero(result != truth), retries=retries,
                                   elapsed_ns=elapsed, request_ns=' '.join(map(str, durations))))
            if (index + 1) % 8 == 0 or index + 1 == len(work):
                print('round', run + 1, 'jobs', index + 1, flush=True)
    return trials, setup


def summary(trials, setup):
    for mode in ('edits', 'revisions'):
        for plan in PLANS:
            records = [row for row in trials if row['reader'] == plan and row['mode'] == mode]
            groups = defaultdict(list)
            for row in records:
                groups[row['source'], row['block']].append(row)
            runs = range(1, ROUNDS + 1)
            if not groups or any(sorted(row['run'] for row in group) != list(runs) for group in groups.values()):
                raise ValueError('incomplete timing comparison')
            first = [row for row in records if row['run'] == 1]
            totals = [sum(row['elapsed_ns'] for row in records if row['run'] == run) for run in runs]
            startup = np.median([row['ns'] for row in setup if row['reader'] == plan])
            elapsed = sum(np.median([row['elapsed_ns'] for row in group]) for group in groups.values())
            timings = np.concatenate([np.fromstring(row['request_ns'], sep=' ', dtype=np.int64) for row in records])
            yield dict(mode=mode, reader=plan, jobs=len(first), requests=len(timings) // ROUNDS,
                       windows=sum(row['windows'] for row in first), errors=sum(row['errors'] for row in records),
                       retries=sum(row['retries'] for row in first), setup_ms=startup / 1e6, elapsed_ms=elapsed / 1e6,
                       with_setup_ms=(elapsed + startup) / 1e6, minimum_ms=min(totals) / 1e6,
                       maximum_ms=max(totals) / 1e6, p95_ms=np.quantile(timings, .95) / 1e6)