"""R314. Can an entirely late record answer an earlier-history query?"""

import numpy as np
from scipy.optimize import linprog

from simulations.cassette_flight import BETA, DISTANCES, late_matrix, plate, read
from simulations.cassette_flight_open import direct_matrix


NOISE = 1e-4
TOLERANCE = .05


def metrics(matrix):
    singular = np.linalg.svd(matrix, compute_uv=False)
    rank = np.linalg.matrix_rank(matrix)
    decoder = np.linalg.pinv(matrix)
    normalized = matrix / np.maximum(np.linalg.norm(matrix, axis=0), np.finfo(float).tiny)
    bias = np.linalg.norm(decoder @ matrix - np.eye(4), ord=np.inf)
    gain = np.linalg.norm(decoder, ord=np.inf)
    bound = bias + NOISE * gain
    return dict(rank=rank, peak=abs(matrix).max(), smallest=singular[-1], largest=singular[0],
                overlap=abs(normalized.T @ normalized - np.eye(4)).max(), bias=bias, gain=gain,
                bound=bound, passed=int(rank == 4 and bound <= TOLERANCE))


def apertures():
    for distance in DISTANCES:
        for order in (1, 2, 3):
            field = plate(distance, order)
            matrix = read(late_matrix(field))
            yield dict(mm=distance, order=order, modes=len(field.frequencies), **metrics(matrix))


def open_paths():
    for distance, factor in ((0, 1.), (6, 1.), (36, 1.), (72, .25), (72, 1.), (72, 4.), (72, 16.)):
        order = 384 if factor < 1. else 128
        fine = direct_matrix(distance, BETA * factor, order=order)
        coarse = direct_matrix(distance, BETA * factor, order=256 if factor < 1. else 64)
        peak = np.linalg.norm(fine, ord=np.inf)
        normalized = metrics(fine / peak)
        yield dict(mm=distance, beta_factor=factor, speed_factor=np.sqrt(factor), order=order,
                   quadrature=abs(fine - coarse).max(), span=peak, unit_bound=normalized['bound'],
                   unit_pass=normalized['passed'], **metrics(fine)), fine


def ambiguity(matrix, noise=NOISE):
    if matrix.ndim != 2 or matrix.shape[1] != 4 or noise <= 0.:
        raise ValueError('expected four input columns and positive noise')
    constraints = np.vstack((matrix, -matrix)) / noise
    witnesses = []
    for objective in np.eye(4):
        fit = linprog(-objective, A_ub=constraints, b_ub=np.ones(len(constraints)), bounds=(-1., 1.), method='highs')
        if not fit.success:
            raise ValueError(fit.message)
        scale = max(1., abs(fit.x).max(), abs(matrix @ fit.x).max() / noise)
        witnesses.append(fit.x * ((1 - 1e-9) / scale))
    return np.stack(witnesses)


def limits(designs):
    for name, matrix in designs.items():
        peak = np.linalg.norm(matrix, ord=np.inf)
        for units, scale in (('raw', 1.), ('unit', peak if peak else 1.)):
            response = matrix / scale
            witnesses = ambiguity(response)
            radii = np.diag(witnesses)
            index = int(radii.argmax())
            worst = witnesses[index]
            observed = abs(response @ worst).max()
            summary = metrics(response)
            if observed > NOISE or radii.max() > summary['bound'] + 1e-7:
                raise ValueError('invalid history witness')
            yield dict(design=name, units=units, span=scale, coordinate=index, radius=radii.max(),
                       impossible=int(radii.max() > TOLERANCE), residual=observed,
                       **{f'input{slot}': value for slot, value in enumerate(worst)},
                       **{f'radius{slot}': value for slot, value in enumerate(radii)}, **summary)