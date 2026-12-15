"""R217. Simultaneous aligned change notifications, separate from digital revisions."""

from itertools import combinations
from math import comb

import numpy as np

from analysis.cassette_exception import SIZE
from analysis.cassette_invalidation import CENTER, CONTEXT, SPAN
from simulations.cassette_chord import LIMIT


POSITIONS = np.delete(np.arange(SPAN), CENTER)
STARTS = np.arange(CONTEXT)
BITS = np.uint32(1) << STARTS.astype(np.uint32)
FULL = (1 << CONTEXT) - 1
LEGAL = np.isin(np.arange(SIZE), POSITIONS)
WIDTHS = (1, 2, 4, 8, 16, CONTEXT)
BYTE_COUNTS = np.array([bin(value).count('1') for value in range(256)], np.uint8)


def incidence():
    site = np.arange(SIZE)[:, None]
    dirty = LEGAL[:, None] & (site >= STARTS) & (site < STARTS + CONTEXT)
    return dirty.astype(np.uint32) @ BITS


def nearest(ids):
    if ids.ndim != 2 or ids.shape[1] not in range(1, LIMIT + 1) or not np.isin(ids, POSITIONS).all():
        raise ValueError('expected one to four aligned flank positions')
    if (np.diff(np.sort(ids, axis=1), axis=1) == 0).any():
        raise ValueError('duplicate tone')
    left = np.where(ids < CENTER, ids + 1, 0).max(axis=1)
    right = np.where(ids > CENTER, ids - CENTER, CONTEXT).min(axis=1)
    prefix = (1 << left.astype(np.int64)) - 1
    tail = FULL ^ ((1 << right.astype(np.int64)) - 1)
    return (prefix | tail).astype(np.uint32)


def count_bits(words):
    data = np.ascontiguousarray(words, np.uint32).view(np.uint8).reshape(-1, 4)
    return BYTE_COUNTS[data].sum(axis=1, dtype=int)


def layout(width):
    masks = incidence()
    if width == 0:
        return [(np.array([site]), int(masks[site])) for site in POSITIONS]
    if width not in WIDTHS:
        raise ValueError('unknown window grouping')
    outputs = [((1 << width) - 1) << shift for shift in range(0, CONTEXT, width)]
    return [(np.flatnonzero(masks & value), value) for value in outputs]


def straps(width):
    outputs = np.zeros(SIZE, np.uint32)
    for ids, value in layout(width):
        outputs[ids] |= value
    return outputs


def domain():
    table = incidence()
    for size in range(1, LIMIT + 1):
        count = comb(len(POSITIONS), size)
        flat = (site for group in combinations(POSITIONS, size) for site in group)
        supports = np.fromiter(flat, np.int16, count=count * size).reshape(-1, size)
        reference = nearest(supports)
        np.testing.assert_array_equal(reference, np.bitwise_or.reduce(table[supports], axis=1))
        dirty = count_bits(reference)
        for width in (0, *WIDTHS):
            predicted = np.bitwise_or.reduce(straps(width)[supports], axis=1)
            if (reference & ~predicted).any() or (width <= 1 and (reference != predicted).any()):
                raise ValueError('missed a changed window')
            added = count_bits(predicted ^ reference)
            yield dict(size=size, width=width, sets=count, results=len(np.unique(reference)),
                       masks=len(np.unique(predicted)), all_dirty=(reference == FULL).sum(),
                       dirty=dirty.sum(), extra=added.sum(), max_extra=added.max(),
                       exact=(added == 0).sum(), clean=(CONTEXT - dirty).sum())


def incompatible():
    """Diagonal witnesses: a common OR channel for two would set an incorrect bit."""
    truth = incidence()
    sites = np.r_[np.arange(CENTER), SPAN - 1]
    marked = (truth[sites, None] & BITS) != 0
    if not np.array_equal(marked & marked.T, np.eye(CONTEXT, dtype=bool)):
        raise ValueError('witness pair covered by one rectangle')
    for age, site in enumerate(sites):
        yield dict(age=age, site=site, word=truth[site])