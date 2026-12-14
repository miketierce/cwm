"""Clocked gate execution. The executor has no access to reference arithmetic."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


@dataclass(frozen=True)
class Stream:
    operands: np.ndarray
    drive: np.ndarray
    noise: np.ndarray


@dataclass(frozen=True)
class Condition:
    name: str
    train: str = 'startup'
    skew_us: float = 0.
    offset: float = 0.
    mix: complex = 0j
    amplitude: float = 1.


@dataclass(frozen=True)
class Execution:
    words: np.ndarray
    carries: np.ndarray
    selector: np.ndarray
    valid: np.ndarray
    clearance: np.ndarray


def stimulus(operands, frames, frequency, quiet, seed):
    random = np.random.default_rng(seed)
    shape = (HISTORY + len(operands) * frames, 2)
    drive = random.uniform(.9, 1.1, shape) * np.exp(1j * np.pi * frequency * 1e-6 * random.standard_normal(shape))
    drive[:HISTORY] *= random.choice([-1., 1.], (HISTORY, 2))
    return Stream(operands, drive, phasor_noise(random, shape[0], quiet))


def execute(plan, streams, lanes, programs, conditions, frequency, timing, delay_us=200., replay=None, partners=None):
    """Batch independent experiments, coupling only explicitly paired channels at the readout."""
    channels, variants, paths = len(streams), len(conditions), len(lanes)
    count = len(streams[0].operands)
    if channels not in (1, 2) or (channels == 1 and any(case.mix for case in conditions)):
        raise ValueError('crosstalk requires a pair')
    if partners is not None and (channels != 2 or not np.array_equal(np.sort(partners), np.arange(paths))):
        raise ValueError('paired paths require a permutation of the second channel')
    if len(programs) != paths or not all(lane.rotate for lane in lanes):
        raise ValueError('each rotating path requires a pulse program')
    frame_us = timing['frame'] * 1e6 / frequency
    late_us = (timing['frame'] - timing['probe']) * 1e6 / frequency
    if delay_us < 0 or delay_us > plan.deadline(frame_us, late_us):
        raise ValueError('dependent operand arrives after its launch deadline')
    if any(len(stream.drive) != HISTORY + count * len(plan.gates) for stream in streams):
        raise ValueError('stimulus length does not match the program')
    registers = np.zeros((plan.registers, channels, variants, paths), dtype=bool)
    registers[1] = True
    for channel, stream in enumerate(streams):
        if stream.operands.shape != (count, len(plan.inputs)):
            raise ValueError('operand dimensions do not match the program')
        for column, bits in enumerate(plan.inputs):
            values = stream.operands[:, column]
            if np.any((values < 0) | (values >= 1 << len(bits))):
                raise ValueError('operand outside declared bit width')
    drives = np.stack([stream.drive for stream in streams], axis=1)
    noise = np.stack([stream.noise for stream in streams], axis=1)
    operands = np.stack([stream.operands for stream in streams], axis=1)
    pulses = np.stack([np.stack([program[case.train] for program in programs], axis=-1)
                       for case in conditions], axis=-2)
    skew = np.exp(-2j * np.pi * frequency * 1e-6 * np.array([case.skew_us for case in conditions]))
    pulses[:, 1] *= skew[:, None]
    flags = [case.name for case in conditions]
    disabled = np.array([name == 'no_early' for name in flags])
    pulses[:, 0, :, disabled, :] = 0.
    if partners is not None:
        pulses = np.stack((pulses, pulses[..., partners]), axis=-3)
    keep = np.array([name != 'no_carry' for name in flags])[:, None]
    missing = np.array([name == 'lost' for name in flags])[:, None]
    offset = np.array([case.offset for case in conditions])[:, None]
    mix = np.array([case.mix for case in conditions])[:, None]
    amplitude = np.array([case.amplitude for case in conditions])[:, None]
    if np.any(amplitude <= 0):
        raise ValueError('nonpositive drive amplitude')
    def paired(values):
        if partners is None:
            return values
        return np.stack((values, values[partners]))[:, None, :]

    current, previous = np.stack([lane.taps[:2] for lane in lanes], axis=1)
    prompt_first, prompt_second = paired(current[:, 0]), paired(current[:, 1])
    prior_first, prior_second = paired(previous[:, 0]), paired(previous[:, 1])
    decay = paired(np.array([lane.decay for lane in lanes]))
    calibration = paired(np.array([lane.axis / lane.cutoff for lane in lanes]))
    state = np.zeros((channels, variants, paths), complex)
    floor = np.full(state.shape, np.inf)
    words = np.zeros((count, len(plan.outputs), *state.shape), dtype=np.uint16)
    carries = np.empty((count, len(plan.carries), *state.shape), dtype=bool)
    selector = np.zeros((count, *state.shape), dtype=bool)
    valid = np.ones_like(selector)
    phases = (-1j) ** np.arange(4)

    def gate(index, early, late, drop=False):
        nonlocal state
        turn = index % 4
        first = np.where(early, pulses[turn, 0, 1], pulses[turn, 0, 0]) * drives[index, :, 0, None, None]
        second = np.where(late, pulses[turn, 1, 1], pulses[turn, 1, 0]) * drives[index, :, 1, None, None]
        if drop:
            first *= ~missing
        field = prompt_first * first + prompt_second * second + state
        state = -1j * (decay * state + prior_first * first + prior_second * second)
        if channels == 2:
            field = field + mix * field[::-1]
        sample = field + phases[turn] * noise[index, :, None, None] / amplitude
        read = (calibration * sample).real + offset
        if index >= HISTORY:
            np.minimum(floor, abs(abs(read) - 1), out=floor)
        return read

    for index in range(HISTORY):
        gate(index, True, True)
    carry_sources = set(plan.carries)
    schedule = [(early, late, early in carry_sources, plan.start + 3 * index)
                for index, (early, late) in enumerate(plan.gates)]
    for word in range(count):
        for column, bits in enumerate(plan.inputs):
            values = operands[word, :, column]
            for shift, source in enumerate(bits):
                registers[source] = ((values >> shift) & 1)[:, None, None]
        if word % 16 == 0:
            valid[word] &= ~missing
        for step, (early, late, carry, target) in enumerate(schedule):
            first = registers[early] & keep if carry else registers[early]
            sample = gate(HISTORY + word * len(schedule) + step, first, registers[late],
                          step == 0 and word % 16 == 0)
            registers[target] = abs(sample) <= 1.
            registers[target + 1] = sample > 1.
            registers[target + 2] = sample >= -1.
            if target + 2 == plan.selector:
                selector[word] = registers[plan.selector]
                for index, name in enumerate(flags):
                    if name in ('always_add', 'always_subtract'):
                        registers[plan.selector, :, index] = name == 'always_subtract'
                    elif name == 'replay':
                        if replay is None:
                            raise ValueError('replay requires an independent selector')
                        registers[plan.selector, :, index] = replay[word]
        carries[word] = registers[plan.carries]
        for output, sources in enumerate(plan.outputs):
            for shift, source in enumerate(sources):
                words[word, output] |= registers[source].astype(np.uint16) << shift
    return Execution(words, carries, selector, valid, floor)