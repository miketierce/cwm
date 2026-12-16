"""R269. A lossless split image with on-demand low mantissa planes."""

from hashlib import sha256
from struct import Struct
import zlib

import numpy as np
import torch
from torch.nn import functional as functional

from analysis.cassette_execution_report import rows
from analysis.cassette_factor import as_parts, complete
from analysis.cassette_factor_host import digest
from analysis.cassette_factor_precision import CHANNELS, WIDTH
from analysis.cassette_factor_service import BATCH, Job
from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_logit_update import storage
from analysis.cassette_restore import attention_rows, full_tail
from analysis.cassette_restore_host import Engine
from analysis.cassette_restore_order import different
from analysis.cassette_restore_service import registered_jobs, training_jobs
from analysis.cassette_restore_study import OUTPUT as PRIOR, probe_jobs


THRESHOLDS = {16: 2. ** -1, 24: 2. ** -9, 32: 2. ** -13}
HEADER = Struct('<3sBI')
PREFIX = HEADER.size + 64
FIELDS = CHANNELS * WIDTH
SEED = 20261233
EXTRA = 65536


def serialize(weight, bits):
    if bits not in THRESHOLDS or weight.dtype != torch.float32 or weight.shape != (CHANNELS, WIDTH):
        raise ValueError('invalid projection or precision')
    words = weight.numpy().astype('<f4', copy=False).tobytes()
    planes = np.frombuffer(words, np.uint8).reshape(FIELDS, 4).T
    split = 4 - bits // 8
    high = planes[split:].tobytes()
    body = zlib.compress(high, level=9)
    prefix = HEADER.pack(b'R69', bits, len(body)) + sha256(high).digest() + sha256(words).digest()
    return prefix + body, planes[:split].tobytes()


class Planes(Engine):
    def __init__(self, model, front, tail):
        if len(front) < PREFIX:
            raise ValueError('missing front')
        tag, bits, size = HEADER.unpack_from(front)
        if tag != b'R69' or bits not in THRESHOLDS or size != len(front) - PREFIX:
            raise ValueError('wrong front header')
        self.model, self.bits = model, bits
        self.plan = f'bits{bits}'
        self.prefix, self.front, self.tail = front[:PREFIX], front[PREFIX:], tail
        self.split = 4 - bits // 8
        if len(tail) != FIELDS * self.split:
            raise ValueError('incorrect tail length')

    @classmethod
    def compile(cls, model, bits):
        return cls(model, *serialize(model.layers[0].self_attn.in_proj_weight, bits))

    def inventory(self):
        original = storage(self.model.parameters())
        retained = original - 4 * FIELDS
        return dict(bits=self.bits, limit=THRESHOLDS[self.bits], retained=retained, header=PREFIX,
                    front=len(self.front), tail=len(self.tail), deployed=retained + PREFIX + len(self.front) + len(self.tail),
                    temporary=4 * FIELDS, original=original)

    def decode(self):
        stream = zlib.decompressobj()
        expected = (4 - self.split) * FIELDS
        try:
            raw = stream.decompress(self.front, expected + 1)
        except zlib.error as error:
            raise ValueError('invalid front data') from error
        if not stream.eof or stream.unused_data or len(raw) != expected or sha256(raw).digest() != self.prefix[8:40]:
            raise ValueError('invalid front data')
        octets = np.zeros((FIELDS, 4), np.uint8)
        octets[:, self.split:] = np.frombuffer(raw, np.uint8).reshape(-1, FIELDS).T
        if self.split:
            octets[:, self.split - 1] = 128
        return torch.from_numpy(octets.view('<f4').reshape(CHANNELS, WIDTH))

    def restore(self, weight):
        octets = weight.numpy().view(np.uint8).reshape(FIELDS, 4)
        if self.split:
            octets[:, :self.split] = np.frombuffer(self.tail, np.uint8).reshape(self.split, FIELDS).T
        if sha256(octets.tobytes()).digest() != self.prefix[40:]:
            raise ValueError('full weight checksum mismatch')

    def parts(self, tokens, weight, exact):
        layer = self.model.layers[0]
        attention = layer.self_attn
        raw = self.model.token(tokens) + self.model.position.weight
        normalized = layer.norm1(raw)
        bias = attention.in_proj_bias
        values = functional.linear(normalized, weight) + bias if exact else functional.linear(normalized, weight, bias)
        return as_parts(raw, values, attention)

    def evaluate(self, tokens):
        weight = self.decode()
        scores = complete(self.model, self.parts(tokens, weight, False))
        pair = scores.topk(2, dim=-1).values
        selected = torch.nonzero(pair[:, 0] - pair[:, 1] <= THRESHOLDS[self.bits]).flatten()
        restored = None
        if len(selected):
            self.restore(weight)
            hidden = attention_rows(self.model, self.parts(tokens[selected], weight, True))
            restored = full_tail(self.model, hidden)
        return scores, selected, restored

    def answer(self, tokens):
        scores, selected, restored = self.evaluate(tokens)
        result = scores.argmax(-1)
        if restored is not None:
            result[selected] = restored.argmax(-1)
        return result, len(selected)


