"""R366. Separate a two-lap sum from recovery of an individual lap."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, adc
from analysis.cassette_rendezvous import solve
from analysis.cassette_stencil_echo import TARGET, curvature, images
from analysis.cassette_stencil_layout import MARGIN, instants
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import TICK, Segment, waves


PERIOD = 37
GAP = 22
PHASES = np.arange(16, 49) / 8.
DEVICE = Segment(gap=GAP * TICK)
OLDER = curvature(INDICES + PERIOD)
MEAN = (TARGET + OLDER) / 2
EXAMPLES = dict(pair=(.5, .5), recent=(1., 0.), earlier=(0., 1.), reverse=(.5, -.5), quiet=(0., 0.))


def histories():
    return np.stack([recent * np.sign(TARGET[0]) + old * np.sign(OLDER[0]) for recent, old in EXAMPLES.values()])


def banks():
    center = images(GAP)
    yield 'instant', MARGIN * np.linalg.norm(center, ord=np.inf), [(2., center)]
    times = np.r_[SAMPLES, instants(GAP, PHASES).ravel()]
    string = images(GAP, filtered=True, samples=times)
    beam = next(waves(DEVICE, ['ordinary'])).sample(times)[0]
    for name, data in (('string', string), ('loaded', beam)):
        span = MARGIN * np.linalg.norm(data, ord=np.inf)
        timed = data[len(SAMPLES):].reshape(len(PHASES), 4, -1)
        yield name, span, [(-1., data[:len(SAMPLES)]), *zip(PHASES, timed)]


def limits():
    for name, span, readings in banks():
        for phase, values in readings:
            matrix = values / span
            peak = np.linalg.norm(matrix, ord=np.inf) + NOISE
            if peak >= 1 - 2. ** -BITS:
                raise ValueError('overloaded two-lap comparison')
            for job, target in (('local', TARGET), ('mean', MEAN)):
                fit = solve(matrix, target)
                yield dict(model=name, phase=phase, reads=len(values), request=job, span=span, peak=peak,
                           lower=fit.lower.max(), upper=fit.upper.max(), passed=int(fit.upper.max() <= TOLERANCE)), matrix, fit


def ambiguity():
    cases = histories()
    for name, span, readings in banks():
        _, values = readings[0]
        levels = cases @ values.T / span
        codes = adc(levels)
        for index, label in enumerate(EXAMPLES):
            other = 4 if label in ('reverse', 'quiet') else 0
            comparison = abs(levels[index] - levels[other]).max()
            yield dict(model=name, reads=len(values), event=label, reference=list(EXAMPLES)[other],
                       recent=TARGET[0] @ cases[index], earlier=OLDER[0] @ cases[index], mean=MEAN[0] @ cases[index],
                       separation=comparison, same=int(np.array_equal(codes[index], codes[other]))), codes[index]