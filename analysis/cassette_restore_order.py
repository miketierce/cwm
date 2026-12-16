"""R248. Compile products and bias in the order of the frozen CPU implementation."""

import numpy as np
import torch
from torch.nn import functional as functional

from analysis.cassette_factor import as_parts, grid, inventory, packed
from analysis.cassette_factor_host import build
from analysis.cassette_factor_precision import WIDTH
from analysis.cassette_factor_service import BATCH
from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_logit_radius import first_layer
from analysis.cassette_logit_update import storage
from analysis.cassette_restore import attention_rows, fresh_parts, full_tail


SEED = 20261228


class Ordered:
    name = 'ordered'

    @torch.inference_mode()
    def __init__(self, model):
        self.model = model
        self.records = packed(fresh_parts(model, grid())).transpose(0, 1).contiguous().flatten(0, 1)

    def gather(self, tokens):
        values = functional.embedding(tokens + SIZE * torch.arange(CONTEXT), self.records)
        return as_parts(values[..., :WIDTH], values[..., WIDTH:], self.model.layers[0].self_attn)

    def inventory(self):
        return inventory(self.model, self.name, len(self.records), storage([self.records]))


@torch.inference_mode()
def bias_checks(model, reader):
    tokens = grid()
    inputs = model.token(tokens) + model.position.weight
    layer = model.layers[0]
    normalized = layer.norm1(inputs)
    weight, bias = layer.self_attn.in_proj_weight, layer.self_attn.in_proj_bias
    combined = functional.linear(normalized, weight, bias)
    separate = functional.linear(normalized, weight) + bias
    old = packed(build(model, 'packed32').gather(tokens))[..., WIDTH:]
    new = packed(reader.gather(tokens))[..., WIDTH:]
    for name, left, right in (('old_vs_combined', old, combined), ('new_vs_separate', new, separate),
                              ('combined_vs_separate', combined, separate), ('old_vs_new', old, new)):
        delta = (left - right).abs()
        yield dict(comparison=name, pairs=tokens.numel(), fields=delta.numel(), different=int(delta.any(-1).sum()),
                   changed=int(delta.count_nonzero()), peak=float(delta.max()))


def different(left, right):
    if left.shape != right.shape or left.dtype != torch.float32 or right.dtype != torch.float32:
        raise ValueError('expected matching FP32 tensors')
    return int((left.view(torch.int32) != right.view(torch.int32)).count_nonzero())


@torch.inference_mode()
def stress(model, reader):
    rng = np.random.default_rng(SEED)
    coverage = np.zeros((CONTEXT, SIZE), bool)
    for batch in range(1, BATCH + 1):
        words = rng.integers(SIZE, size=(batch, CONTEXT), dtype=np.int64)
        coverage[np.arange(CONTEXT), words] = True
        tokens = torch.from_numpy(words)
        parts = reader.gather(tokens)
        original = first_layer(model, tokens)
        hidden = attention_rows(model, parts)
        expected = model(tokens)[:, -1]
        actual = full_tail(model, hidden)
        yield dict(batch=batch, pairs=int(coverage.sum()), products=different(packed(parts), packed(fresh_parts(model, tokens))),
                   hidden=different(hidden, original), logits=different(actual, expected),
                   errors=int((actual.argmax(-1) != expected.argmax(-1)).sum()))