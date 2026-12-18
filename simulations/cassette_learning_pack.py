"""R426-R427. Thin plate receptance reduced at finite patches, not free weights."""

from dataclasses import dataclass

import numpy as np
from scipy.linalg import block_diag
from scipy.optimize import brentq

from simulations.chladni_plates import plate_eigenfrequency


@dataclass(frozen=True)
class Plate:
    length: float = .075
    width: float = .025
    thickness: float = .001
    modulus: float = 70e9
    density: float = 2500.
    poisson: float = .23
    quality: float = 270.
    mass: float = .00015
    patch: float = .010

    @property
    def modal_mass(self):
        return self.density * self.length * self.width * self.thickness / 4

    def frequency(self, horizontal, vertical):
        rigidity = self.modulus * self.thickness ** 3 / (12 * (1 - self.poisson ** 2))
        return plate_eigenfrequency(horizontal, vertical, self.length, self.width, rigidity,
                                    self.density * self.thickness)

    def overlap(self, orders, center, width):
        if min(center, 1 - center) * self.length < width / 2 or width > self.width:
            raise ValueError('patch outside plate')
        horizontal, vertical = orders
        return (np.sin(np.pi * horizontal * center) * np.sin(np.pi * vertical / 2)
                * np.sinc(horizontal * width / (2 * self.length)) * np.sinc(vertical * width / (2 * self.width)))

    def carrier(self):
        orders = modes(24)
        free = self.frequency(*orders) / self.frequency(2, 1)
        weight = self.overlap(orders, .25, self.patch) ** 2 * self.mass / self.modal_mass
        if not self.mass:
            return 1.

        def equation(ratio):
            return 1 - ratio ** 2 * np.sum(weight / (free ** 2 - ratio ** 2))

        return brentq(equation, np.max(free[free < 1. - 1e-10]) + 1e-8, 1. - 1e-8)


SLIDE = Plate()
SILICA = Plate(.025, .025, .001, 72e9, 2200., .17)


def modes(order):
    if order == 1:
        return np.array([[2], [1]])
    indices = np.arange(1, order + 1)
    return np.array(np.meshgrid(indices, indices)).reshape(2, -1)


def string(angle):
    """End force per end displacement for a tensioned segment with a complex wave number."""
    return (angle / np.sin(angle)) * np.array([[np.cos(angle), -1.], [-1., np.cos(angle)]])


def response(plate, count, order, ratio, layout='aligned', network='chain', positions=None,
             strength=.30, loss=.012, offsets=0., masses=1., drag=1., direct=False):
    """Solve K-w^2 M+iwC in patch or full modal coordinates at w/bare21 = ratio."""
    orders = modes(order)
    bare = plate.frequency(*orders) / plate.frequency(2, 1)
    frequencies = np.broadcast_to(1. + np.asarray(offsets), (count,))[:, None] * bare
    pole = frequencies ** 2 - ratio ** 2 + 1j * frequencies * ratio * np.broadcast_to(drag, (count,))[:, None] / plate.quality
    masses = np.broadcast_to(masses, (count,)) * plate.mass / plate.modal_mass
    if positions is None:
        positions = np.full(count - 1, .34)
    positions = np.r_[positions, .25 if network == 'hub' else .34]
    if positions.size != count or layout not in ('aligned', 'ends', 'faces', 'both'):
        raise ValueError('invalid contact layout')
    blocks = []
    for index, contact in enumerate(positions):
        flipped = index % 2 == 1
        center = .75 if flipped and layout in ('ends', 'both') else .25
        sign = -1 if flipped and layout in ('faces', 'both') else 1
        blocks.append(np.stack((sign * plate.overlap(orders, center, plate.patch),
                                plate.overlap(orders, contact, .001), plate.overlap(orders, .66, .001))))
    impedance = np.zeros((3 * count, 3 * count), complex)
    ports = np.arange(count) * 3
    impedance[ports, ports] = -ratio ** 2 * masses
    links = np.broadcast_to(strength, (count - 1,)) + 1j * ratio * np.broadcast_to(loss, (count - 1,))
    for index, spring in enumerate(links / plate.quality):
        other = count - 1 if network == 'hub' else index + 1
        pairs = [(1, 2)] if network == 'opposed' else [(1, 1)]
        if network == 'twin':
            pairs.append((2, 2))
        for source, target in pairs:
            ends = [3 * index + source, 3 * other + target]
            block = np.array([[1., -1.], [-1., 1.]])
            if network == 'guide':
                block = string(np.pi * ratio / 2 - .08j)
                spring = spring.real
            impedance[np.ix_(ends, ends)] += spring * block
    if direct:
        incidence = block_diag(*blocks)
        operator = np.diag(pole.ravel()) + incidence.T @ impedance @ incidence
        return incidence[ports] @ np.linalg.solve(operator, incidence[ports].T) / plate.quality
    green = block_diag(*[(block / diagonal) @ block.T for block, diagonal in zip(blocks, pole)])
    coupled = np.linalg.solve(np.eye(3 * count) + green @ impedance, green[:, ports])
    return coupled[ports] / plate.quality