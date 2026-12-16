"""R255. Signed instantaneous fields with threefold orbit cancellation."""

from math import comb

import numpy as np


SECTOR = 32
SITES = SECTOR * 3
MODES = np.array([order for order in range(1, SITES // 2) if order % 3])
ANGLES = np.arange(SITES) * (2 * np.pi / SITES)


def ring(angles=ANGLES):
    phase = np.outer(angles, MODES)
    return np.stack((np.cos(phase), np.sin(phase)), axis=-1).reshape(SITES, -1) / np.sqrt(SITES / 2)


def wired():
    directions = np.array([[1., 0.], [-.5, np.sqrt(3.) / 2], [-.5, -np.sqrt(3.) / 2]])
    return np.kron(directions, np.eye(SECTOR)) * np.sqrt(2 / 3)


def complete_triplets(readout, missing):
    if readout.shape[0] != SITES or missing.shape != (SITES,) or missing.dtype != bool:
        raise ValueError('expected 96 signed readings and a boolean mask')
    if (missing.reshape(3, SECTOR).sum(axis=0) > 1).any():
        raise ValueError('ambiguous triplet')
    result = readout.copy()
    result[missing] = 0.
    sums = result.reshape(3, SECTOR, *result.shape[1:]).sum(axis=0)
    result[missing] = -sums[np.flatnonzero(missing) % SECTOR]
    return result


def possible_masks(lost):
    return comb(SECTOR, lost) * 3 ** lost if 0 <= lost <= SECTOR else 0


def violations(weight):
    moved = ANGLES + .217
    displaced = moved.copy()
    displaced[0] += 1e-3
    signals = ring(moved) @ weight.T
    missing = np.arange(SITES) < SECTOR
    forbidden = np.cos(3 * moved)[:, None] / np.sqrt(SITES / 2)
    for name, values in (('rotated', signals), ('shifted', ring(displaced) @ weight.T),
                         ('order3', signals + forbidden), ('squared', signals ** 2)):
        syndrome = values.reshape(3, SECTOR, -1).sum(axis=0)
        visible = values.copy()
        visible[missing] = np.nan
        error = complete_triplets(visible, missing) - values
        yield dict(kind=name, null_peak=float(abs(syndrome).max()), missing_peak=float(abs(error).max()))