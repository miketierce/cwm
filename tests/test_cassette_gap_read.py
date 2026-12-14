from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_gap_overlap import shared
from analysis.cassette_gap_programs import Field, tables, trial
from analysis.cassette_order_programs import digits, reference
from analysis.cassette_order_table import decoder, skew
from analysis.cassette_priority import play, predictions, stimuli
from analysis.cassette_winner import WinnerField, score, tournament
from simulations.cassette_gap_order import GREATER, LESS, RATIO, components, decode, electrical_pair, preconditions, target
from simulations.cassette_gap_read import MIXED, SLOTS, TRIPLES, branch, challenges, extremes, margins
from simulations.cassette_timed_logic import Timing


BANK = SimpleNamespace(frequency=126e6 / 1199, quiet=0.)
RATE = 781250.


def synthetic():
    current = np.ones((3, 2, 4, 3, 2), complex) * [-1, 1]
    current[:, 1] *= np.array([1 / 3, 1 / 3, 4 / 3])[:, None]
    empty = np.zeros_like(current)
    return Timing(current, empty, empty, 0j), electrical_pair(1.)


def field(length, seed=68):
    clock, gap = synthetic()
    result = Field(BANK, RATE, [clock], [gap], length, seed)
    result.drive.fill(1.)
    result.axes.fill(1.)
    result.errors.fill(0.)
    result.retain.fill(1.)
    return result


def test_gap_excludes_current_c_but_keeps_preceding_c():
    clock, pair = synthetic()
    old = np.zeros_like(pair.current)
    old[:, :, 2] = [-.2, .2]
    gap = Timing(pair.current, old, old, .1j)
    trials = [Field(BANK, RATE, [clock], [gap], 2, 68) for _ in range(2)]
    first = [item.launch(0, 1, carry) for carry, item in enumerate(trials)]
    np.testing.assert_array_equal(first[0][0], first[1][0])
    assert (first[0][1] != first[1][1]).all()
    second = [item.launch(1, 1, 0) for item in trials]
    assert (second[0][0] != second[1][0]).all()
    invalid = Timing(old, old, old, .1j)
    with pytest.raises(ValueError, match='precede'):
        Field(BANK, RATE, [clock], [invalid], 2, 68)
    with pytest.raises(ValueError, match='carry'):
        extremes(invalid, .1, [1.], True)


def test_gap_range_contains_all_short_histories_and_realizable_failures():
    _, gap = synthetic()
    echo = np.full_like(gap.current, .2) * [-1, 1]
    clock = Timing(gap.current, echo, echo, .25j)
    low, high = extremes(clock, .1, [1.], True)
    codes = np.array(list(np.ndindex(8, 8, 8)))
    prior, previous, current = codes.T
    literal = (gap.current[1, 0, SLOTS, TRIPLES[current]] + echo[1, 0, SLOTS, TRIPLES[previous]]
               + clock.ratio * echo[1, 0, SLOTS, TRIPLES[prior]]).sum(axis=1).real
    assert np.all(low[0, 1, 0, previous, current] <= literal)
    assert np.all(literal <= high[0, 1, 0, previous, current])
    values = margins(clock, .1, .02, 1., 1.)
    np.testing.assert_array_equal(values[:, ::2], values[:, 1::2])
    for row, drive in challenges(clock, .1, .02, 1., 1.):
        assert row['realized_mv'] >= values[row['previous'], row['current']] - 1e-9
        assert np.max(abs(np.angle(drive))) <= .1 + 1e-12
        assert row['wrong'] == (row['realized_mv'] < 0)
    assert not branch(1., 1.) and not branch(-1., 1.)


def test_shared_guard_combines_pulses_instead_of_charging_two_launch_errors():
    wave, gap = synthetic()
    selected = Timing(wave.current[1], wave.first[1], wave.fitted[1], 0j)
    bound = shared(selected, gap, 1, .1, .01, 1., .305, 8, 3, -1)
    rng = np.random.default_rng(70)
    gains = rng.uniform(.9, 1.1, (200, 3)) * np.exp(1j * rng.uniform(-.1, .1, (200, 3)))
    common, slip, pre = np.exp(1j * np.deg2rad(rng.uniform(-1., 1., (3, 200))))
    early, late = (selected.current[:, 0][:, SLOTS, TRIPLES[3]] @ gains.T) * common
    probe = (gap.current[1, 0, SLOTS, TRIPLES[3]] @ gains.T) * common * pre
    inside = 1. - .05 + probe.real
    delayed = (late * slip).real - (early.real + .03 + 1.) / 3 - .05
    assert bound <= np.min((inside + delayed) / 2) + 1e-10


