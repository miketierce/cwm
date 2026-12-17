"""R331. Same four programmable late sample times for each pulse family."""

import numpy as np

from analysis.cassette_rendezvous import Reader, bound, mix, solve
from analysis.cassette_rendezvous_shape import SPAN, audit, scalar
from simulations.cassette_flight import RATE, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_rendezvous import DIFFERENCE
from simulations.cassette_rendezvous_shape import SHAPES, response, shaped_pair


ARMS = (22, 74)
PHASES = np.arange(128) / 16.
SHIFTS = (0., -.25, .25, -1., 1.)


def grid(phase):
    return (ARMS[0] + np.asarray(phase)[..., None] + np.arange(4) * 4) / RATE - WAKE


def records(shape, seconds):
    starts = INDICES * 4 / RATE
    return np.stack([response(starts + ticks / RATE, shape, samples=seconds) for ticks in ARMS])


def scan():
    for shape in SHAPES:
        channels = records(shape, grid(PHASES).ravel()).reshape(2, len(PHASES), 4, -1)
        full = mix(shaped_pair(ARMS[0], shape), 'difference')
        peak = np.linalg.norm(full, ord=np.inf) / SPAN
        for index, phase in enumerate(PHASES):
            matrix = mix(channels[:, index], 'difference') / SPAN
            amplitude = (2 * np.diag(matrix @ DIFFERENCE.T)).mean()
            valid = abs(amplitude) >= .01 and max(peak, np.linalg.norm(matrix, ord=np.inf)) < .999
            fit = solve(matrix) if valid else None
            yield dict(shape=shape, phase=phase, amplitude=amplitude, full_peak=peak, usable=int(valid),
                       scalar=bound(matrix, scalar(matrix)).max() if valid else None,
                       four=fit.upper.max() if valid else None)


def select(rows, shape, method):
    return min((row for row in rows if row['shape'] == shape and row['usable']),
               key=lambda row: (row[method], row['phase']))['phase']


def time_test(rows):
    for shape in SHAPES:
        for choice, method in (('scalar', 'scalar'), ('scalar', 'four'), ('four', 'four')):
            phase = select(rows, shape, choice)
            seconds = grid(phase)
            matrix = mix(records(shape, seconds), 'difference') / SPAN
            inverse = scalar(matrix) if method == 'scalar' else solve(matrix).inverse
            reader = Reader('difference', SPAN, np.arange(4), inverse)
            for shift in SHIFTS:
                channels = records(shape, seconds + shift * 1e-6)
                yield dict(shape=shape, choice=choice, method=method, phase=phase, shift_us=shift,
                           max_weight=abs(inverse).max(), **audit(reader, channels))