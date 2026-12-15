"""R213. Exact reuse of center-conditioned annotations when the flanks change."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry import passages, select_paths, span
from analysis.cassette_expiry_complete import read_image
from analysis.cassette_expiry_service import schedules
from analysis.cassette_expiry_study import OUTPUT as PRIOR


CENTER = CONTEXT - 1
SPAN = 2 * CONTEXT - 1


def reusable(template, current, cached_center):
    """Half-open range of identical windows of a stored center row; empty if unavailable."""
    if len(template) != SPAN or len(current) != SPAN:
        raise ValueError('expected two aligned 63-ID spans')
    if cached_center != current[CENTER]:
        return range(0)
    left = next((index for index in range(CENTER - 1, -1, -1) if template[index] != current[index]), -1)
    right = next((index for index in range(CENTER + 1, SPAN) if template[index] != current[index]), SPAN)
    return range(left + 1, right - CENTER)


def infer(windows, predict, batch=256):
    if not len(windows):
        return np.empty(0, np.uint8)
    return np.concatenate([predict(windows[start:start + batch].astype(np.int64))
                           for start in range(0, len(windows), batch)]).astype(np.uint8)


def flanks(predict):
    old = {(row['sample'], int(row['block'])): row for row in rows(PRIOR / 'flanks.csv')}
    locations = np.delete(np.arange(SPAN), CENTER)
    for sample, windows, truth in passages():
        paths = select_paths(windows, truth)
        stored = {int(row['block']): bytes.fromhex(row['image'])
                  for row in rows(PRIOR / 'complete.csv', sample=sample, layout='dense')}
        for index, block in enumerate(paths.blocks):
            rank = int(schedules(block)['sweep'][0])
            baseline = read_image(stored[block], paths.defaults[index], 'dense', rank)
            template = span(paths.original[index])
            registered = np.frombuffer(template, np.uint8).copy()
            registered[CENTER] = paths.after[index, rank]
            probes = np.tile(registered, (len(locations), 1))
            probes[np.arange(len(probes)), locations] = (registered[locations] + 1) % SIZE
            contexts = np.lib.stride_tricks.sliding_window_view(probes, CONTEXT, axis=1)
            direct = np.lib.stride_tricks.sliding_window_view(registered, CONTEXT)
            keep = np.zeros(contexts.shape[:2], bool)
            for probe, current in enumerate(probes):
                valid = reusable(template, current.tobytes(), registered[CENTER])
                keep[probe, valid.start:valid.stop] = True
            np.testing.assert_array_equal(keep, (contexts == direct).all(axis=-1))
            refreshed = np.tile(baseline, (len(probes), 1))
            refreshed[~keep] = infer(contexts[~keep], predict, 113)
            expected = infer(contexts.reshape(-1, CONTEXT), predict).reshape(keep.shape)
            np.testing.assert_array_equal(refreshed, expected)
            wrong = expected != baseline
            counts = dict(rank=rank, spans=len(probes), windows=keep.size, affected=wrong.any(axis=1).sum(),
                          wrong=wrong.sum(), paid=keep.size)
            previous = old.pop((sample, block))
            if any(int(previous[key]) != value for key, value in counts.items()):
                raise ValueError('different R211 challenge or labels')
            yield dict(sample=sample, block=block, **counts, direct=(~keep).sum(), interval=(~keep).sum(),
                       copied=keep.sum(), incidental=(~keep & ~wrong).sum(), batches=(~keep).any(axis=1).sum(),
                       errors=(refreshed != expected).sum())
    if old:
        raise ValueError('missing R211 sites')