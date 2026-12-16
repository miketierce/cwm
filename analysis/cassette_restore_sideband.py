"""R251. Bounded-error responses as side information for exact operator loading."""

from struct import Struct

import numpy as np
import torch

from analysis.cassette_factor_precision import CHANNELS, RECORDS, SAMPLES, WIDTH
from analysis.cassette_logit_radius import center
from analysis.cassette_restore_residue import (
    DIGEST, FIELDS, MASK, SIGN, Projection, checksum, direction, encode, floats, observations, ordered_keys, original,
)


BITS = (8, 12, 16, 20, 24)
PRIMARY = 12
BLOCKS = (1, 8, 64)
BLOCK = 8
SEED = 20261229
HEADER = Struct('<4sBBH')
PREFIX = HEADER.size + DIGEST + (WIDTH * 2 + CHANNELS) * 4
SHIFTS = np.arange(32, dtype=np.int64)


def pack(values, widths):
    selected = SHIFTS < widths[:, None]
    return np.packbits(((values[:, None] >> SHIFTS) & 1)[selected], bitorder='little').tobytes()


def unpack(data, widths):
    size = int(widths.sum())
    if len(data) != (size + 7) // 8:
        raise ValueError('wrong sideband length')
    bits = np.unpackbits(np.frombuffer(data, np.uint8), bitorder='little')
    if bits[size:].any():
        raise ValueError('nonzero sideband padding')
    fields = np.zeros((len(widths), 32), np.uint8)
    fields[SHIFTS < widths[:, None]] = bits[:size]
    return fields @ (1 << SHIFTS)


def inverse(raw, gain):
    design = (center(raw) * gain).numpy().astype(np.float64)
    return np.linalg.pinv(np.vstack((design, direction(gain))))


def prediction(operator, signals, scale, anchor):
    return (operator @ np.vstack((signals * scale, anchor))).T


def keys(values):
    return ordered_keys(values.astype('<f4').view('<u4'))


def required_widths(target, nominal, radius):
    slack = 1e-10 * (1 + abs(nominal) + radius)
    lower = keys(np.nextafter(nominal - radius - slack, -np.inf))
    upper = keys(np.nextafter(nominal + radius + slack, np.inf))
    distance = np.maximum(abs(target - lower), abs(target - upper))
    return np.minimum(32, np.frexp(distance.astype(np.float64))[1] + 1).astype(np.int64)


def compile_image(reader, bits, block):
    if reader.name != 'fused' or bits not in BITS or block not in BLOCKS:
        raise ValueError('invalid sideband plan')
    raw, terms = observations(reader)
    projection = original(reader.model)
    gain, shift, bias, weight = projection
    operator = inverse(raw, gain)
    scale = np.abs(terms.numpy()).max(axis=0).astype('<f4')
    scale[scale == 0] = 1
    signals = terms.numpy().astype(np.float64) / scale
    anchor = (weight.numpy().astype(np.float64) @ direction(gain)).astype('<f4')
    nominal = prediction(operator, signals, scale, anchor)
    radius = scale.astype(np.float64)[:, None] * abs(operator[:, :RECORDS]).sum(axis=1) * 2. ** -bits
    target = keys(weight.numpy())
    needed = required_widths(target, nominal, radius)
    widths = needed.reshape(-1, block).max(axis=1)
    header = HEADER.pack(b'R251', bits, block, FIELDS) + checksum(raw, projection)
    prefix = header + floats(gain) + floats(shift) + floats(bias) + scale.tobytes() + anchor.tobytes()
    image = prefix + pack(widths - 1, np.full(len(widths), 5)) + pack(target.ravel(), widths.repeat(block))
    return image, signals, radius, widths


