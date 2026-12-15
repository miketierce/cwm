"""R216. A sampled index of offsets with exact full-window confirmation."""

from bisect import bisect_left, bisect_right
from collections import defaultdict

import numpy as np

from analysis.cassette_draft import CONTEXT, corpus
from analysis.cassette_invalidation_history import DOCUMENTS, aligned, keys, snapshots
from analysis.cassette_invalidation_splice import damage, fragments


STEPS = (1, 4, 8, 16, 24, 32)


class Anchors:
    def __init__(self, previous, step):
        if not 1 <= step <= CONTEXT or len(previous) >= 2 ** 32:
            raise ValueError('invalid stride or document size')
        self.previous = previous
        self.step = step
        self.length = CONTEXT + 1 - step
        positions = range(0, len(previous) - self.length + 1, step)
        ordered = sorted(positions, key=lambda pos: previous[pos:pos + self.length])
        self.offsets = np.asarray(ordered, dtype='<u4').tobytes()
        self.probes = self.candidates = self.comparisons = 0

    def __len__(self):
        return len(self.offsets) // 4

    def position(self, index):
        return int.from_bytes(self.offsets[4 * index:4 * index + 4], 'little')

    def __getitem__(self, index):
        start = self.position(index)
        return self.previous[start:start + self.length]

    def find(self, word):
        if len(word) != CONTEXT:
            raise ValueError('expected a complete input')
        for offset in range(self.step):
            anchor = word[offset:offset + self.length]
            self.probes += 1
            first = bisect_left(self, anchor)
            if first == len(self) or self[first] != anchor:
                continue
            for item in range(first, bisect_right(self, anchor, lo=first)):
                self.candidates += 1
                start = self.position(item) - offset
                if 0 <= start <= len(self.previous) - CONTEXT:
                    self.comparisons += 1
                    if self.previous[start:start + CONTEXT] == word:
                        return start
        return -1


def unresolved(new, mapping):
    """Pending duplicates share one search, including answers already copied elsewhere."""
    pending = defaultdict(list)
    for index in np.flatnonzero(mapping < 0):
        pending[new[index:index + CONTEXT]].append(index)
    if pending:
        for index in np.flatnonzero(mapping >= 0):
            word = new[index:index + CONTEXT]
            if word in pending:
                mapping[pending.pop(word)] = mapping[index]
                if not pending:
                    break
    return pending


def resolve(new, mapping, search):
    pending = unresolved(new, mapping)
    missing = []
    for word, indices in pending.items():
        owner = search(word)
        if owner >= 0:
            mapping[indices] = owner
        else:
            missing.append(indices)
    return len(pending), missing


def compare(old, new, steps=STEPS):
    initial, _ = aligned(old, new, fragments(old, new))
    words = keys(new)
    exact = set(keys(old))
    expected = np.array([word in exact for word in words], bool)
    for step in steps:
        mapping = initial.copy()
        index = Anchors(old, step) if step else None
        queries, pending = resolve(new, mapping, index.find if index is not None else old.find)
        np.testing.assert_array_equal(mapping >= 0, expected)
        if any(owner >= 0 and old[owner:owner + CONTEXT] != word for owner, word in zip(mapping, words)):
            raise ValueError('partial anchor accepted')
        yield dict(step=step, length=index.length if step else 0, text=len(old), labels=max(0, len(old) - CONTEXT + 1),
                   index=len(index.offsets) if step else 0, queries=queries, hits=queries - len(pending),
                   paid=len(pending), probes=index.probes if step else queries,
                   candidates=index.candidates if step else None, comparisons=index.comparisons if step else None)


def audit(updates):
    alphabet = corpus()[0]
    expected = {(row['document'], row['version']): row for row in updates}
    for name in DOCUMENTS:
        versions = snapshots(name, alphabet)
        _, old = next(versions)
        for meta, new in versions:
            version = meta['version']
            reference = expected[name, version]
            for record in compare(old, new, (0, *STEPS)):
                if record['paid'] != reference['previous_shared'] or record['queries'] != reference['splice_shared']:
                    raise ValueError('different paid program')
                yield dict(document=name, version=version, **record)
            old = new


def reverse(old, new, mapping, changes, mode):
    """Once retained keys have propagated, only discarded old windows can help."""
    if mode not in ('scan', 'inverse', 'lost_only'):
        raise ValueError('unknown reverse lookup')
    pending = defaultdict(list)
    for index in np.flatnonzero(mapping < 0).tolist():
        pending[new[index:index + CONTEXT]].append(index)
    initial = len(pending)
    propagated = 0
    if mode == 'inverse' and pending:
        for index in np.flatnonzero(mapping >= 0).tolist():
            propagated += 1
            recipients = pending.pop(new[index:index + CONTEXT], None)
            if recipients is not None:
                mapping[recipients] = mapping[index]
                if not pending:
                    break
    remaining = len(pending)
    if mode == 'scan':
        candidates = range(max(0, len(old) - CONTEXT + 1))
    else:
        backwards = ((start, stop, first, last) for first, last, start, stop in changes)
        candidates = np.flatnonzero(damage(len(old), backwards)).tolist()
    probes = 0
    for index in candidates:
        if not pending:
            break
        probes += 1
        recipients = pending.pop(old[index:index + CONTEXT], None)
        if recipients is not None:
            mapping[recipients] = index
    counts = dict(initial=initial, propagated=propagated, clean_hits=initial - remaining, eligible=len(candidates),
                  probes=probes, old_hits=remaining - len(pending), paid=len(pending))
    return counts, list(pending.values())


def reverse_audit(updates):
    alphabet = corpus()[0]
    expected = {(row['document'], row['version']): row for row in updates}
    for name in DOCUMENTS:
        versions = snapshots(name, alphabet)
        _, old = next(versions)
        for meta, new in versions:
            version = meta['version']
            reference = expected[name, version]
            initial, changes = aligned(old, new, fragments(old, new))
            for mode in ('scan', 'inverse', 'lost_only'):
                mapping = initial.copy()
                counts, pending = reverse(old, new, mapping, changes, mode)
                for target in np.flatnonzero((initial < 0) & (mapping >= 0)):
                    source = mapping[target]
                    if old[source:source + CONTEXT] != new[target:target + CONTEXT]:
                        raise ValueError('incorrect reverse match')
                extra = len(pending) - reference['previous_shared']
                if extra < 0 or (mode != 'lost_only' and extra) or counts['initial'] != reference['splice_distinct']:
                    raise ValueError('missing old answers')
                yield dict(document=name, version=version, mode=mode, **counts, extra=extra,
                           keys_bytes=counts['initial'] * CONTEXT, slot_bytes=reference['splice'] * 4)
            old = new