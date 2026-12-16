"""R322. Audit a fixed late decoder under physical and scheduling perturbations."""

from itertools import product

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR, adc, reconstruct
from analysis.cassette_flight_two import POSITIONS, score
from simulations.cassette_flight import RATE, READS, WAKE
from simulations.cassette_flight_guide import DELAY, INDICES, combine, paths


ECHOES = (.05, .1, .2)
DELTA = (.01, .05, .1, .25, .5, 1., 2.)
TARGET = np.eye(len(INDICES))[POSITIONS]
KEPT = READS - 1
PLANS = ('nominal', 'timing', 'combined')


def perturbed(transit_us=0., wake_us=0., width_us=0., skew=0.):
    wake = WAKE + wake_us * 1e-6
    ticks = DELAY + RATE * transit_us * 1e-6
    if not width_us:
        return paths(ticks=ticks, wake=wake, skew=skew)
    lower, upper = [paths(ticks + sign * RATE * width_us * 1e-6, wake=wake, skew=skew) for sign in (-1, 1)]
    routes = np.zeros((max(len(lower), len(upper)), READS, len(INDICES)))
    routes[:len(lower)] += lower / 2
    routes[:len(upper)] += upper / 2
    return routes


def check(matrix, inverse):
    contrast = inverse @ matrix - TARGET
    errors = abs(contrast).sum(axis=1) + ERROR * abs(inverse).sum(axis=1)
    peak = np.linalg.norm(matrix, ord=np.inf) + NOISE
    overload = peak >= 1. - 2. ** -BITS
    corner = None
    if not overload:
        values = matrix @ np.sign(contrast).T + NOISE * np.sign(inverse.T)
        difference = inverse @ adc(values) - TARGET @ np.sign(contrast).T
        corner = abs(np.diag(difference)).max()
        if corner > errors.max() + 1e-10:
            raise ValueError('error escaped linear bound')
    return dict(recent=errors[:4].max(), earlier=errors[4:].max(), upper=errors.max(), corner=corner,
                peak=peak, overload=int(overload), passed=int(not overload and errors.max() <= TOLERANCE),
                failed_example=int(corner is not None and corner > TOLERANCE))


def variations():
    yield 'nominal', 0., paths()
    for name, values in (('transit_us', DELTA), ('wake_us', DELTA), ('width_us', (.25, 1., 2., 5., 10.)),
                         ('skew', (.01, .05)), ('reflection', (.01, .05, .1)), ('gain', (.001, .005, .01))):
        for size, sign in product(values, (1.,) if name == 'width_us' else (-1., 1.)):
            value = sign * size
            yield name, value, perturbed(**{name: value}) if name not in ('gain', 'reflection') else paths()


def sweep():
    nominal = {echo: score(combine(paths(), echo)) for echo in ECHOES}
    for name, change, routes in variations():
        for echo, (record, result) in nominal.items():
            actual = echo * (1 + change) if name == 'reflection' else echo
            gain = 1 + change if name == 'gain' else 1.
            matrix = combine(routes, actual) * gain / record['span']
            late = name == 'wake_us' and change > 0.
            outcome = check(matrix, result.inverse)
            yield dict(echo=echo, kind=name, change=change, late=int(late),
                       served=int(not late and outcome['passed']), **outcome)


def compile_reader(echo):
    routes = paths()
    reference = combine(routes, echo)
    span = 1.05 * np.linalg.norm(reference, ord=np.inf)
    groups = [reference]
    for parameter in ('transit_us', 'wake_us'):
        positive, negative = [combine(perturbed(**{parameter: value}), echo) for value in (.25, -.25)]
        groups.append((positive - negative) / 2)
    positive, negative = [combine(perturbed(skew=value), echo) for value in (.01, -.01)]
    groups.extend(((positive - negative) / 2,
                   (combine(routes, echo * 1.01) - combine(routes, echo * .99)) / 2,
                   .005 * reference, combine(perturbed(width_us=1.), echo) - reference))
    readers = {}
    for name, count in zip(PLANS, (1, 3, 7)):
        surrogate = np.column_stack(groups[:count])[:KEPT] / span
        readers[name] = reconstruct(surrogate, POSITIONS).inverse
    return span, readers


def fixed(compiled):
    for name, change, routes in variations():
        for echo, (span, readers) in compiled.items():
            actual = echo * (1 + change) if name == 'reflection' else echo
            gain = 1 + change if name == 'gain' else 1.
            matrix = combine(routes, actual)[:KEPT] * gain / span
            for plan, inverse in readers.items():
                yield dict(echo=echo, plan=plan, kind=name, change=change, **check(matrix, inverse))