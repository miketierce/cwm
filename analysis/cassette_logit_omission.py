"""R228-R229. Guarded omission of small key/value changes with exact fallback."""

from typing import NamedTuple

import torch
from torch.nn import functional as functional

from analysis.cassette_logit import CONTEXT
from analysis.cassette_logit_radius import Protection, attend_last, center, feed, feed_gain, finish, scale
from analysis.cassette_logit_update import Reader, split_heads


PRIMARY = .25
LIMITS = (.01, .05, PRIMARY, 1.)
BUDGETS = (.05, .25, 1.)


class Cache(NamedTuple):
    state: tuple
    first: torch.Tensor
    before: torch.Tensor
    after: torch.Tensor
    attended: torch.Tensor
    radius: tuple


class Decision(NamedTuple):
    answer: torch.Tensor
    old: torch.Tensor
    proxy: torch.Tensor
    retry: torch.Tensor
    exact: torch.Tensor
    omitted: torch.Tensor
    bound: torch.Tensor
    attended: torch.Tensor


def movement(distance, sigma, root):
    denominator = sigma - distance / root
    return (distance / denominator.clamp_min(1e-15)).clamp_max(2 * root)


def mean_bound(probability, distance, score, value):
    """One error radius per head, including the changed softmax denominator."""
    mass = (probability * (-score).expm1()).sum(dim=-1)
    change = score.expm1()
    numerator = (probability * (change * distance + (change + 1) * value)).sum(dim=-1)
    return numerator / (1 + mass)


class Guarded(Reader):
    @torch.inference_mode()
    def __init__(self, model):
        super().__init__(model)
        self.protection = Protection(model)
        self.gain = feed_gain(model.layers[0])
        layer = model.layers[1]
        attention = layer.self_attn
        self.width = attention.embed_dim
        self.heads = attention.num_heads
        _, keys, values = attention.in_proj_weight.chunk(3, dim=0)
        shape = (self.heads, attention.head_dim, self.width)
        self.key_map = center(keys * layer.norm1.weight).reshape(shape) / self.divisor
        self.value_gain = torch.linalg.matrix_norm(center(values * layer.norm1.weight).reshape(shape), ord=2)
        self.output_gain = torch.linalg.matrix_norm(center(attention.out_proj.weight.T).T, ord=2)

    def cache(self, tokens):
        state, output, residual, hidden = self.prepare_parts(tokens)
        first, second = self.model.layers
        return Cache(state, residual, scale(residual, first.norm2), scale(hidden, second.norm1),
                     output.attended, self.protection.radius(output))

    def late(self, cache, cursor, tokens):
        patch = self.patch(cache.state, cursor, tokens)
        attended = self.second(cache.state, cursor, patch)
        delta = torch.linalg.vector_norm(center(attended - cache.attended[cursor]), dim=-1)
        keep = (delta < cache.radius.attended[cursor]) & ~patch.unstable
        result = cache.radius.winner[cursor].clone()
        missing = ~keep & ~patch.unstable
        if missing.any():
            result[missing] = finish(self.model, attended[missing]).logits.argmax(dim=-1)
        if patch.unstable.any():
            result[patch.unstable] = self.table_answer(tokens[patch.unstable]).logits.argmax(dim=-1)
        return result, keep

    def uncertainty(self, cache, cursor, patch, query):
        root = self.protection.root
        source = cursor[patch.index], patch.row
        delta = torch.linalg.vector_norm(center(patch.attended - cache.first[source]), dim=-1)
        residual = delta + self.gain * movement(delta, cache.before[source], root)
        normalized = movement(residual, cache.after[source], root)
        effective = torch.einsum('bhd,hdw->bhw', query, self.key_map)
        gain = torch.linalg.vector_norm(effective, dim=-1)
        return normalized[:, None] * gain[patch.index], normalized[:, None] * self.value_gain

    def project(self, residual):
        first, second = self.model.layers
        attention = second.self_attn
        hidden = feed(first, residual)
        normalized = second.norm1(hidden)
        weight, bias = attention.in_proj_weight, attention.in_proj_bias
        projected = functional.linear(normalized, weight[self.width:], bias[self.width:])
        return projected.chunk(2, dim=-1)

    def select(self, candidates, patch, radius, heads, keys, values, score_error, value_error):
        return candidates

    def decide(self, cache, cursor, tokens, limit=PRIMARY):
        if not 0 <= limit <= 1.:
            raise ValueError('invalid score limit')
        patch = self.patch(cache.state, cursor, tokens)
        first, second = self.model.layers
        attention = second.self_attn
        last = patch.row == CONTEXT - 1
        hidden = feed(first, patch.attended[last])
        projected = functional.linear(second.norm1(hidden), attention.in_proj_weight, attention.in_proj_bias)
        query, key, value = projected.chunk(3, dim=-1)
        heads = split_heads(query, attention)
        score_error, value_error = self.uncertainty(cache, cursor, patch, heads)
        keys = cache.state.keys[cursor]
        values = cache.state.values[cursor]
        keys[:, -1], values[:, -1] = key, value
        candidates = ~last & (score_error.amax(dim=1) <= limit) & ~patch.unstable[patch.index]
        skip = self.select(candidates, patch, cache.radius.attended[cursor], heads, keys, values, score_error, value_error)
        active = ~last & ~skip
        address = patch.index[active], patch.row[active]
        keys[address], values[address] = self.project(patch.attended[active])

        scores = torch.einsum('bhd,bthd->bht', heads, split_heads(keys, attention)) / self.divisor
        probability = scores.softmax(dim=-1)
        by_head = split_heads(values, attention)
        means = torch.einsum('bht,bthd->bhd', probability, by_head)
        attended = hidden + attention.out_proj(means.flatten(1))
        omitted = torch.bincount(patch.index[skip], minlength=len(tokens))
        position = patch.index[skip], patch.row[skip]
        score = torch.zeros_like(probability).transpose(1, 2)
        deviation = torch.zeros_like(score)
        distance = torch.zeros_like(score)
        score[position] = score_error[skip]
        deviation[position] = value_error[skip]
        distance[position] = torch.linalg.vector_norm(by_head[position] - means[position[0]], dim=-1)
        per_head = mean_bound(probability, distance.transpose(1, 2), score.transpose(1, 2), deviation.transpose(1, 2))
        bound = self.output_gain * torch.linalg.vector_norm(per_head, dim=-1) + (omitted > 0) * 1e-9

        displacement = torch.linalg.vector_norm(center(attended - cache.attended[cursor]), dim=-1)
        old = (displacement + bound < cache.radius.attended[cursor]) & ~patch.unstable
        answer = cache.radius.winner[cursor].clone()
        pending = ~old & ~patch.unstable
        proxy = torch.zeros_like(old)
        exact = pending & (omitted == 0)
        if exact.any():
            answer[exact] = finish(self.model, attended[exact]).logits.argmax(dim=-1)
        need = pending & ~exact
        if need.any():
            radius = self.protection.radius(finish(self.model, attended[need]))
            proxy[need] = bound[need] < radius.attended
            answer[need] = radius.winner
        retry = need & ~proxy
        if retry.any():
            failed = skip & retry[patch.index]
            address = patch.index[failed], patch.row[failed]
            keys[address], values[address] = self.project(patch.attended[failed])
            repaired = hidden[retry] + attend_last(second, query[retry, None], keys[retry], values[retry])
            answer[retry] = finish(self.model, repaired).logits.argmax(dim=-1)
        if patch.unstable.any():
            answer[patch.unstable] = self.table_answer(tokens[patch.unstable]).logits.argmax(dim=-1)
            retry |= patch.unstable
        return Decision(answer, old, proxy, retry, exact, omitted, bound, attended)


