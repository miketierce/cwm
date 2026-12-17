"""R355. Two lag pairs share one reflecting end; a loaded, reciprocal three-port."""

from typing import NamedTuple

import numpy as np

from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_causal import PERIODS, STEPS
from simulations.cassette_rendezvous_filament import Ports, end_response, green
from simulations.cassette_stencil import LOADED, TICK, Segment, mobility, transform


class Rail(NamedTuple):
    ports: Ports = Ports(LOADED, opposed=False)
    end: float = 26 * TICK
    near: float = 22 * TICK
    far: float = 74 * TICK
    compliance_us: float = 0.
    end_drag: float = .05

    @property
    def sites(self):
        return self.end + np.array([0., self.near, self.far])


def response(rail, rates):
    rates = np.asarray(rates, complex)
    ports = rail.ports
    line = ports.line
    sites = rail.sites
    masses = np.array([ports.pickup_us, *line.mass_us])
    drags = np.array([ports.pickup_drag, *line.drag])
    if (ports.opposed or not 0. < sites[0] < sites[1] < sites[2] or len(masses) != 3 or len(drags) != 3
            or min(rail.compliance_us, rail.end_drag, masses.min(), drags.min()) < 0.
            or not np.isfinite(np.r_[sites, masses, drags, rail.compliance_us, rail.end_drag]).all()):
        raise ValueError('expected three ordered same-side passive ports')
    matrix = np.empty(rates.shape + (3, 3), complex)
    own = green(line, rates, 0.)
    for index, site in enumerate(sites):
        for other in range(index + 1):
            direct = own if index == other else green(line, rates, site - sites[other])
            value = direct - green(line, rates, site + sites[other])
            matrix[..., index, other] = matrix[..., other, index] = value
    if rail.compliance_us:
        shapes, stiffness = zip(*(end_response(line, rates, site) for site in sites))
        profiles = np.stack(shapes, axis=-1)
        factor = 2. / (stiffness[0] + rail.end_drag + 1. / (rates * rail.compliance_us * 1e-6))
        matrix += factor[..., None, None] * profiles[..., None, :] * profiles[..., :, None]
    load = rates[..., None] * (masses * 1e-6) + drags
    return np.linalg.solve(np.eye(3) + matrix * load[..., None, :], matrix)


def returns(rail, shapes, cutoff=LOWPASS, steps=STEPS, periods=PERIODS):
    def transfer(rates):
        return np.moveaxis(response(rail, rates)[..., 0, 1:], -1, 0)

    yield from transform(transfer, shapes, cutoff, steps, periods)


def pickups(rail, cutoff=LOWPASS, steps=STEPS, periods=PERIODS):
    def transfer(rates):
        return np.moveaxis(response(rail, rates)[..., 1:, 0], -1, 0)

    return next(transform(transfer, ['ordinary'], cutoff, steps, periods))


def enclosed(rail, rates, length):
    sites = rail.sites
    ports = rail.ports
    rates = np.asarray(rates, complex)
    masses = np.array([ports.pickup_us, *ports.line.mass_us])
    damping = np.array([ports.pickup_drag, *ports.line.drag])
    if (ports.opposed or not 0. < sites[0] < sites[1] < sites[2] < length
            or not np.isfinite(length) or min(masses.min(), damping.min()) < 0.):
        raise ValueError('invalid finite three-port')
    bare = ports.line._replace(mass_us=(0., 0.), drag=(0., 0.))
    matrix = np.empty(rates.shape + (3, 3), complex)
    for first, last in ((0, 1), (1, 2), (0, 2)):
        segment = Segment(bare, sites[first], sites[last] - sites[first], length - sites[last],
                          (rail.compliance_us, 0.), (rail.end_drag, 0.))
        block = mobility(segment, rates)
        matrix[..., first, first] = block[..., 0, 0]
        matrix[..., last, last] = block[..., 1, 1]
        matrix[..., first, last] = matrix[..., last, first] = block[..., 0, 1]
    load = rates[..., None] * (masses * 1e-6) + damping
    return np.linalg.solve(np.eye(3) + matrix * load[..., None, :], matrix)


def closed(rail, length, pulse, cutoff=LOWPASS, steps=STEPS, periods=PERIODS):
    def transfer(rates):
        return np.moveaxis(enclosed(rail, rates, length)[..., 0, 1:], -1, 0)

    return next(transform(transfer, [pulse], cutoff, steps, periods))