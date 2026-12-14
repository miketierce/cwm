import numpy as np
import pytest

from analysis.cassette_join_study import follow
from analysis.cassette_join_swap import POLICIES, routing, run, transitions
from analysis.cassette_modal_control import confirm
from analysis.cassette_return import clearance
from analysis.cassette_time_table import programs, reference
from simulations.cassette_join import HOLD, QUIET, START, allowed, join_bounds, schedule, trigger
from simulations.cassette_modal_control import controls, design
from simulations.cassette_return_stress import (
    PAIRS, PERIOD, PORTS, READ_PORT, Packet, ages, floor, screen, shape, shifted, witness,
)


FREQUENCY = 126e6 / 1199
SECONDS = ages(FREQUENCY, 781250.)
PARAMS = SECONDS, FREQUENCY, .165, .05


def packet():
    taps = np.ones((2, 3, 4, 2, 2), complex) * [-1., 1.]
    taps[0, :, :, 0] *= .13 + .03j
    taps[1, :, :, 1] *= .21 - .05j
    return Packet(taps, .06 * taps, .15j)


def draws(count):
    return np.ones((count, 2)), np.ones((count, 2), int), np.ones((count, 2)), np.zeros((count, 2))


def test_shared_frequency_uses_both_releases_and_every_packet_age():
    model = packet()
    np.testing.assert_allclose(SECONDS[:, 1] * FREQUENCY, [[168, 124], [228, 184]])
    np.testing.assert_allclose(np.diff(SECONDS, axis=1), 1 / 781250.)
    phase = -2j * np.pi * 4.7
    clock = shifted(model, SECONDS, FREQUENCY, -4.7)
    np.testing.assert_allclose(clock.current, model.current * np.exp(phase * SECONDS)[:, :, None, :, None])
    for lag in (1, 2, 7):
        actual = clock.previous * clock.ratio ** (lag - 1)
        rotation = np.exp(phase * (SECONDS + PERIOD * lag / FREQUENCY))[:, :, None, :, None]
        np.testing.assert_allclose(actual, model.previous * model.ratio ** (lag - 1) * rotation)


def test_disk_precedes_gain_and_tracks_the_two_polarities():
    np.testing.assert_allclose(floor(np.array([2., .8, -2.]), 0., 1.), [.9, -.22, -3.3])
    model = packet()
    changes = np.array([[.1, -.2j], [.3j, .4]])
    delta = shape(model, changes)
    np.testing.assert_allclose(abs(delta[:, 0, 0, :, 0]), abs(changes))
    np.testing.assert_allclose(delta[..., 1], -delta[..., 0])
    moved = shifted(model, SECONDS, FREQUENCY, 0., delta)
    np.testing.assert_allclose(moved.previous, model.previous)


def test_zero_error_matches_explicit_sign_and_linked_predecessor_enumeration():
    model = packet()
    plain = screen(model, *PARAMS, 0., 0.)
    linked = screen(model, *PARAMS, 0., 0., linked=True)
    for read, port in enumerate(READ_PORT):
        full = clearance(model, *PARAMS[2:], port)[:, read]
        mask = np.r_[np.any(PAIRS == read, axis=1), True]
        assert plain.lower[read] == pytest.approx(full.min())
        assert linked.lower[read] == pytest.approx(full[..., mask, :].min())
        assert plain.rest[read] == pytest.approx(full[..., -1, :].min())
    assert not plain.grid_error.any()


def test_join_bounds_cover_interior_detuning_and_leave_a_tail_after_silence():
    model = packet()
    margins = join_bounds(model, *PARAMS, 8., .02, step_hz=4.)
    coarse = screen(model, *PARAMS, 8., .02, step_hz=4.)
    np.testing.assert_allclose(margins[:, :4].min(axis=(1, 2)), coarse.lower)
    np.testing.assert_allclose(margins[:, START].min(axis=1), coarse.rest)
    assert np.all(margins[:, QUIET] < margins[:, START])
    for drift in np.linspace(-7.95, 7.95, 19):
        moved = shifted(model, SECONDS, FREQUENCY, drift)
        inside = join_bounds(moved, *PARAMS, 0., .02)
        assert np.all(inside >= margins - 1e-12)
    with pytest.raises(ValueError):
        screen(Packet(model.current, model.previous, 1j), *PARAMS, 5., .02)


