"""R389. Offset the travel period to turn successive ages into different arrival times."""

from itertools import product
from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import ERROR
from analysis.cassette_stencil_layout import MARGIN
from analysis.cassette_thirdlook import LENGTH, TRAIN
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, WINDOW, decay, response
from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import TICK


SLIPS = (-8, -7, -6, -5, -4, 4, 5, 6, 7, 8)
FIRST = (15, 17, 19)
LOSS = (30., 75., 120., 180., 240.)
AGES = np.arange(4)


class Windows(NamedTuple):
    picks: np.ndarray
    signs: np.ndarray
    thresholds: np.ndarray
    span: float

    def decision(self, values):
        signed = CODES * values * self.signs
        return np.all(signed > self.thresholds, axis=-1) | np.all(-signed > self.thresholds, axis=-1)


def layout(slip, first, damping):
    length = (PERIOD * RATE + slip) * TICK / 2
    gap = (first + max(0., -3 * slip)) * TICK
    side = (length - gap) / 2
    if min(gap, side) <= 0.:
        raise ValueError('impossible port spacing')
    return DEVICE._replace(line=DEVICE.line._replace(damping=damping), left=side, gap=gap, right=side)


def extent(proof, spacing=PERIOD):
    retained = max(64, 32 * int(np.ceil(30 / (32 * spacing * proof.rate))))
    window = max(retained + 32, 32 * int(np.ceil(40 / (32 * PERIOD * proof.rate))))
    return min(retained, LAPS), min(window, WINDOW)


def impulse(segment, full=False, steps=STEPS):
    proof = decay(segment)
    retained, window = (LAPS, WINDOW) if full else extent(proof)
    wave = response(segment, steps=steps, window=window)
    data = wave.sample(-PERIOD * np.arange(retained))
    older = proof.tail(WAKE + PERIOD * retained - SLOT, PERIOD)
    extra = older + proof.alias(wave.period, 0., retained) + ALLOWANCE
    span = MARGIN * (np.linalg.norm(data, ord=np.inf) + extra)
    return data / span, span, extra / span


def limits(oriented):
    current = oriented[:, :LENGTH]
    older = abs(oriented[:, LENGTH:]).sum(axis=1)
    scatter = abs(current) @ TRAIN.radius[:LENGTH]
    low = current @ TRAIN.center[:LENGTH] - scatter - older
    alternating = current @ (TRAIN.center[:LENGTH] * (-1.) ** np.arange(LENGTH))
    high = np.empty((len(oriented), len(AGES)))
    for age in AGES:
        others = np.delete(abs(current), age, axis=1)
        high[:, age] = np.partition(others, -3, axis=1)[:, -3:].sum(axis=1) + older
    return low, high, alternating, scatter + older


def compile_windows(matrix, span, extra):
    orientation = np.where(matrix[:, :LENGTH].sum(axis=1) >= 0., 1., -1.)
    low, high, alternating, radius = limits(matrix * orientation[:, None])
    gaps = low[:, None] - high - 2 * (ERROR + extra)
    picks = gaps.argmax(axis=0)
    smallest = np.rint((low[picks] - NOISE - extra) * CODES).astype(int)
    largest = np.rint((high[picks, AGES] + NOISE + extra) * CODES).astype(int)
    thresholds = np.maximum(0, (smallest + largest) // 2)
    program = Windows(picks, orientation[picks], thresholds, span)
    alternate = np.max(thresholds[:, None] - np.rint(CODES * (
        alternating[picks, None] * np.array([-1., 1.]) + radius[picks, None] + NOISE + extra)), axis=0).min()
    peak = np.linalg.norm(matrix, ord=np.inf) + extra + NOISE
    distinct = len(np.unique(picks)) == len(picks)
    passes = distinct and (smallest > thresholds).all() and (largest <= thresholds).all() and alternate >= 0.
    row = dict(span=span, extra=extra, guard=peak, turns=matrix.shape[1], gap=gaps[picks, AGES].min(),
               latest_us=(WAKE + SAMPLES[picks].max()) * 1e6, distinct=int(distinct), alternating=alternate,
               indices=' '.join(map(str, picks)), thresholds=' '.join(map(str, thresholds)),
               passed=int(passes and peak < RANGE))
    details = []
    for age, index in enumerate(picks):
        details.append(dict(age=age, sample=index, peak_turn=abs(matrix[index]).argmax(), sign=orientation[index],
                            strongest=abs(matrix[index]).max(), target=matrix[index, age],
                            train=low[index], absent=high[index, age], gap=gaps[index, age],
                            low=smallest[age], high=largest[age], threshold=thresholds[age]))
    return row, details, program


def survey():
    configurations = [(0, 22, loss) for loss in LOSS] + list(product(SLIPS, FIRST, LOSS))
    for slip, first, loss in configurations:
        segment = layout(slip, first, loss)
        matrix, span, extra = impulse(segment)
        result, details, program = compile_windows(matrix, span, extra)
        yield dict(slip=slip, first=first, loss=loss, length_mm=segment.length * 1e3, side_mm=segment.left * 1e3,
                   direct_mm=segment.gap * 1e3, **result), details, program, matrix


def rank(row):
    return -row['passed'], -row['gap'], row['loss'], row['length_mm'], row['latest_us']