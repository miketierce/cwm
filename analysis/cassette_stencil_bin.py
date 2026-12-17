"""R360. Three desired values in each row, exact scalar codes, and a replayable input."""

from itertools import product

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR, adc
from analysis.cassette_stencil_echo import TARGET
from analysis.cassette_stencil_service import PILOT
from analysis.cassette_stencil_validation import LIMIT as HEADROOM


LIMIT = 2 ** (BITS - 1)
CODES = np.arange(1 - LIMIT, LIMIT)
CORNERS = np.array(list(product((-1., 1.), repeat=3)))
EDGES = np.array(list(product((-1., 1.), repeat=2)))
SCALAR = ('independent', 'balance', 'electrical', 'equal', 'shared')


def strip(row, target, codes=CODES, inset=0.):
    selected = target != 0.
    if selected.sum() != 3 or not 0. <= inset < ERROR:
        raise ValueError('expected three target ages and a valid inset')
    taps, weights = row[selected], target[selected]
    radius = abs(row[~selected]).sum() + ERROR - inset
    low, high = codes / LIMIT - radius, codes / LIMIT + radius
    costs = np.full(len(codes), np.inf)
    points = np.zeros((len(codes), 3))
    for corner in CORNERS:
        response = taps @ corner
        value = weights @ corner
        better = (low <= response + 1e-12) & (high >= response - 1e-12) & (costs > value)
        costs[better] = value
        points[better] = corner
    for axis, tap in enumerate(taps):
        if tap == 0.:
            continue
        fixed = np.arange(3) != axis
        for other in EDGES:
            offset = taps[fixed] @ other
            base = weights[fixed] @ other
            for boundary in (low, high):
                free = (boundary - offset) / tap
                value = base + weights[axis] * free
                better = (abs(free) <= 1. + 1e-12) & (value < costs)
                costs[better] = value[better]
                points[np.ix_(better, fixed)] = other
                points[better, axis] = free[better]
    return costs, points


def extremum(matrix, gains, inset=0.):
    if matrix.shape != TARGET.shape or np.linalg.norm(matrix, ord=np.inf) + NOISE >= HEADROOM:
        raise ValueError('requires scalar outputs with symmetric ADC headroom')
    options = []
    for index, row in enumerate(matrix):
        costs, points = strip(row, TARGET[index], inset=inset)
        contrasts = gains[:, None] * (CODES / LIMIT) - costs
        endpoint, code = np.unravel_index(contrasts.argmax(), contrasts.shape)
        options.append((contrasts[endpoint, code], index, endpoint, CODES[code], points[code]))
    return max(options, key=lambda entry: entry[0])


def realize(row, target, code, point):
    other = target == 0.
    history = np.zeros_like(row)
    history[~other] = np.clip(point, -1., 1.)
    desired = code / LIMIT - row @ history
    room = abs(row[other]).sum()
    if room:
        history[other] = np.sign(row[other]) * np.clip(desired / room, -1., 1.)
    noise = np.clip(code / LIMIT - row @ history, -NOISE, NOISE)
    if abs(history).max() > 1. or adc(np.array([row @ history + noise]))[0] * LIMIT != code:
        raise ValueError('unattainable three-age witness')
    return history, noise


def certificate(record, matrix, reference, inverse):
    scale = inverse[0, 0]
    if scale <= 0. or not np.array_equal(inverse, np.eye(4) * scale):
        raise ValueError('not a shared positive scalar')
    gains = np.array([record['minimum'], record['maximum']]) * scale
    upper = extremum(matrix, gains)[0]
    _, output, endpoint, code, point = extremum(matrix, gains, 1e-9)
    history, noise = realize(matrix[output], TARGET[output], code, point)
    pilot_noise = np.full(4, (1 - 2 * endpoint) * NOISE)
    pilot = adc(reference @ PILOT + pilot_noise)
    gain = 1. / pilot.mean()
    query_noise = np.eye(4)[output] * noise
    samples = adc(matrix @ history + query_noise)
    lower = abs(gain * samples[output] - TARGET[output] @ history)
    if (abs(gain - gains[endpoint]) > 1e-9 or abs(upper - lower) > 1e-6 or upper > record['upper'] + 1e-8
            or lower < record['corner'] - 1e-6 or samples[output] * LIMIT != code):
        raise ValueError('invalid scalar certificate')
    row = dict(plan=record['plan'], level=record['level'], fixture=record['fixture'], output=output,
               endpoint=endpoint, code=code, gain=gain, prior=record['upper'], lower=lower, upper=upper,
               failed=int(lower > TOLERANCE), passed=int(upper <= TOLERANCE))
    return row, dict(history=history, noise=query_noise, samples=samples, pilot_noise=pilot_noise, pilot=pilot)


def resolve(records, raw):
    for row in records:
        if row['plan'] not in SCALAR or not row['pilots']:
            continue
        prefix = f"{row['plan']}_{row['level']}_"
        index = row['fixture']
        yield certificate(row, raw[prefix + 'matrix'][index], raw[prefix + 'install'][index],
                          raw[prefix + 'inverse'][0])


def missing(matrix):
    restricted = np.sign(TARGET).T
    for dropped in range(4):
        kept = np.delete(matrix, dropped, axis=0)
        _, _, directions = np.linalg.svd(kept @ restricted, full_matrices=True)
        history = restricted @ (directions[-1] / abs(directions[-1]).max())
        original = kept @ history
        change = abs(TARGET @ history).max()
        if adc(original).any() or adc(-original).any() or abs(history).max() > 1. or abs(change - 1.) > 1e-12:
            raise ValueError('invalid missing-sample ambiguity')
        yield dict(omitted=dropped, residual=abs(original).max(), change=change), history