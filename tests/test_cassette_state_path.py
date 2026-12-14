from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_last_pair import identity
from analysis.cassette_mixed_bounds import compact_echo, ranges
from analysis.cassette_phase_write import prepare
from analysis.cassette_residual_load import Port
from analysis.cassette_return import clearance
from analysis.cassette_state_cross import crossed
from analysis.cassette_state_path import JOINT, CurrentOnly, Matched, erase
from analysis.cassette_time_table import Addressed, execute, programs, reference
from simulations.cassette_gap_order import electrical_pair
from simulations.cassette_phase_ring import Ring
from simulations.cassette_residual import PAIRS, SAME, Packet, ResidualField, bounds, decide, witnesses
from simulations.cassette_timed_logic import Timing


def lane(kind=Ring):
    bank = SimpleNamespace(frequency=126e6 / 1199, quiet=0.)
    now = np.ones((3, 2, 4, 3, 2), complex) * [-1., 1.]
    now[:, 1] *= np.array([1 / 3, 1 / 3, 4 / 3])[:, None]
    old = now * (.01 + .002j)
    clock = Timing(now, old, old, .1j)
    gap = Timing(electrical_pair(1.).current, old[:, 0], old[:, 0], .1j)
    receiver = kind(bank, 781250., [clock], [gap], 128, 90, 1.)
    receiver.field.drive.fill(1.)
    receiver.field.axes.fill(1.)
    receiver.field.retain.fill(1.)
    receiver.field.errors.fill(0.)
    receiver.rotation.fill(1.)
    return receiver, clock, gap


def packet():
    now = np.ones((3, 4, 2, 2), complex) * [-1., 1.]
    now[:, :, 0] *= .8 + .05j
    return Packet(now, .02j * now, .15j)


def timing():
    now = np.stack([packet().current, packet().current])
    now[0, :, :, 0] *= .05
    now[1, :, :, 1] *= .05
    return Packet(now, .005 * now, .1j)


def test_shadow_removes_only_old_motion_without_disturbing_control():
    receiver, _, _ = lane()
    clear, _, _ = lane(CurrentOnly)
    shadow = Matched(receiver, 90, {})
    receiver.field.state[:, 0, JOINT] = 5.
    clear.field.state[:] = 100.
    control = receiver.fork()
    before = receiver.field.state.copy()
    erase(control)
    np.testing.assert_array_equal(receiver.field.state, before)
    no_history = clear.alternatives(0, 1, 0)
    np.testing.assert_array_equal(no_history, control.alternatives(0, 1, 0))
    live = shadow.alternatives(0, 1, 0)
    assert not live[0].any() and no_history[0].all()
    np.testing.assert_array_equal(shadow.differences[0], 1)
    assert shadow.live.field.tick == shadow.shadow.field.tick == 1


def test_crossed_write_tracks_register_not_the_donor_wave():
    receiver, _, _ = lane()
    state = prepare(receiver, (1, 0, 1))
    motion = receiver.field.state.copy()
    counts, codes, separation, trials = crossed(receiver, state)
    assert (separation > 0).all() and counts['only_y'].all() and not counts['bad_load'].any()
    np.testing.assert_array_equal(codes[0], 0)
    np.testing.assert_array_equal(codes[1], 1)
    for donor in (0, 1, 'clear'):
        assert not trials['zero', donor][3].any() and trials['one', donor][3].all()
    assert not counts['clamped_motion_twelve'].any()
    np.testing.assert_array_equal(receiver.field.state, motion)
    assert receiver.field.tick == 3


def test_r89_last_sign_is_ambiguous_but_the_pair_is_not():
    truth = list(identity())
    assert len(truth) == 16
    for payload in (0, 1):
        group = [row for row in truth if row['payload'] == payload]
        assert {row['last'] for row in group} == {0, 1}
        assert all((row['first'] == row['last']) == payload for row in group)


def test_packet_field_is_a_direct_sum_without_an_earlier_read():
    model = packet()
    field = ResidualField([model], 4)
    rng = np.random.default_rng(93)
    prior = []
    for tick in range(12):
        drives = rng.uniform(.9, 1.1, (4, 2)) * np.exp(1j * rng.uniform(-.15, .15, (4, 2)))
        symbols = PAIRS[:, 0, None].copy()
        field.start(symbols, drives[:, :1])
        symbols[:] ^= 1
        actual = field.finish(PAIRS[:, 1, None], drives[:, 1:], tick % 3)[:, 0]
        newest = (model.current[tick % 3, 0, np.arange(2), PAIRS] * drives).sum(axis=1)
        expected = newest + sum(signal * model.ratio ** lag for lag, signal in enumerate(prior[::-1]))
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)
        np.testing.assert_array_equal(decide(actual.real, 1.), SAME)
        prior.append(.02j * newest)
    with pytest.raises(ValueError, match='earlier'):
        field.finish(1, 1., 0)
    field.start(1, 1.)
    with pytest.raises(ValueError, match='overlap'):
        field.start(0, 1.)


