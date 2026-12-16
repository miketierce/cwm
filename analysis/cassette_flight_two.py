"""R321. One late record, two requested intervals in a continuing stream."""

import numpy as np

from analysis.cassette_flight import TOLERANCE
from analysis.cassette_flight_history import reconstruct
from simulations.cassette_flight_guide import INDICES, combine, paths


TARGETS = np.r_[0:4, -13:-9]
POSITIONS = np.array([np.flatnonzero(INDICES == target)[0] for target in TARGETS])
STRENGTHS = (0., .01, .025, .05, .1, .15, .2, .25, .4, -.2)


def score(matrix):
    span = 1.05 * np.linalg.norm(matrix, ord=np.inf)
    scaled = matrix / (span if span else 1.)
    result = reconstruct(scaled, POSITIONS)
    recent, older = np.split(result.upper, 2)
    return dict(span=span, recent=recent.max(), earlier=older.max(), lower=result.lower.max(),
                upper=result.upper.max(), gap=abs(result.upper - result.lower).max(),
                worst=TARGETS[result.upper.argmax()], passed=int(result.upper.max() <= TOLERANCE),
                impossible=int(result.lower.max() > TOLERANCE),
                **{f'error{index}': error for index, error in enumerate(result.upper)}), result


def sweep():
    for ticks in (24, 25, 26):
        routes = paths(ticks)
        for echo in STRENGTHS:
            for name, active in (('full', routes), ('first', routes[:2])):
                matrix = combine(active, echo)
                record, result = score(matrix)
                yield dict(ticks=ticks, echo=echo, paths=name, **record), matrix, result