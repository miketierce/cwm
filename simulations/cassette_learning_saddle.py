"""R441. Passive, reciprocal finite-area bending ports with one moving joint."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from simulations.cassette_learning_pack import SLIDE, modes


NOMINAL = np.zeros((5, 14))
BASE = SLIDE.frequency(2, 1)
MILLIGRAM = 1e-6 / SLIDE.modal_mass
COMMON = np.array([40e-6, .0015, .0005, .001, .015, .05, .02, .02, .01, .02])
LOCAL = np.array([45e-6, .0015, .001, .002, .02, .08, .02, .03, .01, .03])


@lru_cache(maxsize=8)
def basis(order):
    indices = modes(order)
    bare = SLIDE.frequency(*indices) / BASE
    return indices, bare


@dataclass(frozen=True)
class Config:
    strain: bool = True
    loading: bool = True
    series: bool = True
    saddle_mg: float = 5.
    shunt: bool = True
    completion: bool = True


def properties(draw, broad):
    if np.shape(draw) != (5, 14):
        raise ValueError('four regions plus one shared draw required')
    scales = np.ones(len(COMMON))
    if broad:
        scales[:] = 4
        scales[0] = 30
    offsets = (draw[:4, :10] * LOCAL + draw[4, :10] * COMMON) * scales
    shared = np.maximum(.1, 1 + draw[4, 10:] * [.05, .03, .05, .10] * scales[-1])
    return offsets, np.maximum(.1, 1 + offsets), shared


def assembly(points, ratio, order, config=Config(), draw=NOMINAL, broad=False, trim_mg=0.):
    if ratio <= 0 or config.saddle_mg < 0 or trim_mg < 0:
        raise ValueError('nonphysical frequency or mass')
    indices, bare = basis(order)
    errors, factors, shared = properties(draw, broad)
    frequency = factors[:, 0, None] * bare
    pole = frequency ** 2 - ratio ** 2 + 1j * ratio * frequency * factors[:, 9, None] / SLIDE.quality
    patch = np.array([SLIDE.overlap(indices, .25 + shift, SLIDE.patch) for shift in errors[:, 2]])
    port = patch * bare if config.strain else patch
    contacts = np.array([SLIDE.overlap(indices, point, .001) for point in np.r_[points, .25] + errors[:, 3]])
    patch_mass = SLIDE.mass / SLIDE.modal_mass * factors[:, 1]
    patch_mass[-1] += trim_mg * MILLIGRAM
    displacement_load = -ratio ** 2 * patch_mass.astype(complex)
    curvature_load = np.zeros(4, complex)
    conversion = np.ones(4, complex)
    if config.loading:
        displacement_load += 1j * ratio * .03 / SLIDE.quality
        capacitance = factors[:, 7]
        pole_rc = 2j * np.pi * BASE * ratio * 4.1e-9 * capacitance * np.array([220., 220., 220., 1e6])
        terminated = pole_rc / (1 + pole_rc)
        curvature_load = .010 * (1 + .03j) * factors[:, 6] + .002 * terminated / capacitance
        conversion[:3] = 1 / (1 + pole_rc[:3])
        conversion[-1] = terminated[-1] * factors[-1, 8] / capacitance[-1]
    links = (.30 * factors[:, 4] + 1j * ratio * .012 * factors[:, 5]) / SLIDE.quality
    links[-1] = (10 * shared[1] + .10j * ratio) / SLIDE.quality
    saddle = -ratio ** 2 * MILLIGRAM * config.saddle_mg * shared[0]
    if config.shunt:
        saddle += (.10 * shared[2] + .05j * ratio * shared[3]) / SLIDE.quality
    shape = np.stack((patch, port, contacts), axis=1)
    loads = np.column_stack((displacement_load, curvature_load, np.zeros(4)))
    return pole, shape, loads, links, saddle, conversion, factors[:, 0]


def transfer(points, ratio, order=24, config=Config(), draw=NOMINAL, broad=False, trim_mg=0.):
    pole, shape, loads, links, saddle, conversion, factors = assembly(
        points, ratio, order, config, draw, broad, trim_mg)
    green = (shape / pole[:, None]) @ shape.swapaxes(1, 2)
    if config.strain and config.completion:
        full = SLIDE.length * SLIDE.width / (4 * SLIDE.patch ** 2)
        remainder = full - np.sum(shape[:, 0] ** 2, axis=1)
        green[:, 1, 1] += remainder / factors ** 2
    loaded = np.linalg.solve(np.eye(3) + green * loads[:, None], green)
    compliance = loaded[:, 2, 2]
    series = 1 / links
    if not config.series:
        series[-1] = 0.
    effective = 1 / (series + compliance)
    drive = loaded[:3, 2, 1] * conversion[:3] / SLIDE.quality
    motion = effective[:3] * drive / (saddle + effective.sum())
    return motion * effective[-1] * loaded[-1, 1, 2] * conversion[-1]