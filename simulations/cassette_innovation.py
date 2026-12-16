"""R274. Empty burst histories and an inelastic change of modal inertia."""

from typing import NamedTuple

import numpy as np
from scipy import linalg

from simulations.cassette_fixed_rom import REFERENCE_Q
from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_frame_transient import (
    CHECKPOINTS, WINDOW, filter_modes, modal_motion, one_site, reflect, train_factors,
)


class State(NamedTuple):
    position: np.ndarray
    velocity: np.ndarray


def attach(before, point, mass, incoming=0.):
    if mass < 0 or not np.isfinite(mass) or not np.isfinite(incoming):
        raise ValueError('invalid mass or incoming velocity')
    mismatch = point @ before.velocity - incoming
    coefficient = mass / (1. + mass * (point @ point))
    after = State(before.position, before.velocity - coefficient * mismatch * point)
    return after, .5 * coefficient * mismatch ** 2


def empty_modes(field, quality=REFERENCE_Q, drift=0.):
    ratio = field.frequencies * (1 + drift) / FREQUENCY
    damping = ratio / (2 * quality)
    poles = -damping + 1j * np.sqrt(ratio ** 2 - damping ** 2)
    steady = field.center / (ratio ** 2 - 1. + 2j * damping)
    free = -steady.real + 1j * (-poles.real * steady.real - steady.imag) / poles.imag
    return poles, steady, free


def carry(poles, cycles):
    if cycles == 12:
        return train_factors(poles) - 1.
    if cycles not in (1, 3):
        raise ValueError('expected 1, 3 or 12 conditioning cycles')
    period = 5 * WINDOW * poles
    gap = (5 * WINDOW - 2 * np.pi * cycles) * poles
    release = np.exp(period) - np.exp(gap)
    settled = -release / np.expm1(period)
    return np.vstack([*(settled * -np.expm1((number - 1) * period) for number in CHECKPOINTS[:-1]), settled])


def boundaries(field, quality=REFERENCE_Q, drift=0., cycles=12):
    poles, _, free = empty_modes(field, quality, drift)
    prior = carry(poles, cycles) * free
    return {checkpoint: State(terms.real, (terms * poles).real) for checkpoint, terms in zip(CHECKPOINTS, prior)}


def impact_checks(field, mass=.01):
    for launch, before in boundaries(field).items():
        for site, point in enumerate(field.contacts):
            speed = point @ before.velocity
            for case, fraction, incoming in (('empty', 0., 0.), ('still', mass, 0.), ('comoving', mass, speed)):
                after, loss = attach(before, point, fraction, incoming)
                final_speed = point @ after.velocity
                residual = after.velocity + fraction * final_speed * point - before.velocity - fraction * incoming * point
                initial = before.velocity @ before.velocity + fraction * incoming ** 2
                final = after.velocity @ after.velocity + fraction * final_speed ** 2
                yield dict(launch=launch, site=site, case=case, speed=speed, final_speed=final_speed, loss=loss,
                           jump=np.linalg.norm(after.velocity - before.velocity), momentum=abs(residual).max(),
                           energy=abs(.5 * (initial - final) - loss))


class Motion(NamedTuple):
    cold: np.ndarray
    ringing: np.ndarray
    comoving: np.ndarray
    memory: np.ndarray


class Step(NamedTuple):
    poles: np.ndarray
    coefficients: np.ndarray
    steady: np.ndarray

    def evaluate(self, phases):
        return readout(self.poles, self.coefficients, phases) + np.outer(self.steady, np.exp(1j * phases))

    def pulse(self, phases, start_ms, cycles=1):
        if cycles <= 0 or int(cycles) != cycles:
            raise ValueError('expected positive integer cycles')
        relative = phases - start_ms * WINDOW
        result = np.zeros((len(self.steady), len(phases)), complex)
        active = relative >= 0.
        result[:, active] = self.evaluate(relative[active])
        end = relative - 2 * np.pi * cycles
        released = end >= 0.
        result[:, released] -= self.evaluate(end[released])
        return result


def readout(rates, terms, phases):
    return ((np.exp(np.outer(phases, rates)) * (1 - 1j * rates)) @ terms).T


