"""R124. Oppositely oriented symbol matches at a single scalar pickup."""

import numpy as np

from simulations.cassette_fixed_rom import DRIVE, REFERENCE_Q, SLOT, TONES, drawings
from simulations.cassette_joint_rom import APERTURE, OMEGA, REFERENCE_HZ, junction


SQUARE_WINDOW = 5e-6
SQUARE_THRESHOLD = np.sqrt(5.5 / 50)
PREFIX_DRIVE = np.sqrt(3.)
SPACING = 8e-6
TAP_THRESHOLD = np.sqrt(5.5) / 5
SHARED_BUSES = (0, 1, 2, 1, 2)
SHARED_SIGNS = (1, 1, 1, -1, -1)
DRIVES = np.array([1j * PREFIX_DRIVE, 1, 1])


def ideal(positive, negative):
    """Equal and opposite registrations of a shared symbol cancel, including a common prefix."""
    symbols = np.arange(len(TONES))
    return ((np.asarray(positive)[:, None] == symbols).astype(int)
            - (np.asarray(negative)[:, None] == symbols))


def aperture(scores, triples):
    return scores[np.arange(3), triples].sum(axis=1)


def modes(parts, buses, signs, **conditions):
    """Resolve the same passive junction in coordinates pointing toward the collector."""
    disconnect = conditions.pop('disconnect_negative', False)
    mass, damping, stiffness = junction(np.atleast_2d(parts), **conditions)
    width = mass.shape[1]
    buses, signs = np.asarray(buses), np.asarray(signs)
    if (buses.shape != (width,) or signs.shape != (width,) or not np.isin(signs, [-1, 1]).all()
            or not np.isin(buses, [0, 1, 2]).all()):
        raise ValueError('one bus and one mechanical orientation per plate required')
    generator = np.zeros((len(mass), 2 * width, 2 * width))
    generator[:, :width, width:] = np.eye(width)
    generator[:, width:, :width] = -stiffness / mass[:, :, None]
    generator[:, width:, width:] = -np.eye(width) * (damping / mass)[:, :, None]
    poles, basis = np.linalg.eig(generator)
    if np.any(poles.real >= 0) or np.any(np.linalg.cond(basis) > 1e8):
        raise ValueError('junction has unstable or unresolved poles')
    orientation = np.maximum(signs, 0) if disconnect else signs
    ports = orientation[:, None] * np.eye(3)[buses]
    force = ports / (mass[:, :, None] * REFERENCE_Q)
    pickup = basis[:, width:].mean(axis=1)
    return poles, pickup[:, :, None] * (np.linalg.inv(basis)[:, :, width:] @ force)


def mean_read(parts, buses, signs, **conditions):
    poles, residues = modes(parts, buses, signs, **conditions)
    half = OMEGA * APERTURE / 2
    center = OMEGA * DRIVE - half
    tone = TONES / REFERENCE_HZ
    mean = np.exp(poles * center) * np.sinh(poles * half) / (poles * half)
    positive = 1 / (1j * tone - poles[..., None])
    negative = 1 / (-1j * tone - poles[..., None])
    kernel = positive * (np.sinc(tone * half / np.pi) - mean[..., None] * np.exp(-1j * tone * center))
    field = residues.swapaxes(1, 2) @ kernel
    release = abs(1 - np.exp(poles * (OMEGA * DRIVE))) * (abs(positive) + abs(negative)).max(axis=2) / 2
    carry = np.exp(poles.real * OMEGA * (SLOT - DRIVE)) / -np.expm1(poles.real * OMEGA * SLOT)
    residual = 1.1 * (abs(mean) * carry * release * abs(residues).sum(axis=2)).sum(axis=1)
    return field, residual


def opposed(pairs, **conditions):
    """Compile two triples of symbol IDs into six fixed, equally driven plates."""
    if pairs.ndim != 3 or pairs.shape[1:] != (2, 3):
        raise ValueError('expected a batch of two-key drawings')
    parts = drawings()[pairs].reshape(len(pairs), 6)
    return mean_read(parts, [0, 1, 2] * 2, [1, 1, 1, -1, -1, -1], **conditions)


def waveforms(parts, buses, signs, window, order=24, **conditions):
    """From-rest complex responses at quadrature nodes, before any square or absolute value."""
    poles, residues = modes(parts, buses, signs, **conditions)
    if len(poles) != 1 or not 0 < window <= DRIVE:
        raise ValueError('one junction and one driven aperture required')
    nodes, weights = np.polynomial.legendre.leggauss(order)
    times = nodes * window / 2
    center = DRIVE - window / 2
    angular = 2 * np.pi * TONES
    forced = np.exp(1j * times[:, None] * angular)
    transient = np.exp((center + times[:, None]) * OMEGA * poles[0])
    kernel = (forced[:, None, :] - transient[:, :, None] * np.exp(-1j * angular * center))
    kernel /= 1j * angular / OMEGA - poles[0, :, None]
    return (residues[0].T @ kernel).transpose(1, 2, 0), weights / 2


def quadratic(waves, weights, drives):
    """Exhaustive RMS and absolute mean for three tone buses at a single physical port."""
    physical = (waves * np.asarray(drives)[:, None, None]).real
    means = physical @ weights
    average = means[0, :, None, None] + means[1, :, None] + means[2]
    left, middle, right = physical * np.sqrt(weights)
    power = (left ** 2).sum(axis=1)[:, None, None] + (middle ** 2).sum(axis=1)[:, None] + (right ** 2).sum(axis=1)
    power += 2 * ((left @ middle.T)[:, :, None] + (left @ right.T)[:, None, :] + middle @ right.T)
    return np.sqrt(np.maximum(power.ravel(), 0.)), abs(average.ravel())


def timed_reads(parts, **conditions):
    """Two real aperture means from one uninterrupted drive and one motion history."""
    poles, residues = modes(parts, SHARED_BUSES, SHARED_SIGNS, **conditions)
    angular = 2 * np.pi * TONES
    center = DRIVE - (APERTURE + SPACING) / 2
    offsets = np.array([-.5, .5]) * SPACING
    half = OMEGA * APERTURE / 2
    forced = np.sinc(APERTURE * TONES) * np.exp(1j * offsets[:, None] * angular)
    decay = np.exp((center + offsets[:, None]) * OMEGA * poles[0])
    transient = decay * np.sinh(half * poles[0]) / (half * poles[0])
    kernel = forced[:, None, :] - transient[:, :, None] * np.exp(-1j * angular * center)
    kernel /= 1j * angular / OMEGA - poles[0, :, None]
    return (residues[0].T @ kernel).transpose(1, 2, 0), np.full(2, .5)


def prior_reads(parts, ids):
    """Two samples contributed by an actual unit-gain command in the preceding slot."""
    poles, residues = modes(parts, SHARED_BUSES, SHARED_SIGNS)
    center = DRIVE - (APERTURE + SPACING) / 2
    angular = 2 * np.pi * TONES[ids]
    drive = DRIVES * np.exp(-1j * angular * center)
    release = (1 - np.exp(poles[0] * OMEGA * DRIVE))[:, None] / (1j * angular / OMEGA - poles[0, :, None])
    elapsed = SLOT - DRIVE + center + np.array([-.5, .5]) * SPACING
    half = OMEGA * APERTURE / 2
    motion = np.exp(elapsed[:, None] * OMEGA * poles[0]) * np.sinh(poles[0] * half) / (poles[0] * half)
    return (motion @ (residues[0] * release) @ drive).real