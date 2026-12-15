"""R133. Displacement and velocity at the same physical junction and time."""

import numpy as np

from simulations.cassette_crossing import DWELL, RISING, WINDOW, components, evaluate
from simulations.cassette_fixed_rom import ALLOWANCE, TONES
from simulations.cassette_joint_rom import OMEGA


def displacement(velocity):
    """Negative scaled displacement, including the free solution fixing the initial state."""
    poles, steady, free = velocity
    return poles, -OMEGA * steady / (2j * np.pi * TONES), -OMEGA * free / poles


def plane(parts, buses, signs, **conditions):
    velocity = components(parts, buses, signs, WINDOW, **conditions)
    return displacement(velocity), velocity


def observe(terms, offsets, drives=RISING):
    """Axes: coordinate, bus, symbol, time. Only the sum at the pickup is observable."""
    return np.stack([evaluate(item, offsets, WINDOW) * drives[:, None, None] for item in terms])


def aperture(terms):
    """Centered boxcar means of both coordinates; do not square before averaging."""
    result = []
    for poles, steady, free in terms:
        half = poles * DWELL / 2
        result.append((poles, steady * np.sinc(TONES * DWELL), free * (np.sinh(half) / half)))
    return tuple(result)


def read(field, ids, gain, phase, transfer):
    return (field[:, np.arange(3), ids] * (gain * np.exp(1j * phase) * transfer)[None, :, None]).real.sum(axis=1)


def direction(state, error=ALLOWANCE):
    """+1 approaching equilibrium, -1 departing, 0 unresolved."""
    position, velocity = state
    resolved = np.all(np.abs(state) > error, axis=0)
    return np.where(resolved, np.sign(position * velocity), 0).astype(int)


def full_state(field):
    """Sum three forces at the junction before computing any norm or threshold."""
    return (field[:, 0, :, None, None] + field[:, 1, None, :, None] + field[:, 2, None, None, :]).reshape(2, -1)