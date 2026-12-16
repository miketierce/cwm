"""R238. Factor the first pre-normalized residual and Q/K/V projection by token and position."""

import torch
from torch.nn import functional as functional

from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_logit_radius import center, direct, feed, finish, last_residual
from analysis.cassette_logit_update import Projections, Reader, split_heads, storage


RULES = ('joint', 'scalar', 'separate')
BASELINES = ('last32', 'table32', 'packed32')
REPLACED = ('token.', 'position.', 'layers.0.norm1.', 'layers.0.self_attn.in_proj_')


def as_parts(inputs, projected, attention):
    return Projections(inputs, *(split_heads(part, attention) for part in projected.chunk(3, dim=-1)))


def packed(parts):
    return torch.cat((parts.inputs, *(value.flatten(-2) for value in parts[1:])), dim=-1)


class Factors:
    @torch.inference_mode()
    def __init__(self, model, rule='joint'):
        if rule not in RULES:
            raise ValueError('unknown normalization rule')
        layer = model.layers[0]
        norm, attention = layer.norm1, layer.self_attn
        token, position = model.token.weight, model.position.weight
        joined = torch.cat((token, position))
        terms = functional.linear(center(joined) * norm.weight, attention.in_proj_weight)
        self.token, self.position = torch.cat((joined, terms), dim=1).split((SIZE, CONTEXT))
        self.bias = functional.linear(norm.bias, attention.in_proj_weight, attention.in_proj_bias)
        self.epsilon = token.new_tensor(norm.eps)
        self.width = attention.embed_dim
        self.rule = rule
        self.extra = ()
        if rule == 'scalar':
            inputs = position[:, None] + token[None]
            self.extra = (torch.rsqrt(inputs.var(dim=-1, correction=0) + self.epsilon),)
        elif rule == 'separate':
            self.extra = (token.var(dim=-1, correction=0), position.var(dim=-1, correction=0))

    def nbytes(self):
        return storage((self.token, self.position, self.bias, self.epsilon, *self.extra))

    def combine(self, tokens):
        if tokens.ndim != 2 or tokens.shape[1] != CONTEXT:
            raise ValueError('expected a batch of complete 32-ID windows')
        summed = self.token[tokens] + self.position
        inputs = summed[..., :self.width]
        if self.rule == 'joint':
            inverse = torch.rsqrt(inputs.var(dim=-1, correction=0) + self.epsilon)
        elif self.rule == 'scalar':
            inverse = self.extra[0][torch.arange(CONTEXT), tokens]
        else:
            token, position = self.extra
            inverse = torch.rsqrt(token[tokens] + position + self.epsilon)
        return inputs, summed[..., self.width:] * inverse[..., None] + self.bias

    def gather(self, tokens, attention):
        return as_parts(*self.combine(tokens), attention)


def grid():
    return torch.arange(SIZE)[:, None].expand(SIZE, CONTEXT)


def complete(model, parts):
    attention = model.layers[0].self_attn
    inputs = (value.transpose(1, 2) for value in parts[1:])
    means = functional.scaled_dot_product_attention(*inputs, is_causal=True)
    residual = parts.inputs + attention.out_proj(means.transpose(1, 2).flatten(-2))
    hidden = feed(model.layers[0], residual)
    return finish(model, last_residual(model, hidden)).logits


class Service:
    @torch.inference_mode()
    def __init__(self, model, name):
        self.model = model
        self.name = name
        self.attention = model.layers[0].self_attn
        if name == 'table32':
            self.reader = Reader(model)
        elif name == 'packed32':
            self.records = packed(Reader(model).table).flatten(0, 1)
        elif name not in ('original', 'last32'):
            self.factors = Factors(model, 'scalar' if name == 'fused' else name)

    def gather(self, tokens):
        if self.name == 'table32':
            return self.reader.gather(tokens)
        if self.name == 'packed32':
            values = functional.embedding(tokens + SIZE * torch.arange(CONTEXT), self.records)
            width = self.attention.embed_dim
            return as_parts(values[..., :width], values[..., width:], self.attention)
        if self.name == 'fused':
            factors = self.factors
            summed = functional.embedding(tokens, factors.token) + factors.position
            inverse = factors.extra[0][torch.arange(CONTEXT), tokens]
            projected = torch.addcmul(factors.bias, summed[..., factors.width:], inverse[..., None])
            return as_parts(summed[..., :factors.width], projected, self.attention)
        return self.factors.gather(tokens, self.attention)

    def predict(self, tokens):
        if self.name == 'original':
            return self.model(tokens)[:, -1]
        if self.name == 'last32':
            return direct(self.model, tokens).logits
        return complete(self.model, self.gather(tokens))

    def inventory(self):
        if self.name in ('original', 'last32'):
            count, size = 0, storage(value for name, value in self.model.named_parameters() if name.startswith(REPLACED))
        elif self.name in ('table32', 'packed32'):
            count = SIZE * CONTEXT
            size = storage(self.reader.table if self.name == 'table32' else [self.records])
        else:
            count = SIZE + CONTEXT
            size = self.factors.nbytes()
        return inventory(self.model, self.name, count, size)


def inventory(model, name, count, size):
    original = storage(model.parameters())
    common = storage(value for key, value in model.named_parameters() if not key.startswith(REPLACED))
    build = (count + int(count == SIZE + CONTEXT)) * 3 * model.layers[0].self_attn.embed_dim ** 2
    return dict(reader=name, records=count, first_bytes=size, common_bytes=common,
                deployed=common + size, original=original, build_mac=build)