from dataclasses import replace

import numpy as np
import pytest
from scipy.linalg import expm

from analysis.cassette_deadline_bursts import burst_taps
from analysis.cassette_deadline_challenge import best_guard, guard_margin, taps
from simulations.cassette_deadline import (
    DEADLINES, ENDS, GAP_US, GRID_US, GUARD_US, SEED, SYMBOLS, WAIT_US, WARMUP,
    Plan, balanced, choose_plans, labels, levels, packet_fields, packet_train,
    propagators, qualify, score_deadline, slot,
)
from simulations.cassette_exchange import gates


ANCHOR = dict(frequency_hz=90000., quality=400., between_run_frequency_displacement_hz=.5,
              paired_tau_ratio=1.06, shift_linewidths=.15, tau_s=.0014, window='example')


@pytest.mark.parametrize('deadline', DEADLINES)
def test_deadline_and_handoff_are_feasible_and_sampling_is_noninvasive(deadline):
    maps = propagators(ANCHOR, 6., 1., .01)
    plans = choose_plans(maps, deadline)
    assert 0 < plans['retained'].tap <= deadline
    for plan in plans.values():
        if plan.mode in ('staged', 'simultaneous'):
            assert plan.start >= 200 and plan.width > 0
            span = plan.width if plan.mode == 'simultaneous' else 2 * plan.width + 200
            assert plan.start + span <= deadline
    operators = {name: slot(maps, plan, deadline) for name, plan in plans.items()}
    np.testing.assert_allclose(operators['open'][:, :, 3], operators['retained'][:, :, 3])
    assert np.linalg.svd(np.stack(list(operators.values())), compute_uv=False).max() < 1
    scores = score_deadline(operators)
    assert scores['retained']['tick_worst'] >= scores['open']['tick_worst'] - 1e-12
    assert not scores['retained']['selective']


def test_delayed_edges_do_not_move_guards_or_readout():
    maps = propagators(ANCHOR, 6., 1., 0.)
    stages = slot(maps, Plan('staged', 200, 50), 500)
    scale = 1e-6 / ANCHOR['tau_s']
    modes = gates(ANCHOR, 6., 1.)
    for side, (first, second) in enumerate([('left', 'right'), ('right', 'left')]):
        early = expm(modes[first] * 50 * scale) @ expm(modes['closed'] * 250 * scale)
        np.testing.assert_allclose(stages[2, side, 0], expm(modes['closed'] * 50 * scale) @ early, atol=1e-12)
        np.testing.assert_allclose(stages[2, side, 1], expm(modes['closed'] * 200 * scale) @ early, atol=1e-12)
        late = expm(modes[second] * 50 * scale) @ stages[2, side, 1]
        np.testing.assert_allclose(stages[2, side, 2], expm(modes['closed'] * 100 * scale) @ late, atol=1e-12)
        np.testing.assert_allclose(stages[-1, side, 1], maps['closed'][10], atol=1e-12)


def test_stream_matches_individually_propagated_impulses_including_older_packets():
    maps = propagators(ANCHOR, 6., 1., .01)
    plan = Plan('simultaneous', 200, 250)
    operators = slot(maps, plan, 750)[None]
    train = packet_train(SEED)
    train = replace(train, signs=train.signs[:9], jitter=train.jitter[:9], clock=train.clock[:9])
    full, latest, prior, incoherent = packet_fields(operators, train, np.ones(1, int),
                                                   np.array([.5]), ANCHOR['frequency_hz'])
    contributions = []
    for step, sign in enumerate(train.signs):
        side = step % 2
        kick = sign * np.exp(1j * np.pi * 1e-6 * ANCHOR['frequency_hz'] * train.clock[step])
        contributions.append(np.eye(3)[ENDS[side]] * kick)
        changes = operators[0, train.jitter[step], side]
        observed = np.array([(changes[1] @ state)[ENDS[1 - side]] for state in contributions])
        np.testing.assert_allclose(full[0, step], observed.sum(), atol=1e-12)
        np.testing.assert_allclose(incoherent[0, step], np.sum(abs(observed) ** 2), atol=1e-12)
        assert latest[0, step] == pytest.approx(observed[-1])
        if step:
            assert prior[0, step] == pytest.approx(observed[-2])
        contributions = [changes[3] @ state for state in contributions]
    assert np.max(abs(full - latest - prior)) > .001
    flipped = replace(train, signs=-train.signs)
    other = packet_fields(operators, flipped, np.ones(1, int), np.array([.5]), ANCHOR['frequency_hz'])
    np.testing.assert_allclose(other[0], -full)
    np.testing.assert_array_equal(other[-1], incoherent)


