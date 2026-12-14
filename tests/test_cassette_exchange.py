import numpy as np
import pytest
from scipy.integrate import solve_ivp

from analysis.cassette_exchange_report import survives_errors
from analysis.cassette_exchange_study import packet_pairs
from analysis.cassette_exchange_window import commands, launch, maintain
from simulations.cassette_exchange import (
    ENDS, HORIZON, OLD, OPTIONS, REPEATS, SEED, TARGET, balance, calibrate,
    chamber_map, choose, evolve, gates, packet, powered_plan, preparation,
    read_fields, schedule, track, trajectory,
)
from simulations.cassette_relational import generator


ANCHOR = dict(frequency_hz=90000., quality=400., between_run_frequency_displacement_hz=.5,
              paired_tau_ratio=1.06, shift_linewidths=.15, tau_s=.0014, window='example')


def test_open_is_previous_model_and_closed_removes_both_link_terms():
    modes = gates(ANCHOR, 3., 1.)
    np.testing.assert_allclose(modes['open'], generator(ANCHOR, 3., 1.))
    np.testing.assert_allclose(modes['closed'], np.diag(np.diag(modes['closed'])), atol=1e-14)
    for matrix in modes.values():
        assert np.linalg.eigvalsh(matrix.real).max() < 0
        np.testing.assert_allclose(matrix, matrix.T)
    for invalid in [(-.1, 0.), (0., 1.01), (np.nan, 1.), (1.,)]:
        with pytest.raises(ValueError):
            chamber_map(ANCHOR, 1., 0., invalid)


def test_integrated_accounting_matches_independent_time_domain_solve():
    matrix = chamber_map(ANCHOR, 3., 1., (.5, 1.), (.8, 1.2), True)
    initial = np.array([.9, -.1j, .2 + .7j])
    drive = np.array([.5j, 0., -.8])
    span = .37
    final = evolve(matrix, initial, drive, span)
    work, intrinsic, losses, flow = balance(matrix, initial, final, drive, span)

    def rhs(time, values):
        state = values[:3]
        link = np.diag(matrix, 1)
        viscous = 2 * link.real * abs(np.diff(state)) ** 2
        transmitted = 2 * (state[1:].conj() * link * (state[:-1] - state[1:])).real + viscous / 2
        return np.concatenate([matrix @ state + drive, 2 * (drive * state.conj()).real,
                               -2 * matrix.real.sum(axis=1) * abs(state) ** 2, viscous, transmitted])

    result = solve_ivp(rhs, (0, span), np.r_[initial, np.zeros(10)], atol=1e-12, rtol=1e-11)
    np.testing.assert_allclose(np.r_[final, work, intrinsic, losses, flow], result.y[:, -1], atol=1e-10)
    assert min(losses) >= 0 and min(intrinsic) >= 0


@pytest.mark.parametrize('policy', ['simultaneous', 'staged', 'wrong_order', 'open', 'termination'])
def test_reversed_motion_and_disconnected_control(policy):
    modes = gates(ANCHOR, 3., 0.)
    trials = [packet(modes, schedule(policy, .6, 0., reverse), reverse) for reverse in (False, True)]
    assert trials[0]['received'] == pytest.approx(trials[1]['received'])
    for trial in trials:
        assert sum(trial[key] for key in ('received', 'middle', 'donor', 'dissipated')) == pytest.approx(1)
        if policy == 'wrong_order':
            assert trial['received'] < 1e-14
        else:
            assert trial['received'] > 0
    assert packet(modes, [('closed', 1.)])['received'] < 1e-14


def test_delay_reduces_staged_delivery_and_does_not_inject_energy():
    modes = gates(ANCHOR, 3., 0.)
    early, late = [packet(modes, schedule('staged', .5, delay)) for delay in (0., .2)]
    assert late['elapsed_tau'] - early['elapsed_tau'] == pytest.approx(.4)
    assert late['received'] == pytest.approx(early['received'] * np.exp(-.8))


