"""R405. Prescribed contact forces on the existing finite, loaded guide."""

from typing import NamedTuple

import numpy as np
from scipy.ndimage import spline_filter1d
from scipy.special import jv

from simulations.cassette_cyclefold import LAPS, PERIOD, POLES, SLOTS, STEPS, WINDOW, Response, decay
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_stencil import mobility


AREA = dict(square=.5, half=2 / np.pi, round=3 * np.pi / 16)
ENERGY = dict(square=3 / 8, half=.5, round=16 / 35)


def profile(name, coordinate):
    point = np.clip(coordinate, -1., 1.)
    if name == 'round':
        return (1 - point ** 2) ** 1.5
    if name not in ('square', 'half'):
        raise ValueError('unknown force profile')
    value = np.where(abs(point) < 1., np.cos(np.pi * point / 2), 0.)
    return value ** 2 if name == 'square' else value


def transform(name, width, rates):
    """Laplace transform with support [0, width] and unit peak."""
    if width <= 0.:
        raise ValueError('need positive duration')
    argument = -1j * rates * width / 2
    phase = argument / np.pi
    if name == 'square':
        average = .5 * np.sinc(phase) + .25 * (np.sinc(phase - 1) + np.sinc(phase + 1))
    elif name == 'half':
        average = .5 * (np.sinc(phase - .5) + np.sinc(phase + .5))
    elif name == 'round':
        average = np.full_like(argument, AREA[name], dtype=complex)
        np.divide(1.5 * np.pi * jv(2, argument), argument ** 2, out=average, where=argument != 0.)
    else:
        raise ValueError('unknown force profile')
    return width * np.exp(-rates * width / 2) * average


class Kernel(NamedTuple):
    rates: np.ndarray
    transfer: np.ndarray
    period: float
    omega: float

    def impulse(self, name, width):
        size = 2 * (len(self.rates) - 1)
        spectrum = self.transfer * transform(name, width, self.rates)
        table = np.empty((4, size))
        scaled = self.rates / self.omega
        for order in range(4):
            values = np.fft.irfft(spectrum, n=size) * (size / self.period)
            spline_filter1d(values, order=5, mode='grid-wrap', output=table[order])
            spectrum *= scaled
        return Response(table, self.period / size, self.period, self.omega)


def kernel(device, cutoff=LOWPASS, steps=STEPS, window=WINDOW):
    if steps < 16 or window < 4 or cutoff <= 0.:
        raise ValueError('invalid guide resolution')
    decay(device)
    duration = window * PERIOD
    rates = (2. + 2j * np.pi * np.arange(steps * SLOTS * window // 2 + 1)) / duration
    omega = 2 * np.pi * cutoff
    transfer = np.empty_like(rates)
    for start in range(0, len(rates), 65536):
        block = slice(start, start + 65536)
        transfer[block] = mobility(device, rates[block])[..., 0, 1] / np.polyval(np.poly(POLES), rates[block] / omega)
    return Kernel(rates, transfer, duration, omega)


def truncation(device, last_end, energy, spacing=PERIOD, wake=WAKE, laps=LAPS, window=WINDOW):
    """R369 with a common upper bound on squared-force integral and latest contact end."""
    if energy <= 0. or last_end >= wake or spacing <= 0. or not 0 < laps < window:
        raise ValueError('inconsistent contact history')
    proof = decay(device)
    scale = np.sqrt(energy / (SLOT * ENERGY['square']))
    tail = proof.tail(wake + laps * spacing - last_end, spacing)
    images = proof.alias(window * PERIOD, last_end - SLOT, laps, wake)
    return scale * (tail + images)