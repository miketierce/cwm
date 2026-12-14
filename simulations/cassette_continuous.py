"""Pre-running carrier tables and conservative four-level arithmetic margins."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from analysis.cassette_clock_bounds import TRIPLES
from simulations.cassette_adder import projected_range
from simulations.cassette_clock import TICKS_PER_US, fundamental
from simulations.cassette_gate import HISTORY


BOUNDS = (0., .1, .25, .5)
METHODS = ('restart', 'periodic', 'polarity', 'center_periodic', 'center_polarity')


@dataclass(frozen=True)
class Carrier:
    period: int
    width: np.ndarray
    delay: np.ndarray
    shift: int
    guard: int
    bipolar: bool

    @property
    def guard_us(self):
        return self.guard / TICKS_PER_US

    @property
    def phasor(self):
        pulse = fundamental(self.period, self.width, self.delay)
        if self.bipolar:
            pulse = pulse * np.array([-1., 1.])
        return pulse * np.exp(2j * np.pi * self.shift / self.period)


def carrier(commands, bipolar, center):
    periods = {row['period'] for row in commands}
    if len(periods) != 1 or len(commands) != 24:
        raise ValueError('one clock, four turns, three slots and two signs required')
    ticks, = periods
    delay = np.full((4, 3, 2), -1, int)
    width = np.zeros_like(delay)
    for row in commands:
        key = row['turn'], row['slot'], row['bit']
        delay[key], width[key] = row['delay'], row['high']
    if np.any((delay < 0) | (delay >= ticks) | (width <= 0) | (width >= ticks)):
        raise ValueError('invalid or incomplete carrier table')
    if bipolar:
        delay[:, :, 0] = delay[:, :, 1]
        width[:, :, 0] = width[:, :, 1]
    shifts = np.arange(ticks if center else 1)
    starts = (delay[None] + shifts[:, None, None, None]) % ticks
    gaps = np.minimum(starts, ticks - starts - width).min(axis=(1, 2, 3))
    shift = int(gaps.argmax())
    return Carrier(ticks, width, starts[shift], shift, int(max(0, gaps[shift])), bipolar)


def fields(raw, first, steady, delta, clocks):
    """Current and first-prior contributions in the receiver's absolute phase frame."""
    response = raw[:, None, :, None]
    result = {'restart': steady * response + delta * first[:, None, :, None]}
    for name, clock in clocks.items():
        result[name] = response * clock.phasor
    return result


def bounds(lane, terms, frequency, quiet, timing_us, rotating=True, offset=0., inversion=False):
    """Worst signed clearance for each turn and triple over every independent prior sign."""
    width = 2 * np.pi * frequency * timing_us * 1e-6
    uncertainty = np.full((3, 2), width)
    multiple = np.ones((3, 2))
    if inversion:
        uncertainty[:, 0] += np.deg2rad(2.)
        multiple[:, 0] = 1.01

    def interval(values):
        low, high = projected_range(values, uncertainty)
        if inversion:
            low = np.minimum(.99 * low[..., 0], 1.01 * low[..., 0]), low[..., 1]
            high = np.maximum(.99 * high[..., 0], 1.01 * high[..., 0]), high[..., 1]
            return np.stack(low, axis=-1), np.stack(high, axis=-1)
        return low, high

    turns = np.arange(4 if rotating else 1)
    axis = lane.axis * (-1j) ** turns
    lags = np.arange(1, HISTORY + 1)
    old_turn = (turns[:, None] - lags) % 4 if rotating else np.zeros((1, HISTORY), int)
    history = terms[1, old_turn] * (axis[:, None] * lane.decay ** (lags - 1))[:, :, None, None]
    old_low, old_high = interval(history)
    minimum = old_low.min(axis=-1).sum(axis=(1, 2))
    maximum = old_high.max(axis=-1).sum(axis=(1, 2))
    first_bound = 1.1 * (abs(terms[1]) * multiple).max(axis=(0, 2)).sum()
    guard = 3 * quiet + offset * lane.cutoff + first_bound * abs(lane.decay) ** HISTORY / (1 - abs(lane.decay))
    low, high = interval(terms[0, turns] * axis[:, None, None])
    counts = TRIPLES.sum(axis=1)
    floor = np.array([-np.inf, -2., 0., 2.])[counts] * lane.cutoff
    ceiling = np.array([-2., 0., 2., np.inf])[counts] * lane.cutoff
    slots = np.arange(3)
    bottom = low[:, slots, TRIPLES].sum(axis=-1) + minimum[:, None] - guard
    top = high[:, slots, TRIPLES].sum(axis=-1) + maximum[:, None] + guard
    return bottom, top, np.minimum(bottom - floor, ceiling - top)