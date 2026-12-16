"""R252. One prepared reader per plan; include every selected recovery in host timings."""

from collections import defaultdict
from time import perf_counter_ns

import numpy as np
import torch

from analysis.cassette_factor_host import workloads
from analysis.cassette_factor_live import validate
from analysis.cassette_factor_service import BATCH
from analysis.cassette_logit import frozen_model
from analysis.cassette_logit_host import ROUNDS
from analysis.cassette_logit_update import storage
from analysis.cassette_restore import attention_rows, fast_tail, full_tail, hidden_rows
from analysis.cassette_restore_residue import Projection, encode, original, restored_parts, retry
from analysis.cassette_restore_service import prepare, prices, replay_native, select


PLANS = ('original', 'last32_restart', 'last32_tail', 'direct_restart', 'packed32_restart', 'ordered_native',
         'ordered_all', 'fused_restart', 'fused_shared', 'fused_deflate', 'fused_delta', 'live16_deflate',
         'live16_delta', 'live20_deflate', 'live20_delta')


class Engine:
    def __init__(self, model, plan):
        if plan not in PLANS:
            raise ValueError('unknown restore plan')
        name, _, self.path = plan.partition('_')
        self.reader = prepare(model, name)
        self.plan = plan
        self.image = b''
        if self.path in ('deflate', 'delta'):
            self.image = encode(self.reader, 'direct' if self.path == 'deflate' else 'delta')
        elif self.path == 'shared':
            self.projection = Projection(*(value.clone() for value in original(model)))

    def inventory(self):
        parts = prices(self.reader)
        extra = len(self.image)
        if self.path == 'shared':
            extra = storage(self.projection)
        if self.path == 'restart':
            extra = parts['removable']
        return dict(plan=self.plan, base=parts['replay'], extra=extra, deployed=parts['replay'] + extra)

    def answer(self, tokens):
        reader, path = self.reader, self.path
        model = reader.model
        if self.plan == 'original':
            return model(tokens)[:, -1].argmax(-1), 0
        if path == 'all':
            return replay_native(reader, tokens).argmax(-1), 0
        hidden = hidden_rows(reader, tokens)
        scores = fast_tail(model, hidden)
        if path != 'tail':
            del hidden
        answers = scores.argmax(-1)
        indices = select(scores, reader.name)
        if not len(indices):
            return answers, 0
        if path == 'tail':
            corrected = full_tail(model, hidden[indices])
        elif path == 'restart':
            corrected = model(tokens[indices])[:, -1]
        elif path == 'native':
            corrected = replay_native(reader, tokens[indices])
        elif path == 'shared':
            parts = restored_parts(reader, self.projection, tokens[indices])
            corrected = full_tail(model, attention_rows(model, parts))
        else:
            corrected = retry(reader, self.image, tokens[indices])
        answers[indices] = corrected.argmax(-1)
        return answers, len(indices)

    def request(self, tokens):
        validate(tokens)
        result = torch.empty(len(tokens), dtype=torch.long)
        selected = batches = 0
        for start in range(0, len(tokens), BATCH):
            group = slice(start, start + BATCH)
            answer, count = self.answer(tokens[group])
            result[group] = answer
            selected += count
            batches += int(count > 0)
        return result, selected, batches


def execute(engine, requests):
    values, durations = [], []
    retries = batches = 0
    start = perf_counter_ns()
    for tokens in requests:
        tick = perf_counter_ns()
        result, selected, attempts = engine.request(tokens)
        durations.append(perf_counter_ns() - tick)
        values.append(result)
        retries += selected
        batches += attempts
    answers = torch.cat(values).numpy()
    elapsed = perf_counter_ns() - start
    return answers, dict(elapsed_ns=elapsed, retries=retries, batches=batches, request_ns=' '.join(map(str, durations)))


@torch.inference_mode()
def benchmark(registered):
    model = frozen_model()
    work = workloads(model, registered)
    for plan in PLANS:
        execute(Engine(model, plan), work[0][2])
    trials, setup = [], []
    for run in range(ROUNDS):
        engines = {}
        for plan in PLANS[run:] + PLANS[:run]:
            tick = perf_counter_ns()
            engines[plan] = Engine(model, plan)
            setup.append(dict(run=run + 1, plan=plan, ns=perf_counter_ns() - tick))
        for index, (mode, key, requests, truth) in enumerate(work):
            pivot = (index + run) % len(PLANS)
            for plan in PLANS[pivot:] + PLANS[:pivot]:
                answers, record = execute(engines[plan], requests)
                trials.append(dict(mode=mode, source=key[0], block=key[1], run=run + 1, plan=plan,
                                   windows=len(truth), errors=np.count_nonzero(answers != truth), **record))
            if (index + 1) % 8 == 0 or index + 1 == len(work):
                print('round', run + 1, 'jobs', index + 1, flush=True)
    return trials, setup


def summary(trials, setup):
    for mode in ('edits', 'revisions'):
        for plan in PLANS:
            selected = [row for row in trials if row['mode'] == mode and row['plan'] == plan]
            groups = defaultdict(list)
            for row in selected:
                groups[row['source'], row['block']].append(row)
            rounds = range(1, ROUNDS + 1)
            for group in groups.values():
                if sorted(row['run'] for row in group) != list(rounds):
                    raise ValueError('incomplete timing group')
                if len({(row['windows'], row['retries'], row['batches']) for row in group}) != 1:
                    raise ValueError('changed workload between rounds')
            first = [row for row in selected if row['run'] == 1]
            totals = [sum(row['elapsed_ns'] for row in selected if row['run'] == run) for run in rounds]
            startup = np.median([row['ns'] for row in setup if row['plan'] == plan])
            elapsed = sum(np.median([row['elapsed_ns'] for row in group]) for group in groups.values())
            durations = np.concatenate([np.fromstring(row['request_ns'], sep=' ', dtype=np.int64) for row in selected])
            yield dict(mode=mode, plan=plan, jobs=len(first), requests=len(durations) // ROUNDS,
                       windows=sum(row['windows'] for row in first), errors=sum(row['errors'] for row in selected),
                       retries=sum(row['retries'] for row in first), batches=sum(row['batches'] for row in first),
                       setup_ms=startup / 1e6, elapsed_ms=elapsed / 1e6, with_setup_ms=(elapsed + startup) / 1e6,
                       minimum_ms=min(totals) / 1e6, maximum_ms=max(totals) / 1e6, p95_ms=np.quantile(durations, .95) / 1e6)