"""R261. Simultaneous time-domain observations of a loaded, reciprocal plate."""

import numpy as np
from scipy import linalg, signal

from simulations.cassette_fixed_rom import REFERENCE_Q
from simulations.cassette_frame_null import FREQUENCY, channel, scattered


DEADLINES = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)
PRIMARY = 4
WINDOW = 2 * np.pi * FREQUENCY * .001


def equations(field, mass, quality=REFERENCE_Q, drift=0.):
    count = len(field.frequencies)
    identity = np.eye(count)
    ratio = field.frequencies * (1 + drift) / FREQUENCY
    point = field.contacts[0]
    inverse = identity - mass * np.outer(point, point) / (1 + mass * (point @ point))
    state = np.block([[np.zeros_like(identity), identity], [-inverse * ratio ** 2, -inverse * (ratio / quality)]])
    return state, inverse


def reflect(field):
    order = int(round(np.sqrt(len(field.frequencies) / 84)))
    horizontal, vertical = np.indices((6 * order, 14 * order)).reshape(2, -1)
    return np.stack((np.ones_like(horizontal), (-1) ** horizontal, (-1) ** vertical, (-1) ** (horizontal + vertical)))


def lockin(poles, deadlines):
    shifted = poles - 1j
    start = (np.asarray(deadlines) - 1.)[:, None] * WINDOW
    return 2 * np.exp(start * shifted) * np.expm1(shifted * WINDOW) / (shifted * WINDOW)


def modal_motion(field, mass, quality=REFERENCE_Q, drift=0.):
    count = len(field.frequencies)
    state, inverse = equations(field, mass, quality, drift)
    inputs = reflect(field).T * field.center[:, None]
    steady = np.linalg.solve(-state[count:, :count] - np.eye(count) - 1j * state[count:, count:], inverse @ inputs)
    initial = np.vstack((-steady.real, steady.imag))
    poles, vectors = linalg.eig(state)
    if poles.real.max() >= 0:
        raise ValueError('unstable plate dynamics')
    amplitudes = linalg.solve(vectors, initial)
    return poles, vectors[:count], amplitudes, steady


def motion(field, mass, quality=REFERENCE_Q, drift=0.):
    poles, shapes, amplitudes, steady = modal_motion(field, mass, quality, drift)
    outputs = field.sources @ shapes
    stationary = (field.sources @ steady).T
    permutation = np.arange(4)[:, None] ^ np.arange(4)
    expected = channel(field, quality=quality, drift=drift)
    np.testing.assert_allclose(np.take_along_axis(stationary, permutation, axis=1),
                               expected.baseline + scattered(expected, mass), atol=1e-9, rtol=1e-10)
    return poles, outputs, amplitudes, stationary, permutation


def response(field, mass, quality=REFERENCE_Q, drift=0., deadlines=DEADLINES):
    poles, outputs, amplitudes, stationary, permutation = motion(field, mass, quality, drift)
    transient = np.einsum('tk,pk,ks->tsp', lockin(poles, deadlines), outputs, amplitudes, optimize=True)
    return np.take_along_axis(stationary[None] + transient, permutation[None], axis=2)


def analytic_record(field, mass, phases, quality=REFERENCE_Q, drift=0.):
    poles, outputs, amplitudes, stationary, permutation = motion(field, mass, quality, drift)
    free = np.einsum('tk,pk,ks->tsp', np.exp(np.outer(phases, poles)), outputs, amplitudes, optimize=True)
    combined = stationary[None] * np.exp(1j * phases)[:, None, None] + free
    return np.take_along_axis(combined, permutation[None], axis=2)


PERIODS = (4, 5, 8, 12, 20, 36, 68, 132, 260)
STATES = [('cold', 0)] + [(state, period) for state in ('second', 'periodic') for period in PERIODS]


def multipliers(poles):
    intervals = np.outer(PERIODS, poles * WINDOW)
    gaps = intervals - 4 * poles * WINDOW
    second = 1 + np.exp(intervals) - np.exp(gaps)
    periodic = np.expm1(gaps) / np.expm1(intervals)
    return np.vstack((np.ones_like(poles), second, periodic))


CHECKPOINTS = (*range(1, 17), 32, 64, 'limit')
LOWPASS = 12000.


def train_factors(poles):
    period = 5 * WINDOW * poles
    first_tail = np.exp(WINDOW * poles) * np.expm1(4 * WINDOW * poles)
    partial = [1 + first_tail * np.expm1((index - 1) * period) / np.expm1(period) for index in CHECKPOINTS[:-1]]
    return np.vstack((*partial, np.expm1(WINDOW * poles) / np.expm1(period)))


def filter_modes(poles, coefficients, stationary):
    numerator, denominator = signal.butter(4, LOWPASS / FREQUENCY, analog=True)
    residues, extra, _ = signal.residue(numerator, denominator)
    frequency = np.r_[poles, 1j, -1j]
    amplitudes = np.vstack((coefficients, stationary / 2, stationary.conj() / 2))
    filtered = coefficients * (numerator[0] / np.polyval(denominator, poles))[:, None]
    transient = (residues[:, None] / (extra[:, None] - frequency)) @ amplitudes
    steady = stationary * numerator[0] / np.polyval(denominator, 1j)
    return np.r_[poles, extra], np.vstack((filtered, transient)), steady


def one_site(field, mass, phases, quality=REFERENCE_Q, drift=0., factors=train_factors):
    poles, outputs, amplitudes, stationary, permutation = motion(field, mass, quality, drift)
    response_at_site = outputs.T[:, :4] * amplitudes
    steady = stationary[np.arange(4), permutation[:, 0]]
    filtered = filter_modes(poles, response_at_site, steady)
    for rates, terms, forced in ((poles, response_at_site, steady), filtered):
        multiplier = factors(rates)
        velocities = terms * (1 - 1j * rates[:, None])
        weights = (multiplier.T[:, :, None] * velocities[:, None, :]).reshape(len(rates), -1)
        free = np.exp(np.outer(phases, rates)) @ weights
        yield free.reshape(len(phases), len(multiplier), 4).transpose(1, 2, 0) + np.outer(forced, np.exp(1j * phases))


def history_record(field, mass, phases, quality, drift, factors):
    poles, outputs, amplitudes, stationary, permutation = motion(field, mass, quality, drift)
    multipliers_by_state = factors(poles)
    coefficients = (outputs.T[:, None, :] * amplitudes[:, :, None]).reshape(len(poles), -1)
    coefficients *= (1 - 1j * poles[:, None])
    weights = (multipliers_by_state.T[:, :, None] * coefficients[:, None, :]).reshape(len(poles), -1)
    free = np.exp(np.outer(phases, poles)) @ weights
    trajectory = free.reshape(len(phases), len(multipliers_by_state), 4, 4) + stationary * np.exp(1j * phases)[:, None, None, None]
    result = np.take_along_axis(trajectory, permutation[None, None], axis=3)
    return result.transpose(1, 2, 0, 3), abs(multipliers_by_state).max(axis=1)


def repeated(field, mass, phases, quality=REFERENCE_Q, drift=0.):
    return history_record(field, mass, phases, quality, drift, multipliers)


def train(field, mass, phases, quality=REFERENCE_Q, drift=0.):
    return history_record(field, mass, phases, quality, drift, train_factors)