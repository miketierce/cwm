"""R336. Design the two launches and one scalar read for a particular loaded guide."""

from typing import NamedTuple

import numpy as np
from scipy.optimize import linprog

from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import BITS, ERROR
from analysis.cassette_rendezvous import Reader, mix, solve
from analysis.cassette_rendezvous_load import assembly
from analysis.cassette_rendezvous_phase import PHASES, grid
from analysis.cassette_rendezvous_shape import SPAN, audit
from simulations.cassette_rendezvous import DIFFERENCE, KEPT
from simulations.cassette_rendezvous_causal import trace
from simulations.cassette_rendezvous_filament import DISTANCES, Ports
from simulations.cassette_rendezvous_shape import SAMPLES, waveform


FAMILIES = dict(ordinary=(1, True), balance=(1, False), shared=(5, True), two24=(3, False), two36=(5, False))


class Program(NamedTuple):
    phase: float
    gain: float
    weights: np.ndarray

    def pulses(self):
        return self.weights @ basis_waves()

    def reader(self):
        return Reader('difference', SPAN, np.arange(4), np.eye(4) * self.gain * SPAN)


def basis_waves():
    ordinary = np.array([-.25, .5, -.25])
    factors = np.zeros((5, 5), complex)
    factors[0, 2] = 1.
    for order in (1, 2):
        factors[2 * order - 1, [2 - order, 2 + order]] = .5
        factors[2 * order, [2 - order, 2 + order]] = [.5j, -.5j]
    return np.stack([np.convolve(ordinary, factor)[3:] for factor in factors])


def reference(opposed=True):
    return Ports(assembly(10., 'both'), opposed=opposed)


def influences(ports, phases=PHASES):
    return at_positions(ports, phases, DISTANCES)


def at_positions(ports, phases, distances):
    seconds = np.r_[SAMPLES, grid(phases).ravel()]
    return np.stack([trace(ports, wave, distances).sample(seconds) for wave in basis_waves()], axis=1)


def optimize(samples, family):
    width, common = FAMILIES[family]
    signed = samples[:, :width] * np.array([.5, -.5])[:, None, None, None]
    columns = signed.sum(axis=0) if common else np.concatenate(signed, axis=0)
    count = len(columns)
    rows, terms = DIFFERENCE.shape
    elements = rows * terms
    mapping = columns.reshape(count, elements).T
    mapping = np.column_stack((mapping, -mapping))
    target = DIFFERENCE.ravel()
    absolute = np.zeros((2 * elements, 2 * count + elements + 2))
    absolute[:, :2 * count] = np.vstack((mapping, -mapping))
    absolute[:, 2 * count:-2] = -np.tile(np.eye(elements), (2, 1))
    budgets = np.zeros((rows + count // width, absolute.shape[1]))
    budgets[:rows, 2 * count:-2] = np.kron(np.eye(rows), np.ones((1, terms)))
    budgets[:rows, -2] = -1.
    budgets[rows:, :2 * count] = np.tile(np.kron(np.eye(count // width), np.ones((1, width))), (1, 2))
    budgets[rows:, -1] = -1.
    objective = np.zeros(absolute.shape[1])
    objective[-2:] = (1., SPAN * ERROR)
    result = linprog(objective, A_ub=np.vstack((absolute, budgets)), b_ub=np.r_[target, -target, np.zeros(len(budgets))],
                     method='highs', options=dict(primal_feasibility_tolerance=1e-9, dual_feasibility_tolerance=1e-9))
    if not result.success:
        raise ValueError(result.message)
    positive, negative = np.split(result.x[:2 * count], 2)
    gain = result.x[-1]
    weights = np.zeros((2, 5))
    if gain > 1e-9:
        weights[:, :width] = ((positive - negative) / gain).reshape(-1, width)
    return weights, gain, result.fun


def design(ports, phases=PHASES, families=FAMILIES):
    bench = influences(ports, phases)
    opposed = int(ports.opposed) if isinstance(ports, Ports) else None
    yield from fit_programs(bench, phases, families, opposed)


def fit_programs(bench, phases, families, opposed=None):
    for family in families:
        for index, phase in enumerate(phases):
            candidates = bench[:, :, KEPT + 4 * index:KEPT + 4 * index + 4]
            weights, gain, objective = optimize(candidates, family)
            program = Program(phase, gain, weights)
            signals = np.einsum('ij,ijkl->ikl', weights, candidates)
            guard = np.einsum('ij,ijkl->ikl', weights, bench[:, :, :KEPT])
            record = audit(program.reader(), signals)
            guard_peak = np.linalg.norm(mix(guard, 'difference'), ord=np.inf) / SPAN + NOISE
            if abs(record['upper'] - objective) > 1e-6 or np.linalg.norm(weights, ord=np.inf) > 1. + 1e-6:
                raise ValueError('unverified launch design')
            if guard_peak >= 1 - 2. ** -BITS:
                record.update(overload=1, passed=0)
            yield dict(opposed=opposed, family=family, phase=phase, gain=gain, objective=objective,
                       guard=guard_peak, **record), program


def choose(candidates):
    selected = {}
    for row, program in candidates:
        family = row['family']
        score = row['overload'], row['upper'], row['phase']
        if family not in selected or score < selected[family][0]:
            selected[family] = score, program
    return {name: entry[1] for name, entry in selected.items()}


def verify(ports, programs):
    for name, program in programs.items():
        pulses = program.pulses()
        channels = np.stack([trace(ports, pulse).sample(grid(program.phase))[index]
                             for index, pulse in enumerate(pulses)])
        record = audit(program.reader(), channels)
        fractions = np.linspace(0., 1., 16385)
        launches = np.stack([waveform(pulse, fractions) for pulse in pulses])
        power = abs(pulses[:, 0]) ** 2 + 2 * (abs(pulses[:, 1:]) ** 2).sum(axis=1)
        slopes = np.stack([waveform(pulse * (2j * np.pi * np.arange(4)), fractions) for pulse in pulses])
        if abs(launches).max() > 1.000001 or power.max() > .375001:
            raise ValueError('over-budget source')
        yield dict(opposed=int(ports.opposed), family=name, phase=program.phase, gain=program.gain,
                   launch_peak=abs(launches).max(), negative=launches.min(), power_near=power[0], power_far=power[1],
                   slope=abs(slopes).max(), high_fraction=(2 * abs(pulses[:, 2:]) ** 2).sum() / power.sum(),
                   **record)


def polarities(program):
    wave = trace(reference(), 'ordinary')
    for times in (grid(program.phase), SAMPLES):
        channels = wave.sample(times)
        for name, weights in (('difference', (.5, -.5)), ('reverse', (-.5, .5)),
                              ('sum', (.5, .5)), ('near', (1., 0.))):
            combined = np.einsum('i,ijk->jk', weights, channels)
            if name == 'difference':
                np.testing.assert_allclose(combined, mix(channels, 'difference'), rtol=0., atol=1e-12)
            fit = solve(combined / SPAN)
            reader = Reader('difference', SPAN, np.arange(len(times)), fit.inverse)
            yield dict(launch=name, reads=len(times), lower=fit.lower.max(),
                       **audit(reader, np.stack((2 * combined, np.zeros_like(combined)))))