def filter_state(field, quality, drift, factors):
    poles, steady, free = empty_modes(field, quality, drift)
    sensor = field.sources[0]
    rates = np.r_[poles, poles.conj()]
    terms = np.r_[sensor * free, sensor * free.conj()][:, None] / 2
    filtered, step, _ = filter_modes(rates, terms, np.array([sensor @ steady]))
    history = factors(filtered).T * step
    carried = terms * factors(rates).T
    _, reset, _ = filter_modes(rates, carried, np.zeros(carried.shape[1]))
    tail = slice(len(rates), None)
    return filtered[tail], history[tail] - reset[tail]


def response(field, mass, phases, quality=REFERENCE_Q, drift=0.):
    return histories(field, mass, phases, quality, drift)[0]


def transfer(field, mass, starts, quality, drift):
    mirror = reflect(field)
    poles, shapes, cold, stationary = modal_motion(field, mass, quality, drift)
    sensors = field.sources @ shapes
    signals = sensors.T * cold
    forced = np.einsum('ij,ji->i', field.sources, stationary)
    step = Step(*filter_modes(poles, signals, forced))
    initial = []
    for before in starts:
        for impulse in (True, False):
            for index, point in enumerate(field.contacts):
                after = attach(before, point, mass)[0] if impulse else before
                initial.append(np.r_[mirror[index] * after.position, mirror[index] * after.velocity])
    vectors = np.vstack((shapes, shapes * poles))
    amplitudes = linalg.solve(vectors, np.stack(initial, axis=1))
    free = (amplitudes.reshape(len(poles), -1, 4) * sensors.T[:, None]).reshape(amplitudes.shape)
    rates, terms, _ = filter_modes(poles, free, np.zeros(len(initial)))
    return step, rates, terms


def histories(field, mass, phases, quality=REFERENCE_Q, drift=0., cycles=12):
    starts = boundaries(field, quality, drift, cycles)
    state = filter_state(field, quality, drift, lambda poles: carry(poles, cycles))
    memory = readout(*state, phases)
    step, rates, terms = transfer(field, mass, starts.values(), quality, drift)
    past = readout(rates, terms, phases).reshape(len(starts), 2, 4, len(phases))
    past += memory[:, None, None]
    return Motion(step.evaluate(phases), past[:, 0], past[:, 1], memory), step


def one_release(poles, leads, cycles=1):
    gap = 5 * WINDOW - leads - 2 * np.pi * cycles
    if (gap < 0.).any() or (leads < 0.).any():
        raise ValueError('event outside the silent gap')
    return np.exp(np.outer(gap, poles)) * np.expm1(poles * (2 * np.pi * cycles))


def free_contact(field, mass, phases, leads_us, quality=REFERENCE_Q, drift=0., cycles=1):
    return contact_and_step(field, mass, phases, leads_us, quality, drift, cycles)[0]


def contact_and_step(field, mass, phases, leads_us, quality=REFERENCE_Q, drift=0., cycles=1):
    leads = np.asarray(leads_us, dtype=float) * WINDOW / 1000
    if leads.ndim != 1 or not len(leads) or not np.isfinite(leads).all():
        raise ValueError('expected finite arrival leads')
    empty_poles, _, free = empty_modes(field, quality, drift)
    releasing = one_release(empty_poles, leads, cycles) * free
    velocities = (releasing * empty_poles).real
    starts = [State(position, velocity) for position, velocity in zip(releasing.real, velocities)]
    step, rates, values = transfer(field, mass, starts, quality, drift)
    extra, memory = filter_state(field, quality, drift, lambda poles: one_release(poles, leads, cycles))
    values[-len(extra):] += np.repeat(memory, 8, axis=1)
    values *= np.exp(np.outer(rates, np.repeat(leads, 8)))
    return readout(rates, values, phases).reshape(len(leads), 2, 4, len(phases)), step


def consistency(field, phases, quality=REFERENCE_Q, drift=0.):
    empty = response(field, 0., phases, quality, drift)
    loaded = response(field, .01, phases, quality, drift)
    _, reference = one_site(field, 0., phases, quality, drift)
    _, cold = one_site(field, .01, phases, quality, drift)
    for index, launch in enumerate(CHECKPOINTS):
        unchanged = empty.ringing[index] + empty.cold
        yield dict(launch=launch, empty_peak=abs(unchanged - reference[index]).max(),
                   cold_peak=abs(loaded.cold - cold[0]).max(),
                   reset_peak=abs(unchanged - empty.memory[index] - reference[index]).max(),
                   impulse_peak=abs(loaded.ringing[index] - loaded.comoving[index]).max(),
                   history_peak=abs(loaded.ringing[index]).max())