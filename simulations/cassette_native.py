"""R156. Raw waveform input to alternating, unforced-at-read Q600 stores."""

import numpy as np

from simulations.cassette_delay_compare import HIGH, LEVEL, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW
from simulations.cassette_lifetimes import TAP, projection, release


RATE = round(1 / TAP)
POINTS = round(WINDOW * RATE)
EARLY = .0005
LATE = DRIVE - WINDOW
GRID = np.arange(POINTS) / RATE


def force_map(model):
    """Linear plant simulation on the admissible periodic input span, not a receiver lookup."""
    spectrum = np.exp(-2j * np.pi * TONES[:, None] * GRID)
    return (2 / POINTS) * (release(model) @ spectrum)


def aperture(model, start):
    if start < TAP or start + WINDOW > DRIVE:
        raise ValueError('both measured taps must fit inside the burst')
    rates = model[0]
    return len(TONES) * np.exp(rates[:, None] * (start + GRID))


def norm(waves):
    return np.sqrt(2 * np.mean(waves ** 2, axis=-1))


def score(old, taps):
    """One delayed and one undelayed part of the incoming voltage, without frequency labels."""
    if taps.shape[-1] != POINTS + 1 or old.shape[-1] != POINTS:
        raise ValueError('one extra current sample required for the delay')
    now, delayed = taps[..., 1:], taps[..., :-1]

    def dot(left, right):
        return 2 * np.mean(left * right, axis=-1)

    return projection(dot(old, old), dot(now, now), dot(delayed, delayed),
                      dot(now, delayed), dot(old, now), dot(old, delayed))


class Alternating:
    """No old waveform buffer or incoming ID; only modal coefficients persist."""

    def __init__(self, model, start, batch):
        self.transform = force_map(model) * np.exp(model[0][:, None] * (SLOT - DRIVE))
        self.readout = aperture(model, start)
        self.coast = np.exp(model[0] * SLOT)
        self.state = np.zeros((2, batch, len(model[0])), complex)
        self.port = 0

    def read(self):
        return (self.state[1 - self.port] @ self.readout).real

    def write(self, waves):
        if waves.shape != (self.state.shape[1], POINTS):
            raise ValueError('expected one complete period per block')
        self.state *= self.coast
        self.state[self.port] += waves @ self.transform.T
        self.port = 1 - self.port


def guard(model, start):
    """Audit principal angles on the actual sampled aperture with continuous fixed-rate arrivals."""
    rates = model[0]
    incoming = np.exp(2j * np.pi * TONES[:, None] * GRID)
    force = np.stack((incoming.real, incoming.imag), axis=1)
    state = (force @ force_map(model).T) * np.exp(rates * (SLOT - DRIVE))
    old = (state @ aperture(model, start)).real
    scale = np.sqrt(2 / POINTS)
    left, singular, _ = np.linalg.svd(scale * old.transpose(0, 2, 1), full_matrices=False)
    cross = left.transpose(0, 2, 1)[:, None] @ (scale * force.transpose(0, 2, 1))[None]
    overlap = np.clip(np.linalg.svd(cross, compute_uv=False), 0., 1.)
    initial = release(model) * np.exp(rates[:, None] * (3 * SLOT - DRIVE + start))
    carry = HIGH * np.sqrt(2.) * len(TONES) * abs(initial).sum(axis=0).max() / -np.expm1(rates.real.max() * 2 * SLOT)
    error = ALLOWANCE + carry
    minimum = LOW * singular[:, -1]
    ideal = LOW * np.sqrt(1 - abs(np.cos(2 * np.pi * TONES * TAP)))
    tilt = np.arcsin(np.sqrt(2.) * ALLOWANCE / ideal)
    different = ~np.eye(len(TONES), dtype=bool)
    angle = (np.arccos(overlap[..., 0]) - tilt)[different].min()
    room = angle - np.arccos(LEVEL - ALLOWANCE)
    if room <= 0 or ideal.min() <= 2 * np.sqrt(2.) * ALLOWANCE:
        raise ValueError('no certified off-tone rejection')
    gate = np.ceil((error / np.sin(room) + ALLOWANCE) * 2048) / 2048
    if gate >= 2:
        raise ValueError('gate outside the voltage range')
    worst = np.cos(angle - np.arcsin(error / (gate - ALLOWANCE))) + ALLOWANCE
    if worst > LEVEL:
        raise ValueError('no safe gate')
    deviation = np.arcsin(np.minimum(1., error / minimum))
    same = np.cos(np.minimum(np.pi / 2, np.arccos(overlap[:, :, 1].diagonal()) + tilt + deviation)) - ALLOWANCE
    safe = (same > LEVEL) & (minimum - error - ALLOWANCE > gate)
    return dict(start_ms=start * 1000, floor=minimum.min(), carry=carry, error=error, gate=gate,
                wrong_upper=worst, same_lower=same.min(), guaranteed=int(safe.sum())), safe