from itertools import permutations

import numpy as np
import pytest

from analysis.cassette_checked_report import charge
from analysis.cassette_checked_study import (
    BLOCKS, COUNT, LENGTH, SEEDS, Commands, commands, digital, outcomes, replay,
)
from simulations.cassette_checked import BITS, POLICIES, near_threshold, residue, serial_add
from simulations.cassette_gate import HISTORY


class IdealField:
    shape = (1, len(POLICIES), 1)

    def __init__(self, readings=None):
        self.state = np.zeros(self.shape, int)
        self.readings = readings or {}
        self.tick = HISTORY

    def read(self, bits, missing, reference):
        value = sum(2 * np.asarray(bit, int) - 1 for slot, bit in enumerate(bits) if slot != missing)
        level = self.readings.get(self.tick - HISTORY, np.real(reference * value))
        self.tick += 1
        self.state += 1
        return np.broadcast_to(level, self.shape)


def constant(phase=0, step=0, fine=0):
    return Commands(np.full(BLOCKS, phase), np.full(COUNT, step), np.full(COUNT, fine), np.zeros(BLOCKS, int))


def test_serial_adder_and_checker_exhaustive():
    index = np.arange(1 << 17)
    phase, step, fine = index >> 9, index >> 1 & 255, index & 1
    words = serial_add(phase.astype(np.uint8), step.astype(np.uint8), fine)
    np.testing.assert_array_equal(words, phase + step + fine)
    assert not residue(phase, step, fine, words).any()
    assert residue(phase, step, fine, words ^ 256).all()
    for digits in ((256, 0, 0), (0, -1, 1), (0, 0, 2)):
        with pytest.raises(ValueError, match='width'):
            serial_add(*digits)


def test_all_single_count_changes_but_not_all_double_changes_are_detected():
    for shift in range(BITS):
        for correct, observed in permutations(range(4), 2):
            target = correct << shift
            phase = min(target, 255)
            assert residue(phase, target - phase, 0, observed << shift) != 0
    assert residue(0, 0, 0, 5) == 0
    assert residue(37, 150, 1, 248) == 0


def test_warning_includes_exact_band_limits():
    for boundary in (-2., 0., 2.):
        values = boundary + np.array([-.251, -.25, 0., .25, .251])
        np.testing.assert_array_equal(near_threshold(values), [False, True, True, True, False])
    assert not near_threshold(np.array([-3., -1., 1., 3.])).any()


def test_clean_block_feedback_and_skipped_draws_consume_no_frames():
    field = IdealField()
    inputs = commands(SEEDS[0])
    np.testing.assert_array_equal(np.bincount(inputs.positions), np.full(LENGTH, 2))
    trace = replay(field, inputs, 'clean')
    assert (trace.output == digital(inputs)[:, None, None, None]).all()
    assert (trace.second == -1).all() and (field.state == BITS * COUNT).all()


def test_correct_number_does_not_imply_valid_pulse():
    inputs = constant()
    trace = replay(IdealField(), inputs, 'missing')
    events = outcomes(trace, inputs, digital(inputs), 'missing')
    assert events['exact'].all()
    np.testing.assert_array_equal(events['missed_right'].sum(axis=0).ravel(), [BLOCKS, 0, BLOCKS, 0])
    np.testing.assert_array_equal(events['retries'].sum(axis=0).ravel(), [0, BLOCKS, 0, BLOCKS])


def test_one_bad_update_poisoning_an_entire_block_uses_no_reference_feedback():
    inputs = constant()
    field = IdealField()
    trace = replay(field, inputs, 'reference')
    events = outcomes(trace, inputs, digital(inputs), 'reference')
    np.testing.assert_array_equal(events['wrong'].sum(axis=0).ravel(), [COUNT, 0, 0, 0])
    np.testing.assert_array_equal(events['inherited'].sum(axis=0).ravel(), [COUNT - BLOCKS, 0, 0, 0])
    assert not trace.phase[::LENGTH].any()
    np.testing.assert_array_equal(field.state.ravel(), BITS * (COUNT + np.array([0, BLOCKS, BLOCKS, BLOCKS])))


def test_repeated_missing_launch_halts_only_rejecting_lanes_until_supplied_start():
    field = IdealField()
    inputs = constant()
    trace = replay(field, inputs, 'repeated')
    events = outcomes(trace, inputs, digital(inputs), 'repeated')
    assert (trace.output[:, 0, [1, 3]] == -1).all() and (trace.output[:, 0, [0, 2]] == 0).all()
    assert events['rejected'][::LENGTH, 0, 1].all()
    assert events['inhibited'][:, 0, 1].sum() == COUNT - BLOCKS
    np.testing.assert_array_equal(field.state.ravel(), BITS * np.array([COUNT, 2 * BLOCKS, COUNT, 2 * BLOCKS]))


def test_retry_reuses_original_operands_and_a_collision_feeds_the_next_phase():
    field = IdealField({7: .13, 10: 1.956, 14: -1.990})
    trace = replay(field, constant(37, 150, 1), 'clean')
    assert (trace.first[0] == 316).all()
    np.testing.assert_array_equal(trace.second[0].ravel(), [-1, 248, 248, 248])
    np.testing.assert_array_equal(trace.output[0].ravel(), [316, -1, 248, -1])
    np.testing.assert_array_equal(trace.phase[1].ravel(), [60, -1, 248, -1])
    assert trace.output[1, 0, 2, 0] == 399


def test_failed_attempts_still_cost_time_and_checks():
    clock = dict(counter_ticks_per_byte=2556664, table_bits=156, phase_bits=11)
    ledger = charge(dict(policy='both'), 2, 3, 1, clock)
    assert ledger['selections'] == ledger['level_comparisons'] == 72
    assert ledger['warning_comparisons'] == 144 and ledger['residue_steps'] == 24
    assert ledger['counter_ticks'] == 3 * 2556664 and ledger['check_ticks'] == 27
    assert ledger['ms_per_exact'] == pytest.approx(3 * (2556664 + 9) / 126000)
    assert charge(dict(policy='level'), 1, 2, 0, clock)['ms_per_exact'] is None
    direct = charge(dict(policy='serial'), 1, 1, 1)
    assert direct['full_adder_steps'] == 8 and direct['counter_ticks'] == direct['projections'] == 0