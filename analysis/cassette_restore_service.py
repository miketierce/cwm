"""R249. Compare retained activations, arithmetic replay and restart on the same decisions."""

from collections import Counter
from itertools import chain

import numpy as np
import torch
from torch.nn import functional as functional

from analysis.cassette_draft import contexts, corpus
from analysis.cassette_execution_report import rows
from analysis.cassette_factor import Service, as_parts
from analysis.cassette_factor_host import build, digest
from analysis.cassette_factor_live import validate
from analysis.cassette_factor_precision import WIDTH
from analysis.cassette_factor_retry import LIMITS, resident
from analysis.cassette_factor_service import BATCH, Job, challenge, jobs
from analysis.cassette_factor_tie import signed_gap
from analysis.cassette_logit import CONTEXT
from analysis.cassette_logit_radius import first_layer
from analysis.cassette_restore import (
    PRIOR, attention_rows, fast_tail, flagged, fresh_parts, full_tail, hidden_rows,
)
from analysis.cassette_restore_order import Ordered, different


TRAINING = 131072
READERS = (*LIMITS, 'ordered', 'direct')
PATHS = ('tail', 'native', 'restart')
HIDDEN_BYTES = CONTEXT * WIDTH * 4


class Direct(Service):
    def __init__(self, model):
        super().__init__(model, 'last32')
        self.name = 'direct'

    def gather(self, tokens):
        layer = self.model.layers[0]
        raw = self.model.token(tokens) + self.model.position.weight
        projected = functional.linear(layer.norm1(raw), self.attention.in_proj_weight, self.attention.in_proj_bias)
        return as_parts(raw, projected, self.attention)

    def inventory(self):
        return dict(Service(self.model, 'last32').inventory(), reader=self.name)


def prepare(model, name):
    if name == 'ordered':
        return Ordered(model)
    if name == 'direct':
        return Direct(model)
    return build(model, name)


def prices(reader):
    numbers = reader.inventory()
    installed = numbers['deployed']
    restart = (resident(reader)['retained'] if reader.name in LIMITS else
               numbers['original'] + (numbers['first_bytes'] if reader.name == 'ordered' else 0))
    return dict(reader=reader.name, first=numbers['first_bytes'], common=numbers['common_bytes'],
                replay=installed, restart=restart, removable=restart - installed, build_mac=numbers['build_mac'])


def replay_native(reader, tokens):
    parts = fresh_parts(reader.model, tokens) if reader.name in ('last32', 'direct') else reader.gather(tokens)
    return full_tail(reader.model, attention_rows(reader.model, parts))


def select(scores, name):
    return flagged(scores, name if name in LIMITS else 'packed32')


def registered_jobs(model):
    known = list(jobs(model))
    index = {(row['suite'], row['source'], int(row['block'])): row for row in rows(PRIOR / 'jobs.csv')}
    for job in chain(known, challenge(model, known)):
        saved = index.pop((job.suite, job.source, job.block))
        if (saved['inputs'] != digest(job.tokens) or saved['answers'] != digest(job.truth)
                or len(job.truth) != int(saved['cases']) or saved['original'] != saved['answers']):
            raise ValueError('changed R245 job')
        yield job
    if index:
        raise ValueError('missing R245 job')


def training_jobs(model, known, count=TRAINING):
    seen = {word for job in known for word in map(bytes, job.tokens.numpy().astype(np.uint8))}
    inputs = contexts(corpus()[1][0])
    words = []
    for window in inputs:
        key = window.astype(np.uint8).tobytes()
        if key not in seen:
            seen.add(key)
            words.append(window)
            if len(words) == count:
                break
    if len(words) != count:
        raise ValueError('insufficient distinct training windows')
    for start in range(0, count, BATCH * 16):
        tokens = torch.from_numpy(np.stack(words[start:start + BATCH * 16]))
        truth = torch.cat([model(batch)[:, -1].argmax(-1) for batch in tokens.split(BATCH)]).numpy()
        yield Job('training', 'training', start, tokens, truth)


def counters():
    fields = ['cases', 'raw', 'flagged', 'unflagged', 'max_batch', 'max_flagged', 'retained', 'copied', 'regather']
    fields.extend(f'{path}_{suffix}' for path in PATHS for suffix in ('repaired', 'broken', 'errors'))
    return Counter(dict.fromkeys(fields, 0))


