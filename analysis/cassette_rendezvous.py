"""R329. Recover a selected function of a stream, not necessarily its inputs."""

from typing import NamedTuple

import numpy as np
from scipy.linalg import qr
from scipy.optimize import linprog

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR, Reconstruction, adc
from analysis.cassette_flight_taps import ring
from analysis.cassette_flight_tolerance import KEPT, TARGET
from analysis.cassette_flight_two import TARGETS
from simulations.cassette_rendezvous import COMMON, DIFFERENCE, GEOMETRIES, pair


COUNTS = (4, 5, 6, 7, 8, 12, 16, 29)
MODES = ('difference', 'sum', 'separate')
REQUESTS = dict(change=DIFFERENCE, common=COMMON, originals=TARGET)


class Reader(NamedTuple):
    mode: str
    span: float
    indices: np.ndarray
    inverse: np.ndarray

    def measure(self, channels):
        return mix(channels, self.mode)[self.indices] / self.span


def mix(channels, mode):
    if mode == 'ring':
        return channels
    if mode == 'separate':
        return np.vstack(channels)
    if mode not in ('sum', 'difference'):
        raise ValueError('unknown combiner')
    return (channels[0] + (1 if mode == 'sum' else -1) * channels[1]) / 2


def bound(matrix, inverse, target=DIFFERENCE):
    return abs(inverse @ matrix - target).sum(axis=1) + ERROR * abs(inverse).sum(axis=1)


def solve(matrix, target=DIFFERENCE):
    if matrix.shape[1] != target.shape[1] or not np.isfinite(matrix).all():
        raise ValueError('invalid observation matrix')
    constraints = np.vstack((matrix, -matrix)) / ERROR
    witnesses, inverse = [], []
    for objective in target:
        fit = linprog(-objective, A_ub=constraints, b_ub=np.ones(len(constraints)),
                      bounds=(-1., 1.), method='highs',
                      options=dict(primal_feasibility_tolerance=1e-9, dual_feasibility_tolerance=1e-9))
        if not fit.success:
            raise ValueError(fit.message)
        upper, lower = np.split(-fit.ineqlin.marginals, 2)
        inverse.append((upper - lower) / ERROR)
        factor = max(1., abs(fit.x).max(), abs(matrix @ fit.x).max() / ERROR)
        witnesses.append(fit.x * ((1 - 1e-8) / factor))
    inverse, witnesses = np.stack(inverse), np.stack(witnesses)
    signal = witnesses @ matrix.T
    residual = signal - np.clip(signal, -NOISE, NOISE)
    if adc(residual).any() or adc(-residual).any() or abs(witnesses).max() > 1.:
        raise ValueError('invalid opposing histories')
    lower = np.diag(witnesses @ target.T)
    upper = bound(matrix, inverse, target)
    if np.max(abs(upper - lower)) > 1e-6:
        raise ValueError(f'inconsistent minimax bounds for {matrix.shape}: {lower}, {upper}')
    return Reconstruction(inverse, witnesses, lower, upper)


def schedule(channels, mode, count):
    if mode == 'ring':
        return TARGETS + 13
    if count == 'peaks':
        groups = channels if mode == 'separate' else channels[:1]
        positions = [abs(channel @ TARGET[4 * index:4 * index + 4].T).argmax(axis=0) + index * KEPT
                     for index, channel in enumerate(groups)]
    else:
        if not 1 <= count <= KEPT:
            raise ValueError('invalid number of samples')
        groups = channels if mode == 'separate' else mix(channels, mode)[None]
        positions = [np.sort(qr(group.T, mode='economic', pivoting=True)[2][:count]) + index * KEPT
                     for index, group in enumerate(groups)]
    indices = np.concatenate(positions)
    if len(np.unique(indices)) != len(indices):
        raise ValueError('duplicate sample address')
    return indices


def compile_reader(channels, mode, count, target=DIFFERENCE):
    matrix = mix(channels, mode)
    span = 1.05 * np.linalg.norm(matrix, ord=np.inf)
    indices = schedule(channels, mode, count)
    fit = solve(matrix[indices] / span, target)
    return Reader(mode, span, indices, fit.inverse), fit


def nominal():
    plans = [(near, far, mode, count) for near, far in GEOMETRIES for mode in MODES for count in (*COUNTS, 'peaks')]
    for near, far, mode, count in (*plans, (0, 0, 'ring', 8)):
        channels = ring() if mode == 'ring' else pair(near, far)
        for name, target in REQUESTS.items():
            if name != 'change' and count != KEPT and mode != 'ring':
                continue
            reader, fit = compile_reader(channels, mode, count, target)
            matrix = reader.measure(channels)
            common = np.linalg.norm(reader.inverse @ matrix @ (2 * COMMON.T), ord=np.inf)
            yield dict(near=near, far=far, mode=mode, retained=count, request=name, span=reader.span,
                       reads=len(matrix), indices=' '.join(map(str, reader.indices)),
                       active=int((abs(reader.inverse).max(axis=0) > 1e-10).sum()), common=common,
                       lower=fit.lower.max(), upper=fit.upper.max(), gap=abs(fit.upper - fit.lower).max(),
                       passed=int(fit.upper.max() <= TOLERANCE), impossible=int(fit.lower.max() > TOLERANCE)), matrix, fit