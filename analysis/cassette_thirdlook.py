"""R385. An at-most-three event rival under arbitrary older motion."""

from itertools import combinations

import numpy as np

from analysis.cassette_cyclefold_reader import RANGE, remainder
from analysis.cassette_cyclefold_repeat import Box, classes, collision, nearest
from analysis.cassette_cyclefold_study import OUTPUT as PRIOR
from analysis.cassette_cyclefold_windows import LENGTH, PICKS
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import ERROR, adc
from simulations.cassette_cyclefold import LAPS


TRIPLES = tuple(combinations(range(LENGTH), 3))
ORIGINAL = (0, 6, 9)
TRAIN = next(classes(LENGTH))[0]


def original():
    with np.load(PRIOR / 'running.npz', allow_pickle=False) as archive:
        matrix = archive['single']
    with np.load(PRIOR / 'detection.npz', allow_pickle=False) as archive:
        span = float(archive['windows_span'])
        np.testing.assert_array_equal(archive['windows_picks'], PICKS)
    extra = remainder() / span
    if np.linalg.norm(matrix, ord=np.inf) + NOISE + extra >= RANGE:
        raise ValueError('original cold guard exceeded')
    return matrix, extra


def sparse(positions):
    if (not 1 <= len(positions) <= 3 or len(set(positions)) != len(positions)
            or min(positions) < 0 or max(positions) >= LENGTH):
        raise ValueError('expected one to three distinct recent slots')
    radii = np.ones(LAPS)
    radii[:LENGTH] = 0.
    radii[list(positions)] = 1.
    return Box(np.zeros(LAPS), radii)


def alternatives():
    for positions in TRIPLES:
        yield 'sparse', positions, sparse(positions)
    for _, other, kind, polarity in classes(LENGTH):
        if kind == 'alternate':
            yield kind, (polarity,), other


def assess(matrix, other, extra):
    margin, distance, direction, pair = nearest(matrix, TRAIN, other)
    transfer = direction @ matrix
    low = transfer @ TRAIN.center - abs(transfer) @ TRAIN.radius
    high = transfer @ other.center + abs(transfer) @ other.radius
    cost = (ERROR + extra) * abs(direction).sum()
    gap = (low - high) / 2 - cost
    if abs(gap + cost - margin) > 1e-8:
        raise ValueError('dual gap not reproduced')
    same, noise, codes = collision(pair @ matrix.T)
    separated = gap > 1e-10
    if same and separated:
        raise ValueError('conflicting evidence')
    return dict(distance=distance, margin=margin, budget=cost, gap=gap, threshold=(low + high) / 2,
                passed=int(separated), collision=int(same)), dict(pair=pair, noise=noise, codes=codes, direction=direction)


def screen(matrix, extra):
    for kind, support, rival in alternatives():
        result, evidence = assess(matrix, rival, extra)
        yield dict(kind=kind, positions=' '.join(map(str, support)), **result), evidence


def replay():
    with np.load(PRIOR / 'window_1.npz', allow_pickle=False) as archive:
        matrices = archive['live1_matrix']
    for index, matrix in enumerate(matrices):
        pair = matrix[PICKS]
        factors = np.linalg.solve(np.column_stack((pair[:, 0], pair[:, 6] + pair[:, 9])), pair @ TRAIN.center)
        rival = np.zeros(LAPS)
        rival[list(ORIGINAL)] = factors[[0, 1, 1]]
        signals = np.stack((TRAIN.center, rival)) @ matrix.T
        codes = adc(signals)
        if abs(rival).max() > 1. or not np.array_equal(codes[0, PICKS], codes[1, PICKS]):
            raise ValueError('prior three-event match changed')
        yield dict(fixture=index, first=factors[0], later=factors[1], early=int(2048 * codes[0, PICKS[0]]),
                   late=int(2048 * codes[0, PICKS[1]]), equal=int(np.count_nonzero(codes[0] == codes[1]))), signals