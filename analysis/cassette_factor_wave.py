"""R243. Additive obstruction and ideal coherent mean-square correction."""

import numpy as np
import torch

from analysis.cassette_factor import Service, as_parts, grid, inventory, packed
from analysis.cassette_factor_precision import RECORDS, WIDTH
from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_logit_update import Reader, storage


DELAYS_NS = (0, 1, 10, 100, 1000)
WINDOW = .001
SAMPLES = 512
CYCLES = np.arange(72, 72 + WIDTH)


def fit(values):
    return values.mean(axis=1), values.mean(axis=0) - values.mean(axis=(0, 1))


def rectangle(values, name):
    first, second = np.triu_indices(values.shape[1], 1)
    differences = values[:, first] - values[:, second]
    spans = np.ptp(differences, axis=0)
    pair, channel = np.unravel_index(spans.argmax(), spans.shape)
    column = differences[:, pair, channel]
    high, low = column.argmax(), column.argmin()
    if high == low:
        low = (high + 1) % len(column)
    left, right = first[pair], second[pair]
    token, position = fit(values)
    error = values - (token[:, None] + position)
    return dict(grid=name, high=high, low=low, left=left, right=right, channel=channel,
                high_left=values[high, left, channel], high_right=values[high, right, channel],
                low_left=values[low, left, channel], low_right=values[low, right, channel],
                mixed=spans.max(), lower=spans.max() / 4, peak=np.abs(error).max(),
                rms=np.sqrt(np.mean(error ** 2)))


class Additive(Service):
    def __init__(self, model, target):
        self.name, self.model = 'additive', model
        self.attention = model.layers[0].self_attn
        token, position = fit(target[..., WIDTH:])
        self.token = torch.cat((model.token.weight, torch.from_numpy(token).float()), dim=1)
        self.position = torch.cat((model.position.weight, torch.from_numpy(position).float()), dim=1)

    def gather(self, tokens):
        values = self.token[tokens] + self.position
        return as_parts(values[..., :WIDTH], values[..., WIDTH:], self.attention)

    def inventory(self):
        result = inventory(self.model, self.name, RECORDS, storage((self.token, self.position)))
        result['build_mac'] = SIZE * CONTEXT * WIDTH * WIDTH * 3
        return result


def detector(token, position, delay_ns):
    phase = 2 * np.pi * CYCLES * (delay_ns * 1e-9 / WINDOW)
    cross = (token * np.cos(phase)) @ position.T / WIDTH
    energy = (token ** 2).mean(axis=1)[:, None] + (position ** 2).mean(axis=1) + 2 * cross
    angles = np.arange(SAMPLES)[:, None] * (2 * np.pi / SAMPLES) * CYCLES
    left = token @ np.cos(angles).T
    right = position @ np.cos(angles - phase).T
    observed = np.mean((left[:, None] + right) ** 2, axis=-1) * (2 / WIDTH)
    return energy, observed


@torch.inference_mode()
def experiment(model, double):
    target = packed(Reader(double).gather(grid())).numpy()
    layer = double.layers[0]
    values = torch.cat((double.token.weight, double.position.weight)).numpy()
    centered = values - values.mean(axis=1, keepdims=True)
    terms = (centered * layer.norm1.weight.numpy()) @ layer.self_attn.in_proj_weight.numpy().T
    numerator = terms[:SIZE, None] + terms[SIZE:]
    grids = [rectangle(target[..., :WIDTH], 'raw'), rectangle(numerator, 'numerator'),
             rectangle(target[..., WIDTH:], 'normalized')]
    reference = target[..., :WIDTH].var(axis=-1)
    bias = layer.norm1.bias.numpy() @ layer.self_attn.in_proj_weight.numpy().T + layer.self_attn.in_proj_bias.numpy()
    readers = [Additive(model, target)]
    records = []
    for delay in DELAYS_NS:
        energy, observed = detector(centered[:SIZE], centered[SIZE:], delay)
        np.testing.assert_allclose(energy, observed, rtol=0., atol=1e-10)
        inverse = 1 / np.sqrt(observed + layer.norm1.eps)
        projection = numerator * inverse[..., None] + bias
        error = projection - target[..., WIDTH:]
        reader = Service(model, 'scalar')
        reader.name = f'wave{delay}'
        reader.factors.extra = (torch.from_numpy(inverse.T.copy()).float(),)
        readers.append(reader)
        records.append(dict(reader=reader.name, delay_ns=delay, sampled=np.abs(observed - energy).max(),
                            variance=np.abs(observed - reference).max(), relative=np.abs(observed / reference - 1).max(),
                            peak=np.abs(error).max(), rms=np.sqrt(np.mean(error ** 2))))
    return grids, records, readers