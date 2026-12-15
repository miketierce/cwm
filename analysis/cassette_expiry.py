"""R202-R203. Count natural one-edit neighbors and trace substituted document paths."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_cursor_study import stream
from analysis.cassette_draft import CONTEXT, corpus
from analysis.cassette_exception import FROZEN, SIZE
from analysis.cassette_exception_holdout import BLOCK


PASSAGES = 72
EDIT = 255
FIRST = EDIT - CONTEXT + 1
AGES = np.arange(CONTEXT)
BITS = np.uint32(1) << AGES.astype(np.uint32)


class Paths(NamedTuple):
    blocks: np.ndarray
    original: np.ndarray
    defaults: np.ndarray
    before: np.ndarray
    after: np.ndarray


class Edits(NamedTuple):
    paths: Paths
    answers: np.ndarray
    changed: np.ndarray
    expiry: np.ndarray


def neighbors(library, requested):
    """Return exact matches and possible ages, excluding exact hits from every wildcard."""
    if library.ndim != 2 or requested.ndim != 2 or library.shape[1] != requested.shape[1]:
        raise ValueError('expected two arrays of equally wide words')
    width = library.shape[1]
    if not 1 <= width <= CONTEXT:
        raise ValueError('invalid word width')
    for words in (library, requested):
        if not np.issubdtype(words.dtype, np.integer) or (words < 0).any() or (words >= 256).any():
            raise ValueError('expected byte IDs')
    source = set(map(bytes, np.ascontiguousarray(library, np.uint8)))
    current = list(map(bytes, np.ascontiguousarray(requested, np.uint8)))
    exact = np.array([word in source for word in current], dtype=bool)
    novel = np.flatnonzero(~exact)
    ages = np.zeros(len(current), np.uint32)
    for column in range(width):
        patterns = {word[:column] + word[column + 1:] for word in source}
        hits = [index for index in novel if current[index][:column] + current[index][column + 1:] in patterns]
        ages[hits] |= 1 << (width - 1 - column)
    return exact, ages


def census(library, requests):
    if requests.ndim != 3 or requests.shape[2] != CONTEXT:
        raise ValueError('expected blocks of complete contexts')
    width = requests.shape[1]
    flat = requests.reshape(-1, CONTEXT)
    exact, ages = neighbors(library, flat)
    block_first = np.zeros(len(flat), bool)
    global_first = np.zeros_like(block_first)
    seen = set()
    for block, windows in enumerate(requests):
        local = set()
        for cursor, word in enumerate(np.ascontiguousarray(windows, np.uint8)):
            key = bytes(word)
            index = block * width + cursor
            block_first[index] = key not in local
            global_first[index] = key not in seen
            local.add(key)
            seen.add(key)
    complex_path = (flat[:, 1:] != flat[:, :-1]).sum(axis=1) >= 2
    for name, subset in (('all', np.ones_like(block_first)), ('block', block_first), ('distinct', global_first)):
        for varied, active in ((False, subset), (True, subset & complex_path)):
            eligible = active & (ages != 0)
            yield dict(scope=name, varied=varied, questions=active.sum(), exact=(active & exact).sum(),
                       one=eligible.sum(), other=(active & ~exact & (ages == 0)).sum(),
                       multiple=(eligible & ((ages & (ages - np.uint32(1))) != 0)).sum(),
                       **{f'age_{age}': (active & ((ages & (1 << age)) != 0)).sum() for age in range(CONTEXT)})


def passages():
    alphabet, (_, middle, held) = corpus()
    with np.load(FROZEN / 'target/answers.npz', allow_pickle=False) as saved:
        np.testing.assert_array_equal(saved['alphabet'], alphabet)
        for name, partition in (('compilation', middle), ('text', held)):
            blocks = len(partition) // BLOCK
            windows = np.lib.stride_tricks.sliding_window_view(partition[:blocks * BLOCK].reshape(blocks, BLOCK),
                                                               CONTEXT, axis=1)
            positions = np.arange(blocks)[:, None] * BLOCK + np.arange(windows.shape[1])
            yield name, windows, saved[name][positions, 0]
    yield 'technical', *stream(alphabet)


def select_paths(windows, truth):
    if len(windows) < PASSAGES or windows.shape[1:] != (BLOCK - CONTEXT + 1, CONTEXT) or truth.shape != windows.shape[:2]:
        raise ValueError('expected complete blocks with first-ID annotations')
    blocks = np.linspace(0, len(windows) - 1, PASSAGES, dtype=int)
    original = windows[blocks, FIRST:FIRST + CONTEXT].copy()
    before = original[:, 0, -1]
    np.testing.assert_array_equal(original[:, AGES, CONTEXT - 1 - AGES], np.broadcast_to(before[:, None], original.shape[:2]))
    np.testing.assert_array_equal(original[:, 1:, :-1], original[:, :-1, 1:])
    choices = np.arange(SIZE - 1)
    after = choices + (choices >= before[:, None])
    return Paths(blocks, original, truth[blocks, FIRST:FIRST + CONTEXT].astype(np.uint8), before, after)


def edited(paths, keys):
    pair, age = np.divmod(keys, CONTEXT)
    path, rank = np.divmod(pair, paths.after.shape[1])
    result = paths.original[path, age].copy()
    result[np.arange(len(result)), CONTEXT - 1 - age] = paths.after[path, rank]
    return result


def endpoint(changed):
    """Ages are zero based; expiry is the number of possibly unsafe leading ages."""
    if changed.dtype != bool or changed.shape[-1] != CONTEXT:
        raise ValueError('expected 32 disagreement flags per edit')
    return np.where(changed, AGES + 1, 0).max(axis=-1).astype(np.uint8)


def evaluate(paths, predict):
    unchanged = paths.original.reshape(-1, CONTEXT)
    control = np.concatenate([predict(unchanged[start:start + 256]) for start in range(0, len(unchanged), 256)])
    np.testing.assert_array_equal(control.reshape(paths.defaults.shape), paths.defaults)
    answers = np.empty(paths.after.shape + (CONTEXT,), dtype=np.uint8)
    order = np.arange(answers.size)
    for indices, batch in ((order, 256), (order[::-1], 113)):
        for start in range(0, len(indices), batch):
            keys = indices[start:start + batch]
            values = predict(edited(paths, keys))
            if batch == 256:
                answers.flat[keys] = values
            else:
                np.testing.assert_array_equal(answers.flat[keys], values)
    changed = answers != paths.defaults[:, None, :]
    return Edits(paths, answers, changed, endpoint(changed))


def edits_summary(edits):
    paths, answers, changed, expiry = edits
    prefix = AGES < expiry[..., None]
    public = expiry.max(axis=1)
    if (changed & ~prefix).any():
        raise ValueError('unsafe expiry')
    return dict(paths=len(public), edits=len(expiry.ravel()), positions=answers.size, changed=changed.sum(),
                never=(expiry == 0).sum(), last=(expiry == CONTEXT).sum(),
                relapse=(prefix & ~changed).any(axis=-1).sum(), recoverable=(~changed).sum(),
                missed=(prefix & ~changed).sum(), suffix=(~prefix).sum(),
                unanimous=(~changed.any(axis=1)).sum() * paths.after.shape[1],
                public_suffix=(CONTEXT - public.astype(int)).sum() * paths.after.shape[1])


def by_age(edits):
    for age in AGES:
        changed = edits.changed[:, :, age]
        already = (~edits.changed[:, :, :age]).any(axis=-1)
        yield dict(age=age, cases=changed.size, changed=changed.sum(), unanimous=(~changed.any(axis=1)).sum(),
                   after_match=(changed & already).sum(), expired=(edits.expiry <= age).sum(),
                   public_expired=(edits.expiry.max(axis=1) <= age).sum())


def span(windows):
    return np.concatenate((windows[0], windows[1:, -1])).astype(np.uint8).tobytes()


def match(template, current):
    """Return a replacement rank, -1 for the original, or None for a different passage."""
    center = CONTEXT - 1
    if len(template) != 2 * CONTEXT - 1 or len(current) != len(template):
        raise ValueError('expected two complete byte strings')
    if current[:center] != template[:center] or current[center + 1:] != template[center + 1:]:
        return None
    original, replacement = template[center], current[center]
    if replacement >= SIZE or original >= SIZE:
        raise ValueError('invalid center ID')
    if original == replacement:
        return -1
    return replacement - int(replacement > original)


def flank_challenge(edits, ranks, predict):
    side = np.delete(np.arange(2 * CONTEXT - 1), CONTEXT - 1)
    for index, block in enumerate(edits.paths.blocks):
        rank = int(ranks[index])
        original = span(edits.paths.original[index])
        modified = np.frombuffer(original, np.uint8).copy()
        modified[CONTEXT - 1] = edits.paths.after[index, rank]
        if match(original, original) != -1 or match(original, modified.tobytes()) != rank:
            raise ValueError('legal edit refused')
        probes = np.tile(modified, (len(side), 1))
        probes[np.arange(len(side)), side] = (modified[side] + 1) % SIZE
        if any(match(original, row.tobytes()) is not None for row in probes):
            raise ValueError('changed flank admitted')
        windows = np.lib.stride_tricks.sliding_window_view(probes, CONTEXT, axis=1).reshape(-1, CONTEXT)
        labels = np.concatenate([predict(windows[start:start + 256].astype(int))
                                 for start in range(0, len(windows), 256)]).reshape(len(side), CONTEXT)
        wrong = labels != edits.answers[index, rank]
        yield dict(block=block, rank=rank, spans=len(side), windows=wrong.size, affected=wrong.any(axis=1).sum(),
                   wrong=wrong.sum(), rejected=len(side), paid=wrong.size)