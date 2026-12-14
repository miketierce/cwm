"""Two observed votes and one retained bit drive the next pair of launches."""

from itertools import permutations, product

import numpy as np

from analysis.cassette_order_table import decoder, projections
from analysis.cassette_winner import JOINT
from simulations.cassette_gap_order import GREATER, LESS, RATIO
from simulations.cassette_toggle import Votes


CYCLE = np.array([0, 3, 6, 1, 2, 7, 5, 4])
PHASE = np.argsort(CYCLE)
MODES = ('ring', 'untapped', 'no_invert', 'live', 'wrong_k')
FAULTS = ('selector', 'carry', 'both')


def unpack(code):
    return np.stack([(np.asarray(code) >> bit & 1).astype(bool) for bit in (2, 1, 0)])


def pack(registers):
    control, first, second = registers
    return 4 * control.astype(int) + 2 * first.astype(int) + second.astype(int)


def successor(code, mode='ring', fault=None):
    """Independent logical description of the completed exchange, for scoring only."""
    control, first, second = unpack(code)
    switch = control ^ (mode == 'wrong_k')
    head = np.where(switch, second, first)
    tail = np.where(switch, head if mode == 'live' else first, second ^ (mode != 'untapped'))
    if fault is not None:
        slot, wire = fault
        flip = (switch & (wire != 'carry')) | (~switch & (wire != 'selector'))
        if slot == 0:
            head ^= flip
        else:
            tail ^= flip
    return pack((head, control ^ (mode != 'no_invert'), tail))


def permutations_table():
    states = np.arange(8)
    for tapped, order, inversions in product((False, True), permutations(range(3)), range(8)):
        control, first, second = unpack(states)
        head = np.where(control, second, first)
        tail = np.where(control, first, second ^ tapped)
        terms = np.stack((head, tail, control))
        mapping = pack(terms[list(order)]) ^ inversions
        np.testing.assert_array_equal(np.sort(mapping), states)
        remaining = set(range(8))
        cycles = []
        while remaining:
            value = min(remaining)
            cycle = []
            while value in remaining:
                remaining.remove(value)
                cycle.append(value)
                value = int(mapping[value])
            cycles.append(''.join(map(str, cycle)))
        selected = tapped and order == (0, 2, 1) and inversions == 2
        if selected:
            np.testing.assert_array_equal(mapping[CYCLE], np.roll(CYCLE, -1))
            np.testing.assert_array_equal(mapping, successor(states))
        yield dict(tapped=tapped, order=''.join('HTK'[index] for index in order), inversions=inversions,
                   cycles=' '.join(cycles), count=len(cycles), selected=selected)


class Ring(Votes):
    """Joint arm only. A, B and C now accept independent signs in each model."""

    def alternatives(self, first, second, carry):
        field = self.field
        tick = field.tick
        field.tick += 1
        drive = field.drive[tick]
        axes = field.axes[tick, :, JOINT]
        noise = field.noise[tick]
        if self.split:
            left = np.where(first, 1., -1.) * drive[0, :, None]
            right = np.where(second, 1., -1.) * drive[1, :, None]
            total = (self.level * axes[0] * (left + right)).real + noise[0].real
            diff = (self.level * axes[0] * self.rotation[tick] * (left - right)).real + noise[0].imag
            mixed = abs(total) < self.level * RATIO
            return mixed, np.where(mixed, diff > 0, carry), np.where(mixed, diff < 0, carry)
        terms = np.zeros((2, 3, 3, *self.shape), complex)
        for slot, bit in enumerate((first, second, carry)):
            positive, negative = field.terms[slot, 1, ..., None, :], field.terms[slot, 0, ..., None, :]
            terms += np.where(bit, positive, negative) * drive[slot, :, None]
        current, older = terms
        history = field.state[:, :, JOINT]
        raw = (current + history)[field.positions[tick, :, JOINT], np.arange(3)]
        history[:] = history * field.ratio + older
        gap, early, late = raw * axes[:, None, None] + noise[:, None, None]
        held = field.retain[tick, JOINT] * early.real + field.errors[tick, JOINT]
        readings = gap, early.real, late.real - held / 3
        mixed, flags = decoder('center', self.level, projections(readings, noise[0], self.rotation[tick]))
        return mixed, flags[GREATER], flags[LESS]


def step(receiver, state, mode='ring', fault=None):
    """No phase index or expected state enters the two decisions."""
    if mode not in MODES or (fault is not None and fault not in product((0, 1), FAULTS)):
        raise ValueError('invalid ring connection')
    control, first, second = state
    launched = control ^ (mode == 'wrong_k')

    def read(slot, drive, polarity):
        if fault is not None and slot == fault[0]:
            drive = drive ^ (fault[1] in ('carry', 'both'))
            polarity = polarity ^ (fault[1] in ('selector', 'both'))
        mixed, positive, negative = receiver.alternatives(launched, 0, drive)
        return np.where(polarity, positive, negative), mixed

    head, branch_one = read(0, first, second)
    tail, branch_two = read(1, second ^ (mode != 'untapped'), head if mode == 'live' else first)
    return np.stack((head, control ^ (mode != 'no_invert'), tail)), np.stack((branch_one, branch_two))