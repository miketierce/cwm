"""R352-R353. Explicit echo timing and pre-emphasis on a single physical source."""

from itertools import product

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import bmat, csr_matrix, eye, kron

from analysis.cassette_flight import TOLERANCE
from analysis.cassette_flight_history import ERROR
from analysis.cassette_rendezvous import solve
from analysis.cassette_rendezvous_design import basis_waves
from analysis.cassette_stencil_echo import TARGET
from analysis.cassette_stencil_layout import MARGIN, PHASES, errors, instants
from simulations.cassette_rendezvous_shape import SAMPLES, waveform
from simulations.cassette_stencil import TICK, Segment, waves


LENGTHS = (75, 77, 79)
MOVES = np.arange(-2, 3) / 8.
SPLITS = (0., .25)
TIMES = np.arange(20, 45) / 8.


def layout(length, move, split):
    return Segment(left=(26 + move + split) * TICK, right=(26 + move - split) * TICK,
                   gap=(length - 52 - 2 * move) * TICK)


def compile_pulse(columns):
    quality, weights, gain = compile_drives(columns[None])
    return quality, weights[0], gain


def compile_drives(groups):
    arms, width, rows, terms = groups.shape
    count = arms * width
    elements = rows * terms
    design = csr_matrix(groups.reshape(count, -1).T)
    absolute = -eye(elements)
    budgets = kron(eye(rows), np.ones((1, terms)))
    drives = kron(eye(arms), np.ones((1, width)))
    constraints = bmat([[design, -design, absolute, None, None], [-design, design, absolute, None, None],
                        [None, None, budgets, csr_matrix(-np.ones((rows, 1))), None],
                        [drives, drives, None, None, csr_matrix(-np.ones((arms, 1)))]], format='csr')
    objective = np.r_[np.zeros(2 * count + elements), 1., ERROR]
    fit = linprog(objective, constraints, np.r_[TARGET.ravel(), -TARGET.ravel(), np.zeros(rows + arms)],
                  method='highs', options=dict(primal_feasibility_tolerance=1e-9, dual_feasibility_tolerance=1e-9))
    if not fit.success:
        raise ValueError(fit.message)
    signed = (fit.x[:count] - fit.x[count:2 * count]).reshape(arms, width)
    gain = np.linalg.norm(signed, ord=np.inf)
    weights = signed / gain if gain else np.zeros_like(signed)
    matrix = np.einsum('ij,ijkl->kl', weights, groups)
    quality = errors(matrix, gain * np.eye(rows))
    if abs(quality['upper'] - fit.fun) > 1e-6:
        raise ValueError('unverified shape objective')
    return quality, weights, gain


def best(entries):
    return min(entries, key=lambda row: (row['upper'], row['length'], abs(row['move']), row['split'], row['phase']))


def configuration(length, move, split):
    segment = layout(length, move, split)
    gap = segment.gap / TICK
    phases = np.union1d(TIMES, PHASES)
    times = np.r_[SAMPLES, instants(gap, phases).ravel()]
    data = np.stack([wave.sample(times)[0] for wave in waves(segment, basis_waves())])
    span = MARGIN * abs(data).sum(axis=-1).max()
    by_phase = data[:, len(SAMPLES):].reshape(len(data), len(phases), 4, -1)
    ordinary = by_phase[0, np.searchsorted(phases, PHASES)]
    plain = np.vstack((data[0, :len(SAMPLES)], ordinary.reshape(-1, TARGET.shape[1])))
    ordinary_span = MARGIN * np.linalg.norm(plain, ord=np.inf)
    identity = dict(length=length, move=move, split=split, gap=gap)
    trials = []
    for phase in TIMES:
        quality, weights, gain = compile_pulse(by_phase[:, np.searchsorted(phases, phase)] / span)
        trials.append(dict(**identity, phase=phase, gain=gain, span=span, **quality,
                           passed=int(quality['upper'] <= TOLERANCE),
                           **{f'weight{index}': value for index, value in enumerate(weights)}))
    choice = best(trials)
    weights = np.array([choice[f'weight{index}'] for index in range(len(data))])
    pulse = weights @ basis_waves()
    power = abs(pulse[0]) ** 2 + 2 * np.sum(abs(pulse[1:]) ** 2)
    peak = abs(waveform(pulse, np.linspace(0., 1., 16385))).max()
    if power > .375001 or peak > 1.000001 or abs(weights).sum() > 1.000001:
        raise ValueError('over-budget launch')
    trained = next(waves(segment, [pulse])).sample(np.r_[SAMPLES, instants(gap, choice['phase'])])[0] / span
    checked = errors(trained[-4:], choice['gain'] * np.eye(4))
    if abs(checked['upper'] - choice['upper']) > 1e-7:
        raise ValueError('pulse superposition disagreement')
    models = []
    for name, matrix, scale in (('ordinary', plain[:len(SAMPLES)] / ordinary_span, ordinary_span),
                                ('shaped', trained[:len(SAMPLES)], span)):
        fit = solve(matrix, TARGET)
        quality = errors(matrix, fit.inverse)
        plain_input = name == 'ordinary'
        row = dict(**identity, model=name, span=scale, phase=-1. if plain_input else choice['phase'],
                   power=.375 if plain_input else power, peak=1. if plain_input else peak, lower=fit.lower.max(),
                   passed=int(quality['upper'] <= TOLERANCE), **quality)
        models.append((row, matrix, fit))
    return trials, models


def sweep():
    for settings in product(LENGTHS, MOVES, SPLITS):
        yield configuration(*settings)