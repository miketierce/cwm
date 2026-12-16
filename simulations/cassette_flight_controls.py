"""R317. A pure transit path, local electrical states and direct input capture."""

import numpy as np
from scipy import signal

from simulations.cassette_flight import END, FAR, FAST, NEAR, RATE, READS, SLOT, WAKE, dispersion, late_matrix, read
from simulations.cassette_flight_open import quadrature
from simulations.cassette_frame_null import FREQUENCY, Modes
from simulations.cassette_frame_transient import LOWPASS


LENGTH = np.linalg.norm(FAR - NEAR)
SPEED = float(dispersion(FREQUENCY)[2])


def lobes(seconds):
    relative = np.asarray(seconds)[..., None] / SLOT - np.arange(4)
    return np.sin(np.pi * np.clip(relative, 0., 1.)) ** 2 * ((relative > 0.) & (relative < 1.))


def line(delay, wake=WAKE, reads=READS):
    if delay < 0.:
        raise ValueError('negative transit')
    numerator, denominator = signal.butter(4, 2 * np.pi * LOWPASS, analog=True)
    residues, poles, _ = signal.residue(numerator, denominator)
    instants = wake + (np.arange(reads) + .5) / RATE
    result = np.zeros((reads, 4))
    for index in range(4):
        start = delay + SLOT * index
        lower = max(wake, start)
        duration = np.maximum(0., np.minimum(instants, start + SLOT) - lower)
        offsets, weights = quadrature(duration, 24)
        active = duration > 0.
        times = lower + offsets[active]
        impulse = (np.exp((instants[active, None] - times)[..., None] * poles) @ residues).real
        result[active, index] = (weights[active] * impulse * np.sin(np.pi * (times - start) / SLOT) ** 2).sum(axis=1)
    return result


def resonators(frequencies=(1500., 4500.), quality=10., wake=WAKE, velocity=False):
    modes = np.asarray(frequencies)
    taps = np.full((1, len(modes)), 1. / len(modes))
    field = Modes(modes, taps, (modes / FREQUENCY) ** 2, np.empty((0, len(modes))))
    return read(late_matrix(field, wake=wake, quality=quality, velocity=velocity))


def alternatives():
    for name, speed, length in (('wire', FAST, LENGTH), ('long_wire', FAST, LENGTH * FAST / SPEED),
                                *((f'line_{factor:g}', factor * SPEED, LENGTH) for factor in (.5, 1., 2., 4.))):
        delay = length / speed
        whole = WAKE <= delay and delay + END <= WAKE + READS / RATE
        yield name, line(delay), dict(length_m=length, transit_us=delay * 1e6, whole=int(whole), states=0, before=0)
    for count, quality in ((1, 10), (2, 10), (2, 30), (2, 300)):
        yield f'modes{count}_q{quality}', resonators((1500., 4500.)[:count], quality), dict(
            length_m=None, transit_us=None, whole=None, states=2 * count, before=0)
    for count, indices in ((16, np.arange(16)), (4, np.arange(1, 16, 4))):
        yield f'ring{count}', lobes((indices + .5) / RATE), dict(
            length_m=None, transit_us=None, whole=None, states=0, before=count)