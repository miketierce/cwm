"""R417+. Passive contact-programmed stars in the original oscillator units."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm

from simulations.coupled_cassette import OscillatorChain


HZ = 73737.0683675743
QUALITY = 293.4761237613851
PHASE = 3 * np.pi / 4
LONG = 936
BURST = 93
GAP = 9
EMPTY = np.zeros((4, 13))


def population(seed, count, inputs=3):
    return np.random.default_rng(seed).normal(size=(count, inputs + 1, 13))


def parameters(positions, draws=EMPTY, temperature=0., broad=False, stiffness=.30,
               loss=.012, detune=0., drag=0., loading=1.):
    """Last two axes of draws are region and independent standard-normal error."""
    positions = np.asarray(positions, float)
    size = positions.size + 1
    if draws.shape[-2:] != (size, 13) or not np.all((positions > 0.) & (positions < 1.)):
        raise ValueError('one positive-span contact per drive and one extra hub required')
    error = draws * (4 if broad else 1)
    frequency = (40 * draws[..., 0] + 30 * draws[..., 1] + 25 * draws[..., 2]
                 + 25 * draws[..., :1, 3]) * (30 if broad else 1)
    ratio = 1 + (frequency + 60 * np.asarray(temperature)[..., None]) * 1e-6 + detune / QUALITY
    damping = np.maximum(.1, 1 + .04 * error[..., 4] + drag) * loading
    contact = error[..., :-1, :]
    area = np.maximum(.1, 1 + .025 * contact[..., 5])
    elastic = np.maximum(.1, 1 + .025 * contact[..., 6])
    support = np.maximum(.1, 1 + .015 * error[..., -1:, 7])
    springs = stiffness * area * elastic * support
    losses = loss * np.maximum(.1, 1 + .10 * contact[..., 8])
    angle = 2 * np.pi * (positions + .0025 * contact[..., 9])
    coupling = np.eye(size)[:-1] * np.sin(angle)[..., None]
    coupling[..., -1] = -1
    if np.any(springs < 0) or np.any(losses < 0) or np.any(damping <= 0) or np.any(ratio <= 0):
        raise ValueError('non-passive or invalid design')

    def network(base, links):
        return (np.eye(size) * base[..., None, :]
                + coupling.swapaxes(-2, -1) @ (links[..., None] * coupling) / QUALITY)

    patch = np.cos(2 * np.pi * .005 * error[..., 10])
    capacitance = np.maximum(.1, 1 + .04 * error[..., 11])
    pole = 2j * np.pi * HZ * 220 * 4.1e-9
    transmit = patch[..., :-1] * (1 + pole) / (1 + pole * capacitance[..., :-1])
    receive = patch[..., -1] * np.maximum(.1, 1 + .02 * error[..., -1, 12]) / capacitance[..., -1]
    return network(ratio ** 2, springs), network(damping / QUALITY, losses), transmit, receive


def steady(positions, draws=EMPTY, **options):
    stiffness, damping, transmit, receive = parameters(positions, draws, **options)
    dynamic = (stiffness - np.eye(stiffness.shape[-1]) + 1j * damping) * QUALITY
    return np.linalg.inv(dynamic)[..., -1, :-1] * transmit * np.exp(1j * PHASE) * receive[..., None]


@dataclass(frozen=True)
class Plant:
    chain: OscillatorChain
    transmit: np.ndarray
    receive: float

    @property
    def pickup(self):
        return self.chain.size - 1

    def coast(self, cycles):
        if cycles < 0:
            raise ValueError('negative duration')
        return expm(2 * np.pi * cycles * self.chain.state_matrix)

    def drive(self, cycles, ratio=1.):
        """Return state advance and complex increment before source phase errors."""
        advance = self.coast(cycles)
        field = self.chain.response([HZ * ratio])[0, :, :-1]
        field = field * self.transmit * np.exp(1j * PHASE) / QUALITY
        particular = np.vstack((field, 1j * ratio * field))
        finish = 1. if float(cycles * ratio).is_integer() else np.exp(2j * np.pi * cycles * ratio)
        return advance, finish * particular - advance @ particular

    def taps(self, delayed=False, late=0.):
        advance, increment = self.drive(BURST if delayed else LONG)
        if delayed:
            increment[:, 0] = advance @ self.coast(GAP) @ increment[:, 0]
            increment[:, 2:] = 0
        if late:
            increment = self.coast(late) @ increment
        return self.receive * increment[self.pickup]


def plant(positions, draws=EMPTY, **options):
    stiffness, damping, transmit, receive = parameters(positions, draws, **options)
    if stiffness.ndim != 2:
        raise ValueError('time evolution requires one installation')
    return Plant(OscillatorChain(stiffness, damping, HZ), transmit, float(receive))


def operations(seed, count, inputs=3):
    rng = np.random.default_rng(seed)
    thermal = rng.integers(0, 3, count)
    angle = np.deg2rad(rng.normal(size=(count, inputs)))
    angle += 2 * np.pi * HZ * 50e-9 * rng.normal(size=(count, 1))
    noise = .002 * rng.normal(size=count) + .001 * rng.normal(size=count)
    return thermal, np.exp(1j * angle), noise


def bank(positions, builds, delayed=False, **options):
    return np.array([[plant(positions, draw, temperature=temp, **options).taps(delayed)
                      for temp in (-.5, 0., .5)] for draw in builds])


def observe(taps, inputs, live):
    thermal, phase, noise = live
    samples = np.empty((len(taps), len(inputs)))
    for index in range(3):
        select = thermal == index
        samples[:, select] = (taps[:, index] @ (inputs[select] * phase[select]).T).real
    return samples + noise