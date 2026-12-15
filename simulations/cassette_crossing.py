"""R128. Continuous one-sided observation of the R126 mechanical junction."""

import numpy as np

from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES
from simulations.cassette_joint_rom import APERTURE, OMEGA, firing, relative_scores
from simulations.cassette_magnitude import DRIVES, SPACING, modes


WINDOW = SPACING + APERTURE
TURNED = -1j * DRIVES
REVISED = .535
DWELL = .25e-6
RISING = np.full(3, -1j)


def components(parts, buses, signs, window, **conditions):
    poles, residues = modes(parts, buses, signs, **conditions)
    if len(poles) != 1 or not 0 < window <= DRIVE:
        raise ValueError('expected one junction and one driven window')
    center = DRIVE - window / 2
    angular = 2 * np.pi * TONES
    gain = 1 / (1j * angular / OMEGA - poles[0, :, None])
    steady = residues[0].T @ gain
    free = -residues[0].T[:, :, None] * gain * np.exp(-1j * center * angular)
    return poles[0] * OMEGA, steady, free.swapaxes(1, 2)


def evaluate(terms, offsets, window):
    poles, steady, free = terms
    offsets = np.asarray(offsets)
    if offsets.ndim != 1 or np.any(abs(offsets) > window / 2):
        raise ValueError('observation outside the driven window')
    forced = np.exp(2j * np.pi * TONES[:, None] * offsets)
    transient = np.exp(poles[:, None] * (DRIVE - window / 2 + offsets))
    return steady[:, :, None] * forced + free @ transient


def motion(parts, buses, signs, offsets, window=WINDOW, **conditions):
    """Complex velocity under a real drive phased about the center of the armed window."""
    return evaluate(components(parts, buses, signs, window, **conditions), offsets, window)


def sample(terms, drives, intervals, window=WINDOW):
    """Return per-bus samples and an additive upper bound on any missed peak."""
    if intervals < 1:
        raise ValueError('expected at least one interval')
    poles, steady, free = terms
    offsets = np.linspace(-window / 2, window / 2, intervals + 1)
    field = evaluate(terms, offsets, window) * drives[:, None, None]
    curvature = abs(steady) * (2 * np.pi * TONES) ** 2
    curvature += abs(free) @ (abs(poles) ** 2 * np.exp(poles.real * (DRIVE - window)))
    error = (abs(drives) * curvature.max(axis=1)).sum() * (window / intervals) ** 2 / 8
    return field, offsets, error


def maxima(scores, triples=None):
    if triples is not None:
        return scores[np.arange(3), triples].sum(axis=1).max(axis=1)
    size = scores.shape[1]
    result = np.full((size, size, size), -np.inf)
    for left, middle, right in scores.transpose(2, 0, 1):
        np.maximum(result, left[:, None, None] + middle[:, None] + right, out=result)
    return result.ravel()


def crossings(terms, drives, threshold, window=WINDOW):
    """Resolve a whole gate with refinement only for ambiguous inputs."""
    intervals = 256
    field, _, error = sample(terms, drives, intervals, window)
    peaks = maxima(field.real)
    upper = peaks + error
    pending = np.flatnonzero((peaks <= threshold) & (upper > threshold))
    while len(pending) and intervals < 4096:
        intervals *= 2
        field, _, error = sample(terms, drives, intervals, window)
        triples = np.column_stack(np.unravel_index(pending, (len(TONES),) * 3))
        peaks[pending] = maxima(field.real, triples)
        upper[pending] = peaks[pending] + error
        pending = pending[(peaks[pending] <= threshold) & (upper[pending] > threshold)]
    return peaks, upper, len(pending)


def retained(parts, buses, signs, drives, ids, offsets):
    """Real motion due only to a preceding full slot, with no reset of the junction."""
    poles, residues = modes(parts, buses, signs)
    center = DRIVE - WINDOW / 2
    angular = 2 * np.pi * TONES[ids]
    drive = drives * np.exp(-1j * angular * center)
    release = (1 - np.exp(poles[0] * OMEGA * DRIVE))[:, None] / (1j * angular / OMEGA - poles[0, :, None])
    weights = (residues[0] * release) @ drive
    elapsed = SLOT - DRIVE + center + offsets
    motion = np.exp(elapsed[:, None] * OMEGA * poles[0])
    curvature = (np.abs(weights) * abs(poles[0] * OMEGA) ** 2 * abs(motion[0])).sum()
    return (motion @ weights).real, curvature


def history_bound(terms, drives, window=WINDOW):
    """Each earlier integer-cycle burst stops with a modal release, then coasts to this gate."""
    poles, _, free = terms
    release = (abs(drives) @ abs(free).max(axis=1)) * abs(np.expm1(poles * DRIVE))
    decay = np.exp(poles.real * (SLOT - window)) / -np.expm1(poles.real * SLOT)
    return 1.1 * (release * decay).sum()


def wrong_at_each_time(scores, members):
    """A best nonmember needs at most rank (number of members + 1) on each bus."""
    count = len(members) + 1
    if not 1 <= len(members) <= 2 or scores.shape[1] < count:
        raise ValueError('expected one or two intended addresses')
    top = np.argpartition(scores, -count, axis=1)[:, -count:]
    ranks = np.indices((count,) * 3).reshape(3, -1)
    ids = top[np.arange(3)[:, None], ranks]
    values = np.take_along_axis(scores, ids, axis=1).sum(axis=0)
    for member in members:
        values[(ids == member[:, None, None]).all(axis=0)] = -np.inf
    positions = values.argmax(axis=0)
    ticks = np.arange(scores.shape[-1])
    return values[positions, ticks], ids[:, positions, ticks].T


def rival(scores, members):
    values, inputs = wrong_at_each_time(scores, members)
    tick = values.argmax()
    return values[tick], inputs[tick], tick


def certified(field, members, threshold, pad, memory, stress, window=WINDOW):
    """Sufficient hit dwell and continuous rejection, including the actual reference gain."""
    cells = len(field[0, 0]) - 1
    if stress is None:
        low = high = field.real - threshold / 3
        residual = pad
    else:
        loss, bias = stress
        bounds = [relative_scores(field.transpose(2, 0, 1), np.full(cells + 1, threshold), .25,
                                  loss, bias, sign).transpose(1, 2, 0) for sign in (False, True)]
        low, high = bounds
        residual = (memory + 1.1 * pad) * (1 + loss) + ALLOWANCE
    traces = low[np.arange(3), members].sum(axis=1) - residual
    length = int(np.ceil(DWELL * cells / window)) + 1
    segments = np.lib.stride_tricks.sliding_window_view(traces, length, axis=1)
    dwell = segments.min(axis=2).max(axis=1)
    worst, other, tick = rival(high, members)
    return dict(hit=traces.max(axis=1).min(), dwell=dwell.min(), miss_key=members[dwell.argmin()],
                reject=-worst - residual, rival=other, tick=tick,
                passing=int((dwell > 0).sum()) if worst + residual < 0 else 0)


def candidates(field, pad, threshold):
    """Enumerate actual triggers without consulting the row labels or a software key table."""
    possible = firing(field.real.max(axis=2), threshold - pad - 1e-12)
    if not len(possible):
        return possible, possible
    inputs = np.column_stack(np.unravel_index(possible, (len(TONES),) * 3))
    peaks = maxima(field.real, inputs)
    mask = peaks > threshold
    return possible[mask], possible[~mask & (peaks + pad > threshold)]