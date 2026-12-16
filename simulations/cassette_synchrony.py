"""R305. Direct two-receiver dynamics without assuming reflection symmetry."""

import numpy as np
from scipy import linalg

from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_frame_plate import footprint
from simulations.cassette_frame_transient import WINDOW, equations, filter_modes
from simulations.cassette_innovation import State, Step, attach, empty_modes, filter_state, one_release, readout


DOSES = (0., .0001, .001)


def patch(order, point):
    indices = [(horizontal, vertical) for horizontal in range(1, 6 * order + 1)
               for vertical in range(1, 14 * order + 1)]
    return footprint(np.asarray(point)[None], indices, np.array([.002]))[0]


def installed(field, profile, dose):
    if dose < 0. or not np.isfinite(dose):
        raise ValueError('invalid background dose')
    identity = np.eye(len(field.frequencies))
    if not dose:
        return field, identity
    stiffness = np.diag((field.frequencies / FREQUENCY) ** 2)
    inertia = identity + dose * np.outer(profile, profile)
    squared, modes = linalg.eigh(stiffness, inertia)
    if squared.min() <= 0.:
        raise ValueError('background plate is not positive definite')
    order = np.argsort(field.frequencies, kind='stable')
    transform = np.empty_like(modes)
    transform[:, order] = modes
    frequencies = np.empty_like(field.frequencies)
    frequencies[order] = FREQUENCY * np.sqrt(squared)
    return field._replace(frequencies=frequencies, sources=field.sources @ transform,
                          center=field.center @ transform, contacts=field.contacts @ transform), transform


def receivers(field, other):
    return field._replace(sources=np.stack((field.sources[0], other.sources[0])))


def empty_step(field, quality=300., drift=0.):
    poles, steady, free = empty_modes(field, quality, drift)
    terms = field.sources.T * free[:, None] / 2
    return Step(*filter_modes(np.r_[poles, poles.conj()], np.vstack((terms, terms.conj())), field.sources @ steady))


def boundary(field, lead_us, quality, drift):
    lead = lead_us * WINDOW / 1000.
    leads = np.array([lead])
    poles, _, free = empty_modes(field, quality, drift)
    release = one_release(poles, leads)[0] * free
    before = State(release.real, (release * poles).real)
    memory = []
    for sensor in field.sources:
        pickup = field._replace(sources=sensor[None])
        _, terms = filter_state(pickup, quality, drift, lambda rates: one_release(rates, leads))
        memory.append(terms[:, 0])
    return lead, before, np.column_stack(memory)


def contact(field, site, mass, fraction, phases, quality, drift, start):
    lead, before, memory = start
    point = field.contacts[site]
    incoming = fraction * (point @ before.velocity)
    after, _ = attach(before, point, mass, incoming)
    state, inverse = equations(field._replace(contacts=point[None]), mass, quality, drift)
    count = len(point)
    poles, vectors = linalg.eig(state)
    if poles.real.max() >= 0.:
        raise ValueError('unstable attachment')
    forced = -state[count:, :count] - np.eye(count) - 1j * state[count:, count:]
    steady = linalg.solve(forced, inverse @ field.center)
    initial = np.column_stack((np.r_[after.position, after.velocity], np.r_[-steady.real, steady.imag]))
    amplitudes = linalg.solve(vectors, initial)
    sensors = (field.sources @ vectors[:count]).T
    rates, transient, _ = filter_modes(poles, sensors * amplitudes[:, :1], np.zeros(len(field.sources)))
    transient[-len(memory):] += memory
    passive = readout(rates, transient, phases + lead)
    step = Step(*filter_modes(poles, sensors * amplitudes[:, 1:], field.sources @ steady))
    return passive, step.pulse(phases, 0.)