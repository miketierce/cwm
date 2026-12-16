"""R246. Diagnose first-hidden reuse against full restart on numerical exceptions."""

import torch
from torch.nn import functional as functional

from analysis.cassette_execution_report import rows
from analysis.cassette_factor import as_parts, grid, packed
from analysis.cassette_factor_host import build, digest
from analysis.cassette_factor_retry import LIMITS
from analysis.cassette_factor_study import OUTPUT as PRIOR
from analysis.cassette_factor_tie import SHAPES, signed_gap
from analysis.cassette_logit_radius import feed, finish, first_layer, last_residual
from analysis.cassette_logit_update import storage


def hidden_rows(reader, tokens):
    model = reader.model
    if reader.name == 'last32':
        return first_layer(model, tokens)
    parts = reader.gather(tokens)
    layer = model.layers[0]
    inputs = (part.transpose(1, 2) for part in parts[1:])
    attended = functional.scaled_dot_product_attention(*inputs, is_causal=True)
    residual = parts.inputs + layer.self_attn.out_proj(attended.transpose(1, 2).flatten(-2))
    return feed(layer, residual)


def fast_tail(model, hidden):
    return finish(model, last_residual(model, hidden)).logits


def full_tail(model, hidden):
    return model.head(model.layers[1](hidden, src_mask=model.mask))[:, -1]


def fresh_parts(model, tokens):
    layer = model.layers[0]
    attention = layer.self_attn
    inputs = model.token(tokens) + model.position.weight
    product = functional.linear(layer.norm1(inputs), attention.in_proj_weight)
    return as_parts(inputs, product + attention.in_proj_bias, attention)


def attention_rows(model, parts, native=True):
    layer = model.layers[0]
    attention = layer.self_attn
    heads = attention.num_heads
    query, keys, values = (part.transpose(1, 2).contiguous().flatten(0, 1) for part in parts[1:])
    scores = torch.bmm(query * (attention.head_dim ** -.5), keys.transpose(1, 2)).unflatten(0, (-1, heads))
    if native:
        weights = torch.ops.aten._masked_softmax.default(scores, model.mask.expand_as(scores), -1, 2)
    else:
        weights = scores.masked_fill(model.mask, -torch.inf).softmax(-1)
    means = torch.bmm(weights.flatten(0, 1), values).unflatten(0, (-1, heads))
    residual = parts.inputs + attention.out_proj(means.transpose(1, 2).flatten(-2))
    return feed(layer, residual)


@torch.inference_mode()
def projection_checks(model, readers):
    tokens = grid()
    reference = packed(fresh_parts(model, tokens))
    for reader in readers:
        actual = packed(reader.gather(tokens))
        delta = (actual - reference).abs()
        yield dict(reader=reader.name, pairs=tokens.numel(), different=int(delta.any(-1).sum()),
                   residual=float(delta[..., :64].max()), peak=float(delta.max()))


@torch.inference_mode()
def attention_checks(model, readers, cases):
    for key, word, target in cases:
        for batch in SHAPES:
            tokens = word.repeat(batch, 1)
            original = first_layer(model, tokens)
            canonical = model(tokens)[:, -1]
            alternatives = [('fresh', fresh_parts(model, tokens))]
            alternatives.extend((reader.name, reader.gather(tokens)) for reader in readers)
            for name, parts in alternatives:
                for native in (True, False):
                    hidden = attention_rows(model, parts, native)
                    scores = full_tail(model, hidden)
                    answers = scores.argmax(-1)
                    yield dict(sha256=key, batch=batch, reader=name, softmax='native' if native else 'filled',
                               reference=target, answer=int(answers[0]), errors=int((answers != target).sum()),
                               gap=signed_gap(scores[0], target), hidden_peak=float((hidden - original).abs().max()),
                               peak=float((scores - canonical).abs().max()))


def flagged(scores, name):
    pair = scores.topk(2, dim=-1).values
    return torch.nonzero(pair[:, 0] - pair[:, 1] <= LIMITS[name]).flatten()


def disputed(population):
    index = {(job.suite, job.source, job.block): job for job in population}
    seen = set()
    for record in rows(PRIOR / 'failures.csv', reader='original'):
        job = index[record['suite'], record['source'], int(record['block'])]
        offset = int(record['offset'])
        word, target = job.tokens[offset], int(job.truth[offset])
        key = digest(word)
        if key != record['sha256'] or target != int(record['reference']):
            raise ValueError('different R242 key or label')
        if key not in seen:
            seen.add(key)
            yield key, word, target
    if len(seen) != 10:
        raise ValueError('incomplete R242 exceptions')


def inspect_batch(reader, tokens, target, original, canonical):
    model = reader.model
    hidden = hidden_rows(reader, tokens)
    scores = fast_tail(model, hidden)
    if not torch.equal(scores, reader.predict(tokens)):
        raise ValueError('changed fast path')
    indices = flagged(scores, reader.name)
    restored, restarted = scores.clone(), scores.clone()
    if len(indices):
        restored[indices] = full_tail(model, hidden[indices])
        restarted[indices] = model(tokens[indices])[:, -1]
    result = dict(reader=reader.name, batch=len(tokens), reference=target, flagged=len(indices),
                  hidden_bytes=storage([hidden]), selected_bytes=len(indices) * storage([hidden[0]]),
                  hidden_peak=float((hidden - original).abs().max()))
    for name, values in (('original', canonical), ('raw', scores), ('tail', restored), ('restart', restarted)):
        answers = values.argmax(-1)
        result[name] = int(answers[0])
        result[name + '_errors'] = int((answers != target).sum())
        result[name + '_distinct'] = int(answers.unique().numel())
        result[name + '_gap'] = signed_gap(values[0], target)
    return result


@torch.inference_mode()
def shape_checks(model, cases):
    readers = [build(model, name) for name in LIMITS]
    for key, word, target in cases:
        for batch in SHAPES:
            tokens = word.repeat(batch, 1)
            canonical = model(tokens)[:, -1]
            original = first_layer(model, tokens)
            if not torch.equal(full_tail(model, original), canonical):
                raise ValueError('different canonical split')
            for reader in readers:
                yield dict(sha256=key, **inspect_batch(reader, tokens, target, original, canonical))