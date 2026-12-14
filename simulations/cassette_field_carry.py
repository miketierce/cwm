"""R55. The earlier field, not a latch, supplies the third input of a carry reduction."""

from dataclasses import dataclass

import numpy as np

from simulations.cassette_adder import projected_range
from simulations.cassette_carry_witness import adverse_factors
from simulations.cassette_gate import HISTORY


METHOD = 'center_periodic'
BITS = 8
OFFSET = .02


@dataclass(frozen=True)
class Clearance:
    decisive: np.ndarray
    ties: np.ndarray
    older: np.ndarray
    guard: float

    @property
    def slack(self):
        return self.decisive + self.ties + self.older - self.guard


def by_age(sample, step):
    """Responses by final turn, age (newest first), slot and sign, in projected mV."""
    terms = sample.maps[METHOD]
    turns = np.arange(4)
    ages = np.arange(1, HISTORY + 1)
    earlier = terms[1, (turns[:, None] - step * ages) % 4]
    earlier *= (sample.lane.decay ** (ages - 1))[None, :, None, None]
    axis = sample.lane.axis * (-1j) ** turns
    return np.concatenate((terms[0, :, None], earlier), axis=1) * axis[:, None, None, None]


def tail_bound(sample, slots):
    decay = abs(sample.lane.decay)
    if not 0 <= decay < 1:
        raise ValueError('unbounded previous motion')
    echo = sample.maps[METHOD][1][:, slots]
    peak = abs(echo * sample.lane.axis).max(axis=(0, 2)).sum()
    return 1.1 * peak * decay ** HISTORY / (1 - decay)


def clearance(bank, sample, pair, step, limit):
    values = by_age(sample, step)[:, :, pair]
    angle = 2 * np.pi * bank.frequency * limit * 1e-6
    low, high = projected_range(values, angle)
    signed = np.stack((-high, low), axis=1)
    decisive = np.stack((-high[..., 0].sum(axis=-1), low[..., 1].sum(axis=-1)), axis=1)
    complementary = np.minimum(signed[..., 0, 0] + signed[..., 1, 1], signed[..., 0, 1] + signed[..., 1, 0])
    arbitrary = signed.min(axis=-1).sum(axis=-1)
    ties = np.zeros_like(decisive[..., :BITS + 1])
    ties[..., 1:] = np.cumsum(complementary[..., :BITS], axis=-1)
    older = np.cumsum(arbitrary[..., ::-1], axis=-1)[..., ::-1][..., 1:BITS + 2]
    guard = 3 * bank.quiet + OFFSET * sample.lane.cutoff + tail_bound(sample, pair)
    return Clearance(decisive[..., :BITS + 1], ties, older, guard)


def depth(minima):
    return int(np.cumprod(np.asarray(minima) > 0).sum()) - 1


def witness(bank, sample, pair, step, limit, turn, bit, length):
    """One byte from rest, including a legal preset, replayed in physical order."""
    angle = 2 * np.pi * bank.frequency * limit * 1e-6
    desired = 2 * bit - 1
    values = desired * by_age(sample, step)[turn, :BITS + 1][:, pair]
    factors = adverse_factors(-values, angle)
    costs = (values * factors).real
    terms = sample.maps[METHOD]
    state = 0j
    rows = []
    for age in range(BITS, -1, -1):
        if age == length:
            signs = [bit, bit]
        elif age == BITS:
            signs = [int(costs[age].sum(axis=0).argmin())] * 2
        elif age < length:
            first = int((costs[age, 0] + costs[age, 1, ::-1]).argmin())
            signs = [first, 1 - first]
        else:
            signs = costs[age].argmin(axis=1).tolist()
        current = (turn - step * age) % 4
        drive = factors[age, [0, 1], signs]
        now, echo = terms[:, current, list(pair), signs] @ drive
        value = ((state + now) * sample.lane.axis * (-1j) ** current).real
        state = state * sample.lane.decay + echo
        if age == BITS:
            carry = signs[0]
        else:
            carry = (sum(signs) + carry) >> 1
        shift = -desired * (3 * bank.quiet + OFFSET * sample.lane.cutoff) if age == 0 else 0.
        rows.append(dict(frame=BITS - age, turn=current, first=signs[0], second=signs[1], expected=carry,
                         gain_a=abs(drive[0]), phase_a=np.angle(drive[0]), gain_b=abs(drive[1]), phase_b=np.angle(drive[1]),
                         raw_mv=value, shift_mv=shift, positive=bool(value + shift > 0)))
    if carry != bit:
        raise ValueError('constructed the wrong carry class')
    return rows