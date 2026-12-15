"""R233. Live CPU cost on independent edit requests and full revision misses."""

from collections import defaultdict
from time import perf_counter_ns

import numpy as np
import torch
from torch.nn import functional as functional

from analysis.cassette_draft import corpus
from analysis.cassette_expiry_host import SLOTS
from analysis.cassette_invalidation_history import DOCUMENTS, keys, snapshots
from analysis.cassette_logit import frozen_model, logits, sites
from analysis.cassette_logit_omission import Budgeted, Guarded
from analysis.cassette_logit_radius import direct
from analysis.cassette_logit_revisions import neighbors, stack
from analysis.cassette_logit_update import Reader


PLANS = ('original', 'last32', 'table32', 'table64', 'suffix32', 'update32', 'update64', 'late64', 'guard64', 'budget64')
CONTROL = PLANS[:4]
ROUNDS = 3
BATCH = 256


class Live:
    def __init__(self, name, single, double):
        if name not in PLANS:
            raise ValueError('unknown reader')
        self.name = name
        self.model = double if name.endswith('64') else single
        if name in ('original', 'last32'):
            self.reader = None
        elif name == 'budget64':
            self.reader = Budgeted(self.model)
        elif name in ('late64', 'guard64'):
            self.reader = Guarded(self.model)
        else:
            self.reader = Reader(self.model)
        if name not in CONTROL:
            self.fallback = self.reader if self.model is single else Reader(single)

    def prepare(self, tokens):
        if self.name in CONTROL:
            return None
        if self.name == 'suffix32':
            layer = self.model.layers[1]
            attention = layer.self_attn
            hidden = self.reader.table_hidden(tokens)
            start = attention.embed_dim
            values = functional.linear(layer.norm1(hidden), attention.in_proj_weight[start:], attention.in_proj_bias[start:])
            return (tokens, *values.chunk(2, dim=-1))
        if self.name in ('update32', 'update64'):
            return self.reader.prepare(tokens)[0]
        return self.reader.cache(tokens)

    def predict(self, tokens, state=None, cursor=None):
        if self.name == 'original':
            return self.model(tokens)[:, -1].argmax(-1)
        if self.name == 'last32':
            return direct(self.model, tokens).logits.argmax(-1)
        if self.name in ('table32', 'table64'):
            return self.reader.table_answer(tokens).logits.argmax(-1)
        if state is None:
            return self.fallback.table_answer(tokens).logits.argmax(-1)
        if self.name == 'suffix32':
            return self.reader.suffix(*state, cursor, tokens).logits.argmax(-1)
        if self.name in ('update32', 'update64'):
            return self.reader.update(state, cursor, tokens)[0].logits.argmax(-1)
        if self.name == 'late64':
            return self.reader.late(state, cursor, tokens)[0]
        limit = 1. if self.name == 'budget64' else .25
        return self.reader.decide(state, cursor, tokens, limit).answer


def edit_jobs(model):
    counters = defaultdict(int)
    for site in sites():
        index = counters[site.sample]
        counters[site.sample] += 1
        if site.sample == 'compilation' or index not in SLOTS:
            continue
        locations = site.position + site.cursor
        groups = np.split(np.arange(len(locations)), np.flatnonzero(np.diff(locations)) + 1)
        batches = [(torch.from_numpy(site.current[group]), torch.from_numpy(site.cursor[group])) for group in groups]
        yield (site.sample, site.block), torch.from_numpy(site.baseline), batches, logits(model, site.current).argmax(1)


def revision_jobs(model):
    alphabet = corpus()[0]
    for document in DOCUMENTS:
        versions = snapshots(document, alphabet)
        _, old = next(versions)
        for meta, new in versions:
            past = set(keys(old))
            missing = list(dict.fromkeys(word for word in keys(new) if word not in past))
            tokens = stack(missing)
            truth = logits(model, tokens).argmax(1) if missing else np.empty(0, int)
            yield (document, meta['version']), old, (missing, torch.from_numpy(tokens)), truth
            old = new


def edit_request(engine, baseline, batches):
    start = perf_counter_ns()
    state = engine.prepare(baseline)
    prepared = perf_counter_ns()
    results, durations = [], []
    for tokens, cursor in batches:
        tick = perf_counter_ns()
        results.append(engine.predict(tokens, state, cursor))
        durations.append(perf_counter_ns() - tick)
    answers = torch.cat(results).numpy()
    end = perf_counter_ns()
    return answers, prepared - start, 0, end - start, durations, len(answers)


