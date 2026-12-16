"""R315. A direct flexural path without any reflecting edges."""

import numpy as np
from scipy import signal, special

from simulations.cassette_fixed_rom import REFERENCE_Q
from simulations.cassette_flight import BETA, END, OMEGA, RATE, READS, SLOT, WAKE
from simulations.cassette_frame_plate import SIDE
from simulations.cassette_frame_transient import LOWPASS


def green(radius, time, beta=BETA, quality=REFERENCE_Q, velocity=False):
    if radius < 0. or beta <= 0. or quality <= .5:
        raise ValueError('invalid open plate')
    time = np.asarray(time, dtype=float)
    damping = .5 / quality
    oscillation = np.sqrt(1. - damping ** 2)
    positive = np.where(time > 0., time, 1.)
    argument = radius ** 2 / (4 * beta * positive)
    if velocity:
        derivative = np.exp(-damping * argument) * np.sin(oscillation * argument) / positive
        return np.where(time > 0., derivative / (4 * np.pi * beta * oscillation * OMEGA), 0.)
    if radius == 0.:
        numerator = np.arctan2(oscillation, damping)
    else:
        if not damping:
            numerator = np.pi / 2 - special.sici(argument)[0]
        else:
            numerator = -special.exp1(argument * (damping + 1j * oscillation)).imag
    return np.where(time > 0., numerator / (4 * np.pi * beta * oscillation), 0.)


def quadrature(duration, order):
    nodes, weights = special.roots_legendre(order)
    scale = np.asarray(duration)[..., None] / 2
    return scale * (nodes + 1), scale * weights


def direct_matrix(distance_mm, beta=BETA, wake=WAKE, reads=READS, order=128, quality=REFERENCE_Q, velocity=False):
    if wake < END:
        raise ValueError('all inputs must precede wake')
    elapsed = (np.arange(reads) + .5) / RATE
    delay, weights = quadrature(elapsed, order)
    numerator, denominator = signal.butter(4, 2 * np.pi * LOWPASS, analog=True)
    residues, poles, _ = signal.residue(numerator, denominator)
    impulse = (np.exp(delay[..., None] * poles) @ residues).real
    ages = wake + elapsed[:, None] - delay
    source, integration = quadrature(SLOT, order)
    integration *= np.sin(np.pi * source / SLOT) ** 2
    columns = []
    for index in range(4):
        lag = ages[..., None] - (index * SLOT + source)
        motion = green(distance_mm / 1000., lag, beta, quality, velocity) @ integration
        columns.append(np.sum(weights * impulse * motion, axis=1))
    return np.column_stack(columns) * (OMEGA ** 2 * np.prod(SIDE) / 4)