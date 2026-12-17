"""R378. One absolute-code comparison of a physical, generally non-geometric age kernel."""

from itertools import combinations_with_replacement
from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold_control import pulse_area, settling
from analysis.cassette_cyclefold_reader import GRID, HISTORY, RANGE, nominal, remainder
from analysis.cassette_cyclefold_repeat import amplitude
from analysis.cassette_cyclefold_select import LENGTHS, POLES
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import BITS, ERROR, adc
from analysis.cassette_stencil_layout import MARGIN
from simulations.cassette_cyclefold import FILTER_BOUND, PERIOD, POLES as FILTER_POLES, RESIDUES
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


CODES = 2 ** (BITS - 1)


class Threshold(NamedTuple):
    length: int
    index: int
    threshold: int
    span: float
    ratios: tuple


def double(rate, ages, times, cutoff):
    poles = FILTER_POLES * (2 * np.pi * cutoff)
    residues = RESIDUES * (2 * np.pi * cutoff)
    rise = settling(rate, times, cutoff)
    transient = np.exp(np.outer(times, poles + rate)) - 1.
    slope = np.exp(-rate * times) * ((times[:, None] - transient / (poles + rate)) @ (residues / (poles + rate))).real
    frequency = 2 * np.pi / SLOT
    derivative = SLOT / -np.expm1(-rate * SLOT) - 2 * rate / (frequency ** 2 + rate ** 2)
    scale = pulse_area(rate) * np.exp(-rate * ages)
    return scale * (rise[:, None] * (1 + rate * (ages - derivative)) - rate * slope[:, None])


def cascade(rates, starts, wake=WAKE, times=SAMPLES, cutoff=LOWPASS, period=PERIOD):
    slow, fast = sorted(rates)
    ages = wake - np.asarray(starts)
    if slow <= 0. or period <= 0. or ages.min() <= SLOT or np.any(np.diff(ages) < period - 1e-12):
        raise ValueError('unavailable passive cascade')
    if fast - slow < 1e-6 * slow:
        values = double((slow + fast) / 2, ages, times, cutoff)
    else:
        def pole(rate):
            return np.outer(pulse_area(rate) * settling(rate, times, cutoff), np.exp(-rate * ages))

        values = (fast * pole(slow) - slow * pole(fast)) / (fast - slow)
    oldest = ages[-1] + period - SLOT
    factor = -np.expm1(-slow * period)
    tail = FILTER_BOUND * slow * fast * SLOT * .5 * np.exp(-slow * oldest) * (
        (oldest + SLOT + times.max()) / factor + period * np.exp(-slow * period) / factor ** 2)
    return values, tail


def extremes(row, length):
    recent = row[:length]
    earlier = abs(row[length:]).sum()
    strength = amplitude(length)
    scatter = .1 * strength * abs(recent).sum()
    train = max(0., strength * abs(recent.sum()) - scatter - earlier)
    isolated = abs(recent).max() + earlier
    alternate = strength * abs(recent @ (-1.) ** HISTORY[:length]) + scatter + earlier
    return train, isolated, alternate, earlier


def interval(row, length, extra):
    train, isolated, alternate, past = extremes(row, length)
    rival = max(isolated, alternate)
    low = int(np.rint(max(0., train - NOISE - extra) * CODES))
    high = int(np.rint((rival + NOISE + extra) * CODES))
    return dict(train=train, isolated=isolated, alternate=alternate, past=past, gap=train - rival - 2 * (ERROR + extra),
                low=low, high=high, threshold=(low + high) // 2, passed=int(low > high))


def witnesses(row, length):
    recent = row[:length]
    direction = np.sign(recent.sum()) or 1.
    signs = (-1.) ** HISTORY[:length]
    strength = amplitude(length)
    train = -direction * np.sign(row)
    train[:length] = strength * (1 + .1 * train[:length])
    isolated = np.sign(row)
    isolated[:length] = 0.
    strongest = abs(recent).argmax()
    isolated[strongest] = np.sign(recent[strongest])
    alternate = np.sign(row)
    polarity = np.sign(recent @ signs) or 1.
    alternate[:length] = strength * (polarity * signs + .1 * alternate[:length])
    return np.stack((train, isolated, alternate))


def configurations(wave):
    matrix, span = nominal(wave)
    yield 'beam', (), span, matrix, remainder() / span
    for ratios in combinations_with_replacement(POLES, 2):
        rates = -np.log(ratios) / PERIOD
        raw, tail = cascade(rates, -HISTORY * PERIOD)
        scale = MARGIN * (np.linalg.norm(raw, ord=np.inf) + tail)
        yield 'cascade', ratios, scale, raw / scale, tail / scale


def design(wave):
    records, winners = [], {}
    for name, ratios, span, matrix, uncertainty in configurations(wave):
        guard = np.linalg.norm(matrix, ord=np.inf) + NOISE + uncertainty
        if guard >= RANGE:
            raise ValueError('threshold guard exceeded')
        for length in LENGTHS:
            for index in GRID:
                row = matrix[index]
                details = interval(row, length, uncertainty)
                record = dict(plan=name, length=length, sample=index, first=ratios[0] if ratios else None,
                              second=ratios[1] if ratios else None, span=span, guard=guard, uncertainty=uncertainty,
                              **details)
                records.append(record)
                rank = -details['gap'], index, ratios
                key = name, length
                if key not in winners or rank < winners[key][0]:
                    rule = Threshold(length, index, details['threshold'], span, ratios)
                    winners[key] = rank, record, rule, row.copy()
    selected, rows, plans = [], {}, {}
    for key, (_, record, rule, row) in winners.items():
        cases = witnesses(row, rule.length)
        codes = adc(cases @ row)
        if record['passed'] and not (abs(codes[0]) * CODES > rule.threshold >= abs(codes[1:]).max() * CODES):
            raise ValueError('wrong threshold on extremal pair')
        selected.append(record)
        plans[key] = rule
        rows[key] = row
    return records, selected, plans, rows