def test_disconnected_current_can_be_zero_while_old_field_is_visible():
    maps = propagators(ANCHOR, 6., 0., 0.)
    closed = slot(maps, Plan('closed'), 500)[None]
    full, latest, prior, _ = packet_fields(closed, packet_train(SEED), np.zeros(1, int), np.zeros(1), 90000.)
    np.testing.assert_allclose(latest, 0, atol=1e-12)
    assert abs(prior[0, 1]) > .1 and abs(full[0, 1]) > .1


def test_balanced_clock_and_both_directions_required():
    train = packet_train(SEED)
    for side in range(2):
        indices, signs, equality = labels(train, side)
        assert indices.min() >= WARMUP and signs.sum() == SYMBOLS // 4
        assert balanced(np.ones_like(signs), equality) == pytest.approx(.5)
        assert balanced(equality, equality) == 1.
    example = {prefix + key: value for prefix in ('lr_', 'rl_') for key, value in
               dict(single=1., sign=1., intensity=1., incoherent=.5, stored=.75).items()}
    assert qualify(example, example)['beats_both']
    example.update(rl_sign=.9, rl_intensity=.8)
    assert not qualify(example, example)['sign_ok']
    assert not qualify(example, example)['relation_ok']


@pytest.mark.parametrize('mode', ['simultaneous', 'staged'])
def test_late_search_matches_explicit_schedule_enumeration(mode):
    maps = propagators(ANCHOR, 10, 1, .01)
    deadline = 500
    _, best = best_guard(maps, deadline, mode)
    explicit = []
    for start in range(WAIT_US, deadline, GRID_US):
        for width in range(GRID_US, deadline, GRID_US):
            end = start + (width if mode == 'simultaneous' else 2 * width + WAIT_US)
            if end <= deadline + GUARD_US:
                response = levels(slot(maps, Plan(mode, start, width), deadline))
                explicit.append(guard_margin(response)[0])
    assert best == pytest.approx(max(explicit))


@pytest.mark.parametrize('read_us', [300, 750])
def test_independent_passive_convolution_matches_continuous_field(read_us):
    matrix = gates(ANCHOR, 3., 1., gains=(.8, 1.2), shifted=True)['open']
    impulse = taps(matrix, ANCHOR['tau_s'], 750, read_us)
    maps = propagators(ANCHOR, 3., 1., 0., (.8, 1.2))
    operators = slot(maps, Plan('retained', tap=read_us), 750)[None]
    train = packet_train(SEED)
    full = packet_fields(operators, train, np.zeros(1, int), np.array([.5]), ANCHOR['frequency_hz'])[0][0]
    sequence = train.signs * np.exp(1j * np.pi * 1e-6 * ANCHOR['frequency_hz'] * train.clock)
    for side in range(2):
        indices = np.arange(WARMUP + side, len(train.signs), 2)
        np.testing.assert_allclose(np.convolve(sequence, impulse[side])[indices], full[indices], atol=1e-10)


def test_bounded_burst_normalization_and_first_two_receipts():
    matrix = gates(ANCHOR, 3., 0.)['open']
    bounded, amplitude = burst_taps(matrix, ANCHOR['tau_s'], 1000, 400, 'bounded')
    area, peak = burst_taps(matrix, ANCHOR['tau_s'], 1000, 400, 'area')
    np.testing.assert_allclose(bounded, area * amplitude / peak, atol=1e-12)
    assert peak * 400e-6 / ANCHOR['tau_s'] == pytest.approx(1.)
    assert amplitude * 1.1 < 1.
    scale = 1e-6 / ANCHOR['tau_s']
    source = np.array([amplitude, 0., 0.])
    release = np.linalg.solve(matrix, (expm(400 * scale * matrix) - np.eye(3)) @ source)
    first = expm(600 * scale * matrix) @ release
    second = expm((1000 + GAP_US) * scale * matrix) @ first
    assert first[2] == pytest.approx(bounded[0, 0])
    assert second[0] == pytest.approx(bounded[1, 1])