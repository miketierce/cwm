"""R207. Charge for the first encounter as well as the remaining edit requests."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_expiry_alarm import BUDGET, WIDTH, decode, pack, unpack
from analysis.cassette_expiry_columns import FORMATS, decode_columns


SEED = 20261219
HORIZONS = (1, 8, 32, 64, 128, 512)
PARTIAL = 20
UNITS = (BUDGET * 8 - 5) // 12
SHARED = 3 * CONTEXT - 1
FULL = WIDTH * CONTEXT * 7 // 8
FIXED = ('public', 'end', 'alarm', 'sparse', 'mask', 'list', 'ranked_copy', 'ranked')


def schedules(block):
    rng = np.random.default_rng(SEED + int(block))
    order = rng.permutation(WIDTH)
    length = HORIZONS[-1]
    return dict(single=np.full(length, order[0]), eight=rng.choice(order[:8], length),
                uniform=rng.choice(order, length), sweep=np.resize(order, length))


def encode_delta(entries):
    if sum(1 + len(changes) for _, changes in entries) > UNITS:
        raise ValueError('delta cache overflow')
    bits = len(entries)
    used = 5
    for rank, changes in entries:
        bits |= (rank | (len(changes) << 6)) << used
        used += 12
        for age, answer in changes:
            bits |= (age | (answer << 5)) << used
            used += 12
    return bits.to_bytes(BUDGET, 'little')


def read_delta(data):
    if len(data) != BUDGET:
        raise ValueError('wrong cache size')
    bits = int.from_bytes(data, 'little')
    count, bits = bits & 31, bits >> 5
    entries = []
    for _ in range(count):
        rank, length, bits = bits & 63, (bits >> 6) & 63, bits >> 12
        changes = []
        for _ in range(length):
            changes.append((bits & 31, (bits >> 5) & 127))
            bits >>= 12
        entries.append((rank, changes))
    return entries


def store_delta(entries, rank, answers, defaults):
    changes = [(int(age), int(answers[age])) for age in np.flatnonzero(answers != defaults)]
    if len(changes) + 1 > UNITS:
        return entries
    result = [(rank, changes)]
    remaining = UNITS - len(changes) - 1
    for key, values in entries:
        if key == rank:
            continue
        if len(values) + 1 > remaining:
            break
        result.append((key, values))
        remaining -= len(values) + 1
    return result


def delta_request(data, rank, defaults, evaluate):
    entries = read_delta(data)
    for index, (key, changes) in enumerate(entries):
        if key == rank:
            answers = defaults.copy()
            for age, value in changes:
                answers[age] = value
            entries.insert(0, entries.pop(index))
            return answers, encode_delta(entries), 0
    answers = evaluate(0)
    entries = store_delta(entries, rank, answers, defaults)
    return answers, encode_delta(entries), CONTEXT


def empty_literal():
    return pack([WIDTH, WIDTH] + [0] * (CONTEXT + PARTIAL), 7)


def literal_request(data, rank, evaluate):
    fields = unpack(data, 7, 2 + CONTEXT + PARTIAL)
    first, second = fields[:2]
    old = fields[2:2 + CONTEXT]
    if first == rank:
        return old, data, 0
    copied = PARTIAL if second == rank else 0
    answers = np.concatenate((fields[2 + CONTEXT:2 + CONTEXT + copied], evaluate(copied)))
    return answers, pack(np.r_[rank, first, answers, old[:PARTIAL]], 7), CONTEXT - copied


def cached(requests, labels, defaults, rule):
    """Reference the oracle only on a charged suffix and to check complete results."""
    data = empty_literal() if rule == 'literal' else bytes(BUDGET)
    paid = np.empty(len(requests), int)
    for index, value in enumerate(requests):
        rank = int(value)
        charged = 0

        def evaluate(start):
            nonlocal charged
            charged += CONTEXT - start
            return labels[rank, start:].copy()

        if rule == 'literal':
            result, data, count = literal_request(data, rank, evaluate)
        elif rule == 'delta':
            result, data, count = delta_request(data, rank, defaults, evaluate)
        else:
            raise ValueError('unknown cache')
        if len(data) != BUDGET or charged != count or not np.array_equal(result, labels[rank]):
            raise ValueError('incorrect or over-budget cache')
        paid[index] = count
    return paid


def reading(image, defaults, rule):
    if rule in FORMATS:
        return decode_columns(image, defaults, rule)
    return np.where(decode(image, rule), -1, defaults.astype(int))


def programs(edits, plans):
    lookup = {(record['block'], record['rule']): record['image'] for record in plans}
    for index, block in enumerate(edits.paths.blocks):
        labels = edits.answers[index]
        defaults = edits.paths.defaults[index]
        work = {}
        for rule in FIXED:
            image = bytes.fromhex(lookup[block, rule])
            supplied = reading(image, defaults, rule)
            pending = supplied < 0
            supplied[pending] = labels[pending]
            np.testing.assert_array_equal(supplied, labels)
            work[rule] = len(image), pending.sum(axis=1)
        dense = pack(labels, 7)
        np.testing.assert_array_equal(unpack(dense, 7, labels.size).reshape(labels.shape), labels)
        work['dense'] = len(dense), np.zeros(WIDTH, int)
        yield block, labels, defaults, work


def service(edits, plans):
    for block, labels, defaults, work in programs(edits, plans):
        for traffic, requests in schedules(block).items():
            first = np.zeros(len(requests), int)
            first[np.unique(requests, return_index=True)[1]] = CONTEXT
            costs = dict(fresh=(0, 0, np.full(len(requests), CONTEXT)), memo=(FULL + WIDTH // 8, 0, first))
            for rule in ('literal', 'delta'):
                costs[rule] = BUDGET, 0, cached(requests, labels, defaults, rule)
            for rule, (size, counts) in work.items():
                costs[rule] = size, labels.size, counts[requests]
            for rule, (size, build, paid) in costs.items():
                for horizon in HORIZONS:
                    online = paid[:horizon].sum()
                    yield dict(block=block, traffic=traffic, requests=horizon, rule=rule, size=size,
                               storage=SHARED + size, edits=first[:horizon].sum() // CONTEXT,
                               build=build, online=online, batches=(paid[:horizon] > 0).sum(),
                               windows=horizon * CONTEXT, total=build + online, audited=2 * build + online,
                               cold=CONTEXT + build + online)