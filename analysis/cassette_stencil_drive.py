"""R356-R357. Nominal physical and reciprocal electrical lag pairs."""

from itertools import product
from typing import NamedTuple

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_rendezvous import solve
from analysis.cassette_rendezvous_design import basis_waves
from analysis.cassette_stencil_echo import TARGET
from analysis.cassette_stencil_layout import MARGIN, errors, instants
from analysis.cassette_stencil_shape import TIMES, compile_drives
from simulations.cassette_flight import WAKE
from simulations.cassette_rendezvous_shape import SAMPLES, waveform
from simulations.cassette_stencil import TICK
from simulations.cassette_stencil_rail import Rail, returns


MOVES = (-.125, 0., .125, .25)
OFFSETS = (-.25, 0., .25)
FAMILIES = dict(equal=(1, True), balance=(1, False), shared=(5, True), independent=(5, False))
SIGNS = np.array([.5, -.5])


class Plan(NamedTuple):
    rail: Rail
    phase: float
    weights: np.ndarray
    span: float
    inverse: np.ndarray

    def pulses(self):
        return self.weights @ basis_waves()

    def times(self):
        return instants(22, self.phase) if self.phase >= 0. else SAMPLES

    def combine(self, channels):
        if self.inverse.shape[1] == 2 * len(SAMPLES):
            return np.vstack(channels) / self.span
        return (channels[0] - channels[1]) / (2 * self.span)


def layout(move, offset):
    return Rail(end=(26 + move) * TICK, far=(74 + offset) * TICK)


def rank(row):
    return row['upper'], abs(row['move']), abs(row['offset']), row['phase'], row['move'], row['offset']


def physical(rail, data, identity, span):
    ports = data[:, :, len(SAMPLES):].reshape(2, 5, len(TIMES), 4, -1)
    for family, (width, shared) in FAMILIES.items():
        for index, phase in enumerate(TIMES):
            columns = ports[:, :width, index] * SIGNS[:, None, None, None] / span
            groups = columns.sum(axis=0, keepdims=True) if shared else columns
            quality, amplitudes, gain = compile_drives(groups)
            weights = np.zeros((2, 5))
            weights[:, :width] = amplitudes
            if np.linalg.norm(weights, ord=np.inf) > 1.000001:
                raise ValueError('unverified drive')
            plan = Plan(rail, phase, weights, span, gain * np.eye(4))
            record = dict(**identity, family=family, phase=phase, gain=gain, span=span,
                          passed=int(quality['upper'] <= TOLERANCE), **quality,
                          **{f'weight{number}': value for number, value in enumerate(weights.ravel())})
            yield record, plan


def general(rail, data, identity, span):
    inputs = data[:, 0, :len(SAMPLES)]
    launches = np.zeros((2, 5))
    launches[:, 0] = 1.
    for family in ('bridge', 'separate'):
        if family == 'separate':
            matrix = np.vstack(inputs)
            scale = MARGIN * np.linalg.norm(matrix, ord=np.inf)
        else:
            matrix = (inputs[0] - inputs[1]) / 2
            scale = span
        matrix = matrix / scale
        fit = solve(matrix, TARGET)
        quality = errors(matrix, fit.inverse)
        plan = Plan(rail, -1., launches, scale, fit.inverse)
        row = dict(**identity, family=family, phase=-1., span=scale, lower=fit.lower.max(),
                   reads=len(matrix), passed=int(quality['upper'] <= TOLERANCE), **quality)
        yield row, plan, matrix, fit


def compile_rail(move, offset):
    rail = layout(move, offset)
    times = np.r_[SAMPLES, instants(22, TIMES).ravel()]
    data = np.stack([wave.sample(times) for wave in returns(rail, basis_waves())], axis=1)
    span = MARGIN * .5 * abs(data).sum(axis=-1).max(axis=(1, 2)).sum()
    identity = dict(move=move, offset=offset)
    return list(physical(rail, data, identity, span)), list(general(rail, data, identity, span))


def verify(row, plan):
    pulses = plan.pulses()
    power = abs(pulses[:, 0]) ** 2 + 2 * (abs(pulses[:, 1:]) ** 2).sum(axis=1)
    efforts = np.stack([waveform(pulse, np.linspace(0., 1., 16385)) for pulse in pulses])
    if abs(efforts).max() > 1.000001 or power.max() > .375001:
        raise ValueError('launch envelope exceeded')
    times = plan.times()
    wave = next(returns(plan.rail, [pulses]))
    readings = wave.sample(np.r_[times, SAMPLES])
    matrix = plan.combine(readings[:, :len(times)])
    peak = np.linalg.norm(plan.combine(readings), ord=np.inf) + NOISE
    quality = errors(matrix, plan.inverse)
    end = (WAKE + times.max()) * 1e6
    if abs(quality['upper'] - row['upper']) > 1e-7 or peak >= 1 - 2. ** -BITS or end > 1000.:
        raise ValueError('inconsistent assembled rail')
    return dict(family=row['family'], move=row['move'], offset=row['offset'], phase=row['phase'],
                reads=len(matrix), span=plan.span, latest_us=end, guard=peak, peak=abs(efforts).max(),
                near_power=power[0], far_power=power[1], passed=int(quality['upper'] <= TOLERANCE), **quality)


def design():
    trials, general_fits, winners = [], [], {}
    for move, offset in product(MOVES, OFFSETS):
        launches, decoders = compile_rail(move, offset)
        trials.extend(row for row, _ in launches)
        general_fits.extend((row, matrix, fit) for row, _, matrix, fit in decoders)
        for row, plan, *_ in (*launches, *decoders):
            family = row['family']
            if family not in winners or rank(row) < rank(winners[family][0]):
                winners[family] = row, plan
    checked = [verify(row, plan) for row, plan in winners.values()]
    return trials, general_fits, checked, {name: entry[1] for name, entry in winners.items()}