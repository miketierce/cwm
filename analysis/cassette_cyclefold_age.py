"""R367-R368. What is lost in the average and what can dispersion still distinguish?"""

from itertools import combinations

import numpy as np

from analysis.cassette_cyclefold import DEVICE, OLDER, PERIOD, banks
from analysis.cassette_flight import TOLERANCE
from analysis.cassette_rendezvous import solve
from analysis.cassette_stencil_echo import TARGET
from simulations.cassette_flight import SLOT
from simulations.cassette_flight_guide import INDICES


TIME = SLOT * PERIOD
DECAY = np.exp(-DEVICE.line.damping * TIME)
THROUGH = DECAY / (1. + DEVICE.line.drag[0]) ** 4
WEIGHTS = (*np.arange(20, 41) / 40., DECAY, THROUGH)
BACKGROUND = (0., .001, .01, .05, 1.)
JOBS = dict(ordered=np.eye(2), mean=np.array([[.5, .5]]), contrast=np.array([[.5, -.5]]))


def filtered():
    for name, span, rows in banks():
        if name != 'instant':
            yield name, span, rows[0][1] / span


def fading():
    for name, span, matrix in filtered():
        for ratio in WEIGHTS:
            target = (TARGET + ratio * OLDER) / (1. + ratio)
            fit = solve(matrix, target)
            yield dict(model=name, span=span, ratio=ratio, lower=fit.lower.max(), upper=fit.upper.max(),
                       passed=int(fit.upper.max() <= TOLERANCE)), matrix, fit


def templates(pattern):
    if pattern == 'single':
        return np.array([INDICES == 0, INDICES == -PERIOD], dtype=float)
    if pattern == 'triple':
        return np.sign(np.stack((TARGET[0], OLDER[0])))
    raise ValueError('unknown event pattern')


def pair_search(columns):
    for pair in combinations(range(len(columns)), 2):
        values = columns[list(pair)]
        result = solve(values, JOBS['ordered'])
        yield dict(first=pair[0], second=pair[1], upper=result.upper.max(), lower=result.lower.max(),
                   passed=int(result.upper.max() <= TOLERANCE))


def resolve(choices):
    for name, span, matrix in filtered():
        for pattern in ('single', 'triple'):
            signals = templates(pattern)
            columns = matrix @ signals.T
            other = matrix[:, ~signals.any(axis=0)]
            schedules = [np.arange(len(matrix))]
            if name == 'loaded':
                trials = [dict(pattern=pattern, **row) for row in pair_search(columns)]
                choices.extend(trials)
                best = min(trials, key=lambda item: (item['upper'], item['first'], item['second']))
                schedules.append(np.array([best['first'], best['second']]))
            for picks in schedules:
                for amplitude in BACKGROUND:
                    readings = np.column_stack((columns[picks], amplitude * other[picks]))
                    for job, original in JOBS.items():
                        target = np.pad(original, ((0, 0), (0, other.shape[1])))
                        fit = solve(readings, target)
                        yield dict(model=name, pattern=pattern, request=job, background=amplitude,
                                   reads=len(picks), indices=' '.join(map(str, picks)), span=span,
                                   lower=fit.lower.max(), upper=fit.upper.max(),
                                   passed=int(fit.upper.max() <= TOLERANCE)), readings, fit