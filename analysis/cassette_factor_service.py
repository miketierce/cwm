"""R239. Downstream checks on the same three frozen first-ID services."""

from hashlib import sha256
from typing import NamedTuple

import numpy as np
import torch

from analysis.cassette_chord import PRIOR as RUNS
from analysis.cassette_draft import contexts, corpus
from analysis.cassette_exception import FROZEN
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_alarm import unpack
from analysis.cassette_invalidation_history import DOCUMENTS, keys, reference, snapshots
from analysis.cassette_logit import CONTEXT, PRIOR as HISTORY, SIZE, sites
from analysis.cassette_logit_revisions import stack
from analysis.cassette_logit_study import OUTPUT as PRIOR
from analysis.cassette_run_gate import WORDS, expand


BATCH = 256
SEED = 20261227
CHALLENGE = 131072


class Job(NamedTuple):
    suite: str
    source: str
    block: int
    tokens: torch.Tensor
    truth: np.ndarray


def edits():
    images = {(row['sample'], int(row['block'])): row for row in rows(PRIOR / 'literal.csv')}
    for site in sites():
        entry = images.pop((site.sample, site.block))
        labels = unpack(bytes.fromhex(entry['dense']), 7, len(site.current))
        positions = site.position - (site.position > CONTEXT - 1 - site.cursor)
        truth = labels[site.cursor * (CONTEXT - 1) + positions]
        yield Job('edits', site.sample, site.block, torch.from_numpy(site.current), truth)
    if images:
        raise ValueError('missing R225 sites')


def revisions(model):
    alphabet = corpus()[0]
    registry = {(row['document'], int(row['version'])): row for row in rows(HISTORY / 'versions.csv')}
    counts = {(row['document'], int(row['version'])): int(row['misses']) for row in rows(PRIOR / 'revision.csv')}

    def predict(values):
        return model(torch.from_numpy(values))[:, -1].argmax(-1).numpy()

    for document in DOCUMENTS:
        history = {}
        previous = None
        for record, text in snapshots(document, alphabet):
            key = document, record['version']
            saved = registry.pop(key)
            current = keys(text)
            truth, _ = reference(current, history, predict)
            if any(saved[name] != str(value) for name, value in record.items()) or sha256(truth.tobytes()).hexdigest() != saved['answers']:
                raise ValueError('different R215 revision or predictions')
            if previous is not None:
                missing = list(dict.fromkeys(word for word in current if word not in previous))
                if len(missing) != counts.pop(key):
                    raise ValueError('different revision population')
                yield Job('revisions', *key, torch.from_numpy(stack(missing)), np.array([history[word] for word in missing], int))
            previous = set(current)
    if registry or counts:
        raise ValueError('missing saved versions')


def runs():
    with np.load(RUNS / 'images.npz', allow_pickle=False) as saved:
        truth = saved['dense']
    if len(truth) != WORDS:
        raise ValueError('changed two-run image')
    for start in range(0, WORDS, BATCH * 16):
        keys = np.arange(start, min(start + BATCH * 16, WORDS))
        yield Job('runs', 'R160', start, torch.from_numpy(expand(keys)), truth[keys])


def jobs(model):
    yield from edits()
    yield from revisions(model)
    yield from runs()


def challenge(model, registered):
    seen = {word for job in registered for word in map(bytes, job.tokens.numpy().astype(np.uint8))}
    _, (_, middle, final) = corpus()
    random = np.random.default_rng(SEED).integers(SIZE, size=(CHALLENGE, CONTEXT), dtype=np.int64)
    with np.load(FROZEN / 'target/answers.npz', allow_pickle=False) as saved:
        for source, inputs in (('compilation', contexts(middle)), ('text', contexts(final)), ('random', random)):
            for first in range(0, len(inputs), BATCH * 16):
                group = inputs[first:first + BATCH * 16]
                keep = []
                for index, word in enumerate(map(bytes, group.astype(np.uint8))):
                    if word not in seen:
                        seen.add(word)
                        keep.append(index)
                if not keep:
                    continue
                tokens = torch.from_numpy(group[keep].copy())
                truth = (calculate(lambda batch: model(batch)[:, -1], tokens).argmax(-1).numpy()
                         if source == 'random' else saved[source][first + np.array(keep), 0])
                yield Job('challenge', source, first, tokens, truth)


def calculate(predict, tokens):
    if not len(tokens):
        return torch.empty(0, SIZE)
    return torch.cat([predict(tokens[start:start + BATCH]) for start in range(0, len(tokens), BATCH)])


def measure_scores(job, expected, actual, reader):
    if not torch.isfinite(actual).all() or actual.shape != expected.shape:
        raise ValueError('invalid logit output')
    reference = expected.argmax(-1)
    returned = actual.argmax(-1)
    errors = reference != returned
    absolute = (actual.double() - expected.double()).abs()
    gaps = expected.topk(2, dim=-1).values
    lead = gaps[:, 0] - gaps[:, 1]
    index = int(lead.masked_fill(~errors, -torch.inf).argmax()) if errors.any() else None
    return dict(suite=job.suite, source=job.source, block=job.block, reader=reader, cases=len(expected),
                different=int(absolute.any(dim=-1).sum()), peak=float(absolute.max()) if len(expected) else 0.,
                errors=int(errors.sum()), witness=index, gap=float(lead[index]) if index is not None else None,
                before=int(reference[index]) if index is not None else None,
                after=int(returned[index]) if index is not None else None)


@torch.inference_mode()
def evaluate(job, readers):
    scores = {reader.name: calculate(reader.predict, job.tokens) for reader in readers}
    winners = {name: value.argmax(-1).numpy() for name, value in scores.items()}
    records = []
    for name, values in scores.items():
        record = measure_scores(job, scores['original'], values, name)
        record['archive_errors'] = int(np.count_nonzero(winners[name] != job.truth))
        records.append(record)
    return scores, winners, records