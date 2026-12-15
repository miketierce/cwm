"""R224. Host comparison for complete exact refreshes on saved versions."""

from collections import defaultdict
from hashlib import sha256
from time import perf_counter_ns

import numpy as np

from analysis.cassette_draft import CONTEXT, corpus
from analysis.cassette_invalidation import infer
from analysis.cassette_invalidation_anchor import Anchors, resolve, reverse
from analysis.cassette_invalidation_history import DOCUMENTS, aligned, keys, reference, snapshots
from analysis.cassette_invalidation_splice import fragments


READERS = ('dictionary', 'history', 'changes', 'scan', 'inverse', 'lost_only', 'find', 'anchor16')
ROUNDS = 3


def pending_groups(current, mapping):
    pending = defaultdict(list)
    for start in np.flatnonzero(mapping < 0).tolist():
        pending[current[start:start + CONTEXT]].append(start)
    return list(pending.values())


def dispatch(old, new, prior, reader, memory):
    if reader == 'history':
        if not memory:
            memory.update(zip(keys(old), prior))
        values = np.array([memory.get(word, -1) for word in keys(new)], int)
        return values, pending_groups(new, values)
    if reader == 'dictionary':
        lookup = {word: index for index, word in enumerate(keys(old))}
        mapping = np.array([lookup.get(word, -1) for word in keys(new)], int)
        pending = pending_groups(new, mapping)
    else:
        mapping, changes = aligned(old, new, fragments(old, new))
        if reader == 'changes':
            pending = pending_groups(new, mapping)
        elif reader in ('scan', 'inverse', 'lost_only'):
            _, pending = reverse(old, new, mapping, changes, reader)
        elif reader in ('anchor16', 'find'):
            search = old.find if reader == 'find' else Anchors(old, 16).find
            _, pending = resolve(new, mapping, search)
        else:
            raise ValueError('unknown refresh plan')
    answers = np.full(len(mapping), -1, int)
    clean = mapping >= 0
    answers[clean] = prior[mapping[clean]]
    return answers, pending


def timed(old, new, prior, reader, memory, predict):
    start = perf_counter_ns()
    answers, pending = dispatch(old, new, prior, reader, memory)
    model_ns = 0
    if pending:
        query = [new[group[0]:group[0] + CONTEXT] for group in pending]
        windows = np.frombuffer(b''.join(query), np.uint8).reshape(-1, CONTEXT)
        before = perf_counter_ns()
        outputs = infer(windows, predict)
        model_ns = perf_counter_ns() - before
        if reader == 'history':
            memory.update(zip(query, outputs))
        for group, result in zip(pending, outputs):
            answers[group] = result
    result = answers.astype(np.uint8)
    elapsed = perf_counter_ns() - start
    if (answers < 0).any():
        raise ValueError('missing answer after refresh')
    return result, dict(windows=len(answers), paid=len(pending), batches=(len(pending) + 255) // 256,
                        retained=len(memory), elapsed_ns=elapsed, target_ns=model_ns)


def prepare(versions, predict):
    registry = {(row['document'], int(row['version'])): row for row in versions}
    alphabet = corpus()[0]
    cases = []
    for path in DOCUMENTS:
        history = {}
        old = prior = None
        for record, current in snapshots(path, alphabet):
            saved = registry.pop((path, record['version']))
            if any(saved[key] != str(value) for key, value in record.items()):
                raise ValueError('changed local revision')
            truth, _ = reference(keys(current), history, predict)
            if sha256(truth.tobytes()).hexdigest() != saved['answers']:
                raise ValueError('changed frozen answers')
            if old is not None:
                cases.append((path, record['version'], old, current, prior, truth))
            old, prior = current, truth
    if registry:
        raise ValueError('incomplete history')
    return cases


def benchmark(cases, updates, audits, predict):
    work = {(row['document'], int(row['version'])): row for row in updates}
    lost = {(row['document'], int(row['version'])): int(row['paid']) for row in audits if row['mode'] == 'lost_only'}
    _, _, old, new, prior, truth = cases[0]
    for reader in READERS:
        result, _ = timed(old, new, prior, reader, {}, predict)
        np.testing.assert_array_equal(result, truth)
    for run in range(ROUNDS):
        for index, (path, version, old, new, prior, truth) in enumerate(cases):
            if version == 1:
                history = {}
            entry = work[path, version]
            expected = dict(changes=int(entry['splice_distinct']), history=int(entry['history']),
                            lost_only=lost[path, version])
            pivot = (index + run) % len(READERS)
            for reader in READERS[pivot:] + READERS[:pivot]:
                result, record = timed(old, new, prior, reader, history if reader == 'history' else {}, predict)
                np.testing.assert_array_equal(result, truth)
                if record['paid'] != expected.get(reader, int(entry['previous_shared'])):
                    raise ValueError('host counts differ from registered lookup')
                yield dict(document=path, version=version, reader=reader, run=run + 1, **record)
        print('timing round', run + 1, flush=True)


def summary(trials):
    for reader in READERS:
        selected = [row for row in trials if row['reader'] == reader]
        groups = defaultdict(list)
        for row in selected:
            groups[row['document'], row['version']].append(row)
        if not groups or any(len(group) != ROUNDS for group in groups.values()):
            raise ValueError('incomplete timing sessions')
        totals = [sum(row['elapsed_ns'] for row in selected if row['run'] == run) for run in range(1, ROUNDS + 1)]
        values = {key: sum(np.median([row[key] for row in group]) for group in groups.values())
                  for key in ('elapsed_ns', 'target_ns')}
        first = [row for row in selected if row['run'] == 1]
        yield dict(reader=reader, updates=len(groups), windows=sum(row['windows'] for row in first),
                   paid=sum(row['paid'] for row in first), batches=sum(row['batches'] for row in first),
                   retained=max(row['retained'] for row in first), seconds=values['elapsed_ns'] / 1e9,
                   model_seconds=values['target_ns'] / 1e9, low_seconds=min(totals) / 1e9,
                   high_seconds=max(totals) / 1e9, p95_ms=np.quantile([row['elapsed_ns'] for row in selected], .95) / 1e6)