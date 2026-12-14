"""Passive modal structures and real carrier readout for the internal mixer tests."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm

from analysis.cassette_port_roles import MIN_GAIN, TARGET
from simulations.cassette_mixer import CONTRAST, ERROR, exact_pulse, metrics
from simulations.coupled_cassette import OscillatorChain


@dataclass(frozen=True)
class Structure:
    """Ports are reciprocal force/displacement overlaps. Each bond row is one relative motion."""

    offsets: np.ndarray
    ports: np.ndarray
    bonds: np.ndarray
    springs: np.ndarray
    losses: np.ndarray

    def oscillator(self, anchor, detune=0., offsets=0., strengths=1., load=False):
        quality = anchor['quality']
        ratios = (1. + (self.offsets + offsets) / quality) * (1. + detune)
        stiffness = np.diag(ratios ** 2) + self.bonds.T @ np.diag(self.springs * strengths) @ self.bonds / quality
        damping = np.diag(ratios / quality) + self.bonds.T @ np.diag(self.losses * strengths) @ self.bonds / quality
        if load:
            projection = np.outer(self.ports[:, 1], self.ports[:, 1])
            stiffness += projection * ((1 + anchor['shift_linewidths'] / quality) ** 2 - 1)
            damping += projection * (1 / anchor['paired_tau_ratio'] - 1) / quality
        return OscillatorChain(stiffness, damping, anchor['frequency_hz'])


def line(coupling, loss):
    return Structure(np.zeros(4), np.eye(4), np.diff(np.eye(4), axis=0),
                     np.full(3, coupling), np.full(3, loss))


def carrier_maps(chain, quality, duration, coast, inputs, outputs, cycles=4):
    """Real force followed by coherent integration: output = direct @ x + image @ conj(x)."""
    if np.isinf(duration):
        steady = 1j * chain.response([chain.reference_hz])[0] / quality
        direct = outputs.T @ steady @ inputs
        return direct, np.zeros_like(direct)
    half_span = np.pi * cycles
    if cycles <= 0 or 2 * quality * coast < half_span:
        raise ValueError('the entire read aperture must be after the drive')
    position, velocity = exact_pulse(chain, quality, duration, coast, inputs)
    rotating = chain.state_matrix - 1j * np.eye(2 * chain.size)
    integral = np.linalg.solve(rotating, expm(rotating * half_span) - expm(-rotating * half_span))
    aperture = outputs.T @ integral[:chain.size] / (2 * half_span)
    state = np.vstack((position, velocity))
    image_phase = np.exp(-4j * quality * (duration + coast))
    return aperture @ state, image_phase * (aperture @ state.conj())


def ports_at_clock(structure, anchor, roles, duration, coast, jitter_us=0., **changes):
    drive, listen = roles
    chain = structure.oscillator(anchor, **changes)
    return carrier_maps(chain, anchor['quality'], duration, coast + jitter_us * 1e-6 / anchor['tau_s'],
                        structure.ports[:, drive], structure.ports[:, listen])


def channel_maps(direct, image, quarter_turn, skew=0, pickup=0.):
    convention = np.array([1., 1j if quarter_turn else 1.])
    offset = skew * np.array([1., -1.])
    drive = convention * (1 + .01 * offset) * np.exp(1j * np.deg2rad(2 * offset))
    listen = convention * (1 - .01 * offset) * np.exp(-1j * np.deg2rad(2 * offset))
    return (listen[:, None] * (direct + pickup) * drive,
            listen[:, None] * image * drive.conj())


def operands(seed, pairs=1024):
    random = np.random.default_rng(seed)
    shape = (2, pairs)
    return np.sqrt(random.random(shape)) * np.exp(2j * np.pi * random.random(shape))


def challenge(maps, scale, inputs, noise=0., quarter_turn=True, skew=0, pickup=0.):
    direct, image = maps
    gain = np.linalg.svd(direct, compute_uv=False)[1] - np.linalg.norm(image, ord=2)
    forward, mirror = channel_maps(direct, image, quarter_turn, skew, pickup)
    margin = min(metrics(forward + sign * mirror, scale)['margin'] for sign in (1, -1))
    target = TARGET @ inputs
    prediction = scale * (forward @ inputs + mirror @ inputs.conj() + noise)
    error = np.linalg.norm(prediction - target) / np.linalg.norm(target)
    routes = gain >= MIN_GAIN and margin >= CONTRAST
    return dict(gain=gain, margin=margin, error=error, routes=bool(routes), passed=bool(routes and error <= ERROR))