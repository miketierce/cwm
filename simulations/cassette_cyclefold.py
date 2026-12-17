"""R369. Long mechanical history with a cold receiver and a dissipative tail bound."""

from typing import NamedTuple

import numpy as np
from scipy import signal
from scipy.ndimage import map_coordinates, spline_filter1d

from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_causal import launch
from simulations.cassette_rendezvous_shape import SAMPLES, coefficients
from simulations.cassette_stencil import mobility


SLOTS = 37
PERIOD = SLOTS * SLOT
LAPS = 384
WINDOW = 512
STEPS = 64
PHASES = np.arange(4 - SLOTS, 4)
POLES = signal.butter(4, 1., analog=True, output='zpk')[1]
RESIDUES = 1. / np.polyval(np.polyder(np.poly(POLES)), POLES)
FILTER_BOUND = (abs(RESIDUES) / -POLES.real).sum()


def slots(laps=LAPS):
    if laps < 1:
        raise ValueError('need at least one complete turn')
    return np.r_[(PHASES - SLOTS * np.arange(laps)[:, None]).ravel(), 4:12]


class Decay(NamedTuple):
    rate: float
    peak: float
    lower: float
    upper: float

    def tail(self, age, separation):
        if age < 0. or separation <= 0.:
            raise ValueError('need decaying motion and positive spacing')
        return self.peak * np.exp(-self.rate * age) / -np.expm1(-self.rate * separation)

    def alias(self, period, last_start, count, wake=WAKE):
        age = period + wake - last_start - SLOT
        if age < 0. or count < 1:
            raise ValueError('invalid transform period')
        return count * self.peak * np.exp(-self.rate * age - 2.) / -np.expm1(-self.rate * period - 2.)


def decay(segment):
    line = segment.line
    damping = line.damping
    masses = np.asarray(line.mass_us) * 1e-6
    drag = np.asarray(line.drag)
    if (damping <= 0. or min(masses) <= 0. or (drag < 2 * damping * masses).any()
            or min(segment.compliance_us) < 0. or min(segment.end_drag) < 0.):
        raise ValueError('dissipative tail not established')
    transit = segment.length / line.speed
    length = transit + 1e-6 * segment.compliance_us[0]
    mass_bound = length * (transit + 2 * masses.sum())
    drag_bound = length * (2 * damping * transit + 2 * drag.sum() + sum(segment.end_drag))
    lower = 1. - damping * np.sqrt(mass_bound)
    upper = 1. + damping * (np.sqrt(mass_bound) + drag_bound)
    if lower <= 0. or not np.isfinite(upper):
        raise ValueError('insufficient energy bound')
    velocity = np.sqrt(upper / lower * (3 * SLOT / 8) / (2 * drag[1] * masses[0]))
    return Decay(damping / upper, velocity * FILTER_BOUND, lower, upper)


class Response(NamedTuple):
    spline: np.ndarray
    spacing: float
    period: float
    omega: float

    def at(self, order, ages):
        offsets = np.asarray(ages) / self.spacing
        values = map_coordinates(self.spline[order], offsets.reshape(1, -1), order=5,
                                 mode='grid-wrap', prefilter=False)
        return values.reshape(offsets.shape) * np.exp(2 * ages / self.period)

    def sample(self, starts, times=SAMPLES, wake=WAKE):
        elapsed = np.asarray(times)
        ages = wake - np.asarray(starts)
        if (elapsed.ndim != 1 or ages.ndim != 1 or not elapsed.size or not ages.size
                or not np.isfinite(elapsed).all() or not np.isfinite(ages).all()
                or elapsed.min() < 0. or elapsed.max() + ages.max() >= self.period or ages.min() <= -self.period):
            raise ValueError('exceeds transform window')
        evaluation = ages + elapsed[:, None]
        full = self.at(0, evaluation)
        initial = np.stack([self.at(order, ages) for order in range(4)])
        basis = np.vander(POLES, N=4, increasing=True)
        continuation = np.linalg.solve(basis, np.exp(np.outer(POLES, elapsed * self.omega))).real.T
        return np.where(evaluation > 0., full - continuation @ initial, 0.)


def response(segment, cutoff=LOWPASS, steps=STEPS, window=WINDOW):
    if steps < 16 or window < 4 or cutoff <= 0.:
        raise ValueError('invalid long-history grid')
    decay(segment)
    period = window * PERIOD
    size = steps * SLOTS * window
    omega = 2 * np.pi * cutoff
    table = np.empty((4, size))
    transfer = np.empty(size // 2 + 1, complex)
    for offset in range(0, len(transfer), 65536):
        block = slice(offset, min(offset + 65536, len(transfer)))
        rates = (2. + 2j * np.pi * np.arange(block.start, block.stop)) / period
        receiver = np.polyval(np.poly(POLES), rates / omega)
        transfer[block] = mobility(segment, rates)[..., 0, 1] * launch(coefficients('ordinary'), rates) / receiver
    scaled = (2. + 2j * np.pi * np.arange(len(transfer))) / (period * omega)
    for order in range(4):
        time = np.fft.irfft(transfer, n=size) * (size / period)
        spline_filter1d(time, order=5, mode='grid-wrap', output=table[order])
        transfer *= scaled
    return Response(table, period / size, period, omega)