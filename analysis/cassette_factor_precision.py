"""R240. Packed, signed first-layer component images; no expanded pair cache."""

from hashlib import sha256

import numpy as np
import torch

from analysis.cassette_factor import Factors, Service
from analysis.cassette_logit import CONTEXT, SIZE


BITS = (8, 12, 16, 18, 19, 20, 21, 22, 24)
PRIMARY = 21
RECORDS = SIZE + CONTEXT
WIDTH = 64
CHANNELS = 3 * WIDTH
SAMPLES = RECORDS * CHANNELS
HEADER = (RECORDS * WIDTH + CHANNELS + 1) * 4


def pack_signed(codes, bits):
    values = np.asarray(codes, dtype=np.int64).ravel()
    if bits not in BITS or (values < -(1 << (bits - 1))).any() or (values >= 1 << (bits - 1)).any():
        raise ValueError('invalid signed field')
    digits = (values[:, None] >> np.arange(bits)) & 1
    return np.packbits(digits, bitorder='little').tobytes()


def unpack_signed(data, bits, count):
    if bits not in BITS or len(data) != (count * bits + 7) // 8:
        raise ValueError('invalid payload length')
    digits = np.unpackbits(np.frombuffer(data, np.uint8), bitorder='little')
    if digits[count * bits:].any():
        raise ValueError('nonzero padding')
    sign = 1 << (bits - 1)
    values = digits[:count * bits].reshape(count, bits) @ (1 << np.arange(bits, dtype=np.int64))
    return ((values ^ sign) - sign).astype(np.int32)


def components(factors):
    joined = torch.cat((factors.token, factors.position)).numpy()
    return joined[:, :WIDTH], joined[:, WIDTH:]


def quantize(terms, bits):
    peak = np.max(np.abs(terms), axis=0)
    limit = (1 << (bits - 1)) - 1
    scales = np.where(peak == 0, 1., peak.astype(np.float64) / limit).astype('<f4')
    codes = np.rint(terms.astype(np.float64) / scales).clip(-limit, limit).astype(np.int32)
    return scales, codes


def encode(factors, bits):
    raw, terms = components(factors)
    if raw.dtype != np.float32 or factors.rule != 'joint':
        raise ValueError('expected original FP32 joint factors')
    prefix = np.r_[raw.ravel(), factors.bias.numpy(), factors.epsilon.item()].astype('<f4').tobytes()
    if bits == 'half':
        return prefix + terms.astype('<f2').tobytes()
    if bits not in BITS:
        raise ValueError('invalid precision')
    scales, codes = quantize(terms, bits)
    return prefix + scales.tobytes() + pack_signed(codes, bits)


class Decoded(Factors):
    def __init__(self, data, bits):
        header = np.frombuffer(data[:HEADER], '<f4').copy()
        raw = header[:RECORDS * WIDTH].reshape(RECORDS, WIDTH)
        self.bias = torch.from_numpy(header[-CHANNELS - 1:-1].copy())
        self.epsilon = torch.tensor(float(header[-1]), dtype=torch.float32)
        self.width, self.rule, self.extra = WIDTH, 'joint', ()
        if bits == 'half':
            terms = np.frombuffer(data[HEADER:], '<f2').astype(np.float32).reshape(RECORDS, CHANNELS)
        else:
            start = HEADER + CHANNELS * 4
            scales = np.frombuffer(data[HEADER:start], '<f4')
            codes = unpack_signed(data[start:], bits, SAMPLES).reshape(RECORDS, CHANNELS)
            terms = codes.astype(np.float32) * scales
        joined = torch.from_numpy(np.column_stack((raw, terms)))
        self.token, self.position = joined.split((SIZE, CONTEXT))


class Quantized(Service):
    def __init__(self, model, data, bits):
        self.model = model
        self.name = 'half' if bits == 'half' else f'int{bits}'
        self.attention = model.layers[0].self_attn
        self.factors = Decoded(data, bits)
        self.size = len(data)

    def precision(self, original, data):
        discrepancy = components(self.factors)[1].astype(float) - components(original)[1]
        common = self.inventory()['common_bytes']
        return dict(reader=self.name, stored=self.size, deployed=self.size + common,
                    expanded=self.factors.nbytes() + common, sha256=sha256(data).hexdigest(),
                    peak=np.abs(discrepancy).max(), rms=np.sqrt(np.mean(discrepancy ** 2)))


def images(model):
    factors = Factors(model)
    for bits in (*BITS, 'half'):
        data = encode(factors, bits)
        reader = Quantized(model, data, bits)
        yield reader, reader.precision(factors, data), data