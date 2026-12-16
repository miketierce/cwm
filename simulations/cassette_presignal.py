"""R289. Causal single-cycle empty response before any scheduled contact."""

import numpy as np

from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_frame_transient import filter_modes
from simulations.cassette_innovation import empty_modes, readout


def coast(field, seconds, quality=300., ppm=0.):
    phases = np.asarray(seconds) * (2 * np.pi * FREQUENCY)
    if phases.ndim != 1 or not np.isfinite(phases).all() or (phases < 2 * np.pi).any():
        raise ValueError('expected sample times after the preparation cycle')
    poles, steady, free = empty_modes(field, quality, np.asarray(ppm) * 1e-6)
    rates = np.r_[poles, poles.conj()]
    sensor = field.sources[0]
    terms = np.r_[sensor * free, sensor * free.conj()][:, None] / 2
    filtered, amplitudes, _ = filter_modes(rates, terms, np.array([sensor @ steady]))
    release = amplitudes * np.expm1(2 * np.pi * filtered)[:, None]
    return readout(filtered, release, phases - 2 * np.pi)[0]


def components(field, seconds, quality=300., ppm=0.):
    phases = np.asarray(seconds) * (2 * np.pi * FREQUENCY)
    if phases.ndim != 1 or not np.isfinite(phases).all() or (phases < 2 * np.pi).any():
        raise ValueError('expected sample times after the preparation cycle')
    poles, steady, free = empty_modes(field, quality, np.asarray(ppm) * 1e-6)
    rates = np.r_[poles, poles.conj()]
    sensor = field.sources[0]
    coefficients = np.diag(sensor * free) / 2
    terms = np.vstack((coefficients, coefficients.conj()))
    filtered, amplitudes, _ = filter_modes(rates, terms, sensor * steady)
    release = amplitudes * np.expm1(2 * np.pi * filtered)[:, None]
    return readout(filtered, release, phases - 2 * np.pi).T