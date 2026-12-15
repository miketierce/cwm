"""R209. Fixed-size exact answer cache with a compressed set of observed ranks."""

from math import comb
import zlib

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_expiry_alarm import WIDTH
from analysis.cassette_expiry_complete import expand_groups, group_image
from analysis.cassette_expiry_service import HORIZONS, SHARED, schedules


CAP = WIDTH * CONTEXT // 8
SEEN = WIDTH // 8
LITERAL_ROWS = CAP * 8 // (7 * (1 + CONTEXT))
DELTA_UNITS = (CAP * 8 - 7) // 12
CODECS = ('zip', 'active_zip')


def upper_bits(answers, defaults):
    """Certificate for every subset, independent of the mode and the order of ties."""
    bits = SEEN * 8 + CONTEXT
    for values, original in zip(answers.T, defaults):
        if (values == original).all():
            continue
        counts = np.bincount(values)
        counts = counts[counts > 0]
        remaining, choices = len(values), 1
        for count in counts.tolist():
            choices *= comb(remaining, count)
            remaining -= count
        bits += 13 * len(counts) + (choices - 1).bit_length() + max(len(counts) - 2, 0)
    return bits


def request(state, rank, defaults, evaluate):
    """Read only from the serialized state or a paid miss; never discard a known answer."""
    if len(state) != CAP or not 0 <= rank < WIDTH:
        raise ValueError('invalid state or replacement rank')
    rank = int(rank)
    seen = int.from_bytes(state[:SEEN], 'little')
    position = bin(seen & ((1 << rank) - 1)).count('1')
    known = expand_groups(state[SEEN:], defaults, bin(seen).count('1'))
    if seen & (1 << rank):
        return known[position].copy(), state, 'hit'
    result = evaluate()
    updated = np.insert(known, position, result, axis=0)
    image = (seen | (1 << rank)).to_bytes(SEEN, 'little') + group_image(updated, defaults)
    if len(image) > CAP:
        return result, state, 'bypass'
    return result, image.ljust(CAP, b'\x00'), 'insert'


def zip_image(answers, defaults, codec):
    if codec == 'zip':
        return zlib.compress(answers.T.tobytes(), level=9)
    if codec != 'active_zip':
        raise ValueError('unknown codec')
    active = (answers != defaults).any(axis=0)
    header = np.packbits(active, bitorder='little').tobytes()
    return header + zlib.compress(answers.T[active].tobytes(), level=9)


def expand_zip(payload, defaults, width, codec):
    known = np.tile(defaults, (width, 1))
    if width:
        if codec == 'active_zip':
            active = np.unpackbits(np.frombuffer(payload[:4], np.uint8), bitorder='little').astype(bool)
            payload = payload[4:]
        else:
            active = slice(None)
        decoded = np.frombuffer(zlib.decompress(payload), np.uint8).reshape(-1, width)
        known[:, active] = decoded.T
    return known


def zip_request(state, rank, defaults, evaluate, codec):
    if len(state) != CAP or not 0 <= rank < WIDTH:
        raise ValueError('invalid state or replacement rank')
    rank = int(rank)
    seen = int.from_bytes(state[:SEEN], 'little')
    position = bin(seen & ((1 << rank) - 1)).count('1')
    known = expand_zip(state[SEEN:], defaults, bin(seen).count('1'), codec)
    if seen & (1 << rank):
        return known[position].copy(), state, 'hit'
    result = evaluate()
    updated = np.insert(known, position, result, axis=0)
    image = (seen | (1 << rank)).to_bytes(SEEN, 'little') + zip_image(updated, defaults, codec)
    if len(image) > CAP:
        return result, state, 'bypass'
    return result, image.ljust(CAP, b'\x00'), 'insert'


def switch_request(state, rank, defaults, evaluate):
    if len(state) != CAP or state[0] not in (0, 1) or not 0 <= rank < WIDTH:
        raise ValueError('invalid cache request')
    rank = int(rank)
    seen = int.from_bytes(state[1:SEEN + 1], 'little')
    position = bin(seen & ((1 << rank) - 1)).count('1')
    width = bin(seen).count('1')
    payload = state[1 + SEEN:]
    grouped = state[0] == 1
    known = expand_groups(payload, defaults, width) if grouped else expand_zip(payload, defaults, width, 'active_zip')
    if seen & (1 << rank):
        return known[position].copy(), state, 'hit'
    result = evaluate()
    updated = np.insert(known, position, result, axis=0)
    if not grouped:
        data = zip_image(updated, defaults, 'active_zip')
        grouped = len(data) > CAP - 1 - SEEN
    if grouped:
        data = group_image(updated, defaults)
    if len(data) > CAP - 1 - SEEN:
        return result, state, 'bypass'
    header = bytes([int(grouped)]) + (seen | (1 << rank)).to_bytes(SEEN, 'little')
    return result, (header + data).ljust(CAP, b'\x00'), 'insert'


