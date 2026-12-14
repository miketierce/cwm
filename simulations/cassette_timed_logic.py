"""Two read times on one pulse train. Earlier fields persist at the actual word spacing."""

from dataclasses import dataclass

import numpy as np

from analysis.cassette_clock_bounds import TRIPLES
from simulations.cassette_adder import projected_range
from simulations.cassette_carry_witness import adverse_factors
from simulations.cassette_field_carry import BITS, OFFSET
from simulations.cassette_gate import HISTORY


MAJORITY = TRIPLES.sum(axis=1) >= 2
SLOTS = np.arange(3)


@dataclass(frozen=True)
class Timing:
    current: np.ndarray
    first: np.ndarray
    fitted: np.ndarray
    ratio: complex


def timing(response, idle, model='recorded'):
    if idle not in (0, 1) or model not in ('recorded', 'fitted', 'isolated'):
        raise ValueError('unknown spacing or echo model')
    ratio = response.decay ** (1 + idle) * response.coast ** BITS
    if abs(ratio) >= 1:
        raise ValueError('unstable history')
    delays = BITS + np.arange(BITS + 1)
    fitted = response.echo * (response.decay ** idle * response.coast ** delays)[:, None, None, None]
    first = response.older[BITS:] if not idle and model == 'recorded' else fitted
    if model == 'isolated':
        first = fitted = np.zeros_like(fitted)
    return Timing(response.last, first, fitted, ratio)


def intervals(clock, frequency, limit, quiet, cutoff, slot):
    """Return both signed logic margins and the more conservative absolute-history margins."""
    angle = 2 * np.pi * frequency * limit * 1e-6
    lower, upper = projected_range(clock.current, angle)
    low = lower[..., SLOTS, TRIPLES].sum(axis=-1)
    high = upper[..., SLOTS, TRIPLES].sum(axis=-1)
    prior = clock.fitted[:, :, None] * (clock.ratio ** np.arange(HISTORY))[None, None, :, None, None]
    prior[:, :, 0] = clock.first
    low_old, high_old = projected_range(prior, angle)
    bottom = low_old.min(axis=-1).sum(axis=(-2, -1))
    top = high_old.max(axis=-1).sum(axis=(-2, -1))
    absolute = 1.1 * abs(prior).max(axis=-1).sum(axis=(-2, -1))
    remainder = 1.1 * abs(clock.fitted).max(axis=-1).sum(axis=-1) * abs(clock.ratio) ** HISTORY / (1 - abs(clock.ratio))
    guard = 3 * quiet + OFFSET * cutoff + remainder
    answers = np.stack((MAJORITY, TRIPLES[:, slot].astype(bool)))
    signed = np.where(answers[:, None, None], low + bottom[..., None], -high - top[..., None])
    conservative = np.where(answers[:, None, None], low, -high) - absolute[..., None]
    return signed - guard[..., None], conservative - guard[..., None]


def witness(clock, frequency, limit, quiet, cutoff, delay, turn, triple, expected):
    """Realize the selected losing corner from rest, accumulating each old launch explicitly."""
    direction = 2 * int(expected) - 1
    angle = 2 * np.pi * frequency * limit * 1e-6
    earlier = clock.fitted[delay, turn] * (clock.ratio ** np.arange(HISTORY))[..., None, None]
    earlier[0] = clock.first[delay, turn]
    values = np.concatenate((earlier[::-1], clock.current[delay, turn][None]))
    factors = adverse_factors(-direction * values, angle)
    bits = (direction * values * factors).real.argmin(axis=-1)
    bits[-1] = TRIPLES[triple]
    drives = factors[np.arange(len(bits))[:, None], SLOTS, bits]
    history = 0j
    correction = 0j
    for code, drive in zip(bits, drives):
        now = clock.current[delay, turn, SLOTS, code] @ drive
        first = clock.first[delay, turn, SLOTS, code] @ drive
        fitted = clock.fitted[delay, turn, SLOTS, code] @ drive
        raw = (history + correction + now).real
        history = clock.ratio * history + fitted
        correction = first - fitted
    shift = -direction * (3 * quiet + OFFSET * cutoff)
    return bits, drives, raw, shift