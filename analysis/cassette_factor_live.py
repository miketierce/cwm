"""R241. Live packed components and a separate finite-domain correction control."""

from bisect import bisect_left

import numpy as np
import torch

from analysis.cassette_factor import Service, as_parts, inventory
from analysis.cassette_factor_precision import CHANNELS, HEADER, RECORDS, WIDTH
from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_logit_update import storage


MODES = ('live16', 'sum16', 'live20', 'sum20')
ENTRY = CONTEXT + 1


def validate(tokens):
    if tokens.ndim != 2 or tokens.shape[1] != CONTEXT or tokens.dtype != torch.long:
        raise ValueError('expected complete 32-ID integer windows')
    if (tokens < 0).any() or (tokens >= SIZE).any():
        raise ValueError('invalid alphabet ID')


def signed20(payload):
    parts = payload.reshape(*payload.shape[:-1], -1, 5).to(torch.int32)
    low = parts[..., 0] | (parts[..., 1] << 8) | ((parts[..., 2] & 15) << 16)
    high = (parts[..., 2] >> 4) | (parts[..., 3] << 4) | (parts[..., 4] << 12)
    return (torch.stack((low, high), dim=-1).flatten(-2) ^ (1 << 19)) - (1 << 19)


class Live(Service):
    def __init__(self, model, name, data):
        if name not in MODES:
            raise ValueError('unknown packed reader')
        self.model, self.name = model, name
        self.attention = model.layers[0].self_attn
        self.bits = int(name[-2:])
        start = HEADER + CHANNELS * 4
        if len(data) != start + RECORDS * CHANNELS * self.bits // 8:
            raise ValueError('incorrect image length')
        prefix = torch.from_numpy(np.frombuffer(data[:start], '<f4').copy())
        raw, self.bias, self.epsilon, self.scale = prefix.split([RECORDS * WIDTH, CHANNELS, 1, CHANNELS])
        self.raw = raw.view(RECORDS, WIDTH)
        dtype = '<i2' if self.bits == 16 else 'u1'
        self.codes = torch.from_numpy(np.frombuffer(data[start:], dtype).copy()).view(RECORDS, -1)

    def nbytes(self):
        return storage((self.raw, self.bias, self.epsilon, self.scale, self.codes))

    def inventory(self):
        return inventory(self.model, self.name, RECORDS, self.nbytes())

    def gather(self, tokens):
        inputs = self.raw[tokens] + self.raw[SIZE:]
        inverse = torch.rsqrt(inputs.var(dim=-1, correction=0) + self.epsilon)
        terms, positions = self.codes[tokens], self.codes[SIZE:]
        if self.bits == 20:
            terms, positions = signed20(terms), signed20(positions)
        if self.name.startswith('sum'):
            combined = (terms.to(torch.int32) + positions).float() * self.scale
        else:
            combined = terms.float() * self.scale + positions.float() * self.scale
        return as_parts(inputs, combined * inverse[..., None] + self.bias, self.attention)


def compile_exceptions(reader, jobs, calculate):
    entries = {}
    for job in jobs:
        approximate = calculate(reader.predict, job.tokens).argmax(-1).numpy()
        for index in np.flatnonzero(approximate != job.truth):
            word = job.tokens[index].numpy().astype(np.uint8).tobytes()
            answer = int(job.truth[index])
            if entries.setdefault(word, answer) != answer:
                raise ValueError('conflicting target answers')
    return len(entries).to_bytes(4, 'little') + b''.join(word + bytes([entries[word]]) for word in sorted(entries))


class Exceptions:
    def __init__(self, data):
        self.data = data
        if len(data) != 4 + ENTRY * len(self):
            raise ValueError('invalid answer image')

    def __len__(self):
        return int.from_bytes(self.data[:4], 'little')

    def __getitem__(self, index):
        if not 0 <= index < len(self):
            raise IndexError(index)
        start = 4 + ENTRY * index
        return self.data[start:start + CONTEXT]

    def correct(self, tokens, original):
        validate(tokens)
        if len(tokens) != len(original):
            raise ValueError('one prediction required per window')
        result = original.copy()
        hits = 0
        for index, word in enumerate(map(bytes, tokens.numpy().astype(np.uint8))):
            rank = bisect_left(self, word)
            if rank < len(self) and self[rank] == word:
                result[index] = self.data[4 + ENTRY * rank + CONTEXT]
                hits += 1
        return result, hits