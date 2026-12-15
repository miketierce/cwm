"""R177. One forced junction with disjoint local velocity pickups."""

import numpy as np

from simulations.cassette_chord import electrical_modes
from simulations.cassette_delay_compare import average
from simulations.cassette_fixed_rom import DRIVE, REFERENCE_Q, SLOT, TONES, drawings
from simulations.cassette_joint_rom import OMEGA, SPRING, junction


def hub(patches, **conditions):
    """Return common poles and each site's response, referred to unit force per leaf."""
    leaves = np.concatenate(patches).astype(int)
    ids, counts = np.unique(leaves, return_counts=True)
    if not len(ids) or ids[0] < 0 or ids[-1] >= len(TONES):
        raise ValueError('invalid tile frequencies')
    sides = drawings()[ids]
    width = len(ids)
    padded = np.resize(sides, max(width, 3))
    mass, damping, elastic = junction(padded[None], spring=0., quality=300., **conditions)
    mass, damping = mass[0, :width], damping[0, :width]
    common = np.sqrt(counts / len(leaves))
    stiffness = elastic[0, :width, :width] + (SPRING / REFERENCE_Q) * (np.eye(width) - np.outer(common, common))
    matrix = np.zeros((2 * width, 2 * width))
    matrix[:width, width:] = np.eye(width)
    matrix[width:, :width] = -stiffness / mass[:, None]
    matrix[width:, width:] = -np.diag(damping / mass)
    poles, basis = np.linalg.eig(matrix)
    if (poles.real >= 0).any() or np.linalg.cond(basis) > 1e8:
        raise ValueError('unresolved shared hub')
    force = np.r_[np.zeros(width), np.sqrt(counts) / (REFERENCE_Q * mass)]
    residues = basis[width:] * np.linalg.solve(basis, force) / np.sqrt(counts)[:, None]
    response = 1 / (2j * np.pi * TONES / OMEGA - poles[:, None])
    return ids, len(leaves), OMEGA * poles, residues, response


def patch_model(tile, patch, gain=1.):
    """Read one physical mean, including division of the single hub force over all leaves."""
    ids, count, rates, residues, response = tile
    members = np.searchsorted(ids, patch)
    if not len(members) or (members >= len(ids)).any() or not np.array_equal(ids[members], patch):
        raise ValueError('no such pickup on this tile')
    weights = (gain / count) * residues[members].mean(axis=0)
    field = weights[:, None] * response
    return rates, field.sum(axis=0), -field


def circuit():
    """One closeable electrical branch per tone, two poles per branch."""
    rates, _, free = electrical_modes(TONES)
    readout = np.repeat(np.eye(len(TONES)), 2, axis=1)
    return np.arange(len(TONES)), 1, rates, readout, -free


def singletons(tile):
    """Unit cosines from rest, one row per possible input, before pickup gain."""
    _, count, rates, residues, response = tile
    angular = 2j * np.pi * TONES[:, None]
    transient = average(rates + angular) + average(rates - angular)
    return ((response.T * (1 - transient)) @ residues.T).real / count


def spatial_trace(tile, time, slots, waves, enabled=None):
    """Solve the common modal history once, returning unamplified work by site type."""
    ids, count, rates, residues, response = tile
    if waves.shape != (len(slots), len(time)) or (np.diff(slots) <= 0).any():
        raise ValueError('one complete voltage aperture per increasing slot required')
    if enabled is not None and (enabled.shape != (len(slots), len(ids)) or count != 1 or len(ids) != len(TONES)):
        raise ValueError('only individual electrical branches may be switched')
    angular = 2j * np.pi * TONES[:, None]
    interpolate = 2 * np.exp(-angular * time) / len(time)
    plus, minus = average(rates + angular), average(rates - angular)
    release = -np.expm1(rates * DRIVE) * np.exp(rates * (SLOT - DRIVE))
    coast = np.exp(rates * SLOT)
    state = np.zeros(len(rates), complex)
    readings = np.empty((len(slots), len(ids)))
    for start in range(0, len(slots), 256):
        block = slice(start, start + 256)
        drive = waves[block] @ interpolate.T
        free = drive @ response.T
        steady = abs(drive) ** 2 @ response.T
        terminal = drive @ plus + drive.conj() @ minus
        if enabled is not None:
            active = np.repeat(enabled[block], 2, axis=1)
            free *= active
            steady *= active
            terminal *= active
        for offset, excitation in enumerate(free):
            tick = start + offset
            if tick:
                skipped = slots[tick] - slots[tick - 1] - 1
                if skipped:
                    state *= coast ** skipped
            steady[offset] += (state - excitation) * terminal[offset]
            state = coast * state + release * excitation
        readings[block] = (steady @ residues.T).real / count
    return readings