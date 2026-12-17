"""R349. Compare the first four paths with an actual repeated packet."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_rendezvous import solve
from analysis.cassette_rendezvous_shape import SPAN
from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES, arriving
from simulations.cassette_rendezvous import LAG
from simulations.cassette_rendezvous_shape import SAMPLES


MARGIN = 2 * LAG
SCALE = 4 * SPAN
AGO = np.arange(4)[:, None] - LAG * np.arange(3)
WEIGHTS = np.array([.25, -.5, .25])


def curvature(slots=INDICES):
    links = np.equal(AGO[:, :, None], slots)
    if (links.sum(axis=-1) != 1).any():
        raise ValueError('missing or duplicated age')
    return WEIGHTS @ links


TARGET = curvature()


def images(distance, slots=INDICES, filtered=False, samples=None, truncate=False):
    if samples is None:
        samples = (distance + 2 + 4 * np.arange(4)) / RATE - WAKE
    spacing = 2 * (distance + 2 * MARGIN)
    reach = (WAKE + samples.max() - slots.min() * SLOT) * RATE - distance
    copies = 1 if truncate else int(np.floor(reach / spacing)) + 1
    offsets = distance + spacing * np.arange(copies)[:, None] + 2 * MARGIN * np.arange(3)
    starts = slots * SLOT + offsets[:, :, None] / RATE
    if filtered:
        values = arriving(starts.ravel(), samples=samples).reshape(len(samples), copies, 3, len(slots))
    else:
        fraction = np.clip((WAKE + samples[:, None, None, None] - starts) / SLOT, 0., 1.)
        values = np.sin(np.pi * fraction) ** 2
    return np.einsum('j,kijl->kl', 4 * WEIGHTS, values)


def limits():
    for prior in (64, 104):
        slots = np.r_[0:4, -prior:0, 4:12]
        target = curvature(slots)
        for distance in (21, 22, 23):
            for shortened in (False, True):
                for mode in ('instant', 'filtered', 'full'):
                    if prior > 64 and (mode != 'instant' or shortened):
                        continue
                    samples = SAMPLES if mode == 'full' else None
                    values = images(distance, slots, mode != 'instant', samples, shortened)
                    matrix = values / SCALE
                    peak = np.linalg.norm(matrix, ord=np.inf) + NOISE
                    span = SCALE if peak < 1 - 2. ** -BITS else SPAN * np.linalg.norm(values, ord=np.inf)
                    matrix = values / span
                    fit = solve(matrix, target)
                    yield dict(prior=prior, distance=distance, shortened=int(shortened), mode=mode,
                               reads=len(values), spacing_slots=(distance + 2 * MARGIN) / 2, span=span,
                               peak=peak, headroom=int(span == SCALE), lower=fit.lower.max(),
                               upper=fit.upper.max(), passed=int(fit.upper.max() <= TOLERANCE)), matrix, fit