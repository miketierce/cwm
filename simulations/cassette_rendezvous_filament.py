"""R332. Matched tensioned beam with reciprocal point loads at both readouts."""

from typing import NamedTuple

import numpy as np

from simulations.cassette_fixed_rom import DENSITY, YOUNG
from simulations.cassette_flight import RATE
from simulations.cassette_rendezvous import SPEED


DIAMETERS = (0., 1., 5., 10., 25., 50., 100.)
FREQUENCIES = (3000., 12000., 24000., 36000.)
DISTANCES = np.array([22., 74.]) * SPEED / RATE


class Filament(NamedTuple):
    diameter_um: float = 0.
    speed: float = SPEED
    damping: float = 0.
    mass_us: tuple = (0., 0.)
    drag: tuple = (0., 0.)

    @property
    def beta(self):
        return self.diameter_um * 1e-6 * np.sqrt(YOUNG / DENSITY) / 4

    @property
    def impedance(self):
        return DENSITY * np.pi * (self.diameter_um * 1e-6 / 2) ** 2 * self.speed


def transit():
    gap = np.diff(DISTANCES)[0]
    for diameter in DIAMETERS:
        line = Filament(diameter)
        for frequency in FREQUENCIES:
            omega = 2 * np.pi * frequency
            root = np.sqrt(line.speed ** 4 + 4 * line.beta ** 2 * omega ** 2)
            wave = omega * np.sqrt(2. / (line.speed ** 2 + root))
            phase = omega / wave
            group = (line.speed ** 2 + 2 * line.beta ** 2 * wave ** 2) / phase
            yield dict(diameter_um=diameter, hz=frequency, beta=line.beta, impedance=line.impedance,
                       stress_mpa=DENSITY * line.speed ** 2 * 1e-6, mass_ng=2 * line.impedance * 1e6,
                       phase_us=gap / phase * 1e6, group_us=gap / group * 1e6,
                       short_us=gap * (1 / line.speed - 1 / group) * 1e6)


def green(line, rates, distance):
    rates = np.asarray(rates, dtype=complex)
    if line.speed <= 0 or line.damping < 0 or line.diameter_um < 0 or np.any(rates.real <= 0.):
        raise ValueError('expected passive parameters and a positive Laplace contour')
    distance = abs(distance)
    product = rates * (rates + 2 * line.damping)
    if not line.beta:
        root = np.sqrt(product)
        return rates / root * np.exp(-distance * root / line.speed)
    discriminant = np.sqrt(line.speed ** 4 - 4 * line.beta ** 2 * product)
    slow = np.sqrt(2 * product / (line.speed ** 2 + discriminant))
    fast = np.sqrt((line.speed ** 2 + discriminant) / (2 * line.beta ** 2))
    return line.speed * rates * (np.exp(-slow * distance) / slow - np.exp(-fast * distance) / fast) / discriminant


def transfer(line, rates, distances=DISTANCES):
    rates = np.asarray(rates, dtype=complex)
    masses, drag = np.asarray(line.mass_us), np.asarray(line.drag)
    if (masses < 0.).any() or (drag < 0.).any() or not 0. < distances[0] < distances[1]:
        raise ValueError('invalid pickup parameters')
    near, far = (green(line, rates, distance) for distance in distances)
    own = green(line, rates, 0.)
    mutual = green(line, rates, distances[1] - distances[0])
    first, second = (rates * duration * 1e-6 + loss for duration, loss in zip(masses, drag))
    left, right = 1 + own * first, 1 + own * second
    determinant = left * right - mutual ** 2 * first * second
    return np.stack(((right * near - mutual * second * far) / determinant,
                     (left * far - mutual * first * near) / determinant))


class Ports(NamedTuple):
    line: Filament
    pickup_us: float = 1.
    pickup_drag: float = .02
    opposed: bool = True


class Pinned(NamedTuple):
    line: Filament
    compliance_us: float = 0.
    end_drag: float = 0.


def end_response(line, rates, position):
    product = rates * (rates + 2 * line.damping)
    if not line.beta:
        root = np.sqrt(product)
        return np.exp(-position * root / line.speed), root / rates
    discriminant = np.sqrt(line.speed ** 4 - 4 * line.beta ** 2 * product)
    slow = np.sqrt(2 * product / (line.speed ** 2 + discriminant))
    fast = np.sqrt((line.speed ** 2 + discriminant) / (2 * line.beta ** 2))
    profile = (fast ** 2 * np.exp(-slow * position) - slow ** 2 * np.exp(-fast * position)) / (fast ** 2 - slow ** 2)
    ratio = slow * fast * (line.speed ** 2 + line.beta ** 2 * slow * fast) / (line.speed * rates * (slow + fast))
    return profile, ratio


def half_line(ports, rates, distances=DISTANCES):
    rates = np.asarray(rates, dtype=complex)
    line = ports.line
    near, far = distances
    if not 0. < near < far or min(line.mass_us) < 0. or min(line.drag) < 0.:
        raise ValueError('invalid half-line geometry')
    own = green(line, rates, 0.)
    pickup = own - green(line, rates, far - near)
    source = own - green(line, rates, far + near)
    mutual = green(line, rates, near) - green(line, rates, far)
    if ports.compliance_us < 0. or ports.end_drag < 0.:
        raise ValueError('active termination')
    if ports.compliance_us:
        left, ratio = end_response(line, rates, (far - near) / 2)
        right, _ = end_response(line, rates, (far + near) / 2)
        boundary = 2. / (ratio + ports.end_drag + 1. / (rates * ports.compliance_us * 1e-6))
        pickup += boundary * left ** 2
        source += boundary * right ** 2
        mutual += boundary * left * right
    first, second = (rates * value * 1e-6 + loss for value, loss in zip(line.mass_us, line.drag))
    area = source * pickup - mutual ** 2
    scale = 1 + first * pickup + second * source + area * first * second
    result = np.empty(rates.shape + (2, 2), complex)
    result[..., 0, 0] = (pickup + area * second) / scale
    result[..., 1, 1] = (source + area * first) / scale
    result[..., 0, 1] = result[..., 1, 0] = mutual / scale
    return result


def mobility(ports, rates, distances=DISTANCES):
    rates = np.asarray(rates, dtype=complex)
    line = ports.line
    masses = np.array([ports.pickup_us, *line.mass_us])
    damping = np.array([ports.pickup_drag, *line.drag])
    if (masses < 0.).any() or (damping < 0.).any() or not 0. < distances[0] < distances[1]:
        raise ValueError('invalid three-port loading')
    near, far = distances
    between = far + near if ports.opposed else far - near
    free = np.empty(rates.shape + (3, 3), complex)
    diagonal = np.arange(3)
    free[..., diagonal, diagonal] = green(line, rates, 0.)[..., None]
    for row, column, distance in ((0, 1, near), (0, 2, far), (1, 2, between)):
        free[..., row, column] = free[..., column, row] = green(line, rates, distance)
    load = rates[..., None] * (masses * 1e-6) + damping
    return np.linalg.solve(np.eye(3) + free * load[..., None, :], free)


def arrivals(ports, rates, distances=DISTANCES):
    if isinstance(ports, Filament):
        return transfer(ports, rates, distances)
    if isinstance(ports, Pinned):
        output = half_line(ports, rates, distances)[..., 0, 1]
        return np.stack((output, np.zeros_like(output)))
    response = mobility(ports, rates, distances)
    return np.moveaxis(response[..., 0, 1:], -1, 0)