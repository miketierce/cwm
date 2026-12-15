"""R214. Map only windows entirely within a verified constant-shift run."""

from difflib import SequenceMatcher

import numpy as np

from analysis.cassette_draft import CONTEXT


def edges(old, new, source=0, target=0):
    limit = min(len(old), len(new))
    left = 0
    while left < limit and old[left] == new[left]:
        left += 1
    right = 0
    while right < limit - left and old[-right - 1] == new[-right - 1]:
        right += 1
    if left:
        yield source, target, left
    if right:
        yield source + len(old) - right, target + len(new) - right, right


def lines(ids):
    """ID zero is newline. Other IDs can have the byte values of ASCII line breaks."""
    parts = ids.split(b'\x00')
    records = [part + b'\x00' for part in parts[:-1]]
    if parts[-1]:
        records.append(parts[-1])
    offsets = np.cumsum([0] + list(map(len, records)))
    return records, offsets


def fragments(old, new):
    before, prefix = lines(old)
    after, suffix = lines(new)
    for tag, first, last, start, stop in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        source, target = int(prefix[first]), int(suffix[start])
        if tag == 'equal':
            yield source, target, int(prefix[last]) - source
        else:
            yield from edges(old[source:prefix[last]], new[target:suffix[stop]], source, target)


def verify_runs(old, new, runs):
    merged = []
    source_end = target_end = 0
    for source, target, length in runs:
        if (length < 0 or source < source_end or target < target_end or source + length > len(old)
                or target + length > len(new) or old[source:source + length] != new[target:target + length]):
            raise ValueError('invalid or unverified alignment')
        if not length:
            continue
        if merged and (source, target) == (source_end, target_end):
            prior, current, count = merged.pop()
            merged.append((prior, current, count + length))
        else:
            merged.append((source, target, length))
        source_end, target_end = source + length, target + length
    return merged


def splices(old, new, runs):
    source_end = target_end = 0
    for source, target, length in [*runs, (len(old), len(new), 0)]:
        if (source_end, target_end) != (source, target):
            yield source_end, source, target_end, target
        source_end, target_end = source + length, target + length


def owners(old, new, runs):
    count = max(0, len(new) - CONTEXT + 1)
    lookup = np.full(count, -1, int)
    for source, target, length in runs:
        complete = length - CONTEXT + 1
        if complete > 0:
            lookup[target:target + complete] = np.arange(source, source + complete)
    return lookup


def damage(length, changes):
    count = max(0, length - CONTEXT + 1)
    flags = np.zeros(count, bool)
    for _, _, start, stop in changes:
        flags[max(0, start - CONTEXT + 1):min(count, stop)] = True
    return flags