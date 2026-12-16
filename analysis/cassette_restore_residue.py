"""R250. Recover exact first-projection weights from factor observations and lossless residuals."""

from hashlib import sha256
from itertools import groupby
from struct import Struct
from typing import NamedTuple
import zlib

import numpy as np
import torch
from torch.nn import functional as functional

from analysis.cassette_factor import as_parts
from analysis.cassette_factor_host import digest
from analysis.cassette_factor_live import signed20
from analysis.cassette_factor_precision import CHANNELS, WIDTH
from analysis.cassette_factor_service import BATCH
from analysis.cassette_logit import SIZE
from analysis.cassette_logit_radius import center
from analysis.cassette_logit_update import storage
from analysis.cassette_restore import attention_rows, fast_tail, full_tail, hidden_rows
from analysis.cassette_restore_order import different
from analysis.cassette_restore_service import select


BANKS = ('fused', 'live16', 'live20')
CODECS = ('direct', 'xor', 'delta')
HEADER = Struct('<4sBBH')
DIGEST = 32
SIGN = 1 << 31
MASK = (1 << 32) - 1
FIELDS = CHANNELS * WIDTH


class Projection(NamedTuple):
    gain: torch.Tensor
    shift: torch.Tensor
    bias: torch.Tensor
    weight: torch.Tensor


def original(model):
    layer = model.layers[0]
    return Projection(layer.norm1.weight, layer.norm1.bias, layer.self_attn.in_proj_bias, layer.self_attn.in_proj_weight)


def raw_vectors(reader):
    if reader.name == 'fused':
        factors = reader.factors
        return torch.cat((factors.token[:, :WIDTH], factors.position[:, :WIDTH]))
    if reader.name not in BANKS:
        raise ValueError('expected a factor bank')
    return reader.raw


def observations(reader):
    if reader.name == 'fused':
        factors = reader.factors
        return raw_vectors(reader), torch.cat((factors.token[:, WIDTH:], factors.position[:, WIDTH:]))
    codes = signed20(reader.codes) if reader.bits == 20 else reader.codes
    return reader.raw, codes.float() * reader.scale


def floats(value):
    return value.numpy().astype('<f4', copy=False).tobytes()


def checksum(raw, projection):
    result = sha256(floats(raw))
    for value in projection:
        result.update(floats(value))
    return result.digest()


def direction(gain):
    if not torch.isfinite(gain).all() or (gain == 0).any():
        raise ValueError('invalid normalization gain')
    normal = 1. / gain.numpy().astype(np.float64)
    return normal / np.linalg.norm(normal)


def estimate(raw, terms, gain, anchor):
    source = (center(raw) * gain).numpy().astype(np.float64)
    design = np.vstack((source, direction(gain)))
    responses = np.vstack((terms.numpy(), anchor)).astype(np.float64)
    solution, _, rank, singular = np.linalg.lstsq(design, responses, rcond=None)
    if rank != WIDTH or not np.isfinite(solution).all():
        raise ValueError('invalid projection recovery')
    return np.ascontiguousarray(solution.T, dtype='<f4'), singular


def ordered_keys(words):
    values = words.astype(np.int64)
    return np.where(values & SIGN, MASK - values, values + SIGN)


def residual(actual, predicted):
    delta = (ordered_keys(actual) - ordered_keys(predicted) + SIGN) % (MASK + 1) - SIGN
    return ((delta << 1) ^ (delta >> 31)).astype('<u4')


def recover(predicted, codes):
    zigzag = codes.astype(np.int64)
    delta = (zigzag >> 1) ^ -(zigzag & 1)
    keys = (ordered_keys(predicted) + delta) & MASK
    return np.where(keys & SIGN, keys - SIGN, MASK - keys).astype('<u4')


def encode(reader, codec):
    projection = original(reader.model)
    gain, shift, bias, weight = projection
    target = weight.numpy().view('<u4')
    metadata = HEADER.pack(b'R250', BANKS.index(reader.name), CODECS.index(codec), FIELDS)
    prefix = metadata + checksum(raw_vectors(reader), projection) + floats(gain) + floats(shift) + floats(bias)
    if codec == 'direct':
        codes = target
    else:
        raw, terms = observations(reader)
        anchor = (weight.numpy().astype(np.float64) @ direction(gain)).astype('<f4')
        prefix += anchor.tobytes()
        estimate_fp, _ = estimate(raw, terms, gain, anchor)
        prediction = estimate_fp.view('<u4')
        codes = target ^ prediction if codec == 'xor' else residual(target, prediction)
    planes = codes.view(np.uint8).reshape(FIELDS, 4).T.tobytes()
    return prefix + zlib.compress(planes, level=9)