class Budgeted(Guarded):
    def __init__(self, model, fraction=PRIMARY):
        super().__init__(model)
        self.fraction = fraction

    def select(self, candidates, patch, radius, heads, keys, values, score_error, value_error):
        """Plan only. Recompute the probabilities after buying the other rows."""
        attention = self.model.layers[1].self_attn
        scores = torch.einsum('bhd,bthd->bht', heads, split_heads(keys, attention)) / self.divisor
        probability = scores.softmax(dim=-1)
        by_head = split_heads(values, attention)
        means = torch.einsum('bht,bthd->bhd', probability, by_head)
        index, row = patch.index[candidates], patch.row[candidates]
        distance = torch.linalg.vector_norm(by_head[index, row] - means[index], dim=-1)
        growth = score_error[candidates].expm1()
        change = growth * distance + (growth + 1) * value_error[candidates]
        estimates = self.output_gain * (probability.transpose(1, 2)[index, row] * change).sum(dim=-1)
        costs = radius.new_full((len(radius), CONTEXT), torch.inf)
        costs[index, row] = estimates
        ordered, indices = costs.sort(dim=1, stable=True)
        accepted = ordered.cumsum(dim=1) <= self.fraction * radius[:, None]
        selected = torch.zeros_like(accepted).scatter_(1, indices, accepted)
        return selected[patch.index, patch.row]


def audit(result, exact, truth, winner):
    error = torch.linalg.vector_norm(center(result.attended - exact), dim=-1)
    if (error > result.bound + 1e-10).any() or not torch.isfinite(result.bound).all():
        raise ValueError('proxy displacement exceeded the bound')
    if (result.answer != truth).any():
        raise ValueError('incorrect protected or repaired winner')
    if not (result.old.int() + result.proxy + result.exact + result.retry == 1).all():
        raise ValueError('ambiguous route')
    accepted = result.old | result.proxy
    return dict(cases=len(truth), old=int(result.old.sum()), proxy=int(result.proxy.sum()),
                new_winner=int((result.proxy & (winner != truth)).sum()), exact=int(result.exact.sum()),
                retry=int(result.retry.sum()), proposed=int(result.omitted.sum()),
                skipped=int(result.omitted[accepted].sum()), no_rows=int((result.omitted == 0).sum()),
                largest_error=float(error.max()), max_bound=float(result.bound.max()),
                excess=float((error - result.bound).max()))