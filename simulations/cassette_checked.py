"""Bit-serial reference and observable checks for the R52-R54 phase update."""

import numpy as np


BITS = 8
MASK = (1 << BITS) - 1
POLICIES = ('blind', 'level', 'residue', 'both')


def serial_add(phase, step, fine):
    """One full adder, least significant bit first. Return the wrap as bit eight."""
    phase, step, carry = np.broadcast_arrays(phase, step, fine)
    for value, limit in ((phase, MASK), (step, MASK), (carry, 1)):
        if value.dtype.kind not in 'iub' or np.any((value < 0) | (value > limit)):
            raise ValueError('operand outside declared width')
    word = np.zeros(phase.shape, dtype=np.uint16)
    for bit in range(BITS):
        left, right = (phase >> bit) & 1, (step >> bit) & 1
        partial = left ^ right
        word |= (partial ^ carry).astype(np.uint16) << bit
        carry = (partial & carry) | (left & right)
    return word | (carry.astype(np.uint16) << BITS)


def residue(phase, step, fine, word):
    """Horner reduction of the input minus output, without an expected sum or carry chain."""
    remainder = 4 * (word >> BITS)
    for bit in reversed(range(BITS)):
        digits = ((phase >> bit) & 1) + ((step >> bit) & 1) + (fine if bit == 0 else 0)
        remainder = (5 + 2 * remainder + digits - ((word >> bit) & 1)) % 5
    return remainder


def near_threshold(reading):
    magnitude = np.abs(reading)
    return (magnitude <= .25) | (np.abs(magnitude - 2) <= .25)