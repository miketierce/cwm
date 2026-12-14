from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_exchange_bits import ideal, prepare, route
from analysis.cassette_home import DESTINATION, HOME, graph, maps, synchronize, trajectory
from analysis.cassette_phase_read import INJECT, MODES as READ_MODES, digital, read_phase, run, search
from analysis.cassette_phase_slip import predict
from analysis.cassette_phase_study import score, walk
from analysis.cassette_phase_write import circulate, compute
from analysis.cassette_toggle_faults import intervention, predicted, stimuli
from analysis.cassette_toggle_programs import errors, run as toggle_stream
from analysis.cassette_unroute import execute, expected
from simulations.cassette_gap_order import electrical_pair
from simulations.cassette_phase_ring import CYCLE, FAULTS, MODES, PHASE, Ring, pack, permutations_table, step, successor, unpack
from simulations.cassette_timed_logic import Timing
from simulations.cassette_toggle import Votes, digital_check, reference, word


def field(length=128, runner=Ring, echo=.01):
    bank = SimpleNamespace(frequency=126e6 / 1199, quiet=0.)
    taps = np.ones((3, 2, 4, 3, 2), complex) * [-1, 1]
    taps[:, 1] *= np.array([1 / 3, 1 / 3, 4 / 3])[:, None]
    old = taps * echo * (1. + .2j)
    clock = Timing(taps, old, old, .15j)
    pair = electrical_pair(1.)
    gap = Timing(pair.current, old[:, 0], old[:, 0], clock.ratio)
    receiver = runner(bank, 781250., [clock], [gap], length, 77, 1.)
    receiver.field.drive.fill(1.)
    receiver.field.axes.fill(1.)
    receiver.field.errors.fill(0.)
    receiver.field.retain.fill(1.)
    receiver.rotation.fill(1.)
    return receiver


def test_toggle_connections_match_every_byte_and_both_presets():
    assert digital_check() == 262144
    first, second, initial = stimuli()
    for reverse in (False, True):
        actual = reference(first, second, initial, reverse)
        opposite = reference(first, second, 1 - initial, reverse)
        np.testing.assert_array_equal(actual ^ opposite, True)
    sequence = np.array([0, 1, 1, 0, 1, 0, 0, 1])
    right = np.array([1, 1, 0, 0, 1, 1, 0, 0])
    for mode, toggles in [('forward', [0, 5]), ('opposite', [2, 7])]:
        incoming, selected, launched, mixed, observed, other = word(field(runner=Votes), sequence, right, 0, mode)
        np.testing.assert_array_equal(np.flatnonzero((incoming ^ observed)[:, 0, 0]), toggles)
        np.testing.assert_array_equal(incoming, launched)
        np.testing.assert_array_equal(selected, incoming ^ (mode == 'opposite'))
        np.testing.assert_array_equal(observed ^ other, mixed)


def test_counterfactual_fork_keeps_old_motion_and_does_not_advance_control():
    receiver = field(runner=Votes)
    receiver.alternatives(0, 0, np.ones(receiver.shape, bool))
    before = receiver.field.state.copy()
    assert abs(before).max() > 0
    other = receiver.fork()
    np.testing.assert_array_equal(other.field.state, before)
    other.alternatives(1, 0, np.zeros(receiver.shape, bool))
    assert other.field.tick == 2 and receiver.field.tick == 1
    np.testing.assert_array_equal(receiver.field.state, before)


@pytest.mark.parametrize('wiring', ['forward', 'high'])
def test_perturbations_select_disjoint_inputs_and_survive_only_with_feedback(wiring):
    data = tuple(item[74:76] for item in stimuli())
    first, second, _ = data
    for slot, fault in product((2, 3), FAULTS):
        _, changes = intervention(field(16, Votes), data, wiring, slot, fault)
        np.testing.assert_array_equal(changes[:, :, 0, 0], predicted(first != second, slot, fault, wiring == 'high'))
        if fault == 'both':
            np.testing.assert_array_equal(changes[:, -1], wiring == 'forward')


def test_wrong_selected_result_enters_both_paths_and_two_misses_cancel():
    receiver = field(8, Votes)
    data = np.zeros((1, 8), int), np.ones((1, 8), int), np.zeros(1, int)
    receiver.rotation[[1, 5]] = -1.
    observed = toggle_stream(receiver, data, 'forward')
    counts = errors(data, observed, False)
    for name, amount in dict(local_errors=2, errors=4, final_errors=0, inherited=3, cancelled=1).items():
        np.testing.assert_array_equal(counts[name].sum(axis=tuple(range(counts[name].ndim - 2))), amount)
    np.testing.assert_array_equal(observed[0], observed[1])


def test_live_overwrite_broadcasts_and_broken_second_c_can_hide_on_return():
    receiver = field()
    for command, initial in product(range(4), range(4)):
        bits = np.array([initial >> 1, initial & 1], bool)
        values = prepare(receiver, bits)
        buffered = route(receiver.fork(), command, values)[0]
        np.testing.assert_array_equal(buffered[:, 0, 0], ideal(command, bits))
        live = route(receiver.fork(), command, values, 'live')[0]
        np.testing.assert_array_equal(live[:, 0, 0], ideal(command, bits, True))
        broken = route(receiver, command, values, 'bad_c')[0]
        assert bool((broken != buffered).any()) == (command in (0, 3))
        np.testing.assert_array_equal(route(receiver, command, broken, 'bad_c')[0], values)