def test_reachable_witness_is_a_real_axis_and_reproduces_the_projection():
    model = packet()
    result = screen(model, *PARAMS, 5., .02, linked=True)
    for read in range(2):
        row, prior, drive, changes = witness(model, *PARAMS, .02, result, read, linked=True)
        assert row['previous'] < 4 and read in PAIRS[row['previous']]
        assert abs(row['axis_deg']) <= 2.000001
        np.testing.assert_allclose(abs(changes[read]), .02)
        clock = shifted(model, SECONDS, FREQUENCY, row['drift_hz'], shape(model, changes))
        index = read, row['shift'] + 1, row['turn']
        total = clock.current[index][PORTS, PAIRS[row['code']]] @ drive
        total += clock.previous[index][PORTS, PAIRS[row['previous']]] @ prior
        signed = (2 * row['target'] - 1) * (total * np.exp(1j * np.deg2rad(row['axis_deg']))).real
        assert signed - PARAMS[3] == pytest.approx(result.reachable[read])
        assert result.reachable[read] >= result.lower[read]


def test_modal_control_matches_driven_dynamics_and_bounded_peak():
    circuits = controls(118., 240.)
    nominal = circuits['modal']
    assert nominal.response(-39.) == 0.
    assert nominal.response(0.) == pytest.approx(240.)
    assert abs(nominal.response(176.)) < 1e-8
    assert abs(nominal.response(228.)) > 10 * abs(nominal.response(184.))
    assert circuits['capped'].peak()[1] <= 240. + 1e-10
    assert abs(circuits['center_only'].response(176.)) > 1.
    np.testing.assert_array_equal(nominal.residues, circuits['stretched'].residues)
    for model in circuits.values():
        assert confirm(model, SECONDS, FREQUENCY) < 1e-7
        clock = model.packet(np.tile([-1., 1.], (4, 1)), SECONDS, FREQUENCY)
        np.testing.assert_allclose(clock.previous, clock.current * clock.ratio, atol=1e-8)
    with pytest.raises(ValueError):
        design(-1., 240.)


def test_hold_occurs_before_preset_and_is_not_recursively_guarded():
    codes = np.array([[0], [2], [3], [1]])
    initial = np.array([0, 1, 0, 1])
    events = list(follow([packet()], codes, initial, draws(4), draws(4), 'hold'))
    assert [event[1] for event in events] == [0, HOLD, HOLD, 3, HOLD, 1]
    assert not events[1][3].any() and events[2][3][0, 0]
    assert allowed('hold', 0, 0, HOLD) and not allowed('hold', 1, 0, HOLD)
    assert not allowed('hold', 1, 3, 1)
    assert [tick for tick, _, role in schedule(codes, 'after') if role == 'after'] == [1, 3]


def test_silence_does_not_reset_motion_or_select_a_new_bit():
    model = packet()
    model = Packet(model.current, model.previous, .2)
    events = list(follow([model], np.array([[3, 1]]), np.array([0]), draws(2), None, 'silent'))
    assert events[1][4] is None and events[1][5].all()
    value = model.current[1, 1, 0, PORTS, PAIRS[1]].sum()
    value += model.previous[1, 1, 0, PORTS, PAIRS[3]].sum() * model.ratio
    np.testing.assert_allclose(events[-1][4], value.real)


def test_exchange_preserves_both_bits_only_with_both_controls():
    for policy in POLICIES:
        records = list(transitions(policy))
        assert len(records) == 40
        for row in records:
            inverted = trigger(row['previous'], row['code']) and policy in ('order', 'address')
            assert (row['ideal'] != row['target']) == inverted
    codes, preset = programs(108)
    marked, physical, reverse = routing(codes, 'paired')
    assert np.array_equal(marked, reverse) and not trigger(physical[:-1], physical[1:]).any()
    _, values = run([packet()], codes, preset, draws(codes.size), 'paired')
    for arm, initial in enumerate((preset, 1 - preset)):
        np.testing.assert_array_equal(values[arm, :, 0] > 0, reference(codes, initial).ravel())


def test_reversed_address_uses_an_actual_wrong_bit_not_expected_feedback():
    codes = np.array([[3, 1, 2]])
    inputs = draws(3)
    inputs[-1][0] = -5.
    incoming, values = run([packet()], codes, np.array([0]), inputs, 'paired')
    np.testing.assert_array_equal(incoming[0, :, 0], [0, 0, 1])
    np.testing.assert_array_equal(values[0, :, 0] > 0, [0, 1, 1])