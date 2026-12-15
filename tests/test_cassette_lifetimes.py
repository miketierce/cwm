import numpy as np
import pytest
from scipy.linalg import expm

from analysis.cassette_lifetime_phase import audit_writer, writer_costs, writer_trials
from analysis.cassette_lifetimes import bills, compare_stream, decay, indistinguishable, isolated, models
from simulations.cassette_delay_compare import ALLOWANCE, HIGH, LEVEL, integrals, motion, sequence, solution
from simulations.cassette_fixed_rom import DRIVE, REFERENCE_Q, SLOT, TONES, WINDOW, drawings
from simulations.cassette_joint_rom import OMEGA, junction
from simulations.cassette_lifetimes import (
    CALL, FAST, LAG, SLOW, TAP, compare_phase, difference, evidence, pair_terms, projection, read_matrices,
    phase_bounds, reference_motion, release, residual, retained, stream_basis, strength_gate, swap, writer,
)


@pytest.mark.parametrize('quality', [FAST, SLOW])
def test_release_and_quiet_evolution_use_the_correct_time_origin(quality):
    model = solution(quality=quality)
    last = motion(model, np.array([DRIVE]))[:, 0]
    np.testing.assert_allclose(release(model).sum(axis=0), last, atol=1e-12, rtol=0)
    np.testing.assert_allclose(reference_motion(model, DRIVE, np.array([0.]))[:, 0], last, atol=1e-12, rtol=0)
    first = retained(model, SLOT)
    np.testing.assert_allclose(first * np.exp(model[0][:, None] * (8 * SLOT)), retained(model, 9 * SLOT), atol=1e-13)
    with pytest.raises(ValueError):
        retained(model, DRIVE / 2)


def real_velocity(quality, symbol, coast=None):
    mass, damping, stiffness = junction(drawings(), quality=quality)
    count = len(mass)
    end = 2 * count
    operator = np.zeros((end + 2, end + 2))
    operator[:count, count:end] = np.eye(count)
    operator[count:end, :count] = -stiffness / mass[:, None]
    operator[count:end, count:end] = -np.diag(damping / mass)
    operator[count:end, end] = 1 / (mass * REFERENCE_Q)
    operator[end, end + 1] = -2 * np.pi * TONES[symbol] / OMEGA
    operator[end + 1, end] = -operator[end, end + 1]
    state = np.eye(end + 2)[end]
    if coast is not None:
        state = (expm(operator * OMEGA * DRIVE) @ state)[:end]
        operator = operator[:end, :end]
        state = expm(operator * OMEGA * coast) @ state
    steps = 4096
    delta = WINDOW / steps
    state = expm(operator * OMEGA * (DRIVE - WINDOW + delta / 2)) @ state
    advance = expm(operator * OMEGA * delta)
    readings = np.empty(steps)
    for tick in range(steps):
        readings[tick] = state[count:end].mean()
        state = advance @ state
    return readings


def test_early_pair_agrees_with_two_real_spring_systems():
    slow, fast = solution(quality=SLOW), solution(quality=FAST)
    score = residual(pair_terms(slow, fast, SLOT))
    prior = real_velocity(SLOW, 12, SLOT - DRIVE)
    for symbol in (12, 13):
        current = real_velocity(FAST, symbol)
        np.testing.assert_allclose(score[12, symbol], np.sqrt(2 * np.mean((current - prior) ** 2)), atol=1e-8, rtol=0)


def test_swapped_pairs_eliminate_both_self_powers_at_any_real_weight():
    terms = pair_terms(solution(quality=SLOW), solution(quality=FAST), SLOT)
    for weight in (-3., 0., .75, 10.):
        squared = residual(terms, weight) ** 2
        difference = squared + squared.T - squared.diagonal()[:, None] - squared.diagonal()
        np.testing.assert_allclose(difference, 2 * weight * swap(terms), atol=1e-14, rtol=1e-10)


