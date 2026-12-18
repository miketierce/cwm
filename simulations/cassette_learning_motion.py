"""R437. Continuous loaded-plate dynamics in bare (2,1) angular-time units."""

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm

from simulations.cassette_learning import PHASE
from simulations.cassette_learning_pack import SLIDE, modes


RATIO = SLIDE.carrier()


@dataclass(frozen=True)
class Frame:
    carry: np.ndarray
    excitation: np.ndarray
    idle: np.ndarray
    sensor: np.ndarray
    stationary: np.ndarray

    @property
    def cold(self):
        return self.sensor @ self.excitation


def matrices(positions, order, offsets=0., masses=1., strength=.30):
    orders = modes(order)
    count = orders.shape[1]
    bare = SLIDE.frequency(*orders) / SLIDE.frequency(2, 1)
    frequencies = (1 + np.broadcast_to(offsets, (4,))[:, None]) * bare
    patch = SLIDE.overlap(orders, .25, SLIDE.patch)
    ports = np.kron(np.eye(4), patch)
    loads = np.broadcast_to(masses, (4,)) * SLIDE.mass / SLIDE.modal_mass
    mass = np.eye(4 * count) + (ports.T * loads) @ ports
    bridges = np.zeros((3, 4 * count))
    for index, point in enumerate(positions):
        bridges[index, index * count:(index + 1) * count] = SLIDE.overlap(orders, point, .001)
        bridges[index, -count:] = -SLIDE.overlap(orders, .25, .001)
    stiffness = np.diag(frequencies.ravel() ** 2) + (bridges.T * strength) @ bridges / SLIDE.quality
    damping = (np.diag(frequencies.ravel()) + .012 * bridges.T @ bridges) / SLIDE.quality
    return mass, damping, stiffness, ports


def frame(positions, order, **options):
    mass, damping, stiffness, ports = matrices(positions, order, **options)
    dynamic = stiffness - RATIO ** 2 * mass + 1j * RATIO * damping
    field = np.linalg.solve(dynamic, ports[:3].T) / SLIDE.quality
    steady = np.vstack((field, 1j * RATIO * field)) * np.exp(1j * PHASE)
    size = len(mass)
    generator = np.zeros((2 * size, 2 * size))
    generator[:size, size:] = np.eye(size)
    generator[size:] = np.linalg.solve(mass, -np.hstack((stiffness, damping)))
    three = expm(generator * (6 * np.pi / RATIO))
    gap = np.linalg.matrix_power(three, 3)
    active = np.linalg.matrix_power(three, 31)
    wait = np.linalg.matrix_power(three, 95)
    increment = steady.real - active @ steady.real
    drive = np.column_stack(((active @ gap) @ increment[:, :2], increment[:, 2]))
    sensor = np.r_[ports[-1], np.zeros(size)]
    return Frame(active @ gap @ active, drive, wait, sensor, ports[-1] @ field)


def sequence(operator, values, mode, noise):
    """Combine exact interval maps; the two old columns already include coast and second drive."""
    carry = operator.idle @ operator.carry
    update = operator.idle @ operator.excitation
    prior_output = operator.sensor @ operator.carry
    taps = operator.cold
    state = np.zeros(len(carry))
    previous = False
    records = np.empty((len(values), 4))
    for index, (first, other, new) in enumerate(values):
        signed = -new if previous else new
        inputs = np.array([first, other, signed])
        result = prior_output @ state + taps @ inputs + noise[index]
        records[index] = result, signed, taps[2] * signed + noise[index], prior_output @ state
        previous = abs(result) < .0312 if mode[index] else result >= 0.
        state = carry @ state + update @ inputs
    return records