def decode(reader, data):
    if len(data) < HEADER.size + DIGEST:
        raise ValueError('missing header')
    magic, bank, index, fields = HEADER.unpack_from(data)
    if magic != b'R250' or bank != BANKS.index(reader.name) or index >= len(CODECS) or fields != FIELDS:
        raise ValueError('incorrect projection header')
    codec = CODECS[index]
    start = HEADER.size + DIGEST
    size = 2 * WIDTH + CHANNELS + (CHANNELS if codec != 'direct' else 0)
    offset = start + 4 * size
    if len(data) <= offset:
        raise ValueError('missing projection data')
    prefix = torch.from_numpy(np.frombuffer(data, '<f4', size, start).copy())
    gain, shift, bias = prefix[:2 * WIDTH + CHANNELS].split((WIDTH, WIDTH, CHANNELS))
    stream = zlib.decompressobj()
    try:
        payload = stream.decompress(data[offset:], 4 * FIELDS + 1)
    except zlib.error as error:
        raise ValueError('invalid projection stream') from error
    if not stream.eof or stream.unused_data or len(payload) != 4 * FIELDS:
        raise ValueError('incorrect projection length')
    codes = np.frombuffer(payload, np.uint8).reshape(4, FIELDS).T.copy().view('<u4').reshape(CHANNELS, WIDTH)
    if codec == 'direct':
        raw = raw_vectors(reader)
    else:
        raw, terms = observations(reader)
        predicted, _ = estimate(raw, terms, gain, prefix[-CHANNELS:].numpy())
        words = predicted.view('<u4')
        codes = words ^ codes if codec == 'xor' else recover(words, codes)
    projection = Projection(gain, shift, bias, torch.from_numpy(codes.view('<f4')))
    if not all(torch.isfinite(value).all() for value in projection) or checksum(raw, projection) != data[HEADER.size:start]:
        raise ValueError('projection checksum mismatch')
    return projection


def restored_parts(reader, projection, tokens):
    if reader.name == 'fused':
        raw = reader.factors.token[tokens, :WIDTH] + reader.factors.position[:, :WIDTH]
    else:
        raw = reader.raw[tokens] + reader.raw[SIZE:]
    normalized = functional.layer_norm(raw, (WIDTH,), projection.gain, projection.shift, reader.model.layers[0].norm1.eps)
    projected = functional.linear(normalized, projection.weight) + projection.bias
    return as_parts(raw, projected, reader.attention)


def retry(reader, data, tokens):
    parts = restored_parts(reader, decode(reader, data), tokens)
    return full_tail(reader.model, attention_rows(reader.model, parts))


def diagnostics(reader):
    raw, terms = observations(reader)
    gain, _, _, weight = original(reader.model)
    source = (center(raw) * gain).numpy().astype(np.float64)
    raw_spectrum = np.linalg.svd(source, compute_uv=False)
    anchor = (weight.numpy().astype(np.float64) @ direction(gain)).astype('<f4')
    prediction, spectrum = estimate(raw, terms, gain, anchor)
    delta = abs(prediction.astype(float) - weight.numpy())
    return dict(reader=reader.name, smallest=raw_spectrum[-1], next_smallest=raw_spectrum[-2],
                anchored=spectrum[-1], largest=spectrum[0], unchanged=int((delta == 0).sum()),
                peak=delta.max(), rms=np.sqrt(np.mean(delta ** 2)))


def images(reader):
    original_bytes = storage(original(reader.model))
    base = reader.inventory()['deployed']
    for codec in CODECS:
        data = encode(reader, codec)
        projection = decode(reader, data)
        if any(different(left, right) for left, right in zip(projection, original(reader.model))):
            raise ValueError('different recovered operator')
        yield data, dict(reader=reader.name, codec=codec, stored=len(data), deployed=base + len(data),
                         shared_plain=base + original_bytes, transient=original_bytes, sha256=sha256(data).hexdigest())


@torch.inference_mode()
def verified_retry(job, reader, data):
    original_errors = errors = selected = batches = mismatch = 0
    for start in range(0, len(job.tokens), BATCH):
        tokens = job.tokens[start:start + BATCH]
        truth = torch.from_numpy(job.truth[start:start + BATCH].astype(np.int64))
        scores = reader.predict(tokens)
        answers = scores.argmax(-1)
        original_errors += int((answers != truth).sum())
        indices = select(scores, reader.name)
        if len(indices):
            active = tokens[indices]
            restored = retry(reader, data, active)
            mismatch += different(restored, reader.model(active)[:, -1])
            answers[indices] = restored.argmax(-1)
            batches += 1
            selected += len(indices)
        errors += int((answers != truth).sum())
    return dict(suite=job.suite, source=job.source, block=job.block, reader=reader.name, cases=len(job.tokens),
                raw=original_errors, selected=selected, restores=batches, logits=mismatch, errors=errors)


@torch.inference_mode()
def address_reuse(reader, population):
    seen = set()
    for suite, group in groupby(population, key=lambda job: job.suite):
        words, addresses, hits = [], set(), 0
        for job in group:
            for tokens in job.tokens.split(BATCH):
                if not len(tokens):
                    continue
                scores = fast_tail(reader.model, hidden_rows(reader, tokens))
                for word in tokens[select(scores, reader.name)]:
                    pairs = set(enumerate(word.tolist()))
                    hits += int(pairs <= seen)
                    words.append(word.numpy().astype(np.uint8).tobytes())
                    addresses.update(pairs)
        yield dict(reader=reader.name, suite=suite, selected=len(words), distinct=len(set(words)),
                   new=len(addresses - seen), cumulative=len(seen | addresses), covered=hits,
                   sha256=digest(np.frombuffer(b''.join(words), dtype=np.uint8)))
        seen.update(addresses)