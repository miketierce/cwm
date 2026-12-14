"""Closed-loop polarity selection on the fixed pre-carry and delayed projections."""

from copy import copy

import numpy as np

from analysis.cassette_gap_programs import Field, JITTER
from analysis.cassette_order_table import decoder, projections, skew
from analysis.cassette_winner import JOINT
from simulations.cassette_gap_order import GREATER, LESS, RATIO, target


WIRINGS = ('forward', 'opposite')
CONTROLS = ('high', 'low', 'stale', 'no_c')


def events(first, second, opposite=False):
    return (first == int(opposite)) & (second != int(opposite))


def reference(first, second, preset, opposite=False):
    counts = np.cumsum(events(first, second, opposite), axis=1)
    return ((counts + preset[:, None]) & 1).astype(bool)


def digital_check():
    cases = np.arange(1 << 17)
    left, right, preset = cases >> 9, cases >> 1 & 255, cases & 1
    popcount = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1).sum(axis=1)
    for opposite in (False, True):
        mask = (left & ~right) if opposite else (right & ~left)
        state = preset.astype(bool)
        for bit in range(8):
            mode = np.where(state ^ opposite, GREATER, LESS)
            state = target(mode, left >> bit & 1, right >> bit & 1, state)
            parity = popcount[mask & ((2 << bit) - 1)] % 2
            np.testing.assert_array_equal(state, preset != parity)
    return len(cases) * 2


class Votes:
    """Keep both read signs on the same trajectory; only one sign leaves the receiver."""

    def __init__(self, bank, rate, clocks, gaps, length, seed, level, bounded=False, split=False, disconnect=False):
        self.field = Field(bank, rate, clocks, gaps, length, seed)
        self.rotation = skew(seed, length)[:, JOINT, 0, 0]
        self.level = level
        self.split = split
        self.shape = (len(JITTER), 1 if split else len(clocks))
        if bounded:
            limit = 2 * np.pi * bank.frequency * .25e-6
            drive = self.field.drive[:, :, 0]
            drive[:] = abs(drive) * np.exp(1j * np.angle(drive).clip(-limit, limit))
            noise = self.field.noise
            noise *= 3 * bank.quiet / np.maximum(abs(noise), 3 * bank.quiet)
        if disconnect:
            self.field.drive[:, 2] = 0.

    def fork(self):
        """Copy only the live field; disturbances and command tables are read-only during replay."""
        result = copy(self)
        result.field = copy(self.field)
        result.field.state = self.field.state.copy()
        return result

    def alternatives(self, first, second, carry):
        field = self.field
        tick = field.tick
        noise = field.noise[tick, 0]
        if self.split:
            field.tick += 1
            drive = field.drive[tick]
            left = (2 * first - 1) * drive[0, :, None]
            right = (2 * second - 1) * drive[1, :, None]
            axis = field.axes[tick, 0, JOINT] * self.level
            total = (axis * (left + right)).real + noise.real
            difference = (axis * self.rotation[tick] * (left - right)).real + noise.imag
            mixed = abs(total) < self.level * RATIO
            return mixed, np.where(mixed, difference > 0, carry), np.where(mixed, difference < 0, carry)
        signals = field.launch(first, second, carry)
        values = projections(tuple(value[JOINT] for value in signals), noise, self.rotation[tick])
        mixed, flags = decoder('center', self.level, values)
        return mixed, flags[GREATER], flags[LESS]


def word(receiver, first, second, preset, wiring='forward', invert_sign=-1, invert_c=-1):
    """The requested connection and the previous decision commit before this slot's launch."""
    if wiring not in WIRINGS + CONTROLS:
        raise ValueError('unknown feedback connection')
    result = np.empty((6, len(first), *receiver.shape), bool)
    incoming, select, launches, mixed, output, other = result
    state = stale = np.full(receiver.shape, preset, bool)
    for bit, (left, right) in enumerate(zip(first, second)):
        incoming[bit] = state
        if wiring in ('high', 'low'):
            select[bit] = wiring == 'high'
        elif wiring == 'stale':
            select[bit] = stale
        else:
            select[bit] = state ^ (wiring == 'opposite')
        select[bit] ^= bit == invert_sign
        launches[bit] = state ^ (bit == invert_c)
        mixed[bit], positive, negative = receiver.alternatives(left, right, launches[bit])
        output[bit] = np.where(select[bit], positive, negative)
        other[bit] = np.where(select[bit], negative, positive)
        stale, state = state, output[bit]
    return result