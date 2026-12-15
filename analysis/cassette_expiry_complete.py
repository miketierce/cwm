"""R208. Complete finite edit tables with rank-addressed and grouped exceptions."""

from math import comb
import zlib

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_expiry_alarm import WIDTH, pack, unpack
from analysis.cassette_expiry_columns import encode_guard, read_guard


LAYOUTS = ('dense', 'deflate', 'transpose', 'xor', 'tags', 'groups', 'rows')
STANDALONE = ('dense', 'deflate', 'transpose')


def group_image(answers, defaults):
    active = (answers != defaults).any(axis=0)
    packed = int.from_bytes(pack(active, 1), 'little')
    used = CONTEXT
    for age in np.flatnonzero(active):
        values = answers[:, age]
        base = int(np.bincount(values).argmax())
        other = np.unique(values[values != base]).tolist()
        packed |= (base | (len(other) << 7)) << used
        used += 13
        remaining = values
        for answer in other:
            indices = np.flatnonzero(remaining == answer).tolist()
            _, code = encode_guard(indices, 'ranked')
            packed |= (answer | (code << 7)) << used
            used += 13 + (comb(len(remaining), len(indices)) - 1).bit_length()
            remaining = remaining[remaining != answer]
    return packed.to_bytes((used + 7) // 8, 'little')


def read_groups(image, defaults):
    return expand_groups(image, defaults, WIDTH)


def expand_groups(image, defaults, width):
    bits = int.from_bytes(image, 'little')
    output = np.tile(defaults, (width, 1))
    payload = bits >> CONTEXT
    for age in range(CONTEXT):
        if not bits & (1 << age):
            continue
        output[:, age] = payload & 127
        groups = (payload >> 7) & 63
        payload >>= 13
        ranks = list(range(width))
        for _ in range(groups):
            answer, count = payload & 127, (payload >> 7) & 63
            field_bits = 6 + (comb(len(ranks), count) - 1).bit_length()
            members, _ = read_guard((payload >> 7) & ((1 << field_bits) - 1), 'ranked')
            for member in reversed(members):
                output[ranks.pop(member), age] = answer
            payload >>= 7 + field_bits
    if payload:
        raise ValueError('unconsumed group data')
    return output


def complete_image(answers, defaults, layout):
    if layout == 'dense':
        return pack(answers, 7)
    if layout in ('deflate', 'transpose', 'xor'):
        data = answers.T if layout == 'transpose' else answers ^ defaults if layout == 'xor' else answers
        return zlib.compress(data.astype(np.uint8).tobytes(), level=9)
    if layout == 'groups':
        return group_image(answers, defaults)
    if layout == 'tags':
        ranks, ages = np.nonzero(answers != defaults)
        records = ranks | (ages << 6) | (answers[ranks, ages].astype(int) << 11)
        bits = len(records)
        for position, record in enumerate(records):
            bits |= int(record) << (12 + 18 * position)
        return bits.to_bytes((12 + 18 * len(records) + 7) // 8, 'little')
    if layout == 'rows':
        ends = bytearray()
        payload = bytearray()
        for row in answers:
            ages = np.flatnonzero(row != defaults)
            payload.extend(pack(ages | (row[ages].astype(int) << 5), 12))
            ends.extend(len(payload).to_bytes(2, 'little'))
        return bytes(ends + payload)
    raise ValueError('unknown layout')


def read_image(image, defaults, layout, rank):
    if not 0 <= rank < WIDTH:
        raise ValueError('unknown replacement')
    if layout == 'dense':
        size = CONTEXT * 7 // 8
        return unpack(image[rank * size:(rank + 1) * size], 7, CONTEXT).astype(np.uint8)
    if layout in ('deflate', 'transpose', 'xor'):
        data = np.frombuffer(zlib.decompress(image), np.uint8)
        if layout == 'transpose':
            return data.reshape(CONTEXT, WIDTH)[:, rank].copy()
        result = data.reshape(WIDTH, CONTEXT)[rank].copy()
        return result ^ defaults if layout == 'xor' else result
    if layout == 'groups':
        return read_groups(image, defaults)[rank].copy()
    output = defaults.copy()
    if layout == 'tags':
        bits = int.from_bytes(image, 'little')
        count, bits = bits & 4095, bits >> 12
        for _ in range(count):
            if bits & 63 == rank:
                output[(bits >> 6) & 31] = (bits >> 11) & 127
            bits >>= 18
    elif layout == 'rows':
        begin = int.from_bytes(image[2 * rank - 2:2 * rank], 'little') if rank else 0
        end = int.from_bytes(image[2 * rank:2 * rank + 2], 'little')
        payload = image[2 * WIDTH + begin:2 * WIDTH + end]
        if payload:
            patches = unpack(payload, 12, len(payload) * 8 // 12)
            output[patches & 31] = patches >> 5
    else:
        raise ValueError('unknown layout')
    return output


def complete(edits):
    for index, block in enumerate(edits.paths.blocks):
        labels = edits.answers[index]
        defaults = edits.paths.defaults[index]
        for layout in LAYOUTS:
            image = complete_image(labels, defaults, layout)
            results = np.stack([read_image(image, defaults, layout, rank) for rank in range(WIDTH)])
            np.testing.assert_array_equal(results, labels)
            yield dict(block=block, layout=layout, changed=edits.changed[index].sum(), size=len(image),
                       variable=layout != 'dense', defaults=layout not in STANDALONE,
                       stored=len(image) + 4 * (layout != 'dense'), image=image.hex())