def test_identical_second_sign_loses_first_operand_on_deletion():
    intact = ResidualField([packet()], 4)
    erased = ResidualField([packet()], 4)
    for field, gain in ((intact, 1.), (erased, 0.)):
        field.start(PAIRS[:, 0, None], gain)
    values = intact.finish(PAIRS[:, 1, None], 1., 1).real[:, 0]
    lost = erased.finish(PAIRS[:, 1, None], 1., 1).real[:, 0]
    np.testing.assert_array_equal(decide(values, 1.), SAME)
    np.testing.assert_array_equal(lost[:2], lost[2:])
    assert np.count_nonzero(decide(lost, 1.) != SAME) == 2


def test_compact_bounds_cover_startup_corners_and_mixed_history():
    model = packet()
    args = model, .165, .01, 1., 1.
    budget = bounds(*args)
    assert budget.shape == (5, 4) and budget.min() > 0
    for case, drives in witnesses(*args):
        assert case['realized_mv'] >= budget[case['previous'], case['current']] - 1e-9
        assert np.max(abs(np.angle(drives))) <= .165 + 1e-12
    _, clock, _ = lane()
    full = clock.fitted[:, 0]
    short = compact_echo(full, .9j)
    lower, upper = ranges(model.current, full, .15j, .165, .9j)
    assert lower.shape == (3, 4, 13, 4)
    for code in range(4):
        previous = short[1, 0, np.arange(2), PAIRS[code]].sum()
        now = model.current[1, 0, np.arange(2), PAIRS].sum(axis=1)
        assert np.all(lower[1, 0, 8 + code] <= (now + previous).real)
        assert np.all(upper[1, 0, 8 + code] >= (now + previous).real)


def test_mixed_packet_ages_both_c_pulses_for_the_next_full_command():
    receiver, clock, _ = lane()
    model = packet()
    port = Port(receiver, [model], np.array([.75]))
    receiver.alternatives(0, 0, 0)
    before = port.history.copy()
    port.start(1)
    enabled, observed = port.finish(1, threshold=1.)
    assert enabled.all()
    np.testing.assert_allclose(observed, 1.8 + before[1, 1].real)
    echo = receiver.field.terms[2, 1, 1]
    np.testing.assert_allclose(port.history, before * clock.ratio + 1.75 * echo[:, :, None])
    assert port.pending is None
    port.start(1)
    _, cleared = port.finish(0, clear=True)
    np.testing.assert_allclose(cleared, -1.)


def test_independent_addresses_return_the_two_signs_on_identical_motion():
    model = timing()
    field = Addressed([model])
    controls = np.zeros(2, int), np.ones(2, complex), np.zeros(2)
    for earlier, later in PAIRS:
        field.excite((earlier, later), np.ones(2))
        before = field.motion.copy()
        result = field.read(np.array([[False], [True]]), *controls)
        np.testing.assert_array_equal(result[:, 0] > 0, [later, earlier])
        np.testing.assert_array_equal(field.motion, before)
    for port in (0, 1):
        assert clearance(model, .16, .05, port)[:, 1 - port].min() > 0
        assert clearance(model, .16, .05, port)[:, port].min() < 0


def test_every_four_instruction_program_and_its_preset_twin():
    codes, initial = programs(102)
    length = codes.size
    draws = (np.ones((length, 2)), np.zeros((length, 2), int), np.ones((length, 2)), np.zeros((length, 2)))
    output, opposite = execute([timing()], codes, initial, draws, 'addressed')
    np.testing.assert_array_equal(output[:, :, 0], reference(codes, initial))
    np.testing.assert_array_equal(opposite[:, :, 0], reference(codes, 1 - initial))
    np.testing.assert_array_equal((output ^ opposite)[:, :, 0], np.logical_and.accumulate((codes == 1) | (codes == 2), axis=1))
    assert (output[:, -1] != opposite[:, -1]).sum() == 32
    for mode in ('early', 'late', 'swap', 'no_first', 'no_second'):
        broken = execute([timing()], codes, initial, draws, mode)[0]
        assert (broken != output).any()