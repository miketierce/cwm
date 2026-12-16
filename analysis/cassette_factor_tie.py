"""R242. Separate archived labels, canonical runs, and alternative computations near ties."""

from hashlib import sha256

import numpy as np
import torch

from analysis.cassette_draft import contexts, corpus
from analysis.cassette_factor import BASELINES, Factors, Service
from analysis.cassette_factor_live import MODES, Live
from analysis.cassette_factor_precision import encode
from analysis.cassette_factor_service import BATCH


SHAPES = (1, 2, 32, 113, 256)


def comparisons(model):
    factors = Factors(model)
    return [Service(model, name) for name in (*BASELINES, 'joint', 'scalar')] + [
        Live(model, name, encode(factors, int(name[-2:]))) for name in MODES]


def signed_gap(logits, winner):
    rivals = logits.clone()
    rivals[winner] = -torch.inf
    return float(logits[winner].double() - rivals.max().double())


def diagnostics(job, scores, winners, names):
    reference = scores['original']
    failed = np.logical_or.reduce([winners[name] != job.truth for name in names])
    for index in np.flatnonzero(failed):
        token = job.tokens[index]
        key = sha256(token.numpy().astype(np.uint8).tobytes()).hexdigest()
        registered = int(job.truth[index])
        for name in names:
            current = scores[name][index]
            yield dict(suite=job.suite, source=job.source, block=job.block, offset=index, sha256=key,
                       reference=registered, reader=name, answer=int(winners[name][index]),
                       gap=signed_gap(current, registered), peak=float(abs(current - reference[index]).max()))


def shape_checks(tokens, target, key, model, double, readers):
    double_logits = double(tokens[None])[:, -1][0]
    yield dict(sha256=key, batch=1, reader='original64', answer=int(double_logits.argmax()), distinct=1,
               gap=signed_gap(double_logits, target), delta=0.)
    for size in SHAPES:
        inputs = tokens.repeat(size, 1)
        values = {'original': model(inputs)[:, -1]}
        values.update({reader.name: reader.predict(inputs) for reader in readers})
        for name, result in values.items():
            answers = result.argmax(-1)
            yield dict(sha256=key, batch=size, reader=name, answer=int(answers[0]), distinct=int(answers.unique().numel()),
                       gap=signed_gap(result[0], target), delta=float((result[0].double() - double_logits).abs().max()))


def natural_inputs():
    _, (_, middle, held) = corpus()
    return dict(compilation=contexts(middle), text=contexts(held))


def original_batch(model, inputs, token, target):
    found = np.flatnonzero((inputs == token.numpy()).all(axis=1))
    if not len(found):
        raise ValueError('missing original context')
    position = int(found[0])
    start = position // BATCH * BATCH
    row = model(torch.from_numpy(inputs[start:start + BATCH].copy()))[position - start, -1]
    return dict(position=position, batch=min(BATCH, len(inputs) - start), answer=int(row.argmax()),
                reference=target, gap=signed_gap(row, target))


@torch.inference_mode()
def audit(model, double, disputed, readers):
    samples = natural_inputs()
    shapes, original = [], []
    for key, (job, index) in disputed.items():
        token = job.tokens[index]
        target = int(job.truth[index])
        shapes.extend(shape_checks(token, target, key, model, double, readers))
        if job.suite == 'challenge' and job.source in samples:
            original.append(dict(sha256=key, source=job.source,
                                 **original_batch(model, samples[job.source], token, target)))
    return shapes, original