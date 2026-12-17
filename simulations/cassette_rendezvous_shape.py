"""R330. Finite pulses obtained from a compact filtered target."""

import numpy as np
from scipy import signal

from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_flight_open import quadrature
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import KEPT


SHAPES = ('ordinary', 'narrow', 'reset')
SAMPLES = (np.arange(KEPT) + .5) / RATE
CAP = 3. / 8


def coefficients(shape):
    if shape == 'ordinary':
        return np.array([.5, -.25], complex)
    goal = np.array([10., -7.5, 3., -.5], complex) / 32
    if shape == 'narrow':
        return goal
    if shape != 'reset':
        raise ValueError('unknown pulse shape')
    numerator, denominator = signal.butter(4, 1., analog=True)
    rates = 1j * np.arange(len(goal)) / (SLOT * LOWPASS)
    drive = goal * np.polyval(denominator, rates) / numerator[0]
    peak_bound = abs(drive[0]) + 2 * abs(drive[1:]).sum()
    power = abs(drive[0]) ** 2 + 2 * (abs(drive[1:]) ** 2).sum()
    return drive * min(1 / peak_bound, np.sqrt(CAP / power))


def waveform(coeffs, fraction):
    values = np.asarray(fraction)
    terms = np.exp(2j * np.pi * values[..., None] * np.arange(1, len(coeffs)))
    result = coeffs[0].real + 2 * (terms @ coeffs[1:]).real
    return np.where((values >= 0.) & (values <= 1.), result, 0.)


def effort(shape):
    drive = coefficients(shape)
    grid = np.linspace(0., 1., 16385)
    values = waveform(drive, grid)
    slope = waveform(drive * (2j * np.pi * np.arange(len(drive))), grid)
    return dict(shape=shape, peak=abs(values).max(), minimum=values.min(), area=drive[0].real,
                mean_square=abs(drive[0]) ** 2 + 2 * (abs(drive[1:]) ** 2).sum(),
                slope_per_slot=abs(slope).max(), harmonic_hz=(len(drive) - 1) / SLOT)


def response(starts, shape, wake=WAKE, samples=SAMPLES, cutoff=LOWPASS):
    starts = np.asarray(starts)
    begin = np.maximum(starts, wake)
    instants = wake + np.asarray(samples)[:, None]
    duration = np.minimum(instants, starts + SLOT) - begin
    active = np.nonzero(duration > 0.)
    result = np.zeros_like(duration)
    offsets, weights = quadrature(duration[active], 32)
    times = offsets + begin[active[1], None]
    numerator, denominator = signal.butter(4, 2 * np.pi * cutoff, analog=True)
    residues, poles, _ = signal.residue(numerator, denominator)
    age = instants[active[0]] - times
    impulse = (np.exp(age[..., None] * poles) @ residues).real
    drive = waveform(coefficients(shape), (times - starts[active[1], None]) / SLOT)
    result[active] = (weights * impulse * drive).sum(axis=1)
    return result


def shaped_pair(near, shape):
    return np.stack([response(INDICES * SLOT + ticks / RATE, shape) for ticks in (near, near + 52)])