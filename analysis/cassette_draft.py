"""R111. Freeze a conditional draft for a late choice during greedy decoding."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_return_stress import ROOT


CORPUS = ROOT / 'data/tinyshakespeare.txt'
CONTEXT = 32
BASE = ROOT / 'data/results/coupled_cassette/draft_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_DRAFT_PROTOCOL.md'


class Trace(NamedTuple):
    visible: np.ndarray
    arriving: np.ndarray
    target: np.ndarray


def corpus():
    raw = np.frombuffer(CORPUS.read_bytes(), dtype=np.uint8)
    alphabet, tokens = np.unique(raw, return_inverse=True)
    return alphabet, np.split(tokens, [len(tokens) * 8 // 10, len(tokens) * 9 // 10])


def contexts(partition):
    return np.lib.stride_tricks.sliding_window_view(partition, CONTEXT)


def traces(saved):
    alphabet, (_, middle, held) = corpus()
    np.testing.assert_array_equal(saved['alphabet'], alphabet)
    for name, partition in (('compilation', middle), ('text', held)):
        answers = saved[name].astype(int)
        visible = contexts(partition)
        if answers.shape != (len(visible), 2):
            raise ValueError('unmatched context and answer counts')
        yield name, Trace(visible, *answers.T)
    starts, pairs = saved['starts'], saved['rollout'].astype(int)
    yield 'rollout', generated(contexts(held)[starts], pairs)


def generated(prompts, pairs):
    history = np.column_stack((prompts, pairs.reshape(len(prompts), -1)))
    windows = np.lib.stride_tricks.sliding_window_view(history, CONTEXT, axis=1)
    visible = windows[:, :-1:2].reshape(-1, CONTEXT)
    return Trace(visible, *pairs.reshape(-1, 2).T)


def key(visible, size):
    return visible[:, -2] * size + visible[:, -1]


def frequent(indices, labels, rows, size):
    counts = np.zeros((rows, size), dtype=np.int32)
    np.add.at(counts, (indices, labels), 1)
    return counts.argmax(axis=1), counts.sum(axis=1) > 0


def compile_rows(counts):
    """Fit a single equality test per row. The late input is not available at launch."""
    totals = counts.sum(axis=1)
    blind = totals.argmax(axis=1)
    others = totals[:, None, :] - counts
    scores = counts.max(axis=2) + others.max(axis=2)
    trigger = scores.argmax(axis=1)
    index = np.arange(len(trigger))
    gain = scores[index, trigger] - totals[index, blind]
    normal = others[index, trigger].argmax(axis=1)
    exception = counts[index, trigger].argmax(axis=1)
    return np.column_stack((trigger, np.where(gain, normal, blind), np.where(gain, exception, blind), blind, gain))


def compile_tables(trace, size):
    visible, arriving, target = trace
    early = key(visible, size)
    last = visible[:, -1]
    counts = np.zeros((size ** 2, size, size), np.int32)
    np.add.at(counts, (early, arriving, target), 1)
    seen = counts.any(axis=(1, 2))
    short = counts.reshape(size, size, size, size).sum(axis=0)
    fallback = compile_rows(short)
    fallback[~short.any(axis=(1, 2))] = compile_rows(short.sum(axis=0, keepdims=True))[0]
    rows = fallback[np.arange(size ** 2) % size].copy()
    rows[~seen, 4] = 0
    rows[seen] = compile_rows(counts[seen])
    deeper = visible[:, -3] * size ** 2 + early
    blind3, supported = frequent(deeper, target, size ** 3, size)
    blind3[~supported] = rows[np.flatnonzero(~supported) % size ** 2, 3]
    direct1, populated = frequent(arriving, target, size, size)
    direct1[~populated] = np.bincount(target).argmax()
    direct2, populated = frequent(last * size + arriving, target, size ** 2, size)
    direct2[~populated] = direct1[np.flatnonzero(~populated) % size]
    direct3 = counts.argmax(axis=2)
    unknown = ~counts.any(axis=2)
    direct3[unknown] = direct2.reshape(size, size)[np.arange(size ** 2) % size][unknown]
    return dict(rows=rows, seen=seen, blind3=blind3, direct1=direct1, direct2=direct2, direct3=direct3)


def route(rows, arriving):
    return np.where(rows[:, 0] == arriving, rows[:, 2], rows[:, 1])