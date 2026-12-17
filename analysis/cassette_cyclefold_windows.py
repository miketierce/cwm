"""R380. Two age-sensitive observations, one signed coincidence decision."""

from itertools import product
from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_age import THROUGH
from analysis.cassette_cyclefold_reader import HISTORY, RANGE, nominal, remainder
from analysis.cassette_cyclefold_repeat import amplitude
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import ERROR
from simulations.cassette_cyclefold import PERIOD, STEPS, response


LENGTH = 32
PICKS = np.array([7, 16])


class Coincidence(NamedTuple):
    picks: np.ndarray
    orientation: np.ndarray
    thresholds: np.ndarray
    span: float

    def accepts(self, samples):
        oriented = CODES * samples * self.orientation
        return np.all(oriented > self.thresholds, axis=-1) | np.all(-oriented > self.thresholds, axis=-1)


def envelopes(matrix):
    current = matrix[:, :LENGTH]
    older = abs(matrix[:, LENGTH:]).sum(axis=1)
    strength = amplitude(LENGTH)
    spread = .1 * strength * abs(current).sum(axis=1)
    minimum = strength * current.sum(axis=1) - spread - older
    singleton = abs(current) + older[:, None]
    alternate = strength * abs(current @ (-1.) ** np.arange(LENGTH)) + spread + older
    return minimum, np.column_stack((singleton, alternate))


def code_limits(matrix, extra):
    minimum, rivals = envelopes(matrix)
    low = np.rint((minimum - NOISE - extra) * CODES).astype(int)
    high = np.rint((rivals + NOISE + extra) * CODES).astype(int)
    return low, high


def candidates(matrix, extra):
    minimum, rivals = envelopes(matrix)
    low, high = code_limits(matrix, extra)
    for split, alternate in product(range(1, LENGTH), (0, 1)):
        assignment = np.r_[(np.arange(LENGTH) < split).astype(int), alternate]
        largest = np.array([rivals[index, assignment == index].max() for index in (0, 1)])
        highest = np.array([high[index, assignment == index].max() for index in (0, 1)])
        thresholds = (low + highest) // 2
        gaps = minimum - largest - 2 * (ERROR + extra)
        yield dict(split=split, alternate=alternate, first_min=low[0], second_min=low[1],
                   first_max=highest[0], second_max=highest[1], first=thresholds[0], second=thresholds[1],
                   first_gap=gaps[0], second_gap=gaps[1], gap=gaps.min(), passed=int(np.all(low > highest)))


def choose(matrix, extra):
    options = list(candidates(matrix, extra))
    best = min(options, key=lambda row: (-row['gap'], row['split'], row['alternate']))
    return [dict(**row, selected=int(row is best)) for row in options], best


def design(wave):
    matrix, span = nominal(wave)
    samples = matrix[PICKS]
    orientation = np.sign(samples[:, :LENGTH].sum(axis=1))
    options, best = choose(samples * orientation[:, None], remainder() / span)
    if not best['passed']:
        raise ValueError('nominal thresholds unavailable')
    program = Coincidence(PICKS, orientation, np.array([best['first'], best['second']]), span)
    return options, program


def margins(program, matrix, extra):
    low, high = code_limits(matrix * program.orientation[:, None], extra)
    affirmative = low - program.thresholds - .5
    negative = (program.thresholds[:, None] + .5 - high).max(axis=0)
    return affirmative, negative


def mechanisms(program):
    for bending, mass, drag in product((False, True), (.01, 1.), (.01, 1.)):
        segment = DEVICE._replace(line=DEVICE.line._replace(diameter_um=10. if bending else 0.,
                                                           mass_us=(mass, mass), drag=(.02 * drag, .02 * drag)))
        matrix = response(segment).sample(-HISTORY * PERIOD) / program.span
        extra = remainder(segment) / program.span
        fine = None
        if (mass == drag == .01) or (bending and mass == drag == 1.):
            finer = response(segment, steps=2 * STEPS).sample(-HISTORY * PERIOD) / program.span
            fine = np.linalg.norm(finer - matrix, ord=np.inf)
        yield from describe(program, matrix, extra, 'guide', int(bending), mass, drag, fine)
    reference = response(DEVICE).sample(np.array([0.])) / program.span
    yield from describe(program, reference * THROUGH ** HISTORY, THROUGH ** len(HISTORY), 'geometric', 0, 0., 0., None)


def describe(program, matrix, extra, label, bending, mass, drag, fine):
    peak = np.linalg.norm(matrix, ord=np.inf) + NOISE + extra
    captured = matrix[program.picks]
    positive, negative = margins(program, captured, extra)
    margin = min(positive.min(), negative.min())
    oriented = captured * np.sign(captured[:, :LENGTH].sum(axis=1))[:, None]
    scale = 1.10 * (peak - NOISE)
    _, diagnostic = choose(oriented / scale, extra / scale)
    for index, row in enumerate(captured):
        yield dict(model=label, bend=bending, mass=mass, drag=drag, sample=program.picks[index],
                   now=row[0], maximum=abs(row).max(), peak_turn=abs(row).argmax(),
                   early=abs(row[:4]).sum(), later=abs(row[4:LENGTH]).sum(), older=abs(row[LENGTH:]).sum(),
                   peak=peak, overload=int(peak >= RANGE), uncertainty=extra, fine=fine,
                   margin_codes=margin, passed=int(peak < RANGE and margin > 0.), recompiled=diagnostic['gap']), row