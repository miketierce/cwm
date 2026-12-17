"""R337. Fixed receivers and launch pairs under joint guide and input errors."""

from collections import defaultdict
from typing import NamedTuple

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR
from analysis.cassette_flight_taps import ring
from analysis.cassette_flight_two import POSITIONS, TARGETS
from analysis.cassette_rendezvous import Reader, mix, schedule, solve
from analysis.cassette_rendezvous_design import reference
from analysis.cassette_rendezvous_phase import grid
from analysis.cassette_rendezvous_shape import SPAN, audit
from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import DIFFERENCE, KEPT
from simulations.cassette_rendezvous_causal import STEPS, trace, traces
from simulations.cassette_rendezvous_filament import DISTANCES, Filament, Ports
from simulations.cassette_rendezvous_shape import SAMPLES


SEED = 20261255
EVENT_SEED = 20261256
COUNT = 96


class Errors(NamedTuple):
    speed_ppm: float
    position_um: np.ndarray
    diameter: float
    damping: float
    mass: np.ndarray
    drag: np.ndarray
    gains: np.ndarray
    wake_us: float
    skew_us: float
    cutoff: float
    gain: float
    jitter_us: np.ndarray
    input_us: np.ndarray


def draw(generator):
    return Errors(generator.uniform(-100., 100.), generator.uniform(-10., 10., 2),
                  generator.uniform(-.01, .01), generator.uniform(-.1, .1),
                  generator.uniform(-.05, .05, 3), generator.uniform(-.05, .05, 3),
                  generator.uniform(-.005, .005, 2), generator.uniform(-.25, .25),
                  generator.uniform(-.1, .1), generator.uniform(-.005, .005), generator.uniform(-.005, .005),
                  generator.uniform(-.05, .05, KEPT), generator.uniform(-.25, .25, len(INDICES)))


def physical(errors):
    nominal = reference().line
    line = Filament(nominal.diameter_um * (1 + errors.diameter), nominal.speed * (1 + 1e-6 * errors.speed_ppm),
                    nominal.damping * (1 + errors.damping))
    ratio = nominal.impedance / line.impedance
    mass = ratio * (1. + errors.mass)
    drag = ratio * .02 * (1. + errors.drag)
    actual = line._replace(mass_us=tuple(mass[1:]), drag=tuple(drag[1:]))
    return Ports(actual, mass[0], drag[0]), DISTANCES + errors.position_um * 1e-6, ratio


def direct(errors):
    elapsed = (np.arange(-13, 4)[:, None] - INDICES) * SLOT + 1.5 / RATE
    phase = (elapsed + (errors.jitter_us[:17, None] - errors.input_us) * 1e-6) / SLOT
    return np.sin(np.pi * np.clip(phase, 0., 1.)) ** 2 * (1 + errors.gains[0]) * (1 + errors.gain)


def controls():
    channels = trace(reference(), 'ordinary').sample()
    result = {}
    for name, count in (('pair8', 8), ('pair_full', KEPT)):
        picks = schedule(channels, 'separate', count)
        weights = solve(np.vstack(channels)[picks] / SPAN).inverse
        result[name] = Reader('separate', SPAN, picks, weights)
    matrix = ring()
    indices = TARGETS + 13
    scale = matrix[indices[0], POSITIONS[0]] / SPAN
    result['ring'] = Reader('ring', SPAN, indices, np.column_stack((np.eye(4), -np.eye(4))) / (2 * scale))
    return result


def motion(wave, seconds, errors, ratio):
    starts = INDICES * SLOT + errors.input_us * 1e-6
    wake = WAKE + errors.wake_us * 1e-6
    matrix = np.stack([wave.sample(seconds, wake, starts + shift * 1e-6)[index]
                       for index, shift in enumerate((0., errors.skew_us))])
    return matrix * ratio * (1 + errors.gains)[:, None, None] * (1 + errors.gain)


