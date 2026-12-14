"""R71. Convert the direction of non-cancellation into a digit comparison."""

import numpy as np

from simulations.cassette_gap_read import MIXED, OFFSET, TRIPLES, arc, branch, extremes, margins
from simulations.cassette_timed_logic import Timing


OPERATIONS = ('update', 'keep', 'greater', 'less')
UPDATE, KEEP, GREATER, LESS = range(4)
RATIO = 4 / 3
TOLERANCE = .05


def decode(in_phase, quadrature, early, delayed, threshold):
    """Return the four candidate signs on one trajectory, with no access to operand bits."""
    mixed = branch(in_phase, threshold)
    keep = np.where(mixed, early, delayed)
    greater = np.where(mixed, quadrature, delayed)
    less = np.where(mixed, -quadrature, delayed)
    return mixed, np.stack((early, keep, greater, less)) > 0


def target(operation, first, second, carry):
    left = np.where(operation == LESS, 1 - first, first)
    right = np.where(operation == GREATER, 1 - second, second)
    return np.where(operation == KEEP, carry, left + right + carry >= 2).astype(bool)


def digital_check():
    cases = np.arange(1 << 17)
    left, right, initial = cases >> 9, cases >> 1 & 255, cases & 1
    answers = ((left + right + initial) >> 8, initial, np.where(initial, left >= right, left > right),
               np.where(initial, left <= right, left < right))
    for operation, expected in enumerate(answers):
        carry = initial
        for bit in range(8):
            carry = target(operation, left >> bit & 1, right >> bit & 1, carry)
        np.testing.assert_array_equal(carry, expected)
    return len(answers) * len(cases)


def electrical_pair(level):
    """Memoryless electronic I = A + B, Q = A - B, one disturbance per input."""
    current = np.zeros((3, 4, 3, 2), complex)
    current[:, :, :2] = level * np.array([1 + 1j, 1 - 1j])[:, None] * [-1., 1.]
    zeros = np.zeros_like(current)
    return Timing(current, zeros, zeros, 0j)


def preconditions(gap, angle, quiet, level):
    """Independent threshold endpoints and extra Q skew, including all interior rotations."""
    threshold = RATIO * level
    relation = margins(gap, angle, quiet, level, threshold) - threshold * TOLERANCE
    low, high = extremes(gap, angle, -1j * np.array(arc(3.)), True)
    order = np.where(TRIPLES[:, 0], low, -high).min(axis=(0, 1, 2)) - (3 * quiet + OFFSET * level)
    return relation, order


def components(relation, order, early, delayed):
    """All arbitrary joins and startup. The mixed KEEP uses E, not a copy of the input."""
    if any(field.shape != (9, 8) for field in (relation, order, early, delayed)):
        raise ValueError('all eight predecessors and startup are required')
    keep = np.minimum(relation, np.where(MIXED, early, delayed))
    compare = np.minimum(relation, np.where(MIXED, order, delayed))
    return np.stack((early, keep, compare, compare))