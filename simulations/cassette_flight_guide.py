"""R320. One-way propagation and repeatable returns in a finite-delay guide."""

import numpy as np
from numpy.typing import ArrayLike
from scipy import signal

from simulations.cassette_flight import RATE, READS, SLOT, WAKE
from simulations.cassette_flight_open import quadrature
from simulations.cassette_frame_transient import LOWPASS


INDICES = np.r_[0:4, -64:0, 4:12]
DELAYS = tuple(range(18, 33))
RETURNS = (0., .05, .2, -.2, .4)
DELAY = 25
ECHO = .2


def arriving(starts, wake=WAKE, samples=None, skew: ArrayLike = 0.):
    seconds = (np.arange(READS) + .5) / RATE if samples is None else np.asarray(samples)
    if (seconds < 0.).any():
        raise ValueError('receiver not awake')
    starts = np.asarray(starts)
    begin = np.maximum(wake, starts)
    instants = wake + seconds[:, None]
    duration = np.minimum(instants, starts + SLOT) - begin
    active = np.nonzero(duration > 0.)
    values = np.zeros_like(duration)
    if not len(active[0]):
        return values
    offsets, weights = quadrature(duration[active], 24)
    times = offsets + begin[active[1], None]
    numerator, denominator = signal.butter(4, 2 * np.pi * LOWPASS, analog=True)
    residues, poles, _ = signal.residue(numerator, denominator)
    age = instants[active[0]] - times
    kernel = (np.exp(age[..., None] * poles) @ residues).real
    phase = np.pi * (times - starts[active[1], None]) / SLOT
    shape = np.broadcast_to(skew, starts.shape)[active[1], None]
    lobes = np.sin(phase) ** 2 * (1 + shape * np.sin(2 * phase))
    values[active] = (kernel * weights * lobes).sum(axis=1)
    return values


def paths(ticks: float = DELAY, wake=WAKE, samples=None, source_times=None, skew: ArrayLike = 0.):
    if not np.isfinite(ticks) or ticks <= 0.:
        raise ValueError('positive transit required')
    starts = INDICES * SLOT if source_times is None else np.asarray(source_times)
    last = wake + (READS / RATE if samples is None else np.max(samples))
    delay = ticks / RATE
    count = max(1, int(np.floor(((last - starts.min()) / delay - 1.) / 2)) + 1)
    arrivals = starts[None, :] + (2 * np.arange(count)[:, None] + 1) * delay
    values = arriving(arrivals.ravel(), wake, samples, np.broadcast_to(skew, arrivals.shape).ravel())
    return values.reshape(len(values), count, len(starts)).transpose(1, 0, 2)


def combine(responses, echo):
    if not np.isfinite(echo) or abs(echo) >= 1.:
        raise ValueError('unstable return')
    weights = (1 - abs(echo)) * echo ** np.arange(len(responses))
    return np.einsum('i,ijk->jk', weights, responses)