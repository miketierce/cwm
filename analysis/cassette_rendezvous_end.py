"""R343. Use the phase of a compliant termination to schedule a returning pulse."""

from itertools import product

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR
from analysis.cassette_flight_two import POSITIONS
from analysis.cassette_rendezvous import mix
from analysis.cassette_rendezvous_design import Program, at_positions, choose, fit_programs, optimize
from analysis.cassette_rendezvous_image import pinned
from analysis.cassette_rendezvous_phase import PHASES, grid
from analysis.cassette_rendezvous_shape import SPAN, audit
from simulations.cassette_flight import RATE
from simulations.cassette_rendezvous import DIFFERENCE, KEPT, SPEED
from simulations.cassette_rendezvous_causal import trace
from simulations.cassette_rendezvous_filament import DISTANCES, half_line
from simulations.cassette_rendezvous_shape import SAMPLES


COMPLIANCE = (0., .1, .25, .5, 1., 2., 4., 8.)
DRAG = (0., .1, 1.)
MOVES = (-4, -2, 0, 2, 4, 6, 8)


def geometry(compliance, drag, move):
    line = pinned()._replace(compliance_us=compliance, end_drag=drag)
    shift = move / 16 * SPEED / RATE
    return line, DISTANCES + np.array([-shift, shift])


def single_optimum(matrices):
    rows = np.arange(4)
    recent = matrices[:, rows, POSITIONS[:4]]
    earlier = matrices[:, rows, POSITIONS[4:]]
    remainder = abs(matrices).sum(axis=2) - abs(recent) - abs(earlier) + SPAN * ERROR

    def error(gain):
        scaled = gain[:, None]
        return (abs(recent * scaled - .5) + abs(earlier * scaled + .5) + remainder * abs(scaled)).max(axis=1)

    high = np.full(len(matrices), 1. / (SPAN * ERROR))
    low = -high
    for _ in range(82):
        left, right = (2 * low + high) / 3, (low + 2 * high) / 3
        earlier_minimum = error(left) <= error(right)
        low, high = np.where(earlier_minimum, low, left), np.where(earlier_minimum, right, high)
    gains = (low + high) / 2
    return gains, error(gains)


def survey():
    times = np.r_[SAMPLES, grid(PHASES).ravel()]
    for compliance, drag, move in product(COMPLIANCE, DRAG, MOVES):
        if not compliance and drag:
            continue
        line, distances = geometry(compliance, drag, move)
        rates = 600. + 2j * np.pi * np.linspace(0., 120000., 257)
        passive = np.linalg.eigvalsh(half_line(line, rates, distances).real).min()
        if passive < -1e-10:
            raise ValueError('active model')
        standard = mix(trace(line, 'ordinary', distances).sample(times), 'difference')
        guard = np.linalg.norm(standard[:KEPT], ord=np.inf)
        matrices = standard[KEPT:].reshape(len(PHASES), 4, -1)
        gains, errors = single_optimum(matrices)
        peaks = np.maximum(guard, abs(matrices).sum(axis=2).max(axis=1)) / SPAN + NOISE
        eligible = np.flatnonzero((peaks < 1 - 2. ** -BITS) & (abs(gains) > 1e-7))
        if not len(eligible):
            raise ValueError('no available clock phase')
        chosen = eligible[errors[eligible].argmin()]
        weights, gain, optimum = exact(matrices[chosen])
        if abs(errors[chosen] - optimum) > 1e-6:
            raise ValueError('scalar gain disagrees with linear program')
        yield dict(compliance_us=compliance, drag=drag, move=move, phase=PHASES[chosen], gain=gain,
                   approximate=errors[chosen], upper=optimum, passed=int(optimum <= TOLERANCE),
                   peak=peaks[chosen], passive=passive), Program(PHASES[chosen], gain, weights)


def exact(matrix):
    bench = np.zeros((2, 5, *matrix.shape))
    bench[0, 0] = 2 * matrix
    return optimize(bench, 'ordinary')


def best(entries):
    return min(entries, key=lambda entry: (entry[0]['upper'], entry[0]['compliance_us'], abs(entry[0]['move'])))


def adjusted(row):
    line, distances = geometry(row['compliance_us'], row['drag'], row['move'])
    bench = at_positions(line, PHASES, distances)
    candidates = list(fit_programs(bench, PHASES, ('ordinary', 'shared')))
    programs = choose(candidates)
    for program in programs.values():
        response = trace(line, program.pulses()[0], distances).sample(grid(program.phase))
        actual = audit(program.reader(), response)
        expected, = [item['upper'] for item, selected in candidates if selected is program]
        if abs(actual['upper'] - expected) > 1e-7:
            raise ValueError('unverified single source')
    return candidates, programs