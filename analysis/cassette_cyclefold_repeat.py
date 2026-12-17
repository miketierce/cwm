"""R376. Separate persistent, isolated and alternating histories with matched means."""

from typing import NamedTuple

import numpy as np
from scipy.optimize import linprog

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_age import THROUGH
from analysis.cassette_cyclefold_control import ADDRESS, pulse_area, settling
from analysis.cassette_cyclefold_reader import HISTORY, RANGE, nominal, remainder
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import ERROR, adc
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_stencil_layout import MARGIN
from simulations.cassette_cyclefold import LAPS, PERIOD, response
from simulations.cassette_flight import WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


LENGTHS = (2, 4, 8, 16, 32)
FAST = .25


class Box(NamedTuple):
    center: np.ndarray
    radius: np.ndarray


def amplitude(length):
    return .9 / (THROUGH ** np.arange(length)).sum()


def classes(length):
    if length not in LENGTHS:
        raise ValueError('unregistered length')
    first = HISTORY < length
    event = amplitude(length)
    repeated = Box(np.where(first, event, 0.), np.where(first, .1 * event, 1.))
    for slot in range(length):
        yield repeated, Box(np.zeros(LAPS), (~first | (HISTORY == slot)).astype(float)), 'isolated', slot
    for polarity in (-1, 1):
        signed = repeated.center * polarity * (-1.) ** HISTORY
        yield repeated, Box(signed, repeated.radius), 'alternate', polarity


def nearest(matrix, positive, negative):
    center = matrix @ ((positive.center - negative.center) / 2)
    features = matrix * ((positive.radius + negative.radius) / 2)
    constraints = np.vstack((features, -features))
    constraints = np.column_stack((constraints, -np.ones(len(constraints))))
    fitted = linprog(np.r_[np.zeros(matrix.shape[1]), 1.], constraints, np.r_[-center, center],
                     bounds=[(-1., 1.)] * matrix.shape[1] + [(0., None)], method='highs',
                     options=dict(primal_feasibility_tolerance=1e-9, dual_feasibility_tolerance=1e-9))
    if not fitted.success:
        raise ValueError(fitted.message)
    coordinates = np.clip(fitted.x[:-1], -1., 1.)
    pair = np.stack((positive.center + coordinates * positive.radius, negative.center - coordinates * negative.radius))
    high, low = np.split(fitted.ineqlin.marginals, 2)
    projection = low - high
    margin = projection @ center - abs(projection @ features).sum()
    value = abs(matrix @ (pair[0] - pair[1])).max() / 2
    if (abs(fitted.fun - value) > 1e-6 or abs(margin - value) > 1e-6 or abs(projection).sum() > 1.000001
            or abs(pair).max() > 1.0000001):
        raise ValueError('inconsistent separating direction')
    return margin, value, projection, pair


def collision(readings):
    minimum = adc(readings - NOISE).max(axis=0)
    maximum = adc(readings + NOISE).min(axis=0)
    noise = np.clip(minimum - readings, -NOISE, NOISE)
    codes = adc(readings + noise)
    match = (minimum <= maximum).all()
    if match != np.array_equal(codes[0], codes[1]):
        raise ValueError('unattained ADC pair')
    return bool(match), noise, codes


def leak(ratio):
    rate = -np.log(ratio) / PERIOD
    levels = settling(rate, SAMPLES, LOWPASS) * pulse_area(rate) * np.exp(-rate * WAKE)
    span = MARGIN * abs(levels).max() / (1 - ratio)
    return levels[ADDRESS] / span * ratio ** HISTORY, span


def systems(triple, wave=None):
    matrix, span = nominal(response(DEVICE) if wave is None else wave)
    if not np.isclose(span, triple.span, atol=1e-9, rtol=0.):
        raise ValueError('changed single-lobe receiver range')
    yield 'beam3', matrix[triple.indices], remainder() / span
    yield 'beam29', matrix, remainder() / span
    slow, _ = leak(THROUGH)
    fast, _ = leak(FAST)
    yield 'leak', slow[None], THROUGH ** LAPS
    yield 'dual', np.stack((slow, fast)), THROUGH ** LAPS
    yield 'direct', np.eye(2, LAPS) / SPAN, 0.


def screen(triple, wave=None):
    for name, matrix, unobserved in systems(triple, wave):
        if np.linalg.norm(matrix, ord=np.inf) + NOISE + unobserved >= RANGE:
            raise ValueError('unavailable range')
        for length in LENGTHS:
            for positive, negative, alternative, phase in classes(length):
                margin, value, direction, histories = nearest(matrix, positive, negative)
                samples = histories @ matrix.T
                same, noise, codes = collision(samples)
                budget = (ERROR + unobserved) * abs(direction).sum()
                separated = margin > budget + 1e-10
                if separated and same:
                    raise ValueError('conflicting repetition evidence')
                row = dict(plan=name, length=length, amplitude=amplitude(length), alternative=alternative,
                           phase=phase, margin=margin, distance=value, budget=budget, separated=int(separated),
                           collision=int(same), reads=len(matrix))
                yield row, matrix, dict(direction=direction, histories=histories, noise=noise, codes=codes)