def test_fill_reversal_and_batched_balance():
    modes = gates(ANCHOR, 3., 0.)
    full, filled, state, original, swapped = preparation(modes, modes)
    np.testing.assert_allclose(abs(filled[:, ENDS] / full) ** 2, 1., atol=.001)
    np.testing.assert_allclose(abs(state[:, ENDS] / full) ** 2, np.tile(OLD, (4, 1)), atol=.001)
    np.testing.assert_allclose(np.sum(abs(original) ** 2, axis=1), np.sum(abs(swapped) ** 2, axis=1))
    times = calibrate(modes)
    for policy in (*OPTIONS, 'cycle_only'):
        plan = powered_plan(policy, times, .17)
        assert sum(duration for _, duration in plan) == pytest.approx(HORIZON)
        path, ledger = trajectory(modes, plan, state, swapped, account=True)
        np.testing.assert_allclose(np.sum(abs(path[-1]) ** 2 - abs(state) ** 2, axis=1),
                                   ledger[:, 0] - ledger[:, 1], atol=1e-9)
        if policy == 'drive_swap':
            assert track(path, full)[1].all()
            np.testing.assert_allclose(ledger[:, 2:], 0., atol=1e-12)
            np.testing.assert_allclose(abs(path[-1, :, ENDS].T / full) ** 2, np.tile(TARGET, (4, 1)), atol=.001)


def test_hidden_phase_does_not_change_prepared_levels_or_command_policy():
    nominal = gates(ANCHOR, 1, 0)
    actual = gates(ANCHOR, 1, 0, .1, (.8, 1.2), True)
    plain = read_fields(nominal, actual, False, SEED)
    full, start, drive, estimates, offsets, _ = read_fields(nominal, actual, True, SEED)
    np.testing.assert_allclose(abs(plain[1]), abs(start))
    np.testing.assert_array_equal(plain[3]['command'], estimates['command'])
    assert np.std(offsets) > 0
    assert np.max(abs(start[:, 1])) > 0
    for name in ('wire', 'self'):
        np.testing.assert_array_equal(estimates[name][:, 1], 0)
    choices = choose(nominal, calibrate(nominal), .14, full, estimates, drive)
    assert not np.ptp(choices['command'].reshape(-1, REPEATS), axis=1).any()


def test_reversed_trial_and_same_time_control_both_required():
    records = []
    for policy in ('open', 'simultaneous', 'staged'):
        for reverse in (False, True):
            received = .09 if reverse and policy == 'staged' else .25
            records.append(dict(window='test', coupling=1., mismatch=0., left_gain=1., right_gain=1.,
                                floor=0., delay_us=0, policy=policy, command_tau=.2, elapsed_tau=.4,
                                received=received, gain=.03, reverse=reverse))
    simultaneous, staged = packet_pairs(records)
    assert simultaneous['delivered'] and not simultaneous['closure']
    assert not staged['delivered']


def test_actual_fill_matches_isolated_packet_but_rejects_preloaded_link():
    isolated = gates(ANCHOR, 10., 0.)
    shot = launch(isolated, .2, .15)
    expected = packet(isolated, schedule('simultaneous', .2, .15))
    assert shot['initial_rx'] == pytest.approx(0., abs=1e-12)
    assert shot['min_received'] == pytest.approx(expected['received'])
    open_link = launch(gates(ANCHOR, 10., 0., 1.), .2, .15)
    assert not open_link['clean'] and not open_link['delivered']
    assert open_link['min_gain'] <= 1e-12


def test_closed_response_inverse_and_amplitude_budget():
    modes = gates(ANCHOR, 8., 0., .02)
    drives = commands(modes, 1.)
    assert not drives[:, :, 1].any()
    response = -drives @ np.linalg.inv(modes['closed']).T
    expected = np.broadcast_to(np.array([[1., 1.], OLD, TARGET])[:, None], (3, 4, 2))
    np.testing.assert_allclose(abs(response[:, :, ENDS]) ** 2, expected, atol=1e-12)
    assert abs(drives).max() > 1
    assert maintain(modes, .8, .8 * drives) == 4
    assert survives_errors(modes, .8, .8 * drives, 0., 0.)
    assert not survives_errors(modes, .8, .8 * drives, .03, 0.)