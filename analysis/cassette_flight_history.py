"""R318. Recover a selected interval despite other unknown inputs already in flight."""

from typing import NamedTuple

import numpy as np
from scipy.optimize import linprog

from analysis.cassette_flight import DISTANCES, NOISE, TOLERANCE
from simulations.cassette_flight import END, FAST, RATE, WAKE, late_matrix, plate, read
from simulations.cassette_flight_controls import LENGTH, SPEED, line, lobes, resonators
from simulations.cassette_flight_guide import DELAYS, RETURNS, combine, paths
from simulations.cassette_flight_open import direct_matrix


HISTORY = (0, 4, 16, 64)
BITS = 12
ERROR = NOISE + 2. ** -BITS


class Reconstruction(NamedTuple):
    inverse: np.ndarray
    witnesses: np.ndarray
    lower: np.ndarray
    upper: np.ndarray


def adc(values, bits=BITS):
    limit = 2 ** (bits - 1)
    codes = np.rint(values * limit)
    if np.any((codes < -limit) | (codes >= limit)):
        raise ValueError('receiver overload')
    return codes / limit


def recover(matrix):
    if matrix.ndim != 2 or matrix.shape[1] < 4 or not np.isfinite(matrix).all():
        raise ValueError('need four target columns and finite history')
    return reconstruct(matrix, np.arange(4))


def reconstruct(matrix, indices):
    count, size = matrix.shape
    indices = np.asarray(indices)
    if (indices.ndim != 1 or not len(indices) or not np.issubdtype(indices.dtype, np.integer)
            or len(set(indices)) != len(indices) or np.any((indices < 0) | (indices >= size))):
        raise ValueError('invalid target indices')
    constraints = np.vstack((matrix, -matrix)) / ERROR
    targets = np.zeros((len(indices), size))
    targets[np.arange(len(indices)), indices] = 1.
    inverse, witnesses = [], []
    for objective in targets:
        fit = linprog(-objective, A_ub=constraints, b_ub=np.ones(2 * count), bounds=(-1., 1.), method='highs')
        if not fit.success:
            raise ValueError(fit.message)
        prices = -fit.ineqlin.marginals
        inverse.append((prices[:count] - prices[count:]) / ERROR)
        scale = max(1., abs(fit.x).max(), abs(matrix @ fit.x).max() / ERROR)
        witnesses.append(fit.x * ((1 - 1e-8) / scale))
    inverse, witnesses = np.stack(inverse), np.stack(witnesses)
    lower = witnesses[np.arange(len(indices)), indices]
    upper = abs(inverse @ matrix - targets).sum(axis=1) + ERROR * abs(inverse).sum(axis=1)
    signal = witnesses @ matrix.T
    residual = signal - np.clip(signal, -NOISE, NOISE)
    if adc(residual).any() or adc(-residual).any() or abs(witnesses).max() > 1.:
        raise ValueError('infeasible indistinguishability witness')
    if (lower > upper + 1e-8).any() or abs(upper - lower).max() > 1e-6:
        raise ValueError('primal and dual disagree')
    return Reconstruction(inverse, witnesses, lower, upper)


def block(name, lag, velocity=False):
    wake = WAKE + lag * END
    if name.startswith('plate'):
        return read(late_matrix(plate(int(name[5:])), wake, velocity=velocity))
    if name == 'open72':
        return direct_matrix(72, wake=wake, order=64 if lag else 128, velocity=velocity)
    if name.startswith('modes'):
        return resonators(quality=float(name[5:]), wake=wake, velocity=velocity)
    if velocity:
        raise ValueError('no velocity control for this path')
    if name == 'line':
        return line(LENGTH / SPEED, wake)
    if name == 'wire':
        return line(LENGTH / FAST, wake)
    if name == 'ring4':
        return lobes((np.arange(1, 16, 4) + .5) / RATE + lag * END)
    raise ValueError('unknown history path')


def matrices():
    names = (*(f'plate{distance}' for distance in DISTANCES), 'open72', 'line', 'wire', 'modes10', 'modes300', 'ring4')
    for name in names:
        complete = np.column_stack([block(name, lag) for lag in range(1 + max(HISTORY) // 4)])
        span = 1.05 * np.linalg.norm(complete, ord=np.inf)
        yield name, complete, span if span else 1.


def velocity_paths():
    for name in ('plate6', 'plate36', 'plate72', 'open72', 'modes10', 'modes300'):
        complete = np.column_stack([block(name, lag, True) for lag in range(1 + max(HISTORY) // 4)])
        yield name, complete, 1.05 * np.linalg.norm(complete, ord=np.inf)


def ranged(name, matrix):
    for count in HISTORY:
        path = matrix[:, :4 + count]
        span = 1.05 * np.linalg.norm(path, ord=np.inf)
        if not span:
            span = 1.
        result = recover(path / span)
        yield dict(design=name, prior=count, span=span, lower=result.lower.max(), upper=result.upper.max(),
                   passed=int(result.upper.max() <= TOLERANCE), impossible=int(result.lower.max() > TOLERANCE))


def assessments(name, matrix, span):
    for count in HISTORY:
        measured = matrix[:, :4 + count] / span
        result = recover(measured)
        yield dict(design=name, prior=count, span=span, before=4 if name == 'ring4' else 0,
                   after=0 if name == 'ring4' else len(matrix), lower=result.lower.max(), upper=result.upper.max(),
                   gap=abs(result.upper - result.lower).max(), impossible=int(result.lower.max() > TOLERANCE),
                   passed=int(result.upper.max() <= TOLERANCE),
                   **{f'error{index}': value for index, value in enumerate(result.upper)}), result


def guides():
    for ticks in DELAYS:
        routes = paths(ticks)
        for echo in RETURNS:
            for name, active in (('full', routes), ('first', routes[:2])):
                raw = combine(active, echo)
                span = 1.05 * np.linalg.norm(raw, ord=np.inf)
                result = recover(raw / span)
                yield dict(ticks=ticks, speed=LENGTH * RATE / ticks, echo=echo, paths=name,
                           routes=len(active), span=span, lower=result.lower.max(), upper=result.upper.max(),
                           gap=abs(result.upper - result.lower).max(), passed=int(result.upper.max() <= TOLERANCE),
                           impossible=int(result.lower.max() > TOLERANCE)), raw, result