class Loader:
    def __init__(self, raw, image):
        if len(image) < PREFIX + 8 * CHANNELS:
            raise ValueError('missing sideband')
        magic, bits, block, fields = HEADER.unpack_from(image)
        if magic != b'R251' or bits not in BITS or block not in BLOCKS or fields != FIELDS:
            raise ValueError('invalid sideband header')
        self.raw = raw
        self.expected = image[HEADER.size:HEADER.size + DIGEST]
        start = HEADER.size + DIGEST
        prefix = torch.from_numpy(np.frombuffer(image[start:PREFIX], '<f4').copy())
        self.gain, self.shift, self.bias = prefix.split((WIDTH, WIDTH, CHANNELS))
        self.scale, self.anchor = np.frombuffer(image, '<f4', 2 * CHANNELS, PREFIX).reshape(2, CHANNELS)
        self.operator = inverse(raw, self.gain)
        first = PREFIX + 8 * CHANNELS
        count = FIELDS // block
        last = first + (count * 5 + 7) // 8
        self.widths = (unpack(image[first:last], np.full(count, 5)) + 1).repeat(block)
        self.residues = unpack(image[last:], self.widths)

    def recover(self, signals):
        if signals.shape != (RECORDS, CHANNELS) or not np.isfinite(signals).all():
            raise ValueError('invalid side information')
        predicted = keys(prediction(self.operator, signals, self.scale, self.anchor)).ravel()
        period = 1 << self.widths
        half = period // 2
        offset = (self.residues - predicted + half) % period - half
        actual = np.where(self.widths == 32, self.residues, predicted + offset)
        if (actual < 0).any() or (actual > MASK).any():
            raise ValueError('sideband key out of range')
        values = np.where(actual & SIGN, actual - SIGN, MASK - actual).astype('<u4')
        weight = torch.from_numpy(values.view('<f4').reshape(CHANNELS, WIDTH))
        projection = Projection(self.gain, self.shift, self.bias, weight)
        if checksum(self.raw, projection) != self.expected:
            raise ValueError('sideband checksum mismatch')
        return projection


def levels(data, bits):
    payload = data[PREFIX:]
    kept = min(len(payload), SAMPLES * bits // 8)
    digits = np.unpackbits(np.frombuffer(payload[:kept], np.uint8), bitorder='little')
    padded = np.pad(digits, (0, -len(digits) % bits))
    symbols = padded.reshape(-1, bits) @ (1 << SHIFTS[:bits])
    maximum = (1 << bits) - 1
    signal = 2 * symbols.astype(float) / maximum - 1
    for sign in (-1., 1.):
        received = np.rint((signal + sign * 2. ** -bits + 1) * (maximum / 2)).astype(np.int64)
        np.testing.assert_array_equal(received, symbols)
    return dict(digital=len(data), used=len(symbols), offloaded=kept, remaining=len(data) - kept)


def probes(operator, rng):
    yield 'clean', np.zeros((RECORDS, 1))
    yield 'positive', np.ones((RECORDS, 1))
    yield 'negative', -np.ones((RECORDS, 1))
    yield 'uniform', rng.uniform(-1, 1, (RECORDS, CHANNELS))
    for index, row in enumerate(operator[:, :RECORDS]):
        yield f'upper{index}', np.sign(row[:, None])
        yield f'lower{index}', -np.sign(row[:, None])


@torch.inference_mode()
def study(reader):
    raw, _ = observations(reader)
    weights = original(reader.model).weight.numpy()
    rng = np.random.default_rng(SEED)
    direct = encode(reader, 'direct')
    costs, checks, binaries = [], [], {}
    for bits in BITS:
        baseline = levels(direct, bits)
        for block in BLOCKS:
            image, signals, radius, widths = compile_image(reader, bits, block)
            loader = Loader(raw, image)
            np.testing.assert_array_equal(loader.recover(signals).weight.numpy().view('<u4'), weights.view('<u4'))
            costs.append(dict(bits=bits, block=block, side=len(image), literal=int((widths == 32).sum() * block),
                              radius=radius.max(), **baseline))
            if block != BLOCK:
                continue
            binaries[f'side{bits}.bin'] = image
            nominal = prediction(loader.operator, signals, loader.scale, loader.anchor)
            for probe, offsets in probes(loader.operator, rng):
                for multiplier in ((1, 2) if probe.startswith(('upper', 'lower')) else (1,)):
                    perturbed = signals + offsets * multiplier * 2. ** -bits
                    inferred = prediction(loader.operator, perturbed, loader.scale, loader.anchor)
                    changed = int(np.count_nonzero(keys(inferred) != keys(nominal)))
                    try:
                        reconstructed = loader.recover(perturbed)
                    except ValueError:
                        if multiplier == 1:
                            raise
                        refused = True
                    else:
                        np.testing.assert_array_equal(reconstructed.weight.numpy().view('<u4'), weights.view('<u4'))
                        refused = False
                    checks.append(dict(bits=bits, probe=probe, multiplier=multiplier, changed=changed,
                                       peak=float(abs(inferred - nominal).max()), refused=int(refused)))
    return costs, checks, binaries