def test_phase_independent_reference_bound_applies_to_later_reads():
    slow, fast = solution(quality=SLOW), solution(quality=FAST)
    limit = evidence(slow, LAG * SLOT)
    times = np.linspace(DRIVE - WINDOW, DRIVE, 1601)
    waves = reference_motion(slow, LAG * SLOT, times)
    assert (np.sqrt(2.) * HIGH * abs(waves).max(axis=1) <= limit).all()
    terms = pair_terms(slow, fast, LAG * SLOT)
    assert (abs(residual(terms) - residual(terms, 0.)) <= limit[:, None] + 1e-15).all()


def test_opposing_gain_requirements_and_equal_meter_readings():
    regions = models()
    files = isolated(regions)
    assert len(files['isolated']) == 32
    crossed = files['swaps']
    for negative, positive in zip(crossed[::2], crossed[1::2]):
        assert negative['contrast'] < 0 < positive['contrast']
    for row in files['collisions']:
        assert row['old'] != row['current']
        assert row['same'] + row['same_error'] == pytest.approx(row['different'] + row['different_error'])
    for row in files['isolated']:
        if row['lag'] == LAG:
            assert row['old_bound'] < .02 and row['overlapping'] == 65 * 64
    bounds = list(decay(regions[SLOW]))
    assert np.all(np.diff([record['maximum'] for record in bounds]) < 0)


def test_rotation_reads_coasting_state_without_reset_or_an_old_symbol_bus():
    slow = solution(quality=SLOW)
    symbols = np.arange(24) % len(TONES)
    amplitudes = np.exp(1j * TONES * 1e-6)
    stored = stream_basis(slow, symbols, 12, amplitudes, LAG + 1)
    assert not stored[:, :len(TONES)].any()
    assert not stored[:LAG].any()
    for tick in range(LAG, len(symbols)):
        expected = np.zeros(len(slow[0]), complex)
        for origin in range(tick - LAG, -1, -LAG - 1):
            pauses = max(0, tick - 11) - max(0, origin - 11)
            span = (tick - origin) * SLOT + pauses * CALL
            expected += retained(slow, span)[:, symbols[origin]] * amplitudes[symbols[origin]]
        np.testing.assert_allclose(stored[tick, len(TONES):], expected, atol=1e-16, rtol=1e-9)
    with pytest.raises(ValueError):
        stream_basis(slow, symbols, 12, amplitudes, LAG)


def test_two_regions_recover_old_differential_solver_with_regenerated_input():
    fast = solution(quality=FAST)
    symbols = np.arange(32) % 11
    first = np.ones(len(TONES))
    second = np.exp(2j * np.pi * TONES * .25e-6)
    active = stream_basis(fast, symbols[LAG:], 32 - LAG, first)
    old_drive = stream_basis(fast, symbols[:-LAG], 32 - LAG, second)
    result = difference(read_matrices(fast, fast), active, old_drive)
    expected = sequence(fast, integrals(fast[0]), symbols, LAG, 32, first, second)
    np.testing.assert_allclose(result, expected, atol=1e-10, rtol=0)
    np.testing.assert_allclose(difference(read_matrices(fast, fast), active, active), 0., atol=1e-9)


def test_a_single_old_change_can_hide_through_the_entire_equality_run():
    regions = models()
    matrices = {quality: read_matrices(regions[FAST], model) for quality, model in regions.items()}
    traces = list(indistinguishable(regions, matrices))
    for design in ('shared', 'rotation'):
        group = [row for row in traces if row['design'] == design]
        assert len(group) == 32 and all(row['old'] == row['current'] for row in group)
        assert sum(row['altered_old'] != row['current'] for row in group) == 1
        for row in group:
            assert row['original'] + row['original_error'] == pytest.approx(row['altered'] + row['altered_error'])