def test_three_register_inverse_must_undo_in_reverse_order():
    initial = np.array([0, 1, 0], bool)
    state = prepare(field(), initial)
    sequence = [((0, 1), 2), ((1, 2), 2)]
    proper = execute(field(), state, sequence, 'undo', None)[0]
    np.testing.assert_array_equal(proper[:, :, 0, 0], expected(initial, sequence))
    same = execute(field(), state, sequence, 'same_order', None)[0]
    assert not np.array_equal(same[-1], state)
    wrong = execute(field(), state, sequence, 'one_flip', 0)[0]
    np.testing.assert_array_equal((wrong[-1] != state).sum(axis=0), 1)


def test_ring_matches_original_joint_field_with_changing_selector_and_c_inputs():
    original, dynamic = field(16, Votes), field(16)
    for index in range(16):
        carry = np.array([[True], [False]]) ^ bool(index & 1)
        args = (index >> 2 & 1, index >> 1 & 1, carry)
        np.testing.assert_array_equal(dynamic.alternatives(*args), original.alternatives(*args))
    assert dynamic.field.tick == 16


def test_all_ring_states_and_nonzero_phase_slips_use_actual_votes():
    layouts = list(permutations_table())
    assert len(layouts) == 96 and sum(row['count'] == 1 for row in layouts) == 24
    chosen, = [row for row in layouts if row['selected']]
    assert chosen['cycles'] == '03612754'
    receiver = field()
    for start in CYCLE:
        state = prepare(receiver, unpack(start))
        for mode in MODES:
            observed, _ = step(receiver.fork(), state, mode)
            np.testing.assert_array_equal(pack(observed), successor(start, mode))
        normal, branches = walk(receiver.fork(), state, 16)
        assert score(start, normal, branches)['perfect'].all()
        for fault in product((0, 1), FAULTS):
            actual, _ = walk(receiver.fork(), state, 16, fault=fault)
            np.testing.assert_array_equal((PHASE[actual[1:]] - PHASE[normal[1:]]) % 8, predict(start, *fault))
        control, branches = walk(receiver.fork(), state, 16, 'untapped')
        stats = score(start, control, branches)
        assert not stats['failed_returns'].any() and not stats['perfect'].any()


def test_phase_decoder_and_odd_reentry_are_not_absolute_correction():
    assert sum(row['selected'] for row in search()) == 3
    recovered = 0
    for start in CYCLE:
        receiver = field(200)
        initial = prepare(receiver, unpack(start))
        np.testing.assert_array_equal(pack(read_phase(receiver.fork(), initial)[0]), PHASE[start])
        for mode in READ_MODES:
            states, reads, _ = run(receiver.fork(), initial, mode)
            np.testing.assert_array_equal(reads[:, 0, 0], digital(start, mode))
            np.testing.assert_array_equal(PHASE[states], reads)
            if mode == 'excursion':
                assert not reads[INJECT + 1, 0, 0] % 2 and reads[INJECT + 2, 0, 0] % 2
                recovered += int(reads[-1, 0, 0] == digital(start, 'odd')[-1])
    assert recovered == 4


def test_shortest_word_requires_partial_reversal_and_fault_selects_zero():
    mapping = maps()
    ordinary = list(graph(mapping, 'NOAE'))
    assert min(row['size'] for row in ordinary) == 4
    full = list(graph(mapping, 'NOAES'))
    assert len(full) == 231
    assert next(row['path'] for row in full if row['size'] == 1) == HOME
    assert len(HOME) == 9
    for start in CYCLE:
        receiver = field()
        initial = prepare(receiver, unpack(start))
        result, states, _, _ = synchronize(receiver.fork(), initial)
        np.testing.assert_array_equal(PHASE[states[:, 0, 0]], trajectory(mapping, PHASE[start], HOME))
        np.testing.assert_array_equal(PHASE[pack(result)], DESTINATION)
        broken = synchronize(receiver, initial, invert=8)[0]
        np.testing.assert_array_equal(pack(broken), 0)
        np.testing.assert_array_equal(synchronize(receiver, broken)[0], result)


def test_computed_write_survives_movement_without_the_source_flag():
    receiver = field(3 + 57 * 4)
    state = prepare(receiver, [1, 1, 1])
    for left, right, expected in ((0, 15, 0), (2, 3, 1), (7, 8, 1), (15, 15, 0)):
        vote = compute(receiver, left, right)[0][-1]
        np.testing.assert_array_equal(vote, expected)
        written = synchronize(receiver, state, final_bit=~vote)[0]
        vote[:] = ~vote
        state, codes, _, observed, _ = circulate(receiver, written)
        np.testing.assert_array_equal(codes[[3, 11]] & 1, 0)
        np.testing.assert_array_equal(observed, expected)
    assert receiver.field.tick == 3 + 57 * 4