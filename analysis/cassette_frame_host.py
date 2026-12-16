"""R270. Time direct, inflate-once and split-weight controls on R252 requests."""

from collections import defaultdict
from time import perf_counter_ns
from types import SimpleNamespace

import numpy as np
import torch

from analysis.cassette_factor_host import workloads
from analysis.cassette_frame_precision import PRIOR, THRESHOLDS, Planes
from analysis.cassette_logit import frozen_model
from analysis.cassette_logit_host import ROUNDS
from analysis.cassette_restore_host import Engine, execute
from analysis.cassette_restore_residue import decode, encode, original


PLANS = ('original', 'direct_restart', 'ordered_native', 'expand', *(f'bits{bits}' for bits in THRESHOLDS))


def compressed(model):
    raw = torch.cat((model.token.weight, model.position.weight))
    source = SimpleNamespace(model=model, name='live16', raw=raw)
    data = encode(source, 'direct')
    return source, data


def prepare(plan, model, destination):
    if plan.startswith('bits'):
        return Planes.compile(model, int(plan[4:]))
    if plan == 'expand':
        source, data = compressed(model)
        restored = decode(source, data)
        for target, value in zip(original(destination), restored):
            target.copy_(value)
        return Engine(destination, 'direct_restart')
    return Engine(model, plan)


@torch.inference_mode()
def benchmark(registered):
    model, destination = frozen_model(), frozen_model()
    if compressed(model)[1] != (PRIOR / 'live16_direct.bin').read_bytes():
        raise ValueError('different R250 control')
    work = workloads(model, registered)
    for plan in PLANS:
        execute(prepare(plan, model, destination), work[0][2])
    trials, setup = [], []
    for run in range(ROUNDS):
        readers = {}
        for plan in PLANS[run:] + PLANS[:run]:
            tick = perf_counter_ns()
            readers[plan] = prepare(plan, model, destination)
            setup.append(dict(run=run + 1, plan=plan, ns=perf_counter_ns() - tick))
        for index, (mode, key, inputs, truth) in enumerate(work):
            pivot = (index + run) % len(PLANS)
            for plan in PLANS[pivot:] + PLANS[:pivot]:
                answers, record = execute(readers[plan], inputs)
                trials.append(dict(mode=mode, source=key[0], block=key[1], run=run + 1, plan=plan,
                                   windows=len(truth), errors=np.count_nonzero(answers != truth), **record))
            if (index + 1) % 8 == 0 or index + 1 == len(work):
                print('round', run + 1, 'jobs', index + 1, flush=True)
    return trials, setup


def summary(trials, setup):
    for mode in ('edits', 'revisions'):
        for plan in PLANS:
            group = [row for row in trials if row['mode'] == mode and row['plan'] == plan]
            jobs = defaultdict(list)
            for row in group:
                jobs[row['source'], row['block']].append(row)
            rounds = range(1, ROUNDS + 1)
            if not jobs or any(sorted(item['run'] for item in job) != list(rounds) for job in jobs.values()):
                raise ValueError('incomplete timing records')
            first = [row for row in group if row['run'] == 1]
            totals = [sum(row['elapsed_ns'] for row in group if row['run'] == run) for run in rounds]
            elapsed = sum(np.median([row['elapsed_ns'] for row in job]) for job in jobs.values())
            startup = np.median([row['ns'] for row in setup if row['plan'] == plan])
            times = np.concatenate([np.fromstring(row['request_ns'], sep=' ', dtype=np.int64) for row in group])
            yield dict(mode=mode, plan=plan, jobs=len(first), requests=len(times) // ROUNDS,
                       windows=sum(row['windows'] for row in first), errors=sum(row['errors'] for row in group),
                       retries=sum(row['retries'] for row in first), batches=sum(row['batches'] for row in first),
                       setup_ms=startup / 1e6, elapsed_ms=elapsed / 1e6, with_setup_ms=(elapsed + startup) / 1e6,
                       minimum_ms=min(totals) / 1e6, maximum_ms=max(totals) / 1e6, p95_ms=np.quantile(times, .95) / 1e6)