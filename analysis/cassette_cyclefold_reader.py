"""R372-R373. Sampling and clock limits of a single-phase running average."""

from itertools import combinations
from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_running import ALLOWANCE, score, weights
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR, adc
from analysis.cassette_stencil_layout import MARGIN
from simulations.cassette_cyclefold import LAPS, PERIOD, SLOTS, WINDOW, decay, slots
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


GRID = tuple(range(len(SAMPLES)))
RATES = np.r_[0, np.outer([25, 50, 100, 200, 500, 1000, 2000, 5000], [-1, 1]).ravel()]
RANGE = 1 - 2. ** -BITS
TARGET, MISSING = weights('running')
LEVEL = TARGET[0]
HISTORY = np.arange(LAPS)


class Reader(NamedTuple):
    indices: np.ndarray
    inverse: np.ndarray
    span: float

    def vector(self):
        entries = np.zeros(len(GRID))
        entries[self.indices] = self.inverse
        return entries


def remainder(segment=DEVICE, elapsed=PERIOD, shift=0., wake=WAKE, window=WINDOW):
    proof = decay(segment)
    unknown = proof.tail(wake + LAPS * elapsed - SLOT - shift, elapsed)
    repeat = proof.alias(window * PERIOD, shift, LAPS, wake)
    return unknown + repeat + ALLOWANCE


def nominal(wave):
    values = wave.sample(-HISTORY * PERIOD)
    proof = decay(DEVICE)
    indices = slots()
    tail = proof.tail(WAKE - indices.min() * SLOT, SLOT) + proof.alias(wave.period, indices.max() * SLOT, len(indices))
    span = MARGIN * (np.linalg.norm(values, ord=np.inf) + tail + ALLOWANCE)
    return values / span, span


def fit(matrix, indices, span):
    subset = np.array(indices)
    quality, solution = score(matrix[subset], TARGET, remainder() / span, MISSING)
    return dict(reads=len(subset), indices=' '.join(map(str, indices)), **quality), Reader(
        subset, solution.inverse[0], span), solution.witnesses[0]


def design(wave):
    matrix, span = nominal(wave)
    trials, selected, winners = [], {}, []
    for size in (*range(1, 9), len(GRID)):
        if size <= 3:
            candidates = combinations(GRID, size)
        elif size == len(GRID):
            candidates = [GRID]
        else:
            previous = tuple(selected[size - 1].indices)
            candidates = (tuple(sorted((*previous, index))) for index in GRID if index not in previous)
        results = [fit(matrix, indices, span) for indices in candidates]
        choice, reader, witness = min(results, key=lambda item: (item[0]['upper'], tuple(item[1].indices)))
        trials.extend(dict(**row, selected=int(row is choice)) for row, _, _ in results)
        selected[size] = reader
        actual = reader.vector() @ matrix
        winners.append((dict(**choice, span=span, present=actual[0], constant=actual.sum(),
                             alternating=actual @ (-1.) ** HISTORY, last_us=1e6 * (WAKE + SAMPLES[reader.indices[-1]])),
                        reader, actual, witness))
    return trials, selected, winners, matrix


def audit(matrix, inverse, target, uncertainty, missing=0.):
    residual = inverse @ matrix - target
    upper = abs(residual).sum() + (ERROR + uncertainty) * abs(inverse).sum() + missing
    corner = np.sign(residual)
    levels = matrix @ corner + NOISE * np.sign(inverse)
    limit = 2 ** (BITS - 1)
    codes = np.rint(levels * limit)
    if (codes < -limit).any() or (codes >= limit).any():
        return upper, None
    values = adc(levels)
    realized = abs(inverse @ values - target @ corner)
    if realized > upper + 1e-9:
        raise ValueError('unbounded event')
    return upper, realized


def detuning(wave, readers):
    for ppm in RATES:
        interval = PERIOD * (1 + ppm * 1e-6)
        values = wave.sample(-HISTORY * interval)
        for size, reader in readers.items():
            matrix = values / reader.span
            noise = remainder(elapsed=interval) / reader.span
            guard = np.linalg.norm(matrix, ord=np.inf) + noise + NOISE
            clipped = guard >= RANGE
            observed = matrix[reader.indices]
            quality, _ = score(observed, TARGET, noise, MISSING)
            upper, example = audit(observed, reader.inverse, LEVEL, noise, MISSING)
            yield dict(period_ppm=ppm, reads=size, peak=guard, overload=int(clipped), example=example,
                       example_clipped=int(example is None),
                       upper=upper, passed=int(not clipped and upper <= TOLERANCE),
                       known_upper=quality['upper'], known_lower=quality['lower'])


def background(wave, readers):
    indices = slots()
    active = (indices % SLOTS) == 0
    samples = wave.sample(indices * SLOT)
    proof = decay(DEVICE)
    extra = proof.tail(WAKE - indices.min() * SLOT, SLOT) + proof.alias(wave.period, indices.max() * SLOT, len(indices))
    for size, reader in readers.items():
        matrix = samples / reader.span
        inverse = reader.vector()
        residual = abs(inverse @ matrix[:, active] - LEVEL).sum()
        gain = abs(inverse @ matrix[:, ~active]).sum()
        noise = (extra + ALLOWANCE) / reader.span
        base = residual + (ERROR + noise) * abs(inverse).sum() + MISSING
        range_left = RANGE - NOISE - noise - abs(matrix[:, active]).sum(axis=1)
        off = abs(matrix[:, ~active]).sum(axis=1)
        headroom = np.min(range_left / np.maximum(off, 1e-15))
        room = (TOLERANCE - base) / max(gain, 1e-15)
        yield dict(reads=size, base=base, leakage=gain, range_limit=headroom, accuracy_limit=room,
                   available=max(0., min(1., headroom, room)), at_one_pct=base + .01 * gain)