def observations(programs, baseline, errors, steps=STEPS):
    ports, distances, ratio = physical(errors)
    shapes = [program.pulses() for program in programs.values()] + ['ordinary']
    waves = traces(ports, shapes, distances, LOWPASS * (1 + errors.cutoff), steps=steps)
    standard = SAMPLES + errors.jitter_us * 1e-6
    for name, program in programs.items():
        wave = next(waves)
        times = grid(program.phase) + errors.jitter_us[:4] * 1e-6
        channels = motion(wave, np.r_[times, standard], errors, ratio)
        yield name, program.reader(), channels, times
    pair = motion(next(waves), standard, errors, ratio)
    for name, reader in baseline.items():
        if name == 'ring':
            yield name, reader, direct(errors), np.zeros(1)
        else:
            yield name, reader, pair, standard[reader.indices % KEPT]


def evaluate(reader, channels, history, noise):
    matrix = reader.measure(channels)
    record = audit(reader, channels)
    signal = matrix @ history + noise[reader.indices]
    codes = np.rint(signal * (2 ** (BITS - 1)))
    limit = 2 ** (BITS - 1)
    clipped = int(np.count_nonzero((codes < -limit) | (codes >= limit)))
    samples = np.clip(codes, -limit, limit - 1) / limit
    answer = reader.inverse @ samples
    error = abs(answer - DIFFERENCE @ history).max()
    if not clipped and error > record['upper'] + 1e-8:
        raise ValueError('observation escaped signed-cube bound')
    output = reader.inverse @ matrix
    residual = output.copy()
    residual[:, POSITIONS[:4]] += residual[:, POSITIONS[4:]]
    residual[:, POSITIONS[4:]] = 0.
    equal = (abs(residual).sum(axis=1) + ERROR * abs(reader.inverse).sum(axis=1)).max()
    return dict(**record, equal=equal, realized=error, correct=int(not clipped and error <= TOLERANCE),
                clipped=clipped), matrix, samples, answer


def challenge(programs, baseline, count=COUNT):
    generator = np.random.default_rng(SEED)
    events = np.random.default_rng(EVENT_SEED)
    records, draws, raw = [], [], defaultdict(list)
    for index in range(count):
        errors = draw(generator)
        history = events.uniform(-1., 1., len(INDICES))
        noise = events.uniform(-NOISE, NOISE, 2 * KEPT)
        draws.append(dict(fixture=index, **{key: value for key, value in errors._asdict().items() if np.isscalar(value)}))
        for key, value in dict(**errors._asdict(), history=history, noise=noise).items():
            raw[key].append(value)
        for name, reader, channels, times in observations(programs, baseline, errors):
            result, matrix, samples, answer = evaluate(reader, channels, history, noise)
            deadline = 0. if name == 'ring' else WAKE * 1e6 + errors.wake_us + times.max() * 1e6
            records.append(dict(fixture=index, plan=name, reads=len(samples), deadline_us=deadline,
                                served=int(result['passed'] and deadline <= 1000.), **result))
            for key, value in (('matrix', matrix), ('samples', samples), ('answer', answer)):
                raw[name + '_' + key].append(value)
        if (index + 1) % 24 == 0:
            print('opposed timing fixtures', index + 1, flush=True)
    return draws, records, {key: np.stack(values) for key, values in raw.items()}


def summary(records):
    for name in dict.fromkeys(row['plan'] for row in records):
        group = [row for row in records if row['plan'] == name]
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('repeated fixture')
        yield dict(plan=name, fixtures=len(group), reads=group[0]['reads'], served=sum(row['served'] for row in group),
                   correct=sum(row['correct'] for row in group), overload=sum(row['overload'] for row in group),
                   equal_pass=sum(row['equal'] <= TOLERANCE and not row['overload'] for row in group),
                   failed=sum(bool(row['failed_example'] or not row['correct']) for row in group),
                   worst=max(row['upper'] for row in group), worst_realized=max(row['realized'] for row in group),
                   latest_us=max(row['deadline_us'] for row in group))