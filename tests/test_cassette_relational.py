import numpy as np
import pytest

from analysis.cassette_door import duty_scan, source_control
from analysis.cassette_reference import capture_features
from analysis.cassette_relational_study import paired
from simulations.cassette_preflight import chain_for
from simulations.cassette_relational import (
    FILL, HOLD, SEED, TICK, boundary, driven_maps, generator, impulses, load_site,
    matched_error, observability, observe, probe_draws, probe_maps, regulate,
    score_probes, trajectory, yoked_schedule,
)


ANCHOR = dict(frequency_hz=90000., quality=400., between_run_frequency_displacement_hz=.5,
              paired_tau_ratio=1.06, shift_linewidths=.15)


def test_pre_reference_cannot_use_post_stop_terminal_voltage():
    sample_rate = 781250.
    time = np.arange(3968) / sample_rate
    signal = np.cos(2 * np.pi * 90000 * time)
    wire = np.where(time < .001, signal, 0.)
    before = capture_features(signal, wire, 90000, sample_rate, .001)
    after = capture_features(signal, signal, 90000, sample_rate, .001)
    for method in ('wire', 'paired', 'receiver', 'self_reference'):
        np.testing.assert_array_equal(before[method], after[method])
    assert after['post_terminal'][0] > before['post_terminal'][0] + .9


@pytest.mark.parametrize('kind', ['historical', 'one_linewidth'])
def test_switched_dynamics_passive_and_steady_state_matches_resolvent(kind):
    matrix = generator(ANCHOR, 3., 1.)
    steady, free, forced = driven_maps(matrix, boundary(ANCHOR, kind))
    exact = chain_for(ANCHOR, 3, 3., .3, 1.).response([90000])[0, :, 0]
    np.testing.assert_allclose(steady[0], 1j * exact / 400, atol=1e-12)
    assert np.linalg.svd(free, compute_uv=False).max() < 1
    np.testing.assert_allclose(np.einsum('bij,bj->bi', free, steady) + forced, steady)
    with pytest.raises(ValueError, match='non-passive'):
        load_site(matrix, 1, 10)


def test_known_state_prediction_and_replay_use_same_kicks():
    maps = probe_maps(ANCHOR, 1, 0, 1, True, .15)
    draws = probe_draws(SEED, True, .01, True)
    single = probe_draws(SEED, True, .01, False)
    np.testing.assert_allclose(np.sum(draws['command'] ** 2), np.sum(single['command'] ** 2))
    rx, nominal, actions = trajectory(maps, maps, draws, 'fixed')
    matrix = load_site(generator(ANCHOR, 1, 0, True), 1, boundary(ANCHOR, 'historical'))
    response = impulses(maps, actions[0], draws['command'])
    assert matched_error(matrix, 1, .15, response[1]) < 1e-10
    np.testing.assert_allclose(nominal[0], response[0])
    replayed = trajectory(maps, maps, draws, 'yoked', actions)
    np.testing.assert_allclose(replayed[0], rx, atol=1e-12)


def test_feedback_causal_and_yoked_control_paired():
    maps = probe_maps(ANCHOR, 1, 0, 1, False, .15)
    draws = probe_draws(SEED, True, .01, True)
    actions = trajectory(maps, maps, draws, 'feedback')[2]
    draws['background'][:, 4:] += 100
    changed = trajectory(maps, maps, draws, 'feedback')[2]
    np.testing.assert_array_equal(actions[:, :5], changed[:, :5])
    donors = np.arange(len(actions))[:, None]
    yoked = yoked_schedule(donors)
    np.testing.assert_array_equal(yoked[::2], yoked[1::2])
    assert np.all(yoked // 2 != donors // 2)


def test_zero_change_has_no_signal_and_no_decision_leak():
    maps = probe_maps(ANCHOR, 3, 1, .2, False, 0)
    inputs = probe_draws(SEED, True, .001, True)
    for key in ('wire', 'estimate', 'background'):
        inputs[key][1::2] = inputs[key][::2]
    observed = observe(maps, maps, inputs, 'feedback')
    scores = score_probes(observed, observed)
    assert scores['paired'] == scores['broken'] == scores['actions_only'] == .5
    assert not scores['state_ok'] and not scores['reference_ok']


def test_quiet_C_can_hide_motion_only_visible_later():
    connected = probe_maps(ANCHOR, 1, 0, .2, False, .15)
    visible = observability(connected, False, .001)
    assert visible['initial_difference'] == 0 and visible['resolvable']
    isolated = np.broadcast_to(.8 * np.eye(3), connected.shape)
    assert observability(isolated, False, .001)['usable_rank'] == 1
    assert not observability(isolated, False, .001)['resolvable']
    assert observability(isolated, True, .001)['usable_rank'] == 3


def test_fill_is_shared_and_full_level_is_not_a_clamp():
    settings, trace, _ = regulate(ANCHOR, 3, 0, 'historical', True, SEED)
    coast, door, direct = [settings.index((.5, policy)) for policy in ('coast', 'door_only', 'direct_start')]
    np.testing.assert_array_equal(trace[:FILL, coast], trace[:FILL, door])
    assert not trace[:FILL, direct, :2].any()
    assert (trace[FILL:, door, 3] == 1).all()
    assert (np.diff(trace[FILL - 1:, coast, 1]) <= 1e-14).all()
    assert trace[:, door, 0].max() > 1


def test_duty_scan_has_both_static_endpoints_and_all_periods():
    cases = list(duty_scan(ANCHOR, 1, 0, 'historical'))
    for period in (0., 1., 4.):
        block = [row for row in cases if row['period_tau'] == period and row['target'] == .5]
        assert len(block) == 21
        assert block[0]['low_duty'] == 0 and block[-1]['low_duty'] == 1
        assert block[0]['local_mean'] == pytest.approx(1., abs=.01)


def test_causal_challenge_matches_original_open_loop_and_limits_effort():
    settings, trace, _ = regulate(ANCHOR, 1, 0, 'historical', True, SEED)
    for row in source_control(ANCHOR, 1, 0, SEED, 10):
        assert row['effort'] <= (row['prefill'] * FILL + HOLD) * TICK + 1e-10
        if row['mode'] == 'fixed' and row['prefill']:
            index = settings.index((row['target'], 'open_loop'))
            tail = trace[-(HOLD // 2):, index, 0]
            assert row['local_mae'] == pytest.approx(np.mean(abs(tail - row['target'])))


def test_no_unmatched_or_duplicate_control_in_paired_report():
    case = dict(geometry=1, arm='paired')
    for rows in ([case], [case, case], [case, dict(geometry=2, arm='single')]):
        with pytest.raises(ValueError):
            paired(rows, 'arm', ['paired', 'single'], ['geometry'])