"""R256. Mirror-orbit identities for signed fields of a simply supported rectangle."""

import numpy as np

from simulations.cassette_fixed_rom import DENSITY, POISSON, THICKNESS, YOUNG
from simulations.chladni_plates import plate_eigenfrequency, plate_mode_shape


SIDE = np.array([.042, .090])
GRID = (6, 14)
SEED = 20261232
TIMES = np.arange(1024) * 1e-5
RIGIDITY = YOUNG * THICKNESS ** 3 / (12 * (1 - POISSON ** 2))
ALL = [(horizontal, vertical) for horizontal in range(1, GRID[0] + 1) for vertical in range(1, GRID[1] + 1)]
ACTIVE = [indices for indices in ALL if not all(order % 2 for order in indices)]
PILOT = (1, 1)
CENTER = SIDE[None] / 2


def orbit(points):
    return np.stack([np.where(reflected, SIDE - points, points) for reflected in
                     ((False, False), (True, False), (False, True), (True, True))])


def sites():
    first = np.indices((GRID[0] // 2, GRID[1] // 2)).reshape(2, -1).T + 1
    return orbit(first * SIDE / (np.array(GRID) + 1))


def modes(points, orders):
    return np.stack([plate_mode_shape(horizontal, vertical, points[..., 0], points[..., 1], *SIDE)
                     for horizontal, vertical in orders], axis=-1)


def frequencies(orders):
    return np.array([plate_eigenfrequency(horizontal, vertical, *SIDE, RIGIDITY, DENSITY * THICKNESS)
                     for horizontal, vertical in orders])


def layout(pilot):
    orders = ACTIVE + ([PILOT] if pilot else [])
    points = sites().reshape(-1, 2)
    return modes(np.vstack((points, CENTER)) if pilot else points, orders)


def footprint(points, orders, widths):
    ratios = np.asarray(orders) / (2 * SIDE)
    factors = np.sinc(np.asarray(widths)[:, None, None] * ratios).prod(axis=2)
    return modes(points, orders) * factors


def pickup(center_mm, spatial, offset=(0., 0.)):
    outside = np.sqrt((85 * 1.5 ** 2 - center_mm ** 2) / 84)
    widths = np.r_[np.full(84, outside), center_mm] * 1e-3
    points = np.vstack((sites().reshape(-1, 2), CENTER + np.array(offset)))
    clearance = abs(points[:84] - points[-1]).max(axis=1)
    if not np.isfinite(outside) or outside >= 6 or np.any(clearance < (widths[:-1] + widths[-1]) / 2):
        raise ValueError('overlapping pickups')
    response = footprint(points, ACTIVE + [PILOT], widths)
    if spatial:
        response *= widths[:, None] / .0015
    return response, widths


def complete(observed, missing, center=None):
    if observed.shape[:2] != (4, 21) or missing not in range(4):
        raise ValueError('expected four quadrants with one known loss')
    completed = observed.copy()
    completed[missing] = 0.
    value = -completed.sum(axis=0)
    if center is not None:
        reference = modes(sites()[0], [PILOT]).reshape((21,) + (1,) * (value.ndim - 1))
        value += 4 * reference * center
    completed[missing] = value
    return completed


def free_field(orders, times, state, drift=0.):
    quality = np.geomspace(136., 635., len(orders))
    frequency = frequencies(orders) * (1 + drift)
    phase = np.outer(2 * np.pi * frequency, times)
    decay = np.exp(-phase / (2 * quality[:, None]))
    oscillation = phase * np.sqrt(1. - .25 / quality[:, None] ** 2)
    return decay * (state[:, :1] * np.cos(oscillation) + state[:, 1:] * np.sin(oscillation))


def transients():
    orders = ACTIVE + [PILOT, (1, 3)]
    state = np.random.default_rng(SEED).standard_normal((len(orders), 2))
    state[-1] = (.1, 0.)
    points = sites()
    basis = modes(points, orders)
    reference = modes(CENTER, orders)
    for name in ('dark', 'pilot', 'drift', 'skew', 'extra', 'squared'):
        enabled = len(ACTIVE) + int(name != 'dark') + int(name == 'extra')
        amplitudes = free_field(orders, TIMES, state, .005 if name == 'drift' else 0.)[:enabled]
        field = basis[..., :enabled] @ amplitudes
        central = reference[:, :enabled] @ amplitudes
        visible = field.copy()
        visible[0] = np.nan
        if name == 'skew':
            visible[1] = basis[1, :, :enabled] @ free_field(orders, TIMES + 1e-6, state)[:enabled]
        if name == 'squared':
            field, visible, central = field ** 2, visible ** 2, central ** 2
        result = complete(visible, 0, None if name == 'dark' else central)
        delta = result[0] - field[0]
        yield dict(case=name, samples=len(TIMES), center=float(abs(central).max()), peak=float(abs(delta).max()),
                   relative=float(np.linalg.norm(delta) / np.linalg.norm(field[0])))