def test_first_loop_decision_charges_every_check_including_warmup():
    symbols = np.arange(32 + 15) % LAG
    symbols[5] = 12
    scores = (symbols[LAG:] != symbols[:-LAG]).astype(float)
    exact = compare_stream(scores, symbols, symbols[32:], 15)
    assert exact['first'] == 15 and exact['exact']
    assert exact['would_copy'] == exact['wrong_if_copied'] == 0
    early = compare_stream(np.zeros_like(scores), symbols, symbols[32:], 15)
    assert early['first'] == 9 and early['premature'] and early['would_copy'] == 6
    base, shared, _, rotation = bills(4836)
    assert shared['writes'] == 4836 + 9 * 72
    assert shared['drive_nj'] == 2 * base['drive_nj']
    assert rotation['plates'] == 11 * 65 and rotation['operations'] == shared['operations'] + 2 * shared['writes']


def test_projection_rejects_silence_and_a_redundant_reference():
    power = np.ones(3)
    score = projection(np.array([0., 1., 1.]), power, power, np.array([0., 1., 0.]), .6 * power, .8 * power)
    assert np.isnan(score[:2]).all() and score[2] == pytest.approx(1.)


def test_projection_matches_direct_least_squares_on_real_waveforms():
    regions = models()
    _, scores = compare_phase(regions[SLOW], regions[FAST], SLOT)
    times = DRIVE - WINDOW + (np.arange(16384) + .5) * WINDOW / 16384
    old = reference_motion(regions[SLOW], SLOT, times).real
    active = motion(regions[FAST], times).real
    delayed = motion(regions[FAST], times - TAP).real
    for first, second in ((0, 0), (8, 10), (10, 10), (63, 64)):
        columns = np.column_stack((active[second], delayed[second]))
        fitted = columns @ np.linalg.lstsq(columns, old[first], rcond=None)[0]
        expected = np.linalg.norm(fitted) / np.linalg.norm(old[first])
        assert scores[first, second] == pytest.approx(expected, abs=2e-7)
    assert np.isnan(compare_phase(regions[SLOW], regions[FAST], LAG * SLOT)[1]).all()


@pytest.mark.parametrize('wire', [False, True])
def test_angular_bounds_cover_nominal_data_and_widen_with_carry(wire):
    regions = models()
    slow = regions[SLOW]
    fast = None if wire else regions[FAST]
    _, scores = compare_phase(slow, fast, SLOT)
    lower, upper, valid, _, _ = phase_bounds(slow, fast, SLOT, False)
    assert valid.all() and np.all(scores >= lower) and np.all(scores <= upper)
    slow_low, slow_high, _, _, _ = phase_bounds(slow, fast, SLOT, True)
    assert (slow_low <= lower).all() and (slow_high >= upper).all()
    assert not phase_bounds(slow, fast, LAG * SLOT, False)[2].any()


def test_alternating_zones_charge_the_actual_interleaved_call_delays():
    slow = solution(quality=SLOW)
    waits = np.array([False, True, False, False, True])
    ids = np.arange(len(waits))
    result = stream_basis(slow, ids, 2, np.ones(len(TONES)), 2, lag=1, waits=waits)
    expected = retained(slow, SLOT)[:, 3] + retained(slow, 3 * SLOT + CALL)[:, 1]
    np.testing.assert_allclose(result[4, len(TONES):], expected, atol=1e-15, rtol=0)
    with pytest.raises(ValueError):
        stream_basis(slow, ids, 2, np.ones(len(TONES)), 2, lag=1, waits=waits[:-1])


