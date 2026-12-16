"""R253. Opposite references in the null space of a pair-sum readout."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_factor_precision import CHANNELS, RECORDS, WIDTH
from analysis.cassette_logit import CONTEXT, SIZE
from analysis.cassette_restore_residue import direction, original


LEVELS = (0., .25, .5, 1., 2., 4.)
RTOL = 1e-12
SIGNS = np.r_[np.ones(SIZE), -np.ones(CONTEXT)]


class Bank(NamedTuple):
    source: np.ndarray
    normal: np.ndarray
    weight: np.ndarray


def bank(model):
    projection = original(model)
    raw = np.vstack((model.token.weight.numpy(), model.position.weight.numpy())).astype(float)
    centered = raw - raw.mean(axis=1, keepdims=True)
    return Bank(centered * projection.gain.numpy(), direction(projection.gain), projection.weight.numpy().astype(float))


def pairs(values):
    if values.shape[0] != RECORDS:
        raise ValueError('expected 65 token and 32 position responses')
    return (values[:SIZE, None] + values[SIZE:]).reshape(SIZE * CONTEXT, -1)


def frame(data, level=1.):
    source, normal, _ = data
    if level == 'anchor':
        design = np.vstack((source, normal))
    else:
        amplitude = level * np.sqrt(np.mean(source ** 2))
        design = source + amplitude * np.outer(SIGNS, normal)
    scale = np.linalg.norm(source) / np.linalg.norm(design)
    return scale * design, scale


def spectrum(design):
    singular = np.linalg.svd(design, compute_uv=False)
    rank = int(np.count_nonzero(singular > RTOL * singular[0]))
    return rank, singular


def geometry(data):
    target = pairs(data.source) @ data.weight.T
    for level in (*LEVELS, 'anchor'):
        design, scale = frame(data, level)
        rank, singular = spectrum(design)
        signals = design @ data.weight.T
        recovered = np.linalg.lstsq(design, signals, rcond=RTOL)[0].T
        combined = pairs(design[:RECORDS])
        yield dict(level=level, rows=len(design), scale=scale, drive=float(np.sum(design ** 2)),
                   peak_row=np.linalg.norm(design, axis=1).max(), rank=rank, smallest=singular[-1],
                   condition=singular[0] / singular[-1] if rank == WIDTH else None,
                   pair_rank=spectrum(combined)[0], pair_peak=abs(pairs(signals[:RECORDS]) / scale - target).max(),
                   weight_peak=abs(recovered - data.weight).max())


def ambiguity(data):
    design, _ = frame(data)
    perturbation = np.outer(np.linspace(-1., 1., CHANNELS), data.normal)
    alternative = data.weight + perturbation
    difference = design @ alternative.T - design @ data.weight.T
    return dict(incidence_rank=spectrum(pairs(np.eye(RECORDS)))[0],
                null_peak=abs(pairs(SIGNS)).max(), weight_peak=abs(perturbation).max(),
                separate_peak=abs(difference).max(), pair_peak=abs(pairs(difference)).max())