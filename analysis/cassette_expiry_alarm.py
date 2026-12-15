"""R205. Fixed-path skip tables. A true bit is an order to evaluate, not a prediction."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_expiry import AGES, edited, endpoint


WIDTH = SIZE - 1
BUDGET = 48
TAGS = (8 * BUDGET - CONTEXT) // 11
RULES = ('public', 'public_end', 'end', 'pruned', 'alarm', 'sparse', 'mask')


def pack(values, width):
    values = np.asarray(values, dtype=int).ravel()
    if (values < 0).any() or (values >= 1 << width).any():
        raise ValueError('code out of range')
    bits = (values[:, None] >> np.arange(width)) & 1
    return np.packbits(bits, bitorder='little').tobytes()


def unpack(data, width, count):
    bits = np.unpackbits(np.frombuffer(data, np.uint8), bitorder='little')[:count * width]
    return bits.reshape(count, width).astype(int) @ (1 << np.arange(width))


def conditional(changed, active, wake):
    order = np.cumsum(active & ~wake)
    counts = np.where(changed & ~wake, order, 0).max(axis=1)
    paid = WIDTH * wake.sum() + counts.sum()
    return counts, paid


def alarm(changed, optional):
    active = changed.any(axis=0)
    wake = np.zeros(CONTEXT, bool)
    if active.all():
        wake[0] = True
    counts, paid = conditional(changed, active, wake)
    while optional:
        best = None
        for age in np.flatnonzero(active & ~wake):
            proposal = wake | (AGES == age)
            candidate, cost = conditional(changed, active, proposal)
            if cost < paid:
                best, counts, paid = age, candidate, cost
        if best is None:
            break
        wake[best] = True
    return pack([active, wake], 1) + pack(counts, 5)


def sparse(changed):
    costs = changed.sum(axis=0)
    dense = costs > 0
    tags = []
    for age in np.argsort(costs, kind='stable'):
        if len(tags) + costs[age] > TAGS:
            break
        dense[age] = False
        tags.extend(age * WIDTH + np.flatnonzero(changed[:, age]))
    if not tags:
        dense[0] = True
        tags.append(0)
    tags.extend([tags[-1]] * (TAGS - len(tags)))
    return pack(dense, 1) + pack(tags, 11)


def compile_rule(changed, rule):
    if changed.dtype != bool or changed.shape != (WIDTH, CONTEXT):
        raise ValueError('expected 64 replacement masks')
    if rule == 'public':
        return pack(changed.any(axis=0), 1)
    if rule == 'public_end':
        return pack(endpoint(changed).max(), 6)
    if rule == 'end':
        return pack(endpoint(changed), 6)
    if rule in ('pruned', 'alarm'):
        return alarm(changed, rule == 'alarm')
    if rule == 'sparse':
        return sparse(changed)
    if rule == 'mask':
        return pack(changed, 1)
    raise ValueError('unknown rule')


def decode(data, rule):
    """Expand a byte image for the complete set of 64 valid requests, with no oracle."""
    shape = (WIDTH, CONTEXT)
    if rule == 'public':
        return np.broadcast_to(unpack(data, 1, CONTEXT).astype(bool), shape)
    if rule in ('public_end', 'end'):
        expiry = unpack(data, 6, 1 if rule == 'public_end' else WIDTH)
        return np.broadcast_to(AGES < expiry[:, None], shape)
    if rule in ('pruned', 'alarm'):
        active, wake = unpack(data[:8], 1, 2 * CONTEXT).astype(bool).reshape(2, CONTEXT)
        counts = unpack(data[8:], 5, WIDTH)
        return wake | (active & (np.cumsum(active & ~wake) <= counts[:, None]))
    if rule == 'sparse':
        dense = unpack(data[:4], 1, CONTEXT).astype(bool)
        paid = np.broadcast_to(dense, shape).copy()
        ages, ranks = np.divmod(unpack(data[4:], 11, TAGS), WIDTH)
        paid[ranks, ages] = True
        return paid
    if rule == 'mask':
        return unpack(data, 1, WIDTH * CONTEXT).reshape(shape).astype(bool)
    raise ValueError('unknown rule')


def distinct(paths):
    shape = paths.after.shape + (CONTEXT,)
    inputs = edited(paths, np.arange(np.prod(shape))).astype(np.uint8)
    keys = inputs.view(np.dtype((np.void, CONTEXT))).ravel()
    _, first = np.unique(keys, return_index=True)
    keep = np.zeros(len(keys), bool)
    keep[first] = True
    return keep.reshape(shape)


def catalogue(edits, cold):
    for index, block in enumerate(edits.paths.blocks):
        changed = edits.changed[index]
        labels = edits.answers[index]
        defaults = edits.paths.defaults[index]
        keep = cold[index]
        for rule in RULES:
            image = compile_rule(changed, rule)
            paid = decode(image, rule)
            if rule != 'mask' and len(image) > BUDGET:
                raise ValueError('rule exceeds budget')
            np.testing.assert_array_equal(np.where(paid, labels, defaults), labels)
            wakes = int.from_bytes(image[4:8], 'little') if rule in ('pruned', 'alarm') else 0
            yield dict(block=block, rule=rule, size=len(image), windows=paid.size, paid=paid.sum(),
                       skipped=(~paid).sum(), cold=keep.sum(), cold_skips=(keep & ~paid).sum(),
                       changed=changed.sum(), wakes=wakes, image=image.hex())
        unanimous = np.all(labels == labels[:1], axis=0)
        image = pack(np.where(unanimous, labels[0], SIZE), 7)
        answers = unpack(image, 7, CONTEXT)
        paid = np.broadcast_to(answers == SIZE, changed.shape)
        np.testing.assert_array_equal(np.where(paid, labels, answers), labels)
        yield dict(block=block, rule='common', size=len(image), windows=paid.size, paid=paid.sum(),
                   skipped=(~paid).sum(), cold=keep.sum(), cold_skips=(keep & ~paid).sum(),
                   changed=changed.sum(), wakes=0, image=image.hex())


def comparisons(records):
    for block in dict.fromkeys(row['block'] for row in records):
        lookup = {row['rule']: row for row in records if row['block'] == block}
        result = dict(block=block, cold=lookup['public']['cold'])
        for name, row in lookup.items():
            result[name] = row['cold_skips']
        for name in ('common', 'public'):
            entries = (BUDGET - lookup[name]['size']) * 8 // 7
            result[name + '_dict'] = min(result['cold'], result[name] + entries)
        result['vs_direct'] = result['alarm'] - max(result[name] for name in ('sparse', 'public_dict', 'common_dict'))
        yield result