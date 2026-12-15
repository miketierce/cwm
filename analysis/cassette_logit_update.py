"""R227. Token-position projections and exact single-substitution attention updates."""

from typing import NamedTuple

import torch
from torch.nn import functional as functional

from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_logit_radius import attend_last, feed, finish, last_residual, project_last


class Projections(NamedTuple):
    inputs: torch.Tensor
    queries: torch.Tensor
    keys: torch.Tensor
    values: torch.Tensor


class State(NamedTuple):
    tokens: torch.Tensor
    means: torch.Tensor
    log_mass: torch.Tensor
    probability: torch.Tensor
    keys: torch.Tensor
    values: torch.Tensor


class Patch(NamedTuple):
    index: torch.Tensor
    row: torch.Tensor
    attended: torch.Tensor
    unstable: torch.Tensor


def split_heads(values, attention):
    return values.unflatten(-1, (attention.num_heads, attention.head_dim))


def storage(parts):
    return sum(value.numel() * value.element_size() for value in parts)


class Reader:
    @torch.inference_mode()
    def __init__(self, model):
        self.model = model
        layer = model.layers[0]
        attention = layer.self_attn
        inputs = model.position.weight[:, None] + model.token.weight[None, :]
        projected = functional.linear(layer.norm1(inputs), attention.in_proj_weight, attention.in_proj_bias)
        queries, keys, values = projected.chunk(3, dim=-1)
        self.table = Projections(inputs, *(split_heads(item, attention) for item in (queries, keys, values)))
        self.positions = torch.arange(CONTEXT)
        self.divisor = attention.head_dim ** .5

    def gather(self, tokens):
        return Projections(*(part[self.positions, tokens] for part in self.table))

    def layer_one(self, rows, means):
        layer = self.model.layers[0]
        return feed(layer, rows + layer.self_attn.out_proj(means.flatten(-2)))

    def table_hidden(self, tokens):
        parts = self.gather(tokens)
        means = functional.scaled_dot_product_attention(*(item.transpose(1, 2) for item in parts[1:]), is_causal=True)
        return self.layer_one(parts.inputs, means.transpose(1, 2))

    def table_answer(self, tokens):
        return finish(self.model, last_residual(self.model, self.table_hidden(tokens)))

    def prepare(self, tokens):
        state, output, _, _ = self.prepare_parts(tokens)
        return state, output

    def prepare_parts(self, tokens):
        parts = self.gather(tokens)
        queries, keys, values = (item.transpose(1, 2) for item in parts[1:])
        scores = (queries @ keys.transpose(-1, -2)) / self.divisor
        scores = scores.masked_fill(self.model.mask, -torch.inf)
        log_mass = torch.logsumexp(scores, dim=-1)
        probability = scores.softmax(dim=-1)
        means = (probability @ values).transpose(1, 2)
        first = self.model.layers[0]
        residual = parts.inputs + first.self_attn.out_proj(means.flatten(-2))
        hidden = feed(first, residual)
        query, keys, values = project_last(self.model.layers[1], hidden)
        attended = hidden[:, -1] + attend_last(self.model.layers[1], query, keys, values)
        state = State(tokens, means, log_mass.transpose(1, 2), probability.permute(0, 2, 3, 1),
                      keys.contiguous(), values.contiguous())
        return state, finish(self.model, attended), residual, hidden

    def suffix(self, tokens, keys, values, cursor, current):
        different = current != tokens[cursor]
        if not (different.sum(dim=1) == 1).all() or (current < 0).any() or (current >= SIZE).any():
            raise ValueError('expected one legal substitution per window')
        start = different.long().argmax(dim=1)
        index, row = torch.where(self.positions >= start[:, None])
        parts = self.gather(current)
        means = functional.scaled_dot_product_attention(*(item.transpose(1, 2) for item in parts[1:]), is_causal=True)
        hidden = self.layer_one(parts.inputs[index, row], means.transpose(1, 2)[index, row])
        layer = self.model.layers[1]
        normalized = layer.norm1(hidden)
        weight = layer.self_attn.in_proj_weight
        bias = layer.self_attn.in_proj_bias
        width = layer.self_attn.embed_dim
        last = row == CONTEXT - 1
        query = functional.linear(normalized[last], weight[:width], bias[:width])[:, None]
        projected = functional.linear(normalized, weight[width:], bias[width:])
        updated_keys, updated_values = keys[cursor], values[cursor]
        updated_keys[index, row], updated_values[index, row] = projected.chunk(2, dim=-1)
        attended = hidden[last] + attend_last(layer, query, updated_keys, updated_values)
        return finish(self.model, attended)

    def patch(self, state, cursor, tokens):
        """Flatten only affected rows. Reject malformed edits before using a prior state."""
        different = tokens != state.tokens[cursor]
        if not (different.sum(dim=1) == 1).all() or (tokens < 0).any() or (tokens >= SIZE).any():
            raise ValueError('expected one legal substitution per window')
        position = different.long().argmax(dim=1)
        queries = torch.arange(len(tokens))
        replacement = tokens[queries, position]
        before = state.tokens[cursor, position]
        new_key = self.table.keys[position, replacement]
        new_value = self.table.values[position, replacement]
        old_value = self.table.values[position, before]
        index, row = torch.where(self.positions >= position[:, None])
        original = cursor[index]
        means = state.means[original, row].clone()
        replaced = row == position[index]
        active = ~replaced
        later, step = index[active], row[active]
        base = original[active]
        fixed = self.table.queries[step, tokens[later, step]]
        exponent = (fixed * new_key[later]).sum(-1) / self.divisor - state.log_mass[base, step]
        probability = state.probability[base, step, position[later]]
        weight = exponent.clamp(-60., 60.).exp()
        divisor = 1 - probability + weight
        bad = (exponent.abs() > 60.) | (divisor < 1e-8) | ~torch.isfinite(divisor)
        unstable = torch.zeros(len(tokens), dtype=torch.bool)
        unstable[later[bad.any(dim=1)]] = True
        means[active] = (means[active] - probability[..., None] * old_value[later]
                         + weight[..., None] * new_value[later]) / divisor.clamp_min(1e-8)[..., None]

        query = self.table.queries[position, replacement]
        batch, prefix = torch.where(self.positions <= position[:, None])
        key = self.table.keys[prefix, tokens[batch, prefix]]
        value = self.table.values[prefix, tokens[batch, prefix]]
        scores = query.new_full((len(tokens), CONTEXT, query.shape[1]), -torch.inf)
        scores[batch, prefix] = (query[batch] * key).sum(-1) / self.divisor
        contribution = scores.softmax(dim=1)[batch, prefix, :, None] * value
        means[replaced] = torch.zeros_like(query).index_add_(0, batch, contribution)
        inputs = self.table.inputs[row, tokens[index, row]]
        return Patch(index, row, inputs + self.model.layers[0].self_attn.out_proj(means.flatten(-2)), unstable)

    def second(self, state, cursor, patch):
        hidden = feed(self.model.layers[0], patch.attended)
        layer = self.model.layers[1]
        attention = layer.self_attn
        width = attention.embed_dim
        last = patch.row == CONTEXT - 1
        normalized = layer.norm1(hidden)
        weight, bias = attention.in_proj_weight, attention.in_proj_bias
        query = functional.linear(normalized[last], weight[:width], bias[:width])[:, None]
        changed = functional.linear(normalized, weight[width:], bias[width:])
        keys, values = state.keys[cursor], state.values[cursor]
        keys[patch.index, patch.row], values[patch.index, patch.row] = changed.chunk(2, dim=-1)
        return hidden[last] + attend_last(layer, query, keys, values)

    def update(self, state, cursor, tokens):
        patch = self.patch(state, cursor, tokens)
        attended = self.second(state, cursor, patch)
        if patch.unstable.any():
            attended[patch.unstable] = self.table_answer(tokens[patch.unstable]).attended
        return finish(self.model, attended), patch