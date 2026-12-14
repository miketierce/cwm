"""Three contributions yield four levels, a sum bit, and a carry bit."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


class FourLevel:
    def __init__(self, *widths):
        self.start = 2
        self.inputs = []
        for width in widths:
            self.inputs.append(list(range(self.start, self.start + width)))
            self.start += width
        self.gates = []
        self.outputs = []

    def gate(self, first, second, third):
        target = self.start + 2 * len(self.gates)
        if min(first, second, third) < 0 or max(first, second, third) >= target:
            raise ValueError('unavailable operand')
        if self.gates and max(first, second) >= target - 2:
            raise ValueError('the immediately preceding decision belongs in slot three')
        self.gates.append((first, second, third))
        return target, target + 1


def adder():
    plan = FourLevel(8, 8, 1)
    left, right, initial = plan.inputs
    carry = initial[0]
    output = []
    for first, second in zip(left, right):
        total, carry = plan.gate(first, second, carry)
        output.append(total)
    plan.outputs = [output + [carry]]
    return plan


@dataclass(frozen=True)
class Mode:
    name: str
    rotate: bool = True
    jitter: float = .5


@dataclass(frozen=True)
class Result:
    words: np.ndarray
    carries: np.ndarray
    flagged: np.ndarray
    invalid: np.ndarray


def decode(reading):
    positive = reading > 0
    return (reading > -2) ^ positive ^ (reading > 2), positive


def simulate(plan, digits, bank, modes, seed):
    if digits.shape[1] != len(plan.inputs):
        raise ValueError('wrong number of arguments')
    if 1e6 * (bank.timing['frame'] - bank.timing['probe']) / bank.frequency < 200:
        raise ValueError('missed carry deadline')
    count = HISTORY + len(digits) * len(plan.gates)
    paths = len(bank.lanes)
    size = (len(modes), paths)
    random = np.random.default_rng(seed)
    jitter = np.array([mode.jitter for mode in modes])
    amplitudes = random.uniform(.9, 1.1, (count, 3, 1))
    phases = 2j * np.pi * bank.frequency * 1e-6 * random.standard_normal((count, 3, 1))
    drive = amplitudes * np.exp(phases * jitter)
    noise = phasor_noise(random, count, bank.quiet)
    table = np.stack(bank.drives, axis=-1)
    history = np.array([mode.name != 'reset' for mode in modes])[:, None]
    early = np.array([mode.name != 'no_early' for mode in modes])[:, None]
    carry = np.array([mode.name != 'no_carry' for mode in modes])[:, None]
    lost = np.array([mode.name == 'lost' for mode in modes])[:, None]
    turns = np.arange(4)[:, None] * np.array([int(mode.rotate) for mode in modes])
    reference = (-1j) ** turns[:, :, None]
    step = reference[1]
    scale = np.array([lane.axis / lane.cutoff for lane in bank.lanes])
    decay = np.array([lane.decay for lane in bank.lanes])
    current, prior = np.stack([lane.taps[:2] for lane in bank.lanes], axis=1)
    state = np.zeros(size, complex)
    rows = np.arange(paths)
    registers = np.zeros((plan.start + 2 * len(plan.gates), *size), bool)
    registers[1] = True
    words = np.zeros((len(digits), len(plan.outputs), *size), np.uint16)
    flags = np.zeros((len(digits), *size), bool)
    invalid = np.zeros_like(flags)
    carries = np.empty((len(digits), len(plan.gates), *size), bool)

    def frame(index, sources, drop):
        nonlocal state
        turn = turns[index % 4, :, None]
        inputs = [table[turn, slot, bit.astype(int), rows] * drive[index, slot, :, None]
                  for slot, bit in enumerate(sources)]
        inputs[0] *= early & ~drop
        first, second, third = inputs
        field = current[:, 0] * first + current[:, 1] * second + current[:, 2] * third + state
        state = history * step * (decay * state + prior[:, 0] * first + prior[:, 1] * second + prior[:, 2] * third)
        return (scale * (field + reference[index % 4] * noise[index])).real

    for index, bits in enumerate(random.integers(2, size=(HISTORY, 3))):
        frame(index, bits, np.zeros_like(lost))
    blank = np.zeros_like(lost)
    for word, values in enumerate(digits):
        for value, bits in zip(values, plan.inputs):
            if not 0 <= value < (1 << len(bits)):
                raise ValueError('operand outside declared width')
            for shift, address in enumerate(bits):
                registers[address] = (value >> shift) & 1
        for slot, (first, second, third) in enumerate(plan.gates):
            drop = lost if word % 16 == 0 and slot == 0 else blank
            invalid[word] |= drop
            address = plan.start + 2 * slot
            feedback = registers[third] & carry if third >= plan.start else registers[third]
            reading = frame(HISTORY + word * len(plan.gates) + slot, (registers[first], registers[second], feedback), drop)
            registers[address], registers[address + 1] = decode(reading)
            carries[word, slot] = registers[address + 1]
            absolute = abs(reading)
            flags[word] |= np.minimum(abs(absolute - 1), abs(absolute - 3)) > .5
        for output, bits in enumerate(plan.outputs):
            for shift, address in enumerate(bits):
                words[word, output] |= registers[address].astype(np.uint16) << shift
    return Result(words, carries, flags, invalid)