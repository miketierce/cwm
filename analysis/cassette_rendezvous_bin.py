"""R341. Tight signed error for a scalar output after an actual ADC bin decision."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR, adc
from analysis.cassette_flight_two import POSITIONS
from analysis.cassette_rendezvous_pilot import PATTERNS, TRAINING
from analysis.cassette_rendezvous_validation import PROGRAMS
from simulations.cassette_rendezvous import DIFFERENCE


LIMIT = 2 ** (BITS - 1)


def strip(row, index, codes, inset):
    first, second = POSITIONS[[index, index + 4]]
    left, right = row[first], row[second]
    rest = abs(row).sum() - abs(left) - abs(right)
    radius = rest + ERROR - inset
    lower, upper = codes / LIMIT - radius, codes / LIMIT + radius
    coordinates = []
    for sign in (-1., 1.):
        fixed = np.full_like(lower, sign)
        for other in (-1., 1.):
            coordinates.append((fixed, np.full_like(lower, other)))
        for edge in (lower, upper):
            if right:
                coordinates.append((fixed, (edge - sign * left) / right))
            if left:
                coordinates.append(((edge - sign * right) / left, fixed))
    recent, earlier = (np.stack(group) for group in zip(*coordinates))
    response = recent * left + earlier * right
    valid = ((abs(recent) <= 1. + 1e-12) & (abs(earlier) <= 1. + 1e-12) &
             (response >= lower - 1e-12) & (response <= upper + 1e-12))
    target = np.where(valid, (recent - earlier) / 2, np.inf)
    chosen = np.argmin(target, axis=0)
    positions = (chosen, np.arange(len(codes)))
    return target[positions], np.stack((recent[positions], earlier[positions]))


def extreme(matrix, gain, inset=0.):
    if np.linalg.norm(matrix, ord=np.inf) + NOISE >= 1 - 2. ** -BITS:
        raise ValueError('unbounded clipping case')
    codes = np.arange(1 - LIMIT, LIMIT)
    maximum = -np.inf
    for index, row in enumerate(matrix):
        target, values = strip(row, index, codes, inset)
        errors = gain * codes / LIMIT - target
        best = np.argmax(errors)
        if errors[best] > maximum:
            maximum = errors[best]
            winner = index, codes[best], values[:, best]
    return maximum, winner


def realize(row, index, code, values):
    selected = POSITIONS[[index, index + 4]]
    other = np.ones(len(row), bool)
    other[selected] = False
    history = np.zeros_like(row)
    history[selected] = np.clip(values, -1., 1.)
    desired = code / LIMIT - row @ history
    radius = abs(row[other]).sum()
    if radius:
        history[other] = np.sign(row[other]) * np.clip(desired / radius, -1., 1.)
    noise = np.clip(code / LIMIT - row @ history, -NOISE, NOISE)
    observed = adc(np.array([row @ history + noise]))[0]
    if observed * LIMIT != code or abs(history).max() > 1.:
        raise ValueError('unattainable code witness')
    return history, noise


def resolve(programs, records, raw):
    for row in records:
        name, fixture, level = row['plan'], row['fixture'], row['level']
        selected = fixture == 59 and name in ('balance', 'two36')
        if name not in PROGRAMS or row['pilots'] != 1 or (not selected and (row['failed'] or row['served'])):
            continue
        matrix = raw[f'{name}_{level}_matrix'][fixture]
        calibration = raw[name + '_install'][fixture]
        scale = programs[name].reader().inverse[0, 0]
        yield certificate(row, matrix, calibration, scale)


def certificate(row, matrix, calibration, scale):
    endpoints = np.array([row['minimum'], row['maximum']]) * scale
    upper, extreme_index = max((extreme(matrix, gain)[0], index) for index, gain in enumerate(endpoints))
    gain = endpoints[extreme_index]
    _, (index, code, values) = extreme(matrix, gain, inset=1e-9)
    history, noise = realize(matrix[index], index, code, values)
    pilot_noise = NOISE * (1 - 2 * extreme_index) * PATTERNS[0]
    pilot = adc(calibration @ TRAINING[0] + pilot_noise)
    factor = 1. / (pilot @ PATTERNS[0] / 4)
    signed_noise = np.eye(4)[index] * noise
    samples = adc(matrix @ history + signed_noise)
    actual = abs(factor * samples[index] - DIFFERENCE[index] @ history)
    if not np.isclose(factor, gain, rtol=0., atol=1e-9) or abs(upper - actual) > 1e-6:
        raise ValueError('uncertain ADC witness')
    return dict(plan=row['plan'], fixture=row['fixture'], level=row['level'], output=index, code=code, gain=gain,
                prior=row['upper'], lower=actual, upper=upper, failed=int(actual > TOLERANCE),
                passed=int(upper <= TOLERANCE)), dict(history=history, noise=signed_noise, samples=samples,
                                                     pilot_noise=pilot_noise, pilot=pilot)


def reflected_cases(program, entries, raw):
    for level in (1, 8):
        group = [row for row in entries if row['level'] == level and row['plan'] == 'pin_shape' and row['pilots'] == 1]
        closest = max((row for row in group if row['served']), key=lambda row: row['upper'], default=None)
        for row in group:
            if row is not closest and (row['served'] or row['failed']):
                continue
            key = f'pin_shape_{level}'
            index = row['fixture']
            yield certificate(row, raw[key + '_matrix'][index], raw[key + '_install'][index],
                              program.reader().inverse[0, 0])