def switching(edits, audits):
    for index, audit in enumerate(audits):
        block = audit['block']
        for traffic, requests in schedules(block).items():
            state = bytes(CAP)
            calls = bypass = switch = 0
            for tick, rank in enumerate(requests, 1):
                def evaluate():
                    nonlocal calls
                    calls += 1
                    return edits.answers[index, rank].copy()

                result, updated, action = switch_request(state, rank, edits.paths.defaults[index], evaluate)
                if not np.array_equal(result, edits.answers[index, rank]) or updated[0] < state[0]:
                    raise ValueError('invalid cache answer or backward transition')
                if updated[0] > state[0]:
                    switch = tick
                state = updated
                bypass += action == 'bypass'
                if tick in HORIZONS:
                    edits_seen = len(np.unique(requests[:tick]))
                    if audit['bound'] + 1 <= CAP and (bypass or calls != edits_seen):
                        raise ValueError('certified escape path failed')
                    yield dict(block=block, traffic=traffic, requests=tick, rule='switch', size=CAP,
                               storage=SHARED + CAP, bound=audit['bound'] + 1, edits=edits_seen,
                               total=calls * CONTEXT, batches=calls, bypass=bypass, transition=switch)


def codec_service(edits):
    for index, block in enumerate(edits.paths.blocks):
        defaults = edits.paths.defaults[index]
        labels = edits.answers[index]
        for codec in CODECS:
            complete = SEEN + len(zip_image(labels, defaults, codec))
            for traffic, requests in schedules(block).items():
                state = bytes(CAP)
                misses = bypass = 0
                for tick, rank in enumerate(requests, 1):
                    result, state, action = zip_request(state, rank, defaults, lambda: labels[rank], codec)
                    if not np.array_equal(result, labels[rank]):
                        raise ValueError('incorrect codec answer')
                    misses += action != 'hit'
                    bypass += action == 'bypass'
                    if tick in HORIZONS:
                        yield dict(block=block, traffic=traffic, requests=tick, rule=codec, size=CAP,
                                   storage=SHARED + CAP, complete=complete, edits=len(np.unique(requests[:tick])),
                                   total=misses * CONTEXT, batches=misses, bypass=bypass,
                                   resident=bin(int.from_bytes(state[:SEEN], 'little')).count('1'))


def audit_cache(edits):
    for index, block in enumerate(edits.paths.blocks):
        labels = edits.answers[index]
        defaults = edits.paths.defaults[index]
        bound = upper_bits(labels, defaults)
        state = bytes(CAP)
        peak = bypass = 0
        order = schedules(block)['sweep'][:WIDTH]
        for rank in order:
            result, state, action = request(state, rank, defaults, lambda: labels[rank].copy())
            if action == 'hit' or not np.array_equal(result, labels[rank]):
                raise ValueError('incorrect first encounter')
            bypass += action == 'bypass'
            seen = np.flatnonzero(np.unpackbits(np.frombuffer(state[:SEEN], np.uint8), bitorder='little'))
            rebuilt = expand_groups(state[SEEN:], defaults, len(seen))
            np.testing.assert_array_equal(rebuilt, labels[seen])
            peak = max(peak, SEEN + len(group_image(rebuilt, defaults)))
        complete = SEEN + len(group_image(labels, defaults))
        if max(peak, complete) > (bound + 7) // 8 or (bound <= CAP * 8 and bypass):
            raise ValueError('violated subset certificate')
        for rank in order[::-1]:
            result, _, action = request(state, rank, defaults, lambda: labels[rank].copy())
            if (not bypass and action != 'hit') or not np.array_equal(result, labels[rank]):
                raise ValueError('incorrect repeated lookup')
        yield dict(block=block, bits=bound, bound=(bound + 7) // 8, certified=bound <= CAP * 8,
                   peak=peak, complete=complete, bypass=bypass, image=state.hex())


def lru(requests, units, capacity):
    """Equivalent whole-row LRU; units are known only on a paid request for that row."""
    live = []
    paid = np.zeros(len(requests), int)
    for index, rank in enumerate(requests):
        if rank in live:
            live.remove(rank)
        else:
            paid[index] = CONTEXT
            if units[rank] > capacity:
                continue
            while sum(units[key] for key in live) + units[rank] > capacity:
                live.pop()
        live.insert(0, rank)
    return paid


def lazy_service(edits, audits):
    for index, row in enumerate(audits):
        block = row['block']
        defaults = edits.paths.defaults[index]
        labels = edits.answers[index]
        for traffic, requests in schedules(block).items():
            paid = np.zeros(len(requests), int)
            first = np.unique(requests, return_index=True)[1]
            if row['certified']:
                paid[first] = CONTEXT
            else:
                state = bytes(CAP)
                for tick, rank in enumerate(requests):
                    result, state, action = request(state, rank, defaults, lambda: labels[rank].copy())
                    np.testing.assert_array_equal(result, labels[rank])
                    paid[tick] = CONTEXT * int(action != 'hit')
            literal = lru(requests, np.ones(WIDTH, int), LITERAL_ROWS)
            delta = lru(requests, 1 + edits.changed[index].sum(axis=1), DELTA_UNITS)
            costs = dict(lazy=paid, literal256=literal, delta256=delta)
            if row['complete'] <= CAP:
                costs['groups'] = np.zeros_like(paid)
            for rule, windows in costs.items():
                build = labels.size if rule == 'groups' else 0
                for horizon in HORIZONS:
                    online = windows[:horizon].sum()
                    yield dict(block=block, traffic=traffic, requests=horizon, rule=rule, size=CAP,
                               storage=SHARED + CAP, edits=(first < horizon).sum(), build=build, online=online,
                               batches=(windows[:horizon] > 0).sum(), windows=horizon * CONTEXT,
                               total=build + online, audited=2 * build + online, cold=CONTEXT + build + online)