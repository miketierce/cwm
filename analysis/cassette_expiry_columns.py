"""R206. Direct, per-cursor answer guards within a fixed bit budget."""

from math import comb
from typing import NamedTuple

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_expiry_alarm import BUDGET, WIDTH


FORMATS = ('bitmap', 'list', 'ranked_copy', 'ranked')
DIRECTORY = 2 * CONTEXT
CAPACITY = BUDGET * 8 - DIRECTORY


class Choice(NamedTuple):
    opcode: int
    cost: int
    code: int
    saved: int


def rank_width(count):
    return (comb(WIDTH, count) - 1).bit_length()


def encode_guard(members, kind):
    if kind == 'bitmap':
        return WIDTH, sum(1 << rank for rank in members)
    count = len(members)
    if count >= WIDTH:
        raise ValueError('a full guard cannot save work')
    if kind == 'list':
        value = sum(rank << (6 * index) for index, rank in enumerate(members))
        return 6 + 6 * count, count | (value << 6)
    index = sum(comb(rank, position) for position, rank in enumerate(members, 1))
    return 6 + rank_width(count), count | (index << 6)


def read_guard(bits, kind):
    if kind == 'bitmap':
        return [rank for rank in range(WIDTH) if bits & (1 << rank)], bits >> WIDTH
    count, payload = bits & 63, bits >> 6
    if kind == 'list':
        members = [(payload >> (6 * index)) & 63 for index in range(count)]
        if members != sorted(set(members)):
            raise ValueError('invalid rank list')
        return members, payload >> (6 * count)
    length = rank_width(count)
    code = payload & ((1 << length) - 1)
    if code >= comb(WIDTH, count):
        raise ValueError('not a subset of this size')
    members = []
    rank = WIDTH - 1
    for position in range(count, 0, -1):
        while comb(rank, position) > code:
            rank -= 1
        members.append(rank)
        code -= comb(rank, position)
        rank -= 1
    return members[::-1], payload >> length


def choices(answers, default, kind):
    yield Choice(0, 0, 0, 0)
    alternative = int(np.bincount(answers, minlength=SIZE).argmax())
    for opcode, answer in ((2, default), (3, alternative)):
        if opcode == 3 and (kind == 'ranked_copy' or answer == default):
            continue
        veto = np.flatnonzero(answers != answer).tolist()
        if len(veto) == WIDTH:
            continue
        if not veto and opcode == 2:
            yield Choice(1, 0, 0, WIDTH)
            continue
        cost, code = encode_guard(veto, kind)
        if opcode == 3:
            cost, code = cost + 7, answer | (code << 7)
        yield Choice(opcode, cost, code, WIDTH - len(veto))


def compile_columns(answers, defaults, kind):
    if kind not in FORMATS or answers.shape != (WIDTH, CONTEXT) or defaults.shape != (CONTEXT,):
        raise ValueError('invalid column program')
    states = {0: (0, 0, 0)}
    for age in range(CONTEXT):
        options = list(choices(answers[:, age], int(defaults[age]), kind))
        following = {}
        for used, (score, header, payload) in states.items():
            for option in options:
                cost = used + option.cost
                total = score + option.saved
                if cost <= CAPACITY and (cost not in following or following[cost][0] < total):
                    following[cost] = total, header | (option.opcode << (2 * age)), payload | (option.code << used)
        states = following
    used = max(states, key=lambda cost: (states[cost][0], -cost))
    score, header, payload = states[used]
    return (header | (payload << DIRECTORY)).to_bytes(BUDGET, 'little'), used + DIRECTORY, score


def decode_columns(image, defaults, kind):
    if kind not in FORMATS or len(image) != BUDGET:
        raise ValueError('invalid column program')
    header = int.from_bytes(image, 'little')
    payload = header >> DIRECTORY
    answers = np.broadcast_to(defaults, (WIDTH, CONTEXT)).astype(int).copy()
    for age in range(CONTEXT):
        opcode = (header >> (2 * age)) & 3
        if opcode == 0:
            answers[:, age] = -1
        elif opcode >= 2:
            if opcode == 3:
                if (payload & 127) >= SIZE or kind == 'ranked_copy':
                    raise ValueError('invalid alternative ID')
                answers[:, age] = payload & 127
                payload >>= 7
            members, payload = read_guard(payload, kind)
            answers[members, age] = -1
    if payload:
        raise ValueError('nonzero padding')
    return answers


def columns(edits, cold):
    for index, block in enumerate(edits.paths.blocks):
        defaults = edits.paths.defaults[index]
        labels = edits.answers[index]
        for kind in FORMATS:
            image, bits, saved = compile_columns(labels, defaults, kind)
            reading = decode_columns(image, defaults, kind)
            skip = reading >= 0
            if skip.sum() != saved:
                raise ValueError('decoded utility changed')
            np.testing.assert_array_equal(reading[skip], labels[skip])
            yield dict(block=block, rule=kind, size=len(image), bits=bits, windows=skip.size,
                       paid=(~skip).sum(), skipped=saved, cold=cold[index].sum(),
                       cold_skips=(cold[index] & skip).sum(), replacements=(edits.changed[index] & skip).sum(),
                       image=image.hex())