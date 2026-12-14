"""Two bit streams sharing one rotating field, a clock and two threshold axes."""

from __future__ import annotations

import numpy as np

from simulations.cassette_clock import pulse_program
from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


JITTER = (0., .05, .1, .125, .25, .5)
SETTINGS = tuple((rms, 0) for rms in JITTER) + tuple((.1, angle) for angle in (-5, -2, 2, 5))


def quadrature_program(frequency, timing, weights):
    """Index by (clock phase, slot, 2*I_bit + Q_bit); each symbol has unit magnitude."""
    diagonal = (1 + 1j) / np.sqrt(2.)
    programs, _ = pulse_program(frequency, timing, weights * diagonal)
    turns = np.array([2, 1, 3, 0])
    phasors = diagonal * 1j ** turns
    return np.stack([np.roll(programs['startup'][:, :, 1], -turn, axis=0) * phasor
                     for turn, phasor in zip(turns, phasors)], axis=-1)


def scatter(count, frequency, quiet, seed, jitter):
    random = np.random.default_rng(seed)
    shape = (count, 2)
    magnitude = random.uniform(.9, 1.1, shape)
    timing = random.standard_normal(shape)
    rotation = 2j * np.pi * frequency * 1e-6 * timing[:, :, None] * np.asarray(jitter)
    noise = phasor_noise(random, count, quiet)
    return magnitude[:, :, None] * np.exp(rotation), noise


def packed(plan, operands, lanes, programs, frequency, quiet, seed, settings=SETTINGS, drop_q=False):
    if operands.shape[1:] != (2, len(plan.inputs)):
        raise ValueError('two operand sets required')
    if not all(lane.rotate for lane in lanes) or len(programs) != len(lanes):
        raise ValueError('a rotating clock and one pulse table per path are required')
    count = len(operands)
    paths = len(lanes)
    samples = HISTORY + count * len(plan.gates)
    jitter, phases = np.asarray(settings).T
    drive, noise = scatter(samples, frequency, quiet, seed, jitter)
    commands = np.stack(programs, axis=-1)
    current, previous = np.stack([lane.taps[:2] for lane in lanes], axis=1)
    decay = np.array([lane.decay for lane in lanes])
    axis = np.sqrt(2.) * np.array([lane.axis / lane.cutoff for lane in lanes])
    calibration = np.exp(-1j * np.deg2rad(phases))[:, None] * axis
    state = np.zeros((len(settings), paths), complex)
    registers = np.zeros((plan.registers, 2, len(settings), paths), bool)
    registers[1] = True
    words = np.zeros((count, len(plan.outputs), *registers.shape[1:]), dtype=np.uint16)
    path = np.arange(paths)
    reference = (-1j) ** np.arange(4)

    def frame(index, early, late):
        nonlocal state
        turn = index % 4
        first = commands[turn, 0, early, path] * drive[index, 0, :, None]
        second = commands[turn, 1, late, path] * drive[index, 1, :, None]
        field = current[:, 0] * first + current[:, 1] * second + state
        state = -1j * (decay * state + previous[:, 0] * first + previous[:, 1] * second)
        voltage = calibration * (field + noise[index] * reference[turn])
        return np.stack((voltage.real, np.zeros_like(voltage.real) if drop_q else voltage.imag))

    warmup = np.random.default_rng(seed + 1).integers(4, size=(HISTORY, 2))
    for index, (first, second) in enumerate(warmup):
        frame(index, first, second)
    for word in range(count):
        for column, bits in enumerate(plan.inputs):
            for shift, source in enumerate(bits):
                registers[source] = ((operands[word, :, column] >> shift) & 1)[:, None, None]
        for step, (early, late) in enumerate(plan.gates):
            first = 2 * registers[early, 0] + registers[early, 1]
            second = 2 * registers[late, 0] + registers[late, 1]
            sample = frame(HISTORY + word * len(plan.gates) + step, first, second)
            target = plan.start + 3 * step
            registers[target] = abs(sample) <= 1.
            registers[target + 1] = sample > 1.
            registers[target + 2] = sample >= -1.
        for output, sources in enumerate(plan.outputs):
            for shift, source in enumerate(sources):
                words[word, output] |= registers[source].astype(np.uint16) << shift
    return words