def evaluate_batch(reader, tokens, target, totals):
    model = reader.model
    hidden = hidden_rows(reader, tokens)
    raw = fast_tail(model, hidden)
    selected = select(raw, reader.name)
    errors = raw.argmax(-1) != target
    totals['cases'] += len(tokens)
    totals['raw'] += int(errors.sum())
    totals['flagged'] += len(selected)
    totals['max_batch'] = max(totals['max_batch'], len(tokens))
    totals['max_flagged'] = max(totals['max_flagged'], len(selected))
    totals['retained'] = totals['max_batch'] * HIDDEN_BYTES
    totals['copied'] = totals['max_flagged'] * HIDDEN_BYTES
    totals['regather'] = totals['max_flagged'] * 4 * HIDDEN_BYTES
    values = {}
    if len(selected):
        active = tokens[selected]
        values['tail'] = full_tail(model, hidden[selected])
        values['native'] = replay_native(reader, active)
        values['restart'] = model(active)[:, -1]
    before = errors[selected]
    unflagged = errors.clone()
    unflagged[selected] = False
    leftover = int(unflagged.sum())
    totals['unflagged'] += leftover
    for name in PATHS:
        after = values[name].argmax(-1) != target[selected] if len(selected) else before
        totals[name + '_repaired'] += int((before & ~after).sum())
        totals[name + '_broken'] += int((~before & after).sum())
        totals[name + '_errors'] += leftover + int(after.sum())
    for index in torch.nonzero(unflagged).flatten().tolist():
        yield witness(index, target, raw, {}, None)
    if values:
        exceptional = before.clone()
        for scores in values.values():
            exceptional |= scores.argmax(-1) != target[selected]
        for offset in torch.nonzero(exceptional).flatten().tolist():
            yield witness(int(selected[offset]), target, raw, values, offset)


def witness(index, target, raw, values, offset):
    answer = int(target[index])
    result = dict(index=index, reference=answer, flagged=int(offset is not None), raw=int(raw[index].argmax()),
                  gap=signed_gap(raw[index], answer))
    for path in PATHS:
        scores = raw[index] if offset is None else values[path][offset]
        result[path] = int(scores.argmax())
        result[path + '_gap'] = signed_gap(scores, answer)
    return result


@torch.inference_mode()
def assess(model, job, readers, files, prior=None):
    validate(job.tokens)
    label = dict(suite=job.suite, source=job.source, block=job.block)
    counts = {name: counters() for name in readers}
    exact = dict(hidden=0, logits=0, errors=0)
    repeated = {}
    for start in range(0, len(job.tokens), BATCH):
        group = slice(start, start + BATCH)
        tokens = job.tokens[group]
        target = torch.from_numpy(job.truth[group].astype(np.int64))
        reference = model(tokens)[:, -1]
        if not torch.equal(reference.argmax(-1), target):
            raise ValueError('changed canonical IDs')
        ordered = attention_rows(model, readers['ordered'].gather(tokens))
        actual = full_tail(model, ordered)
        exact['hidden'] += different(ordered, first_layer(model, tokens))
        exact['logits'] += different(actual, reference)
        exact['errors'] += int((actual.argmax(-1) != target).sum())
        for name, reader in readers.items():
            for record in evaluate_batch(reader, tokens, target, counts[name]):
                index = record.pop('index')
                key = digest(tokens[index])
                signature = (name, key, *record.values())
                if job.suite == 'shapes' and signature in repeated:
                    repeated[signature]['copies'] += 1
                    continue
                entry = dict(**label, reader=name, sha256=key, offset=start + index, copies=1, **record)
                files['witnesses'].append(entry)
                if job.suite == 'shapes':
                    repeated[signature] = entry
    files['jobs'].append(dict(**label, cases=len(job.tokens), inputs=digest(job.tokens), answers=digest(job.truth), **exact))
    for name, totals in counts.items():
        if prior is not None and name in LIMITS and job.suite not in ('training', 'shapes'):
            saved = prior.pop((job.suite, job.source, job.block, name))
            for key, field in (('cases', 'cases'), ('raw', 'raw'), ('flagged', 'retries'), ('restart_errors', 'errors')):
                if totals[key] != int(saved[field]):
                    raise ValueError('changed R244 decision or retry count')
        for path in PATHS:
            if totals[path + '_errors'] != totals['raw'] - totals[path + '_repaired'] + totals[path + '_broken']:
                raise ValueError('unreconciled selection')
        files['service'].append(dict(**label, reader=name, **totals))