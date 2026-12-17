"""R377. Optimize observations against the promised alternatives, not example histories."""

from itertools import combinations
from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold_age import THROUGH
from analysis.cassette_cyclefold_reader import GRID, nominal, remainder
from analysis.cassette_cyclefold_repeat import amplitude, classes, leak, nearest
from analysis.cassette_flight_history import ERROR
from simulations.cassette_cyclefold import LAPS


LENGTHS = (16, 32)
POLES = (.01, .05, .1, .15, .25, .4, .5, .6, .7, .8, THROUGH, .875, .9, .95)


class Rule(NamedTuple):
    length: int
    picks: np.ndarray
    directions: np.ndarray
    thresholds: np.ndarray
    span: np.ndarray
    ratios: tuple

    def decision(self, codes):
        projections = codes @ self.directions.T
        return np.maximum((projections - self.thresholds).min(axis=-1),
                          (-projections - self.thresholds).min(axis=-1)) > 0.


def single_pole(length):
    low = .9 * amplitude(length)
    ratio = (1. / ((2 + low) * length)) ** (1. / (length - 1))
    persistent = low * (1 - ratio ** length) - ratio ** length
    isolated = 1. - ratio + ratio ** length
    return dict(length=length, minimum=low, ratio=ratio, train_low=persistent, isolated_high=isolated,
                best_gap=persistent - isolated)


def directions(matrix):
    axes = np.eye(len(matrix))
    if len(matrix) == 2:
        corners = np.column_stack((matrix[1], -matrix[0]))
        size = abs(corners).sum(axis=1)
        nonzero = size > 0.
        axes = np.vstack((axes, corners[nonzero] / size[nonzero, None]))
    elif len(matrix) != 1:
        raise ValueError('expected one or two samples')
    return np.vstack((axes, -axes))


def gaps(matrix, length, tail):
    normals = directions(matrix)
    coefficients = normals @ matrix
    current = coefficients[:, :length]
    unknown = abs(coefficients[:, length:]).sum(axis=1)
    event = amplitude(length)
    scatter = .1 * event * abs(current).sum(axis=1)
    alternate = event * (current @ (-1.) ** np.arange(length))
    lower = event * current.sum(axis=1) - scatter - unknown
    alternatives = np.column_stack((abs(current), scatter - alternate, scatter + alternate)) + unknown[:, None]
    distance = ((lower[:, None] - alternatives) / 2).max(axis=0)
    return np.maximum(distance, 0.) - (ERROR + tail)


def choose(matrix, length, tail, size):
    candidates = []
    for indices in combinations(GRID, size):
        penalties = gaps(matrix[list(indices)], length, tail)
        candidates.append(dict(length=length, reads=size, first=indices[0], last=indices[-1],
                               margin=penalties.min(), passed=int(penalties.min() > 1e-10)))
    return candidates


def compile_rule(length, matrix, picks, span, ratios=()):
    normals, thresholds, distances = [], [], []
    for repeated, other, _, _ in classes(length):
        margin, _, normal, _ = nearest(matrix, repeated, other)
        coefficients = normal @ matrix
        lower = coefficients @ repeated.center - abs(coefficients) @ repeated.radius
        upper = coefficients @ other.center + abs(coefficients) @ other.radius
        normals.append(normal)
        thresholds.append((lower + upper) / 2)
        distances.append(margin)
    rule = Rule(length, np.asarray(picks), np.stack(normals), np.asarray(thresholds), np.atleast_1d(span), ratios)
    return rule, np.array(distances)


def select(wave, triple):
    matrix, span = nominal(wave)
    tail = remainder() / span
    reference = {ratio: leak(ratio) for ratio in POLES}
    trials, analog, chosen, rules = [], [], [], {}
    for length in LENGTHS:
        for size in (1, 2):
            candidates = choose(matrix, length, tail, size)
            trials.extend(candidates)
            best = min(candidates, key=lambda item: (-item['margin'], item['last'], item['first']))
            if size == 2:
                pair = np.array([best['first'], best['last']])
        for slow, fast in combinations(POLES[::-1], 2):
            controls = np.stack((reference[slow][0], reference[fast][0]))
            score = gaps(controls, length, slow ** LAPS).min()
            analog.append(dict(length=length, slow=slow, fast=fast, margin=score, passed=int(score > 1e-10)))
        winner = min((row for row in analog if row['length'] == length),
                     key=lambda item: (-item['margin'], item['slow'], item['fast']))
        ratios = winner['slow'], winner['fast']
        for name, picks in (('beam2', pair), ('beam3', triple.indices), ('beam29', np.arange(len(GRID))),
                            ('dual', np.arange(2))):
            if name == 'dual':
                signals, spans = zip(*(reference[ratio] for ratio in ratios))
                values = np.stack(signals)
                budget = ERROR + max(ratios) ** LAPS
                rule, margins = compile_rule(length, values, picks, spans, ratios)
                check = winner['margin']
            else:
                values = matrix[picks]
                budget = ERROR + tail
                rule, margins = compile_rule(length, values, picks, span)
                check = best['margin'] if name == 'beam2' else None
            score = margins.min() - budget
            if check is not None and abs(score - check) > 1e-6:
                raise ValueError('direction search disagrees with LP')
            rules[length, name] = rule
            chosen.append(dict(plan=name, length=length, reads=len(picks), indices=' '.join(map(str, picks)),
                               slow=ratios[0] if name == 'dual' else None, fast=ratios[1] if name == 'dual' else None,
                               margin=score, passed=int(score > 1e-10), comparisons=len(margins)))
    return trials, analog, chosen, rules