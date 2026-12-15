"""R193. A fixed finite-precision decoder for a restricted two-reading alphabet."""

from itertools import combinations, product

import numpy as np

from analysis.cassette_chord import GRID, STRESSES, voltage
from analysis.cassette_level import ANCHOR, VARIABLE, WEIGHTS, alternatives, combined, example
from analysis.cassette_spatial import selected_capture
from simulations.cassette_chord import released, work
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, SLOT, TONES
from simulations.cassette_level import lag_terms, projected, quantized
from simulations.cassette_lifetimes import TAP
from simulations.cassette_spatial import hub


SEED = 20261218
TICKS = 11
DEPTH = 10
STEP = 8 / 2 ** DEPTH
GRID_UNITS = 32768
STATES = 7


def regions(model, normals):
    ids = np.array([ANCHOR, *VARIABLE])
    enabled = [np.isin(ids, alternatives(code)) for code in range(STATES)]
    intervals = projected(model, ids, enabled, TICKS * TAP, normals)
    return intervals + np.abs(normals).sum(axis=1)[:, None] * np.array([-.5, .5]) * STEP


def boundaries(model):
    angles = np.arange(64) * np.pi / 64
    normals = np.column_stack((np.cos(angles), np.sin(angles)))
    intervals = regions(model, normals)
    for first, second in combinations(range(STATES), 2):
        forward = intervals[second, :, 0] - intervals[first, :, 1]
        reverse = intervals[first, :, 0] - intervals[second, :, 1]
        best = np.maximum(forward, reverse).argmax()
        sign = 1 if forward[best] >= reverse[best] else -1
        axis = np.rint(normals[best] * sign * GRID_UNITS).astype(int)
        tightened = regions(model, axis[None, :] / GRID_UNITS)
        lower, upper = tightened[first, 0, 1], tightened[second, 0, 0]
        cut = int(np.rint(GRID_UNITS * (lower + upper) / 2))
        margin = min(cut / GRID_UNITS - lower, upper - cut / GRID_UNITS)
        if margin <= 0.:
            raise ValueError('precision destroyed the nominal boundary')
        yield dict(first=first, second=second, x=axis[0], y=axis[1], cut=cut, margin=margin)


def decisions(scores, rules):
    """With STEP = 1/128, every test uses only integer multiply-add and compare."""
    codes = quantized(scores, DEPTH)
    votes = np.zeros((*codes.shape[:-1], STATES), int)
    for rule in rules:
        projection = codes[..., 0] * rule['x'] + codes[..., 1] * rule['y']
        first = projection <= rule['cut'] * int(1 / STEP)
        votes[..., rule['first']] += first
        votes[..., rule['second']] += ~first
    winners = votes == STATES - 1
    return np.where(winners.sum(axis=-1) == 1, winners.argmax(axis=-1), -1)


def stream():
    rng = np.random.default_rng(SEED)
    for iteration in range(16):
        for code in range(STATES):
            ids = alternatives(code)
            if iteration < 3:
                gain, phase = (1., LOW, HIGH)[iteration], 0.
            else:
                gain = rng.uniform(LOW, HIGH, len(ids))
                phase = rng.uniform(-np.pi, np.pi, len(ids))
            yield code, voltage(ids, gain=gain, phase=phase)


def pairs(model, waves):
    interpolate = 2 * np.exp(-2j * np.pi * TONES[:, None] * GRID) / len(GRID)
    state = np.zeros_like(model[0])
    coast, release = np.exp(model[0] * SLOT), released(model)
    axes = [lag_terms(model, delay) for delay in (0., TICKS * TAP)]
    for wave in waves:
        drive = interpolate @ wave
        yield [work(terms, drive, state) for terms in axes]
        state = state * coast + release @ drive


def audit(rules):
    patches, _ = example()
    normals = np.array([[rule['x'], rule['y']] for rule in rules]) / GRID_UNITS
    labels, waves = zip(*stream())
    sampled = np.array(waves)
    sampled[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
    present = selected_capture(sampled, np.isin(np.arange(len(TONES)), VARIABLE))
    np.testing.assert_array_equal(present[:, VARIABLE] @ np.array([1, 2, 4]), labels)
    corners = np.array(list(product((-ALLOWANCE, ALLOWANCE), repeat=2)))
    for condition, options in dict(nominal={}, **STRESSES).items():
        model = combined(hub(patches, **options), WEIGHTS)
        bounds = regions(model, np.vstack((normals, np.eye(2))))
        rails = bounds[:, -2:]
        unclipped = rails[..., 0].min() >= -4 and rails[..., 1].max() <= 4 - STEP
        margins = []
        for index, rule in enumerate(rules):
            cut = rule['cut'] / GRID_UNITS
            margins.append(min(cut - bounds[rule['first'], index, 1], bounds[rule['second'], index, 0] - cut))
        values = np.array(list(pairs(model, waves)))
        result = decisions(values[:, None] + corners, rules)
        wrong = (result != np.array(labels)[:, None]).any(axis=1)
        plain = decisions(values, rules) != labels
        certified = unclipped and min(margins) > 0.
        if certified and (wrong.any() or plain.any()):
            raise ValueError('witness contradicts fixed boundaries')
        yield dict(condition=condition, margin=min(margins), unclipped=unclipped, certified=certified,
                   cases=len(labels), plain=plain.sum(), corner_failures=wrong.sum(),
                   failed_inputs=(wrong | plain).sum(), no_winner=(result < 0).any(axis=1).sum())