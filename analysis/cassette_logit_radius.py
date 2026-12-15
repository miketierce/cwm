"""R226. Last-query control and sufficient centered radii around a known winner."""

from typing import NamedTuple

import torch
from torch.nn import functional as functional


RESERVE = .001
GELU_SLOPE = 1.13


class Output(NamedTuple):
    attended: torch.Tensor
    residual: torch.Tensor
    normalized: torch.Tensor
    logits: torch.Tensor


class Radius(NamedTuple):
    winner: torch.Tensor
    attended: torch.Tensor
    residual: torch.Tensor
    normalized: torch.Tensor


def center(values):
    return values - values.mean(dim=-1, keepdim=True)


def scale(values, normalization):
    return (center(values).square().mean(dim=-1) + normalization.eps).sqrt()


def feed(layer, attended):
    return attended + layer.linear2(layer.activation(layer.linear1(layer.norm2(attended))))


def finish(model, attended):
    residual = feed(model.layers[1], attended)
    norm, readout = model.head
    normalized = functional.layer_norm(residual, norm.normalized_shape, eps=norm.eps)
    logits = readout(normalized * norm.weight + norm.bias)
    return Output(attended, residual, normalized, logits)


def project_last(layer, hidden):
    normalized = layer.norm1(hidden)
    attention = layer.self_attn
    width = attention.embed_dim
    weight, bias = attention.in_proj_weight, attention.in_proj_bias
    query = functional.linear(normalized[:, -1:], weight[:width], bias[:width])
    keys, values = functional.linear(normalized, weight[width:], bias[width:]).chunk(2, dim=-1)
    return query, keys, values


def attend_last(layer, query, keys, values):
    attention = layer.self_attn
    heads, width = attention.num_heads, attention.head_dim
    parts = [value.reshape(len(value), -1, heads, width).transpose(1, 2) for value in (query, keys, values)]
    combined = functional.scaled_dot_product_attention(*parts)
    return attention.out_proj(combined.reshape(len(query), heads * width))


def last_residual(model, hidden):
    layer = model.layers[1]
    return hidden[:, -1] + attend_last(layer, *project_last(layer, hidden))


def first_layer(model, tokens):
    original = model.token(tokens) + model.position.weight
    return model.layers[0](original, src_mask=model.mask)


@torch.inference_mode()
def direct(model, tokens):
    return finish(model, last_residual(model, first_layer(model, tokens)))


def feed_gain(layer):
    incoming = center(layer.linear1.weight * layer.norm2.weight)
    outgoing = center(layer.linear2.weight.T).T
    return GELU_SLOPE * torch.linalg.matrix_norm(incoming, ord=2) * torch.linalg.matrix_norm(outgoing, ord=2)


def invert_motion(limit, sigma, root):
    return limit * sigma / (1 + limit / root)


def invert_feed(limit, sigma, gain, root):
    """Smaller root of t + gain*t/(sigma - t/root) = limit, avoiding cancellation."""
    total = sigma + gain + limit / root
    return 2 * limit * sigma / (total + (total.square() - 4 * limit * sigma / root).clamp_min(0).sqrt())


class Protection:
    def __init__(self, model):
        self.model = model
        norm, readout = model.head
        effective = center(readout.weight * norm.weight)
        self.distance = torch.linalg.vector_norm(effective[:, None] - effective[None, :], dim=-1)
        self.gain = feed_gain(model.layers[1])
        self.root = effective.shape[1] ** .5

    def radius(self, old):
        winner = old.logits.argmax(dim=-1)
        gaps = old.logits.gather(1, winner[:, None]) - old.logits - 2 * RESERVE
        norms = self.distance[winner]
        ratios = gaps / norms.clamp_min(1e-14)
        ratios.scatter_(1, winner[:, None], torch.inf)
        normalized = ratios.amin(dim=-1).clamp_min(0)
        residual = invert_motion(normalized, scale(old.residual, self.model.head[0]), self.root)
        attended = invert_feed(residual, scale(old.attended, self.model.layers[1].norm2), self.gain, self.root)
        return Radius(winner, attended, residual, normalized)


def radius_audit(old, new, radius, cursor, reference):
    result = {}
    for name in ('attended', 'residual', 'normalized'):
        motion = center(getattr(new, name) - getattr(old, name)[cursor])
        kept = torch.linalg.vector_norm(motion, dim=-1) < getattr(radius, name)[cursor]
        if (kept & (reference != radius.winner[cursor])).any():
            raise ValueError('radius authorized a different ID')
        result[name] = int(kept.sum())
    return result