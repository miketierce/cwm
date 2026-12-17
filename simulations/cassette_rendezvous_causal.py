"""R333. Causal response on a tensioned line with a receiver switched on late."""

from typing import NamedTuple

import numpy as np
from scipy import signal
from scipy.interpolate import CubicSpline

from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_filament import DISTANCES, arrivals
from simulations.cassette_rendezvous_shape import SAMPLES, coefficients


STEPS = 512
PERIODS = 512
HORIZON = 96


def launch(coeffs, rates):
    integral = np.zeros_like(rates, complex)
    for index, value in enumerate(coeffs):
        frequency = 2j * np.pi * index / SLOT
        integral += value / (rates - frequency)
        if index:
            integral += value.conjugate() / (rates + frequency)
    return -np.expm1(-rates * SLOT) * integral


class Trace(NamedTuple):
    curve: CubicSpline
    poles: np.ndarray
    omega: float

    def sample(self, samples=SAMPLES, wake=WAKE, starts=INDICES * SLOT, cold=True):
        elapsed = np.asarray(samples)
        ages = wake - np.asarray(starts)
        if elapsed.ndim != 1 or not elapsed.size or elapsed.min() < 0. or elapsed.max() + ages.max() > HORIZON * SLOT:
            raise ValueError('outside the causal measurement interval')
        times = elapsed[:, None] + ages
        full = self.curve(np.maximum(0., times))[:, 0] * (times > 0.)
        if not cold:
            return full
        initial = self.curve(np.maximum(0., ages)) * (ages > 0.)
        powers = self.poles[None, :] ** np.arange(4)[:, None]
        free = np.exp(np.outer(elapsed * self.omega, self.poles))
        continuation = np.linalg.solve(powers.T, free.T).T.real
        return full - continuation @ initial


def trace(line, shape, distances=DISTANCES, cutoff=LOWPASS, steps=STEPS, periods=PERIODS):
    return next(traces(line, [shape], distances, cutoff, steps, periods))


def traces(line, shapes, distances=DISTANCES, cutoff=LOWPASS, steps=STEPS, periods=PERIODS):
    if periods <= HORIZON or steps < 16 or cutoff <= 0.:
        raise ValueError('invalid transform grid')
    count = periods * steps
    period = periods * SLOT
    shift = 24. / period
    rates = shift + 2j * np.pi * np.fft.rfftfreq(count, SLOT / steps)
    omega = 2 * np.pi * cutoff
    poles = signal.butter(4, 1., analog=True, output='zpk')[1]
    scaled = rates / omega
    kernel = arrivals(line, rates, distances) / np.polyval(np.poly(poles), scaled)
    time = np.arange(steps * HORIZON + 1) * (SLOT / steps)
    for shape in shapes:
        if isinstance(shape, str):
            source = launch(coefficients(shape), rates)
        elif np.ndim(shape) == 2:
            source = np.stack([launch(pulse, rates) for pulse in shape])
        else:
            source = launch(shape, rates)
        output = kernel * source
        values = np.empty((2, 4, len(time)))
        for order in range(4):
            transformed = np.fft.irfft(output * scaled ** order, n=count, axis=-1)
            values[:, order] = transformed[:, :len(time)] * np.exp(shift * time) * (count / period)
        yield Trace(CubicSpline(time, values, axis=-1, extrapolate=False), poles, omega)