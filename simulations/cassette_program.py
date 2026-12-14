"""Static bit routing for the two-slot, three-level wave gate. No data-dependent timing."""

from __future__ import annotations

from typing import NamedTuple

import numpy as np


MATRIX = ((3, 5), (7, 2))


class Results(NamedTuple):
    middle: int
    high: int
    not_low: int


class Program:
    """Register IDs 0 and 1 are constants. Later IDs are inputs or latched gate results."""

    def __init__(self, *widths):
        self.inputs = []
        self.start = 2
        for width in widths:
            self.inputs.append(list(range(self.start, self.start + width)))
            self.start += width
        self.gates = []
        self.outputs = []
        self.carries = []
        self.selector = None

    @property
    def registers(self):
        return self.start + 3 * len(self.gates)

    def gate(self, early, late):
        target = self.registers
        if not (0 <= early < target and 0 <= late < target):
            raise ValueError('use only inputs and prior decisions')
        self.gates.append((early, late))
        return Results(target, target + 1, target + 2)

    def deadline(self, frame_us, late_us):
        """Shortest path from the end of a read to the launch consuming its bit."""
        slack = []
        for index, pair in enumerate(self.gates):
            for source, delay in zip(pair, (0., late_us)):
                if source >= self.start:
                    producer = (source - self.start) // 3
                    slack.append((index - producer - 1) * frame_us + delay)
        return min(slack, default=np.inf)

    def add(self, left, right, carry=0):
        if not left or len(left) != len(right):
            raise ValueError('adder inputs require the same positive width')
        result = []
        for first, second in zip(left, right):
            pair = self.gate(first, second)
            total = self.gate(carry, pair.middle)
            carry = self.gate(pair.high, total.high).not_low
            result.append(total.middle)
            self.carries.append(carry)
        return result + [carry]

    def multiply(self, left, right):
        width = len(left) + len(right)
        rows = []
        for shift, bit in enumerate(right):
            digits = [self.gate(source, bit).high for source in left]
            rows.append([0] * shift + digits + [0] * (width - shift - len(left)))
        accumulator = rows[0]
        for row in rows[1:]:
            accumulator = self.add(accumulator, row)[:width]
        return accumulator


def constant(value, width):
    return [(value >> bit) & 1 for bit in range(width)]


def compile_task(name):
    if name == 'add':
        plan = Program(8, 8, 1)
        left, right, carry = plan.inputs
        plan.outputs = [plan.add(left, right, carry[0])]
    elif name == 'subtract':
        plan = Program(8, 8)
        left, right = plan.inputs
        inverse = [plan.gate(register, 1).middle for register in right]
        plan.outputs = [plan.add(left, inverse, 1)]
    elif name == 'multiply':
        plan = Program(4, 4)
        plan.outputs = [plan.multiply(*plan.inputs)]
    elif name == 'matrix':
        plan = Program(4, 4)
        for row in MATRIX:
            terms = [plan.multiply(value, constant(weight, 4)) for value, weight in zip(plan.inputs, row)]
            plan.outputs.append(plan.add(*terms))
    elif name == 'branch':
        plan = Program(8, 8, 8, 8)
        left, right, first, second = plan.inputs
        plan.selector = plan.add(left, right)[-1]
        signed = [plan.gate(register, plan.selector).middle for register in second]
        plan.outputs = [plan.add(first, signed, plan.selector)]
    else:
        raise ValueError('unknown wave program')
    return plan