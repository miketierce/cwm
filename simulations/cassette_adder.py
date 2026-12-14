"""A time-shared three-level gate. Electronic latches hold partial sum and carry bits."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


WORDS = 512
BITS = 8
FRAMES = 3 * BITS
SEEDS = (20264614, 20264615, 20264616)


@dataclass(frozen=True)
class Workload:
    left: np.ndarray
    right: np.ndarray
    initial: np.ndarray
    drive: np.ndarray
    noise: np.ndarray


@dataclass(frozen=True)
class Lane:
    taps: np.ndarray
    decay: complex
    axis: complex
    cutoff: float
    rotate: bool
    forget: bool = False


def workload(frequency, quiet, seed):
    random = np.random.default_rng(seed)
    left, right = random.integers(256, size=(2, WORDS))
    initial = random.integers(2, size=WORDS)
    shape = (HISTORY + FRAMES * WORDS, 2)
    drive = random.uniform(.9, 1.1, shape) * np.exp(1j * np.pi * frequency * 1e-6 * random.standard_normal(shape))
    drive[:HISTORY] *= random.choice([-1., 1.], size=(HISTORY, 2))
    return Workload(left, right, initial, drive, phasor_noise(random, shape[0], quiet))


def add(stream, lanes):
    """One simulated clock per lane; lanes are separate trials, not parallel hardware."""
    current, previous = np.stack([lane.taps[:2] for lane in lanes], axis=1)
    decay = np.array([lane.decay for lane in lanes])
    step = np.array([-1j if lane.rotate else 1. for lane in lanes])
    reference = np.array([lane.axis for lane in lanes])
    cutoff = np.array([lane.cutoff for lane in lanes])
    propagate = np.array([not lane.forget for lane in lanes])
    state = np.zeros(len(lanes), complex)
    phases = step[None, :] ** np.arange(4)[:, None]
    if len(stream.drive) != HISTORY + len(stream.left) * FRAMES:
        raise ValueError('one warmup plus 24 frames per word required')

    def frame(index, first, second):
        nonlocal state
        early = np.where(first, 1., -1.) * stream.drive[index, 0]
        late = np.where(second, 1., -1.) * stream.drive[index, 1]
        field = current[:, 0] * early + current[:, 1] * late + state
        read = (reference * (field + phases[index % 4] * stream.noise[index])).real
        state = step * (decay * state + previous[:, 0] * early + previous[:, 1] * late)
        return read

    for index in range(HISTORY):
        frame(index, True, True)
    output = np.empty((len(lanes), len(stream.left), BITS), np.uint8)
    for word in range(len(stream.left)):
        carry = stream.initial[word]
        for bit in range(BITS):
            index = HISTORY + word * FRAMES + 3 * bit
            pair = frame(index, (stream.left[word] >> bit) & 1, (stream.right[word] >> bit) & 1)
            total = frame(index + 1, carry, abs(pair) <= cutoff)
            combined = frame(index + 2, pair > cutoff, total > cutoff)
            next_carry = combined >= -cutoff
            output[:, word, bit] = (abs(total) <= cutoff) + 2 * next_carry
            carry = next_carry & propagate
    return output


def decode(output):
    low = ((output & 1) * (1 << np.arange(BITS))).sum(axis=-1)
    return low + (output[..., -1].astype(int) >> 1) * 256


def score(stream, output):
    """Construct reference carries only after the simulated path has finished."""
    target = stream.left + stream.right + stream.initial
    actual = decode(output)
    groups, expected = [], []
    carry = stream.initial
    for bit in range(BITS):
        left = (stream.left >> bit) & 1
        right = (stream.right >> bit) & 1
        groups.append(4 * left + 2 * right + carry)
        expected.append(left + right + carry)
        carry = expected[-1] >> 1
    groups = np.array(groups).T.ravel()
    counts = np.bincount(groups, minlength=8)
    if not np.all(counts):
        raise ValueError('missing input triple')
    correct = output == np.array(expected).T
    for index, words in enumerate(actual):
        hits = np.bincount(groups[correct[index].ravel()], minlength=8)
        worst = np.argmin(hits / counts)
        exact = np.mean(words == target)
        least = hits[worst] / counts[worst]
        yield dict(exact=exact, errors=np.count_nonzero(words != target), least=least,
                   weakest=worst, hits=hits[worst], count=counts[worst], passed=bool(exact >= .99 and least >= .95))


def projected_range(values, radians):
    """Extrema of Re(g z exp(i angle)), |angle| <= radians and 0.9 <= g <= 1.1."""
    angle = abs(np.angle(values))
    lower = abs(values) * np.cos(np.minimum(np.pi, angle + radians))
    upper = abs(values) * np.cos(np.maximum(0., angle - radians))
    return np.minimum(.9 * lower, 1.1 * lower), np.maximum(.9 * upper, 1.1 * upper)


def margin(lane, frequency, quiet):
    """Sufficient ternary slack for every history, not a Gaussian error guarantee."""
    if abs(lane.decay) >= 1:
        raise ValueError('unbounded prior field')
    phase = (-1j if lane.rotate else 1.) ** (np.arange(len(lane.taps)) % 4)
    projected = lane.axis * lane.taps * phase[:, None]
    low, high = projected_range(projected, np.pi * frequency * 1e-6)
    bright = low[0].sum() - lane.cutoff
    dark = lane.cutoff - np.max(high[0] - low[0, ::-1])
    old = np.maximum(abs(low[1:]), abs(high[1:])).sum()
    old += 1.1 * abs(lane.taps[-1]).sum() * abs(lane.decay) / (1 - abs(lane.decay))
    slack = min(bright, dark) - old - 3 * quiet
    return dict(bright_mv=bright, dark_mv=dark, history_mv=old, slack_mv=slack, sufficient=bool(slack > 0))