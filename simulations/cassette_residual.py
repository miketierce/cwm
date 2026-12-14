"""Two independently signed launches, one final projection, no earlier bit at readout."""

from dataclasses import dataclass

import numpy as np

from simulations.cassette_adder import projected_range
from simulations.cassette_carry_witness import adverse_factors
from simulations.cassette_gap_order import OFFSET, TOLERANCE, arc


PAIRS = np.array(list(np.ndindex(2, 2)))
SAME = PAIRS[:, 0] == PAIRS[:, 1]
PORTS = np.arange(2)


@dataclass(frozen=True)
class Packet:
    current: np.ndarray
    previous: np.ndarray
    ratio: complex


def decide(read, level):
    return abs(read) > level


def intervals(packet, angle, quiet, level, threshold, rotations, axis=1., prefix=True):
    """Aperture, turn, previous packet (4 = rest) and current pair, by reference rotation."""
    if abs(packet.ratio) >= 1:
        raise ValueError('unstable older motion')
    axes = axis * np.asarray(rotations)[:, None, None, None, None]

    def limits(values):
        return [terms[..., PORTS, PAIRS].sum(axis=-1) for terms in projected_range(axes * values, angle)]

    low, high = limits(packet.current)
    old_low, old_high = limits(packet.previous)
    if prefix:
        ratio = abs(packet.ratio)
        older = 1.1 * abs(axes * packet.previous).max(axis=-1).sum(axis=-1) * ratio / (1 - ratio)
        old_low -= older[..., None]
        old_high += older[..., None]
    zero = np.zeros_like(old_low[..., :1])
    lower = low[..., None, :] + np.concatenate((old_low, zero), axis=-1)[..., None]
    upper = high[..., None, :] + np.concatenate((old_high, zero), axis=-1)[..., None]
    guard = 3 * quiet + OFFSET * level + TOLERANCE * threshold
    near = threshold - np.maximum(upper, -lower)
    far = np.maximum(lower, -upper) - threshold
    return np.where(SAME, far, near) - guard, lower, upper


def bounds(packet, angle, quiet, level, threshold, axis=1.):
    values, _, _ = intervals(packet, angle, quiet, level, threshold, arc(2.), axis)
    return values.min(axis=(0, 1, 2))


def witnesses(packet, angle, quiet, level, threshold, axis=1.):
    phases = np.array([-2., 0., 2.])
    rotations = np.exp(1j * np.deg2rad(phases))
    values, low, high = intervals(packet, angle, quiet, level, threshold, rotations, axis, False)
    for same in (False, True):
        masked = np.where(SAME == same, values, np.inf)
        point = np.unravel_index(masked.argmin(), masked.shape)
        ref, place, turn, previous, current = point
        direction = (1 if high[point] >= -low[point] else -1) * (-1 if same else 1)
        terms = [packet.current[place, turn, PORTS, PAIRS[current]]]
        if previous != 4:
            terms.insert(0, packet.previous[place, turn, PORTS, PAIRS[previous]])
        contributions = axis * rotations[ref] * np.stack(terms)
        drives = adverse_factors(direction * contributions, angle)
        signal = (contributions * drives).real
        raw = signal.sum()
        np.testing.assert_allclose(raw, high[point] if direction == 1 else low[point], atol=1e-8, rtol=0)
        observed = raw + direction * 3 * quiet
        limit = threshold + (1 if same else -1) * (threshold * TOLERANCE + OFFSET * level)
        yield dict(same=same, previous=previous, current=current, turn=turn, shift=place - 1, angle_deg=phases[ref],
                   first_mv=signal[-1, 0], second_mv=signal[-1, 1], older_mv=signal[:-1].sum(),
                   observed_mv=observed, limit_mv=limit, wrong=bool(decide(observed, limit) != same),
                   realized_mv=(abs(observed) - limit) * (1 if same else -1)), drives


class ResidualField:
    """Only complex contributions survive the first command; no label or earlier read is kept."""

    def __init__(self, packets, lanes, turn=0):
        self.now = np.stack([packet.current[:, turn] for packet in packets], axis=-1)
        self.old = np.stack([packet.previous[:, turn] for packet in packets], axis=-1)
        self.ratio = np.array([packet.ratio for packet in packets])
        self.memory = np.zeros((len(self.now), lanes, len(packets)), complex)
        self.first = None

    def launch(self, port, sign, drive):
        return tuple(np.where(sign, taps[:, port, 1, None], taps[:, port, 0, None]) * drive
                     for taps in (self.now, self.old))

    def start(self, sign, drive):
        if self.first is not None:
            raise ValueError('overlapping packet')
        self.first = self.launch(0, sign, drive)

    def finish(self, sign, drive, place):
        if self.first is None:
            raise ValueError('no earlier command')
        first, earlier = self.first
        second, later = self.launch(1, sign, drive)
        observed = (self.memory + first + second)[place]
        self.memory = self.memory * self.ratio + earlier + later
        self.first = None
        return observed