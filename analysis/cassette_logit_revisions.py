"""R231. Demand on the distinct previous-document misses, not all repeated words."""

from collections import defaultdict
from hashlib import sha256
from typing import NamedTuple

import numpy as np
import torch

from analysis.cassette_draft import corpus
from analysis.cassette_execution_report import rows
from analysis.cassette_invalidation_history import DOCUMENTS, keys, snapshots
from analysis.cassette_logit import CONTEXT, PRIOR, Site, logits
from analysis.cassette_logit_omission import audit
from analysis.cassette_logit_radius import RESERVE, direct


HALF = CONTEXT // 2


class Revision(NamedTuple):
    document: str
    version: int
    stats: dict
    site: Site
    novel: np.ndarray
    truth: np.ndarray


def stack(words):
    return np.frombuffer(b''.join(words), np.uint8).reshape(-1, CONTEXT).astype(np.int64)


def neighbors(old, missing):
    """Return the earliest exact one-edit neighbor for each missing word, if any."""
    index = defaultdict(list)
    for start, word in enumerate(old):
        index[0, word[:HALF]].append(start)
        index[1, word[HALF:]].append(start)
    owners = np.full(len(missing), -1, int)
    checks = 0
    for offset, word in enumerate(missing):
        best = len(old)
        for candidates in (index.get((0, word[:HALF]), ()), index.get((1, word[HALF:]), ())):
            for start in candidates:
                if start >= best:
                    break
                checks += 1
                delta = int.from_bytes(old[start], 'little') ^ int.from_bytes(word, 'little')
                if not delta:
                    raise ValueError('exact input reached the change-only reader')
                first = ((delta & -delta).bit_length() - 1) // 8
                if delta >> (8 * (first + 1)) == 0:
                    best = start
                    break
        if best < len(old):
            owners[offset] = best
    return owners, checks, len(index)


def revision_inputs(document, version, old, current, answers, history, reference):
    earlier = set(old)
    new = list(dict.fromkeys(word for word in current if word not in earlier))
    fresh = np.array([word not in history for word in new], bool)
    if len(new) != int(reference['previous_shared']) or fresh.sum() != int(reference['history']):
        raise ValueError('changed exact cache accounting')
    owners, checks, buckets = neighbors(old, new)
    valid = owners >= 0
    source, cursor = np.unique(owners[valid], return_inverse=True)
    baseline = stack([old[start] for start in source])
    requested = stack([new[index] for index in np.flatnonzero(valid)])
    diff = requested != baseline[cursor]
    if not (diff.sum(axis=1) == 1).all():
        raise ValueError('not a single edit')
    position = diff.argmax(axis=1)
    old_answers = np.array([answers[old[start]] for start in source], np.uint8)
    truth = np.array([answers[new[index]] for index in np.flatnonzero(valid)], np.uint8)
    site = Site(document, version, baseline, old_answers, cursor, position, requested)
    stats = dict(document=document, version=version, prior=len(old), misses=len(new), cold=int(fresh.sum()),
                 eligible=int(valid.sum()), templates=len(source), cold_eligible=int(fresh[valid].sum()),
                 candidates=checks, buckets=buckets, offsets=2 * len(old), key_bytes=HALF * buckets)
    return Revision(document, version, stats, site, fresh[valid], truth)


def revisions(model):
    alphabet = corpus()[0]
    versions = {(row['document'], int(row['version'])): row for row in rows(PRIOR / 'versions.csv')}
    updates = {(row['document'], int(row['version'])): row for row in rows(PRIOR / 'revisions.csv')}
    for document in DOCUMENTS:
        old = None
        answers = {}
        for meta, text in snapshots(document, alphabet):
            version = meta['version']
            registered = versions.pop((document, version))
            if any(registered[key] != str(value) for key, value in meta.items()):
                raise ValueError('snapshot changed since R215')
            current = keys(text)
            history = set(answers)
            novel = list(dict.fromkeys(word for word in current if word not in history))
            for start in range(0, len(novel), 256):
                batch = novel[start:start + 256]
                answers.update(zip(batch, logits(model, stack(batch)).argmax(axis=1).tolist()))
            if sha256(bytes(answers[word] for word in current)).hexdigest() != registered['answers']:
                raise ValueError('R215 reference changed')
            if old is not None:
                yield revision_inputs(document, version, old, current, answers, history, updates.pop((document, version)))
            old = current
    if versions or updates:
        raise ValueError('missing local revisions')


@torch.inference_mode()
def score_revision(revision, model, reader):
    site = revision.site
    if not len(site.current):
        return dict(**revision.stats, flips=0, third=0, rows=0, old=0, proxy=0, new_winner=0, exact=0, retry=0,
                    skipped=0, cold_skipped=0, cold_old=0, late=0, max_error=0.)
    cursor = torch.from_numpy(site.cursor)
    previous = torch.from_numpy(site.baseline)
    current = torch.from_numpy(site.current)
    old = logits(model, site.baseline)
    scores = logits(model, site.current)
    np.testing.assert_array_equal(old.argmax(axis=1), site.answers)
    np.testing.assert_array_equal(scores.argmax(axis=1), revision.truth)
    reference = torch.from_numpy(revision.truth.astype(np.int64))
    exact = direct(reader.model, current)
    original = direct(reader.model, previous)
    error = max(abs(original.logits.numpy() - old).max(), abs(exact.logits.numpy() - scores).max())
    if error >= RESERVE:
        raise ValueError('numerical reserve exhausted')
    cache = reader.cache(previous)
    if reader.patch(cache.state, cursor, current).unstable.any():
        raise ValueError('cancellation needs separate accounting')
    result = reader.decide(cache, cursor, current, limit=1.)
    counts = audit(result, exact.attended, reference, cache.radius.winner[cursor])
    if not torch.equal(exact.logits.argmax(dim=1), reference) or not np.array_equal(cache.radius.winner.numpy(), site.answers):
        raise ValueError('direct control changed the winner')
    fresh = torch.from_numpy(revision.novel)
    flips = revision.truth != site.answers[site.cursor]
    runner = np.argsort(-old, axis=1, kind='stable')[site.cursor, 1]
    motion = exact.attended - original.attended[cursor]
    late = torch.linalg.vector_norm(motion - motion.mean(dim=-1, keepdim=True), dim=-1) < cache.radius.attended[cursor]
    if (late & (reference != cache.radius.winner[cursor])).any():
        raise ValueError('incorrect late gate')
    return dict(**revision.stats, flips=int(flips.sum()), third=int((flips & (revision.truth != runner)).sum()),
                rows=int((CONTEXT - site.position).sum()), old=counts['old'], proxy=counts['proxy'],
                new_winner=counts['new_winner'], exact=counts['exact'], retry=counts['retry'], skipped=counts['skipped'],
                cold_skipped=int(result.omitted[fresh & ~result.retry].sum()), cold_old=int((fresh & result.old).sum()),
                late=int(late.sum()), max_error=error)