def test_four_decisions_on_identical_waves_and_reversal_only_on_mixed_pairs():
    first, second, carry = TRIPLES.T
    values = (2 * (first + second - 1), 2 * (first - second), 2 * TRIPLES.sum(axis=1) - 3, 2 * carry - 1)
    mixed, normal = decode(*values, RATIO)
    np.testing.assert_array_equal(mixed, MIXED)
    np.testing.assert_array_equal(normal, target(np.arange(4)[:, None], first, second, carry))
    _, reversed_sign = decoder('reverse_q', 1., values)
    np.testing.assert_array_equal(reversed_sign[:2], normal[:2])
    np.testing.assert_array_equal(reversed_sign[2:], normal[2:] ^ MIXED)
    _, missing = decoder('dead_d', 1., values)
    assert not missing[1:, ~MIXED].any()
    assert (missing[1:, ~MIXED] != normal[1:, ~MIXED]).any()


def test_order_orientation_is_not_a_requirement_on_equal_pairs():
    _, gap = synthetic()
    relation, order = preconditions(gap, .01, 0., 1.)
    assert order[:, ~MIXED].max() < 0 < order[:, MIXED].min()
    delayed = np.where(np.broadcast_to(MIXED, order.shape), -1., 1.)
    assert components(relation, order, np.ones_like(order), delayed).min() > 0
    with pytest.raises(ValueError, match='startup'):
        components(relation[:-1], order, delayed, delayed)


def test_table_uses_input_c_only_as_label_after_the_wave():
    for policy, count in (('wave', 0), ('always_early', 2), ('inverted', 2)):
        scores = trial(field(8), tables(TRIPLES), 1., policy, True)
        np.testing.assert_array_equal(scores['errors'], count)
    np.testing.assert_array_equal(scores['branch_errors'], 8)


def test_polarity_changes_byte_order_without_changing_operands():
    first, second = digits([255, 64, 128]), digits([1, 64, 127])
    for key in (0, 37, 128, 255):
        operations = np.where(digits([key] * 3), GREATER, LESS)
        result = reference((first, second, operations, np.zeros(3, int)))
        np.testing.assert_array_equal(result[:, -1], (np.array([255, 64, 128]) ^ key) < (np.array([1, 64, 127]) ^ key))


def test_winner_routing_uses_observed_flags_and_keeps_earliest_duplicate():
    values = np.array([[177, 0, 35, 171, 196, 0, 11, 228]] * 3)
    masks = np.array([0, 128, 222])
    draws = field(168)
    receiver = WinnerField(draws, np.ones((168, 8, 1, 1)), 1., False)
    result = tournament(receiver, values, masks)
    np.testing.assert_array_equal(result[0][:, -1, 0, 0], [1, 3, 4])
    assert not score(values, masks, result)['stage_errors'].any()

    class WrongFirstChoice:
        shape = (1, 1)

        def __init__(self):
            self.incumbent = []

        def launch(self, first, second, carry, reverse):
            self.incumbent.append(second.item())
            return True, np.full(self.shape, len(self.incumbent) == 8)

    forced = WrongFirstChoice()
    tournament(forced, np.array([[1, 201, 3]]), [0])
    np.testing.assert_array_equal(forced.incumbent[8:], digits([201])[0])


def test_reversal_influence_and_write_polarity_are_independent():
    first, second, initial = stimuli()
    expected, change = predictions(first, second, initial)
    other, opposite = predictions(second, first, initial)
    np.testing.assert_array_equal(change, opposite)
    np.testing.assert_array_equal(change[:, :, -1].sum(axis=1), 2 ** np.arange(1, 9))
    assert change.sum() == 3586 and change[:, :, -1].sum() == 510
    pattern = 2 * 0x25
    selected = slice(pattern, pattern + 2)
    for write_first, target_values in ((True, expected), (False, other)):
        for slot in range(-1, 8):
            receiver = WinnerField(field(16), skew(76, 16), 1., False)
            _, actual = play(receiver, first[selected], second[selected], initial[selected], slot, write_first)
            desired = target_values[selected] ^ (change[slot, selected] if slot >= 0 else False)
            np.testing.assert_array_equal(actual[:, :, 0, 0], desired)