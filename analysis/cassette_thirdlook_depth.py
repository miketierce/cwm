"""R393-R394. Separate a lower bound on observations from amplitude fidelity."""

import numpy as np

from analysis.cassette_cyclefold_running import score
from analysis.cassette_flight import TOLERANCE
from analysis.cassette_flight_history import ERROR
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_thirdlook_clock import schedules
from analysis.cassette_thirdlook_walk import AGES
from simulations.cassette_cyclefold import LAPS, PERIOD
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


STRENGTHS = np.eye(len(AGES), LAPS)


def triples(name, matrix, extra, selected=()):
    chosen = set(selected)
    for row, witness in schedules(matrix, extra):
        picks = set(map(int, row['indices'].split()))
        missing = chosen - picks if picks <= chosen else set()
        fourth = next(iter(missing)) if len(missing) == 1 else None
        separation = None
        if witness is not None and fourth is not None:
            positive, negative = witness['pair']
            separation = abs(matrix[fourth] @ (positive - negative))
            if separation <= 2 * (ERROR + extra):
                raise ValueError('fourth time did not resolve a three-read match')
        yield dict(plan=name, fourth=fourth, separation=separation, extra=extra, **row), witness


def diagonal(matrix, extra):
    own = np.diag(matrix[:, :4])
    if np.any(abs(own) < 1e-12):
        raise ValueError('age has no direct sensitivity')
    interference = abs(matrix).sum(axis=1) - abs(own)
    bound = (interference + ERROR + extra) / abs(own)
    for age in AGES:
        yield dict(age=age, own=own[age], other=interference[age], upper=bound[age],
                   passed=int(bound[age] <= TOLERANCE))


def strengths(original, uncertainty, short, designs, arrays, frozen):
    for name, design in (('aligned', None), *designs.items()):
        if design is None:
            matrix, extra, picks = original, uncertainty, short.picks
        else:
            matrix, picks = arrays[name + '_matrix'], design.program.picks
            extra = next(row['extra'] for row in frozen if row['plan'] == name)
        for chosen in (picks, np.arange(len(matrix))):
            yield name, matrix[chosen], extra
    yield 'marked', STRENGTHS / SPAN, 0.
    ages = WAKE + SAMPLES[:4] + AGES * PERIOD - SLOT / 2
    yield 'hold', np.exp(-ages[:, None] / .1) * STRENGTHS / SPAN, .0051


def recover(configurations, diagonals):
    for name, matrix, extra in configurations:
        result, fit = score(matrix, STRENGTHS, extra, 0.)
        if len(matrix) == 4:
            diagonals.extend(dict(plan=name, **row) for row in diagonal(matrix, extra))
        yield dict(plan=name, reads=len(matrix), **result), matrix, fit