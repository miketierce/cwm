"""R157-R158. Fixed arrival clock, causal answer reuse and cost of each physical frame."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_exception_holdout import BLOCK, resample
from analysis.cassette_native import PATHS, SAMPLES
from simulations.cassette_fixed_rom import DRIVE, SLOT, WINDOW
from simulations.cassette_lifetimes import CALL
from simulations.cassette_native import EARLY, LATE, POINTS


POLICIES = ('fresh', 'adjacent', 'memo')
READ_MS = .001


def answer_plan(ids, policy):
    """Map each cursor to its paid request. No keys or responses cross a block."""
    contexts = np.lib.stride_tricks.sliding_window_view(ids, CONTEXT, axis=1)
    blocks, requests, _ = contexts.shape
    owners = np.tile(np.arange(requests), (blocks, 1))
    if policy == 'adjacent':
        comparisons = ids[:, 1:] == ids[:, :-1]
        repeats = np.lib.stride_tricks.sliding_window_view(comparisons, CONTEXT, axis=1).all(axis=-1)
        for cursor in range(1, requests):
            owners[:, cursor] = np.where(repeats[:, cursor - 1], owners[:, cursor - 1], cursor)
    elif policy == 'memo':
        for block, inputs in enumerate(contexts):
            cache = {}
            for cursor, current in enumerate(inputs):
                key = current.astype(np.uint8).tobytes()
                owners[block, cursor] = cache.setdefault(key, cursor)
    elif policy != 'fresh':
        raise ValueError(policy)
    return contexts, owners


def infer(ids, policy, predict):
    contexts, owners = answer_plan(ids, policy)
    result = np.empty(owners.shape, int)
    paid = owners == np.arange(owners.shape[1])
    for cursor in range(owners.shape[1]):
        active = paid[:, cursor]
        if active.any():
            result[active, cursor] = predict(contexts[active, cursor].copy())
        repeats = ~active
        result[repeats, cursor] = result[repeats, owners[repeats, cursor]]
    return result, paid


def readiness(path, reuse):
    """ID arrival relative to the opening of the current frame; buffers are charged separately."""
    ready = np.full(reuse.shape, 1000 * WINDOW + READ_MS)
    if path.startswith('early_'):
        ready[:, 1:] = 1000 * (EARLY + WINDOW) + READ_MS + 1000 * WINDOW * ~reuse[:, 1:]
    elif path == 'late_fft':
        ready[:, 1:] = 1000 * (LATE + WINDOW) + READ_MS * (1 + ~reuse[:, 1:])
    elif path == 'bin_fft':
        ready[:, 1:] += READ_MS * ~reuse[:, 1:]
    return ready


def receiver(path, reuse, acquired, adc_pj=1., drive_uw=1.):
    """Per-block front-end energy. No charge for the upstream producer on any path."""
    if path not in PATHS or (path in ('counter', 'fft') and reuse.any()):
        raise ValueError('invalid receiver or direct reuse')
    if not path.startswith('early_') and not acquired.all():
        raise ValueError('direct or buffered input not acquired')
    blocks, length = reuse.shape
    frames = np.full(blocks, length, int)
    tests = frames - 1
    full = (~reuse).sum(axis=1)
    captures = acquired.sum(axis=1)
    if reuse[:, 0].any() or (~acquired & ~reuse).any():
        raise ValueError('missing input or cold reuse')
    counter = path.endswith('counter')
    mechanical = path.startswith(('early_', 'late_'))
    storage = 2 if counter else SAMPLES + 65 * 4
    ops = frames + captures + full
    front = 1000 * (DRIVE * frames + WINDOW * captures)
    conversion = .001 * captures * (POINTS if counter else SAMPLES * adc_pj)
    logic = .001 * full * (POINTS if counter else SAMPLES * 8 + 2 * 65)
    actuation = np.zeros(blocks)
    if path == 'bin_fft':
        storage += 4 * SAMPLES + 1
        ops += 1 + tests + frames
        logic += .001 * tests * (SAMPLES + 2)
    if mechanical:
        storage += 4
        ops += 1 + 2 * frames + tests
        front += 2 * WINDOW * 1000 * tests
        actuation = drive_uw * 1000 * DRIVE * frames
        logic += .001 * (65 * frames + (3 + 12 + 16) * tests)
    return storage, ops, front, actuation, conversion, logic


def bill(path, policy, reuse, acquired, paid, adc_pj=1., drive_uw=1.):
    storage, ops, front, actuator, conversion, logic = receiver(path, reuse, acquired, adc_pj, drive_uw)
    ready = readiness(path, reuse)[:, CONTEXT - 1:]
    if ready.shape != paid.shape or paid.shape[1] < 1 or not paid[:, 0].all():
        raise ValueError('wrong request alignment')
    response = ready + paid * (CALL * 1000)
    if (response[:, :-1] > SLOT * 1000 + ready[:, 1:]).any():
        raise ValueError('previous target still busy at next dispatch')
    requests = paid.size
    count = paid.shape[1]
    length = reuse.shape[1]
    hits = (~paid).sum(axis=1)
    control = np.full(len(paid), length + 2 * count, int)
    extra = np.zeros(len(paid))
    storage += CONTEXT
    if policy == 'adjacent':
        storage += 3
        control += 1 + 2 * (length - 1) + hits
        extra += .007 * (length - 1)
    elif policy == 'memo':
        storage += BLOCK * (CONTEXT + 2)
        control += 1 + 3 * count + hits
        extra += .001 * 7 * CONTEXT * count
    elif policy != 'fresh':
        raise ValueError(policy)
    duration = 1000 * SLOT * length + np.maximum(0., response[:, -1] - DEADLINE_MS)
    idle = duration * (1 + storage * 8e-6)
    input_nj = ops + front + actuator + conversion + logic
    work_nj = input_nj + control + extra + idle + 1000 * paid.sum(axis=1)
    total = 1000 + work_nj.sum()
    on_time = response <= DEADLINE_MS
    relaxed = response <= DEADLINE_MS + 1000 * CALL
    summary = dict(path=path, policy=policy, adc_pj=adc_pj, drive_uw=drive_uw, frames=reuse.size,
                   requests=requests, target_calls=paid.sum(), target_saved=hits.sum(),
                   decoded=(~reuse).sum(), captures=acquired.sum(), storage_bytes=storage,
                   rx_ops=ops.sum(), front_nj=front.sum(), actuation_nj=actuator.sum(), conversion_nj=conversion.sum(),
                   rx_logic_nj=logic.sum(), input_per_frame_nj=input_nj.sum() / reuse.size,
                   controller_ops=control.sum(), comparisons_nj=extra.sum(), duration_ms=duration.sum(),
                   idle_nj=idle.sum(), total_nj=total,
                   mean_ms=response.mean(), first_ms=response[:, 0].mean(), p95_ms=np.quantile(response, .95),
                   worst_ms=response.max(), late=(~on_time).sum(), relaxed_late=(~relaxed).sum(),
                   per_on_time_nj=total / on_time.sum() if on_time.any() else None,
                   per_relaxed_nj=total / relaxed.sum() if relaxed.any() else None)
    return summary, work_nj


def comparison(decoder, reuse, acquired, paid):
    """Credit all avoided decoder work, then ask how much comparison can cost."""
    empty = np.zeros_like(reuse)
    direct, base = bill(decoder, 'adjacent', empty, ~empty, paid)
    gated, actual = bill('early_' + decoder, 'adjacent', reuse, acquired, paid)
    passive, free = bill('early_' + decoder, 'adjacent', reuse, acquired, paid, drive_uw=0.)
    if direct['late'] or gated['late'] or passive['late']:
        raise ValueError('not a matched service')
    _, draws = resample(np.arange(len(paid)))
    per_answer = draws @ (actual - base) / paid.size
    low, high = np.quantile(per_answer, [.025, .975])
    tests = reuse[:, 1:].size
    decoder_cost = direct['input_per_frame_nj'] - 1 - 1000 * DRIVE
    budget = int(reuse.sum()) * decoder_cost / reuse.size
    difference = (actual - base).sum() / reuse.size
    free_difference = (free - base).sum() / reuse.size
    slope = .001 * SAMPLES * reuse.sum() / reuse.size if decoder == 'fft' else 0.
    return dict(decoder=decoder, frames=reuse.size, comparisons=tests, avoided=reuse.sum(),
                avoidable_per_decode_nj=decoder_cost, available_per_frame_nj=budget,
                available_per_test_nj=budget * reuse.size / tests if tests else None,
                cost_per_frame_nj=budget + difference, free_drive_cost_nj=budget + free_difference,
                free_drive_all_repeats_nj=free_difference + budget - decoder_cost * tests / reuse.size,
                extra_per_answer_nj=(actual - base).sum() / paid.size, extra_low=low, extra_high=high,
                extra_free_per_answer_nj=(free - base).sum() / paid.size,
                break_even_adc_pj=1 + difference / slope if slope else None,
                free_drive_break_even_adc_pj=1 + free_difference / slope if slope else None)