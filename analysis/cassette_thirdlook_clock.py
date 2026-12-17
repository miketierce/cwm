"""R386-R387. One allowed counterexample suffices to rule out a clock schedule."""

from itertools import combinations

import numpy as np

from analysis.cassette_cyclefold_reader import GRID
from analysis.cassette_cyclefold_repeat import leak
from analysis.cassette_cyclefold_select import POLES
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_thirdlook import ORIGINAL, PICKS, PRIOR, TRAIN, TRIPLES, alternatives, assess, sparse
from simulations.cassette_cyclefold import LAPS


SUPPORTS = np.asarray(TRIPLES)
HARDEST = (1, 7, 15)
FOCUS = (7, 16, 19)


def legacy(signals):
    for index in GRID:
        values = signals[:, :, index]
        low = adc(values - NOISE).max(axis=1)
        high = adc(values + NOISE).min(axis=1)
        diff = abs(np.diff(values, axis=1))[:, 0]
        yield dict(sample=index, original=int(index in PICKS), minimum=diff.min(), maximum=diff.max(),
                   different=int(np.count_nonzero(np.diff(adc(values), axis=1))),
                   disjoint=int(np.count_nonzero(low > high)))


def quiet_match(matrix):
    if len(matrix) != 3:
        return None
    cubes = matrix[:, SUPPORTS].transpose(1, 0, 2)
    scale = abs(cubes).max(axis=2)
    scaled = cubes / np.maximum(scale[:, :, None], 1e-30)
    valid = np.flatnonzero(abs(np.linalg.det(scaled)) > 1e-10)
    if not len(valid):
        return None
    amplitudes = np.linalg.solve(scaled[valid], ((matrix @ TRAIN.center) / scale[valid])[:, :, None])[:, :, 0]
    maximum = abs(amplitudes).max(axis=1)
    for multiplier in (1., .900001):
        allowed = np.flatnonzero(maximum * multiplier <= 1.)
        if len(allowed):
            winner = allowed[maximum[allowed].argmin()]
            rival = np.zeros(LAPS)
            positions = SUPPORTS[valid[winner]]
            rival[positions] = multiplier * amplitudes[winner]
            pair = np.stack((multiplier * TRAIN.center, rival))
            if abs(matrix @ (pair[0] - pair[1])).max() <= 1e-9:
                return tuple(positions), pair
    return None


def shared(matrix, pair):
    values = pair @ matrix.T
    midpoint = adc(values.mean(axis=0))
    noise = np.clip(midpoint - values, -NOISE, NOISE)
    codes = adc(values + noise)
    same = np.array_equal(codes[0], codes[1])
    slack = .5 / CODES - abs(values + noise - codes).max()
    return same, slack, dict(pair=pair, noise=noise, codes=codes)


def ordered():
    for positions in (HARDEST, ORIGINAL):
        yield 'sparse', positions, sparse(positions)
    for entry in alternatives():
        if entry[1] not in (HARDEST, ORIGINAL):
            yield entry


def counterexample(matrix, extra):
    match = quiet_match(matrix)
    tried = 0
    solution = None
    if match is not None:
        positions, pair = match
        same, slack, evidence = shared(matrix, pair)
        if same and slack > extra:
            solution = 'quiet', positions, evidence, slack
    unresolved = 0
    if solution is None:
        for kind, positions, rival in ordered():
            trial, witness = assess(matrix, rival, extra)
            tried += 1
            if trial['passed']:
                continue
            same, slack, evidence = shared(matrix, witness['pair'])
            if same and slack > extra:
                solution = kind, positions, evidence, slack
                break
            unresolved += 1
    if solution is None:
        return dict(kind='none', support='', tried=tried, unresolved=unresolved, collision=0,
                    passed=int(not unresolved), delta=None, slack=None), None
    kind, positions, evidence, slack = solution
    pair = evidence['pair']
    delta = abs(matrix @ (pair[0] - pair[1])).max()
    if (abs(pair[0] - TRAIN.center) > TRAIN.radius + 1e-12).any() or abs(pair).max() > 1.:
        raise ValueError('inadmissible match')
    return dict(kind=kind, support=' '.join(map(str, positions)), tried=tried, unresolved=unresolved,
                collision=1, passed=0, delta=delta, slack=slack), evidence


def schedules(matrix, extra):
    for indices in combinations(GRID, 3):
        row, witness = counterexample(matrix[list(indices)], extra)
        yield dict(indices=' '.join(map(str, indices)), extension=int(set(PICKS).issubset(indices)), **row), witness


def controls():
    with np.load(PRIOR / 'detection.npz', allow_pickle=False) as archive:
        cascade = archive['cascade_32_kernel']
        original = tuple(archive['dual_32_ratios'])
    banks = {ratio: leak(ratio)[0] for ratio in POLES}
    for ratios in combinations(POLES, 3):
        matrix = np.stack([banks[ratio] for ratio in ratios])
        yield 'parallel', ratios, matrix, max(ratios) ** LAPS, set(original).issubset(ratios)
    for ratio, response in banks.items():
        yield 'cascade', (ratio,), np.stack((cascade, response)), max(.8, ratio) ** LAPS + 1e-12, True
    for size in (3, 4):
        yield 'direct', (size,), np.eye(size, LAPS) / SPAN, 0., False


def electrical():
    for name, ratios, matrix, extra, extension in controls():
        row, witness = counterexample(matrix, extra)
        yield dict(model=name, settings=' '.join(map(str, ratios)), extension=int(extension), reads=len(matrix),
                   extra=extra, **row), matrix, witness