"""R237. The finite successor service also admits an exact bit mask and packed corrections."""

import numpy as np

from analysis.cassette_expiry_alarm import pack, unpack
from analysis.cassette_logit import CENTER, CONTEXT, SIZE


MASK_BYTES = CONTEXT * 4
PAYLOAD = MASK_BYTES + CONTEXT * 2


def compile_image(site, answers):
    order = np.lexsort((site.position, site.cursor))
    labels = answers[order]
    masks = bytearray()
    offsets = bytearray()
    corrections = []
    for cursor in range(CONTEXT):
        selected = order[site.cursor[order] == cursor]
        positions = site.position[selected]
        np.testing.assert_array_equal(positions, np.delete(np.arange(CONTEXT), CENTER - cursor))
        changed = selected[answers[selected] != site.answers[cursor]]
        flags = sum(1 << int(position) for position in site.position[changed])
        masks.extend(flags.to_bytes(4, 'little'))
        offsets.extend((7 * len(corrections)).to_bytes(2, 'little'))
        corrections.extend(answers[changed].tolist())
    return pack(labels, 7), bytes(masks + offsets) + pack(corrections, 7)


def lookup(image, baseline, previous, cursor, word):
    if not 0 <= cursor < CONTEXT:
        raise ValueError('invalid cursor')
    difference = np.flatnonzero(baseline[cursor] != word)
    if len(difference) != 1:
        return None
    position = int(difference[0])
    if position == CENTER - cursor or word[position] != (int(baseline[cursor, position]) + 1) % SIZE:
        return None
    mask = int.from_bytes(image[4 * cursor:4 * cursor + 4], 'little')
    bit = 1 << position
    if not mask & bit:
        return int(previous[cursor])
    offset = MASK_BYTES + 2 * cursor
    address = int.from_bytes(image[offset:offset + 2], 'little') + 7 * bin(mask & (bit - 1)).count('1')
    index, shift = divmod(address, 8)
    return (int.from_bytes(image[PAYLOAD + index:PAYLOAD + index + 2], 'little') >> shift) & 127


def verify_image(site, answers):
    literal, image = compile_image(site, answers)
    positions = site.position - (site.position > CENTER - site.cursor)
    cells = site.cursor * (CONTEXT - 1) + positions
    np.testing.assert_array_equal(unpack(literal, 7, len(answers))[cells], answers)
    restored = [lookup(image, site.baseline, site.answers, int(cursor), word)
                for cursor, word in zip(site.cursor, site.current)]
    np.testing.assert_array_equal(restored, answers)
    flips = int(np.count_nonzero(answers != site.answers[site.cursor]))
    if len(image) != PAYLOAD + (7 * flips + 7) // 8:
        raise ValueError('extra payload')
    return dict(cells=len(answers), flips=flips, mask=MASK_BYTES, literal=len(literal),
                indexed=len(image) + 4, shared=3 * CONTEXT - 1, data=image.hex(), dense=literal.hex())