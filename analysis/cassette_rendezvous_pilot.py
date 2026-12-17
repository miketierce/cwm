"""R339. One signed scalar calibration and exact extrema of its digitized estimate."""

import numpy as np
from scipy.linalg import hadamard

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, adc
from analysis.cassette_rendezvous import bound
from analysis.cassette_rendezvous_challenge import direct
from analysis.cassette_rendezvous_error import corners, received, setting, without
from simulations.cassette_rendezvous import DIFFERENCE


PILOTS = (0, 1, 4)
PATTERNS = hadamard(4)
TRAINING = PATTERNS @ (2 * DIFFERENCE)


def gains(inverse, calibration, count):
    if count == 0:
        return np.ones(3), np.zeros((0, len(calibration)))
    if count not in PILOTS:
        raise ValueError('unknown pilot schedule')
    signals = TRAINING[:count] @ calibration.T
    weights = (PATTERNS[:count] @ inverse) / (4 * count)
    samples = adc(signals)
    extrema = [np.sum(weights * adc(signals + sign * NOISE * np.sign(weights))) for sign in (-1., 1.)]
    if extrema[0] <= 0.:
        raise ValueError('unobservable pilot')
    nominal = (weights * samples).sum()
    return 1. / np.array([extrema[1], nominal, extrema[0]]), samples


def calibrated(inverse, calibration, matrix, count, history, noise):
    factors, samples = gains(inverse, calibration, count)
    adjusted = factors[1] * inverse
    limits = [bound(matrix, factor * inverse).max() for factor in factors[::2]]
    peak = np.linalg.norm(matrix, ord=np.inf) + NOISE
    overload = peak >= 1. - 2. ** -BITS
    capture = adc(matrix @ history + noise)
    answer = adjusted @ capture
    error = abs(answer - DIFFERENCE @ history).max()
    corner = None if overload else max(abs(corners(matrix, factor * inverse)[-1]).max() for factor in factors)
    upper = max(limits)
    if error > upper + 1e-8 or (corner is not None and corner > upper + 1e-8):
        raise ValueError('pilot interval did not enclose a query')
    return dict(pilots=count, factor=factors[1], minimum=factors[0], maximum=factors[2], upper=upper,
                lower_gain_bound=limits[0], upper_gain_bound=limits[1], overload=int(overload),
                served=int(not overload and upper <= TOLERANCE), corner=corner, realized=error,
                failed=int(error > TOLERANCE or (corner is not None and corner > TOLERANCE)),
                correct=int(error <= TOLERANCE)), samples, answer


def pilot_sweep(programs, baseline, raw):
    for index, history in enumerate(raw['history']):
        errors = without(setting(raw, index), ('jitter_us', 'input_us'))
        for name in (*programs, 'ring'):
            if name == 'ring':
                reader = baseline[name]
                channels = direct(errors)
            else:
                reader = programs[name].reader()
                channels = received(programs[name], errors)
            calibration = reader.measure(channels)
            for count in PILOTS:
                result, _, _ = calibrated(reader.inverse, calibration, raw[name + '_matrix'][index], count,
                                           history, raw['noise'][index, reader.indices])
                yield dict(fixture=index, plan=name, **result)