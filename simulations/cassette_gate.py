"""A local sign-product operation on a continuously driven internal field."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm
from scipy.signal import lfilter

from simulations.cassette_relational import phasor_noise


SEEDS = (20264014, 20264015, 20264016)
TICKS = (.5, 1., 1.5, 2., 3., 5.)
HISTORY = 64
SYMBOLS = 4096
RMS = .01


@dataclass(frozen=True)
class Sequence:
    signs: np.ndarray
    inputs: np.ndarray
    noise: np.ndarray

    @property
    def truth(self):
        return self.signs[:, HISTORY:].prod(axis=0) > 0


def sequence(frequency, seed):
    random = np.random.default_rng(seed)
    pairs = random.permutation(np.repeat(np.arange(16), SYMBOLS // 32))
    labels = np.column_stack((pairs // 4, pairs % 4)).ravel()
    labels = np.r_[random.integers(4, size=HISTORY), labels]
    signs = 2 * np.stack((labels // 2, labels % 2)) - 1
    amplitude = random.uniform(.9, 1.1, signs.shape) / np.sqrt(2)
    angle = np.pi * frequency * 1e-6 * random.standard_normal(signs.shape)
    inputs = signs * amplitude * np.exp(1j * angle)
    noise = phasor_noise(random, (2, 2, len(labels)), RMS / np.sqrt(2))
    return Sequence(signs, inputs, noise)


def clock_taps(chain, quality, ports, roles, cycles, aperture=4):
    """Exact real oscillator maps for the last complete cycles, retaining old fields."""
    if not 0 < aperture <= cycles or int(cycles) != cycles or int(aperture) != aperture:
        raise ValueError('read and symbol periods must contain whole carrier cycles')
    drive, listen = roles
    dynamic = chain.state_matrix
    identity = np.eye(len(dynamic))
    period, span = 2 * np.pi * cycles, 2 * np.pi * aperture
    advance = expm(dynamic * period)
    if np.linalg.norm(np.linalg.matrix_power(advance, HISTORY), 2) > 1e-10:
        raise ValueError('insufficient prehistory for this clock')
    rotating = dynamic - 1j * identity
    integral = np.linalg.solve(rotating, expm(rotating * span) - identity) / span
    read = ports[:, listen].T @ integral[:chain.size] @ expm(dynamic * (period - span))
    position = 1j * chain.response([chain.reference_hz])[0] @ ports[:, drive] / quality
    steady = np.vstack((position, 1j * position))
    history = [-read]
    lag = read @ (identity - advance)
    for _ in range(HISTORY):
        history.append(lag)
        lag = lag @ advance
    direct = np.array(history) @ steady
    direct[0] += ports[:, listen].T @ position
    return direct, np.array(history) @ steady.conj()


def contributions(maps, inputs):
    """Keep the drive terms separate only for the no-interference control."""
    direct, image = maps
    fields = np.empty((2, 2, inputs.shape[1]), complex)
    for output, source in np.ndindex(2, 2):
        fields[output, source] = (lfilter(direct[:, output, source], [1.], inputs[source])
                                  + lfilter(image[:, output, source], [1.], inputs[source].conj()))
    return fields


def decision(fields, threshold=None, coherent=True):
    power = abs(fields.sum(axis=1)) ** 2 if coherent else (abs(fields) ** 2).sum(axis=1)
    return power[0, HISTORY:] > (power[1, HISTORY:] if threshold is None else threshold)


def score(stream, predicted):
    labels = 2 * (stream.signs[0] > 0).astype(int) + (stream.signs[1] > 0)
    transition = 4 * labels[HISTORY - 1:-1] + labels[HISTORY:]
    counts = np.bincount(transition, minlength=16)
    if not np.all(counts):
        raise ValueError('missing input transitions')
    truth = stream.truth
    correct = predicted == truth
    hits = np.bincount(transition[correct], minlength=16)
    weakest = np.argmin(hits / counts)
    positive = np.mean(correct[truth])
    negative = np.mean(correct[~truth])
    balanced = (positive + negative) / 2
    least = hits[weakest] / counts[weakest]
    return dict(balanced=balanced, same=positive, opposite=negative, errors=int((~correct).sum()),
                previous=int(weakest // 4), current=int(weakest % 4),
                hits=int(hits[weakest]), count=int(counts[weakest]), minimum=least,
                passed=bool(balanced >= .99 and least >= .95))