def population(model):
    original = list(registered_jobs(model))
    population = original + list(training_jobs(model, original))
    index = {(job.suite, job.source, job.block): job for job in population}
    metadata = [row for row in rows(PRIOR / 'jobs.csv') if row['suite'] != 'shapes']
    if len(metadata) != len(index) or len(index) != len(population):
        raise ValueError('missing R249 job')
    for job, row in zip(population, metadata):
        if (job.suite, job.source, job.block) != (row['suite'], row['source'], int(row['block'])):
            raise ValueError('different job order')
        if digest(job.tokens) != row['inputs'] or digest(job.truth) != row['answers']:
            raise ValueError('different R249 answers')
    disputed = {}
    for row in rows(PRIOR / 'witnesses.csv'):
        if row['suite'] == 'shapes':
            continue
        job = index[row['suite'], row['source'], int(row['block'])]
        offset = int(row['offset'])
        word, answer = job.tokens[offset], int(job.truth[offset])
        if digest(word) != row['sha256'] or answer != int(row['reference']):
            raise ValueError('incorrect disputed label')
        disputed[row['sha256']] = (word, answer)
    if len(disputed) != 11:
        raise ValueError('incomplete dispute registry')
    cases = [(key, *values) for key, values in disputed.items()]
    yield from probe_jobs(cases)
    yield from population
    seen = {word for job in population for word in map(bytes, job.tokens.numpy().astype(np.uint8))}
    if len(seen) != 892679:
        raise ValueError('different prior coverage')
    rng = np.random.default_rng(SEED)
    selected = []
    while len(selected) < EXTRA:
        group = rng.integers(SIZE, size=(EXTRA - len(selected), CONTEXT), dtype=np.int64)
        for window, key in zip(group, map(bytes, group.astype(np.uint8))):
            if key not in seen:
                selected.append(window)
                seen.add(key)
    for first in range(0, EXTRA, 16 * BATCH):
        tokens = torch.from_numpy(np.stack(selected[first:first + 16 * BATCH]))
        answers = torch.cat([model(group)[:, -1].argmax(-1) for group in tokens.split(BATCH)])
        yield Job('extra', 'uniform', first, tokens, answers.numpy())


def score(reader, job, failures):
    counts = dict(batches=0, raw=0, selected=0, reloads=0, fetched=0, mismatches=0, errors=0)
    label = dict(suite=job.suite, source=job.source, block=job.block, bits=reader.bits)
    for start in range(0, len(job.tokens), BATCH):
        group = slice(start, start + BATCH)
        tokens = job.tokens[group]
        target = torch.from_numpy(job.truth[group].astype(np.int64))
        scores, selected, restored = reader.evaluate(tokens)
        answers = scores.argmax(-1)
        counts['batches'] += 1
        counts['fetched'] += len(reader.front)
        counts['raw'] += int((answers != target).sum())
        counts['selected'] += len(selected)
        if restored is not None:
            counts['mismatches'] += different(restored, reader.model(tokens[selected])[:, -1])
            counts['reloads'] += 1
            counts['fetched'] += len(reader.tail)
            answers[selected] = restored.argmax(-1)
        wrong = torch.nonzero(answers != target).flatten()
        counts['errors'] += len(wrong)
        if len(wrong):
            index = int(wrong[0])
            failures.append(dict(**label, offset=start + index, sha256=digest(tokens[index]), cases=len(wrong),
                                 target=int(target[index]), answer=int(answers[index])))
    return dict(**label, cases=len(job.tokens), inputs=digest(job.tokens), answers=digest(job.truth), **counts)


@torch.inference_mode()
def study(model):
    readers = [Planes.compile(model, bits) for bits in THRESHOLDS]
    records, failures, binaries = [], [], {}
    for reader in readers:
        binaries[reader.plan + '.bin'] = reader.prefix + reader.front + reader.tail
    for index, job in enumerate(population(model)):
        records.extend(score(reader, job, failures) for reader in readers)
        if index % 40 == 0:
            print('weight planes', index, job.suite, flush=True)
    return [reader.inventory() for reader in readers], records, failures, binaries