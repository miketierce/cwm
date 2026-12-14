"""R63. Receiver phase, charge retention and subtraction on a shared pulse history."""

from dataclasses import dataclass
from itertools import product

import numpy as np

from simulations.cassette_timed_logic import MAJORITY, OFFSET, SLOTS, TRIPLES, Timing, intervals, witness


@dataclass(frozen=True)
class Receiver:
    tolerance: float = .05
    common_deg: float = 0.
    slip_deg: float = 0.
    tau_ms: float = np.inf
    error_mv: float = 0.


def arc(degrees):
    """Enclose the rotation arc with its chord and the two endpoint tangents."""
    if not 0 <= degrees < 90:
        raise ValueError('phase half-width must be in [0, 90) degrees')
    if not degrees:
        return (1. + 0j,)
    edge = np.exp(1j * np.deg2rad(degrees))
    return 1. + 0j, edge.conjugate(), edge, complex(1 / edge.real)


def corners(receiver, hold_ms):
    """The reading is affine in each factor with the others held fixed."""
    if not (0 <= receiver.tolerance < 1 and receiver.tau_ms > 0 and hold_ms > 0 and receiver.error_mv >= 0):
        raise ValueError('invalid receiver bounds')
    weights = np.unique((1 + np.array([-1., 1.]) * receiver.tolerance) / 3)
    survival = np.unique([np.exp(-hold_ms / receiver.tau_ms), 1.])
    choices = product(arc(receiver.common_deg), arc(receiver.slip_deg), weights, survival)
    common, slip, weight, retain = np.array(list(choices)).T
    physical = (common.real <= 1) & (slip.real <= 1)
    return common, slip, weight.real, retain.real, physical


def transform(clock, common, slip, scale):
    """Combine each launch's two contributions before charging its gain and phase."""
    def pair(terms):
        early = common[:, None, None, None] * terms[0]
        late = (common * slip)[:, None, None, None] * terms[-1]
        return np.concatenate((early, late - scale[:, None, None, None] * early))

    return Timing(pair(clock.current), pair(clock.first), pair(clock.fitted), clock.ratio)


def projections(clock, turn, bits, drives):
    """Direct complex sums at the two windows without combining or rotating taps."""
    def launch(terms, code, drive):
        return terms[[0, -1], turn][:, SLOTS, code] @ drive

    result = launch(clock.current, bits[-1], drives[-1])
    for lag in range(1, len(bits)):
        taps = clock.first if lag == 1 else clock.fitted
        result += clock.ratio ** (lag - 1) * launch(taps, bits[-1 - lag], drives[-1 - lag])
    return result


def budget(clock, frequency, quiet, cutoff, hold_ms, receiver, limit_us=.25):
    """Return a continuous lower bound and a separate reachable finite-history replay."""
    common, slip, weight, retain, physical = corners(receiver, hold_ms)
    combined = transform(clock, common, slip, weight * retain)
    count = len(weight)
    scores, _ = intervals(combined, frequency, limit_us, quiet, cutoff, 2)
    extra = weight * (retain * 3 * quiet + receiver.error_mv)
    values = np.stack((scores[0, :count], scores[1, count:] - extra[:, None, None]))
    early, late = values.min(axis=(1, 2, 3))
    values[:, ~physical] = np.inf
    keep, point, turn, triple = np.unravel_index(values.argmin(), values.shape)
    target = int(TRIPLES[triple, 2] if keep else MAJORITY[triple])
    sign = 2 * target - 1
    index = keep * count + point
    noise = quiet + keep * extra[point] / 3
    bits, drives, raw, shift = witness(combined, frequency, limit_us, noise, cutoff, index, turn, triple, target)
    first, second = projections(clock, turn, bits, drives)
    update = (common[point] * first).real
    delayed = (common[point] * slip[point] * second).real
    read = delayed - weight[point] * retain[point] * update if keep else update
    noisy = update + (1 if keep else -1) * sign * 3 * quiet
    held = retain[point] * noisy + sign * receiver.error_mv
    result = delayed - sign * 3 * quiet - weight[point] * held if keep else noisy
    result -= sign * OFFSET * cutoff
    remainder = (1.1 * abs(combined.fitted[index, turn]).max(axis=-1).sum()
                 * abs(clock.ratio) ** (len(bits) - 1) / (1 - abs(clock.ratio)))
    np.testing.assert_allclose([read, result, sign * result - remainder], [raw, raw + shift, values.min()],
                               rtol=0, atol=1e-8)
    row = dict(early_mv=early, late_mv=late, lower_mv=min(early, late), replay_mv=sign * result,
               remainder_mv=remainder, wrong=bool((result > 0) != target), keep=keep, turn=turn, triple=triple,
               expected=target, common_deg=np.angle(common[point], deg=True), slip_deg=np.angle(slip[point], deg=True),
               weight=weight[point], retained=retain[point], hold_ms=hold_ms, early_raw_mv=update, late_raw_mv=delayed,
               stored_error_mv=sign * receiver.error_mv * keep, result_mv=result)
    return row, bits, drives