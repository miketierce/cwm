"""R68. Bounds and realizable challenges for one pre-carry projection."""

import numpy as np

from simulations.cassette_adder import projected_range
from simulations.cassette_carry_witness import adverse_factors
from simulations.cassette_receiver import OFFSET, SLOTS, TRIPLES, arc


MIXED = TRIPLES[:, 0] != TRIPLES[:, 1]


def branch(projection, threshold):
    return np.abs(projection) < threshold


def extremes(clock, angle, axes, prefix):
    """Ranges by reference, aperture, turn, previous triple (8 = rest) and current triple."""
    if abs(clock.ratio) >= 1 or np.any(clock.current[..., 2, :]):
        raise ValueError('a gap requires stable history and no current carry')
    rotations = np.asarray(axes)[:, None, None, None, None]

    def bounds(terms):
        return [values[..., SLOTS, TRIPLES].sum(axis=-1) for values in projected_range(rotations * terms, angle)]

    low, high = bounds(clock.current)
    bottom, top = bounds(clock.first)
    if prefix:
        ratio = abs(clock.ratio)
        older = 1.1 * abs(rotations * clock.fitted).max(axis=-1).sum(axis=-1) * ratio / (1 - ratio)
        bottom -= older[..., None]
        top += older[..., None]
    zeros = np.zeros_like(bottom[..., :1])
    return (np.concatenate((bottom, zeros), axis=-1)[..., None] + low[..., None, :],
            np.concatenate((top, zeros), axis=-1)[..., None] + high[..., None, :])


def clearance(low, high, threshold, guard, near=MIXED):
    inside = threshold - np.maximum(high, -low)
    outside = np.maximum(low, -high) - threshold
    return np.where(near, inside, outside) - guard


def margins(clock, angle, quiet, level, threshold, axis=1., near=MIXED):
    axes = axis * np.asarray(arc(2.))
    low, high = extremes(clock, angle, axes, True)
    return clearance(low, high, threshold, 3 * quiet + OFFSET * level, near).min(axis=(0, 1, 2))


def challenges(clock, angle, quiet, level, threshold, axis=1., near=MIXED):
    """Replay physical reference angles with one preceding command or from rest."""
    phases = np.array([0., -2., 2.])
    axes = axis * np.exp(1j * np.deg2rad(phases))
    low, high = extremes(clock, angle, axes, False)
    guard = 3 * quiet + OFFSET * level
    values = clearance(low, high, threshold, guard, near)
    for mixed in (False, True):
        masked = np.where(MIXED == mixed, values, np.inf)
        point = np.unravel_index(masked.argmin(), masked.shape)
        phase, shift, turn, previous, current = point
        inside = bool(near[current])
        direction = (1 if high[point] >= -low[point] else -1) * (1 if inside else -1)
        pulses = [(clock.current, current)]
        if previous != 8:
            pulses.insert(0, (clock.first, previous))
        terms = np.array([taps[shift, turn, SLOTS, TRIPLES[code]] for taps, code in pulses])
        drive = adverse_factors(direction * axes[phase] * terms, angle)
        drive[-1, 2] = 1.
        raw = axes[phase] * np.sum(terms * drive)
        np.testing.assert_allclose(raw.real, high[point] if direction > 0 else low[point], atol=1e-8, rtol=0)
        observed = raw.real + direction * 3 * quiet
        limit = threshold + (-1 if inside else 1) * OFFSET * level
        actual = (limit - abs(observed)) * (1 if inside else -1)
        record = dict(mixed=mixed, near=inside, previous=previous, current=current, turn=turn, shift=shift - 1,
                      phase_deg=phases[phase], raw_mv=raw.real, noise_mv=direction * 3 * quiet,
                      threshold_mv=limit, realized_mv=actual, wrong=bool(branch(observed, limit) != inside))
        yield record, drive