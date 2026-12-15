"""R161-R162. Exact answer bypasses and complete fixed-arrival costs."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_exception_holdout import BLOCK, resample
from analysis.cassette_native_service import READ_MS, readiness, receiver
from analysis.cassette_run_gate import WIDTH, address, run_codes
from simulations.cassette_fixed_rom import DRIVE, SLOT
from simulations.cassette_lifetimes import CALL


class Selection(NamedTuple):
    answers: np.ndarray
    pairs: np.ndarray
    repaired: np.ndarray

    @property
    def hit(self):
        return self.answers >= 0


def comparisons(ids):
    same = np.zeros_like(ids, bool)
    same[:, 1:] = ids[:, 1:] == ids[:, :-1]
    return same


def select(ids, equal, layout, image=None, dense=None):
    last = ids[:, CONTEXT - 1:]
    answers = np.full(last.shape, -1, int)
    pairs = np.zeros(last.shape, bool)
    repaired = np.zeros(last.shape, bool)
    if layout == 'memo':
        return Selection(answers, pairs, repaired)
    if layout == 'constant':
        streak = np.ones(len(ids), int)
        for tick in range(1, ids.shape[1]):
            streak = np.where(equal[:, tick], np.minimum(CONTEXT, streak + 1), 1)
            if tick >= CONTEXT - 1:
                valid = streak == CONTEXT
                answers[valid, tick - CONTEXT + 1] = image.constants[ids[valid, tick]]
        return Selection(answers, pairs, repaired)

    codes = run_codes(equal).astype(int)
    pairs = (codes > 0) & (codes < CONTEXT)
    if layout == 'invariant':
        keys = np.where(codes == CONTEXT, last, -1)
        keys[pairs] = SIZE + ((codes[pairs] - 1) * SIZE + last[pairs]) * WIDTH
    else:
        keys = address(ids[:, :last.shape[1]], last, codes)
    if layout == 'dense':
        valid = keys >= 0
        answers[valid] = dense[keys[valid]]
    else:
        answers = image.read(keys, layout)
        if layout == 'patched':
            rows = (keys[pairs] - SIZE) // WIDTH
            repaired[pairs] = answers[pairs] != image.default[rows]
    return Selection(answers, pairs, repaired)


def dispatch(ids, selection, predict):
    """Run each block chronologically; batch only independent target misses at the same cursor."""
    windows = np.lib.stride_tricks.sliding_window_view(ids, CONTEXT, axis=1)
    answers = selection.answers.copy()
    if answers.shape != windows.shape[:2]:
        raise ValueError('unmatched lookup and cursor counts')
    paid = np.zeros_like(answers, bool)
    caches = [{} for _ in ids]
    for cursor in range(answers.shape[1]):
        pending = {}
        for block in np.flatnonzero(answers[:, cursor] < 0):
            key = windows[block, cursor].astype(np.uint8).tobytes()
            if key in caches[block]:
                answers[block, cursor] = caches[block][key]
            else:
                pending[block] = key
        if pending:
            active = list(pending)
            paid[active, cursor] = True
            answers[active, cursor] = predict(windows[active, cursor])
            for block, key in pending.items():
                caches[block][key] = answers[block, cursor]
    return answers, paid


def price(path, layout, reuse, acquired, selection, paid, rom_bytes, fused=False, drive_uw=1.):
    if path not in ('counter', 'early_counter') or not np.array_equal(acquired, ~reuse):
        raise ValueError('expected one counter acquisition per ID not supplied by a repeat')
    hit = selection.hit
    if paid.shape != hit.shape or (paid & hit).any() or (selection.repaired & ~(hit & selection.pairs)).any():
        raise ValueError('inconsistent lookup and target work')
    gated = layout != 'memo'
    if not gated and (rom_bytes or hit.any() or selection.pairs.any()):
        raise ValueError('memo-only service cannot use a table')
    blocks, length = reuse.shape
    count = length - CONTEXT + 1
    if paid.shape != (blocks, count):
        raise ValueError('wrong request alignment')
    storage, ops, front, drive, conversion, logic = receiver(path, reuse, acquired, drive_uw=drive_uw)
    input_nj = ops + front + drive + conversion + logic
    probes = (~hit).sum(axis=1)
    cached = (~paid & ~hit).sum(axis=1)
    control = length + 2 * count + 1 + 3 * probes + cached
    comparisons_nj = .001 * 7 * CONTEXT * probes
    counters = 0 if not gated else 1 if layout == 'constant' else 2
    tests = length - 1 if gated else 0
    updates = int(gated) + (0 if fused else 2 * tests)
    update_bits = tests * (6 * counters + 7 * (path == 'counter'))
    attempts = (selection.pairs | hit).sum(axis=1)
    pairs = selection.pairs.sum(axis=1)
    repairs = selection.repaired.sum(axis=1)
    endpoints = pairs * (layout in ('veto', 'patched', 'dense'))
    masks = pairs * (layout in ('veto', 'patched'))
    words = attempts + masks + 2 * repairs
    fetched = attempts + 8 * masks + 5 * repairs
    lookup_ops = attempts + words + endpoints
    lookup_bits = 8 * (fetched + endpoints) + 14 * endpoints + 64 * repairs
    gate_nj = updates + lookup_ops + .001 * (update_bits + lookup_bits)
    storage += CONTEXT + BLOCK * (CONTEXT + 2) + counters + rom_bytes
    idle = 1000 * SLOT * length * (1 + 8e-6 * storage)
    ready = readiness(path, reuse)[:, CONTEXT - 1:] + READ_MS * int(gated)
    ready += READ_MS * selection.repaired
    response = ready + 1000 * CALL * paid
    if (response > DEADLINE_MS).any() or (response[:, :-1] > 1000 * SLOT + ready[:, 1:]).any():
        raise ValueError('deadline or dispatch collision')
    work = input_nj + control + comparisons_nj + gate_nj + idle + 1000 * paid.sum(axis=1)
    total = 1000 + work.sum()
    summary = dict(path=path, layout=layout, fused=fused, drive_uw=drive_uw, frames=reuse.size,
                   captures=acquired.sum(), requests=paid.size, rom_bytes=rom_bytes, storage_bytes=storage,
                   rom_hits=hit.sum(), attempts=attempts.sum(), pairs=pairs.sum(), repairs=repairs.sum(),
                   refused=(selection.pairs & ~hit).sum(), memo_probes=probes.sum(), memo_hits=cached.sum(),
                   calls=paid.sum(), rx_nj=input_nj.sum(), controller_ops=control.sum(), memo_bits_nj=comparisons_nj.sum(),
                   update_ops=updates * blocks, update_bits=update_bits * blocks, lookup_ops=lookup_ops.sum(),
                   lookup_bits=lookup_bits.sum(), gate_nj=gate_nj.sum(), idle_nj=idle * blocks, total_nj=total,
                   per_answer_nj=total / paid.size, first_ms=response[:, 0].mean(), mean_ms=response.mean(),
                   p95_ms=np.quantile(response, .95), worst_ms=response.max(), late=(response > DEADLINE_MS).sum())
    return summary, work


def compare(work, reference, requests, compile_windows):
    """Positive differences are a penalty. Setup is a separate lower bound, not a measured price."""
    difference = work - reference
    _, draws = resample(np.arange(len(work)))
    low, high = np.quantile(draws @ difference / requests, [.025, .975])
    saving = -difference.sum()
    compile_nj = 1000 * compile_windows
    return dict(extra_nj=difference.sum() / requests, low_nj=low, high_nj=high,
                cheaper_blocks=(difference < 0).sum(), compile_floor_nj=compile_nj,
                passes=int(compile_nj // saving) + 1 if saving > 0 else None,
                audited_passes=int((2 * compile_nj) // saving) + 1 if saving > 0 else None)


def receiver_penalty(repeats, drive_uw, length=BLOCK):
    """R163. Early minus direct nJ for a program consuming the same IDs and equality bits."""
    repeats = np.asarray(repeats)
    if ((repeats < 0) | (repeats >= length)).any():
        raise ValueError('cold frame cannot be a repeat')
    frame = 3 + .065 + 1000 * DRIVE * drive_uw + 4 * 8e-6 * 1000 * SLOT
    boundary = 2 + .031 - .007
    return length * frame + (length - 1) * boundary - 3.80 * repeats


def check_penalty(drive_uw):
    counts = np.arange(BLOCK)
    flags = np.arange(BLOCK) > counts[:, None]
    empty = np.zeros_like(flags)
    direct, *base = receiver('counter', empty, ~empty)
    early, *gated = receiver('early_counter', flags, ~flags, drive_uw=drive_uw)
    memory = (early - direct) * 8e-6 * 1000 * SLOT * BLOCK
    actual = sum(gated) - sum(base) + memory - .007 * (BLOCK - 1)
    np.testing.assert_allclose(actual, receiver_penalty(flags.sum(axis=1), drive_uw), rtol=0, atol=1e-9)
    return dict(drive_uw=drive_uw, frames=BLOCK, counts=len(counts), repeats_at_minimum=flags[actual.argmin()].sum(),
                min_nj_frame=actual.min() / BLOCK, max_nj_frame=actual.max() / BLOCK)