@pytest.mark.parametrize('wire', [False, True])
def test_online_phase_reader_without_truth_matches_independent_time_samples(wire):
    slow = solution(quality=SLOW)
    fast = None if wire else solution(quality=FAST)
    symbols = np.array([[8, 8, 8, 8, 8, 8], [10, 8, 9, 12, 12, 7]])
    drives = np.ones(len(TONES))
    scores, reuse = writer(slow, fast, symbols, 3, drives, drives)
    assert not reuse[:, 0].any() and reuse[0, 1:].all() and not reuse[1].any()
    times = DRIVE - WINDOW + (np.arange(8192) + .5) * WINDOW / 8192
    for block, ids in enumerate(symbols):
        waits = np.r_[False, False, ~reuse[block]]
        older = stream_basis(slow, ids, 3, drives, 2, 1, waits)[-1, len(TONES):]
        signal = (older @ np.exp(slow[0][:, None] * times)).real
        if wire:
            columns = np.column_stack([np.cos(2 * np.pi * TONES[ids[-1]] * (times - shift)) for shift in (0., TAP)])
        else:
            now = stream_basis(fast, ids, 3, drives, waits=waits)[-1]
            rates = np.r_[2j * np.pi * TONES, fast[0]]
            columns = np.column_stack([(now @ np.exp(rates[:, None] * (times - shift))).real for shift in (0., TAP)])
        fitted = columns @ np.linalg.lstsq(columns, signal, rcond=None)[0]
        assert scores[block, -1] == pytest.approx(np.linalg.norm(fitted) / np.linalg.norm(signal), abs=2e-6)


def test_writer_audit_validates_only_the_current_answer_and_tracks_unsafe_hits():
    symbols = np.zeros((1, 36), int)
    symbols[0, 34] = 1
    truth = np.array([[2, 2, 2, 9, 3]])
    scores = np.ones((1, 35))
    decisions = np.array([[False, True, True, True, False]])
    record, = audit_writer(symbols, truth, scores, decisions)
    assert record['expected'] == 2 and record['unsafe'] == record['wrong_if_reused'] == 1
    decisions[0, 0] = True
    with pytest.raises(ValueError):
        list(audit_writer(symbols, truth, scores, decisions))


@pytest.mark.parametrize('wire', [False, True])
def test_read_enable_bounds_every_wrong_tone_at_both_spacings(wire):
    regions = models()
    slow = regions[SLOW]
    fast = None if wire else regions[FAST]
    gate, safe, checks = strength_gate(slow, fast)
    assert gate * 2048 == int(gate * 2048)
    for item in checks:
        assert item['required'] + ALLOWANCE <= gate
        assert item['worst_wrong'] <= LEVEL
    assert safe.any() and not safe.all()
    repeated = np.tile(np.flatnonzero(safe)[:, None], (1, 34))
    unit = np.ones(len(TONES))
    scores, hits = writer(slow, fast, repeated, 32, unit, unit, -ALLOWANCE, gate)
    assert np.all(scores > LEVEL) and hits[:, 1:].all()
    weak, blocked = writer(slow, fast, repeated[:1], 32, unit, unit, gate=2.)
    assert np.isnan(weak).all() and not blocked.any()


def test_a_weak_pair_never_gets_free_reuse_credit_in_the_price_model():
    ids = np.array([[1] * 36, [64] * 36])
    contexts = np.lib.stride_tricks.sliding_window_view(ids, 32, axis=1)
    samples = writer_trials(models(), contexts, np.zeros(contexts.shape[:2], int))
    for record in samples['writer']:
        if record['gated']:
            assert record['guaranteed'] == (4 if record['block'] == 0 else 0)
            assert not record['unsafe']
    records = [dict(source=source, case='nominal', gated=gated, requests=481, checks=511, expected=5, guaranteed=3)
               for source in ('fast', 'electrical') for gated in (False, True) for _ in range(72)]
    digital, bypass, fast, gated_bypass, gated_fast = writer_costs(records)
    assert digital['rounds'] == bypass['rounds'] == fast['rounds'] == 34272
    assert gated_fast['rounds'] == gated_bypass['rounds'] == 34632 - 3 * 72
    assert gated_fast['storage_bytes'] == fast['storage_bytes'] + 2