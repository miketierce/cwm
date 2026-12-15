"""R215. Replay immutable, local first-parent versions of the same technical documents."""

import hashlib
import os
import subprocess

import numpy as np

from analysis.cassette_draft import CONTEXT, ROOT, contexts, corpus
from analysis.cassette_exception_holdout import encode
from analysis.cassette_invalidation import infer
from analysis.cassette_invalidation_splice import damage, edges, fragments, owners, splices, verify_runs


PARENT = 'b23dcff'
DOCUMENTS = ('readme.md', 'INDEX.md', 'paper/v18.md', 'paper/cwm_core.md', 'paper/cwm_advanced.md', 'paper/v19r.md')


def git(*args):
    return subprocess.check_output(['git', '--no-pager', '--no-replace-objects', *args], cwd=ROOT,
                                   env=dict(os.environ, GIT_NO_LAZY_FETCH='1'))


def snapshots(path, alphabet):
    revisions = git('log', '--first-parent', '--reverse', '--format=%H', PARENT, '--', path).decode().splitlines()
    if len(revisions) < 2:
        raise ValueError(f'need original version and at least one revision for {path}')
    for index, commit in enumerate(revisions):
        blob = git('rev-parse', f'{commit}:{path}').decode().strip()
        raw = git('cat-file', 'blob', blob)
        ids = encode(raw, alphabet).astype(np.uint8).tobytes()
        yield dict(document=path, version=index, commit=commit, blob=blob, sha256=hashlib.sha256(raw).hexdigest(),
                   raw=len(raw), outside=len(raw.translate(None, alphabet.tobytes())), symbols=len(ids),
                   normalized=hashlib.sha256(ids).hexdigest()), ids


def keys(ids):
    return [ids[start:start + CONTEXT] for start in range(len(ids) - CONTEXT + 1)]


def reference(inputs, history, predict):
    novel = list(dict.fromkeys(word for word in inputs if word not in history))
    windows = np.frombuffer(b''.join(novel), np.uint8).reshape(-1, CONTEXT)
    history.update(zip(novel, infer(windows, predict)))
    return np.array([history[word] for word in inputs], np.uint8), len(novel)


def aligned(old, new, runs):
    checked = verify_runs(old, new, runs)
    changes = list(splices(old, new, checked))
    previous = owners(old, new, checked)
    np.testing.assert_array_equal(damage(len(new), changes), previous < 0)
    return previous, changes


def refresh(old, new, prior, expected, history_misses, predict):
    source, current = keys(old), keys(new)
    lookup = {word: index for index, word in enumerate(source)}
    offset = np.array([index if index < len(source) and source[index] == word else -1
                       for index, word in enumerate(current)], int)
    whole, _ = aligned(old, new, edges(old, new))
    multiple, changes = aligned(old, new, fragments(old, new))
    previous = np.array([lookup.get(word, -1) for word in current], int)
    plans = dict(full=np.full(len(current), -1, int), offset=offset, edges=whole, splice=multiple, previous=previous)
    overlap = min(len(current), len(source))
    stale = np.count_nonzero(prior[:overlap] != expected[:overlap])
    stats = dict(windows=len(current), unique=len(set(current)), previous_windows=len(source),
                 compared=overlap, stale=stale, joins=len(changes),
                 inserted=sum(start == stop for start, stop, _, _ in changes),
                 deleted=sum(start == stop for _, _, start, stop in changes),
                 shifted=((multiple >= 0) & (multiple != np.arange(len(current)))).sum(),
                 rescued=((multiple < 0) & (previous >= 0)).sum(), history=history_misses)
    for name, mapping in plans.items():
        if any(owner >= 0 and source[owner] != word for owner, word in zip(mapping, current)):
            raise ValueError('misaligned context')
        selected = mapping >= 0
        np.testing.assert_array_equal(prior[mapping[selected]], expected[selected])
        pending = {word for word, valid in zip(current, selected) if not valid}
        copied = {word for word, valid in zip(current, selected) if valid}
        stats[name] = int((~selected).sum())
        stats[name + '_distinct'] = len(pending)
        stats[name + '_shared'] = len(pending - copied)
    if not history_misses <= stats['previous_shared'] <= stats['splice_shared'] <= stats['splice']:
        raise ValueError('exact cache failed to include shifted copies')
    valid = multiple >= 0
    answers = np.empty(len(current), np.uint8)
    answers[valid] = prior[multiple[valid]]
    if (~valid).any():
        requests = contexts(np.frombuffer(new, np.uint8))[~valid]
        answers[~valid] = infer(requests, predict, 113)
    np.testing.assert_array_equal(answers, expected)
    stats['errors'] = (answers != expected).sum()
    return stats, changes


def revisions(predict):
    versions, updates, changes = [], [], []
    alphabet = corpus()[0]
    if alphabet[0] != ord('\n'):
        raise ValueError('unexpected newline ID')
    for path in DOCUMENTS:
        history = {}
        old = prior = None
        for record, current in snapshots(path, alphabet):
            inputs = keys(current)
            expected, misses = reference(inputs, history, predict)
            versions.append(dict(**record, windows=len(inputs), distinct=len(set(inputs)), novel=misses,
                                 answers=hashlib.sha256(expected.tobytes()).hexdigest()))
            if old is not None:
                label = dict(document=path, version=record['version'])
                result, seams = refresh(old, current, prior, expected, misses, predict)
                updates.append(dict(**label, **result))
                for first, last, start, stop in seams:
                    changes.append(dict(**label, old_start=first, old_stop=last, start=start, stop=stop,
                                        dirty_start=max(0, start - CONTEXT + 1), dirty_stop=min(stop, len(inputs))))
            old, prior = current, expected
    return versions, updates, changes