def revision_request(engine, old, inputs):
    missing, tokens = inputs
    start = perf_counter_ns()
    answers = torch.empty(len(missing), dtype=torch.long)
    selected = 0
    state = cursor = None
    if engine.name not in CONTROL and missing:
        previous = keys(old)
        owners = neighbors(previous, missing)[0]
        active = np.flatnonzero(owners >= 0)
        selected = len(active)
        groups = [active, np.flatnonzero(owners < 0)]
        origin, ids = np.unique(owners[active], return_inverse=True)
        cursor = torch.from_numpy(ids)
        baseline = torch.from_numpy(stack([previous[index] for index in origin]))
    else:
        groups = [np.arange(len(missing))]
    searched = perf_counter_ns()
    if selected:
        state = engine.prepare(baseline)
    prepared = perf_counter_ns()
    for rank, group in enumerate(groups):
        for first in range(0, len(group), BATCH):
            indices = torch.from_numpy(group[first:first + BATCH])
            if rank == 0 and selected:
                answers[indices] = engine.predict(tokens[indices], state, cursor[first:first + BATCH])
            else:
                answers[indices] = engine.predict(tokens[indices])
    result = answers.numpy()
    elapsed = perf_counter_ns() - start
    return result, prepared - searched, searched - start, elapsed, [elapsed], selected


@torch.inference_mode()
def benchmark(registered):
    single, double = frozen_model(), frozen_model().double()
    edits, revisions = list(edit_jobs(single)), list(revision_jobs(single))
    reference = {(row['document'], int(row['version'])): row for row in registered}
    for name in PLANS:
        edit_request(Live(name, single, double), *edits[0][1:3])
    trials, setup = [], []
    for run in range(ROUNDS):
        engines = {}
        for name in PLANS:
            tick = perf_counter_ns()
            engines[name] = Live(name, single, double)
            setup.append(dict(run=run + 1, reader=name, ns=perf_counter_ns() - tick))
        for mode, jobs, execute in (('edits', edits, edit_request), ('revisions', revisions, revision_request)):
            for index, (key, old, inputs, truth) in enumerate(jobs):
                pivot = (index + run) % len(PLANS)
                for name in PLANS[pivot:] + PLANS[:pivot]:
                    result, prepare_ns, search_ns, elapsed_ns, durations, selected = execute(engines[name], old, inputs)
                    if mode == 'revisions':
                        row = reference[key]
                        expected = 0 if name in CONTROL else int(row['eligible'])
                        if selected != expected or len(truth) != int(row['misses']):
                            raise ValueError('different revision work')
                    trials.append(dict(mode=mode, source=key[0], block=key[1], run=run + 1, reader=name,
                                       windows=len(truth), selected=selected, errors=np.count_nonzero(result != truth),
                                       prepare_ns=prepare_ns, search_ns=search_ns, elapsed_ns=elapsed_ns,
                                       request_ns=' '.join(map(str, durations))))
        print('timing round', run + 1, flush=True)
    return trials, setup


def summary(trials, setup):
    for mode in ('edits', 'revisions'):
        for name in PLANS:
            selected = [row for row in trials if row['mode'] == mode and row['reader'] == name]
            groups = defaultdict(list)
            for row in selected:
                groups[row['source'], row['block']].append(row)
            if not groups or any(len(group) != ROUNDS for group in groups.values()):
                raise ValueError('incomplete host comparison')
            first = [row for row in selected if row['run'] == 1]
            totals = [sum(row['elapsed_ns'] for row in selected if row['run'] == run) for run in range(1, ROUNDS + 1)]
            startup = np.median([row['ns'] for row in setup if row['reader'] == name])
            elapsed = sum(np.median([row['elapsed_ns'] for row in group]) for group in groups.values())
            warm = sum(np.median([row['elapsed_ns'] - row['prepare_ns'] - row['search_ns'] for row in group])
                       for group in groups.values())
            timings = np.concatenate([np.fromstring(row['request_ns'], sep=' ', dtype=np.int64) for row in selected])
            yield dict(mode=mode, reader=name, jobs=len(first), requests=len(timings) // ROUNDS,
                       windows=sum(row['windows'] for row in first), errors=sum(row['errors'] for row in selected),
                       setup_ms=startup / 1e6, warm_ms=warm / 1e6, elapsed_ms=elapsed / 1e6,
                       with_setup_ms=(elapsed + startup) / 1e6, minimum_ms=min(totals) / 1e6,
                       maximum_ms=max(totals) / 1e6, p95_ms=np.quantile(timings, .95) / 1e6)