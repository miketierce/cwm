import numpy as np
import pytest
from scipy.integrate import quad
from scipy.signal import butter, residue

from analysis.cassette_cyclefold import DEVICE, MEAN, OLDER, PERIOD, ambiguity, histories, limits
from analysis.cassette_cyclefold_age import DECAY, THROUGH, fading, resolve, templates
from analysis.cassette_cyclefold_challenge import challenge, cohort, evaluate, summary, typical
from analysis.cassette_cyclefold_coincidence import SECOND, SEEDS, alternatives, check, sparse_copy
from analysis.cassette_cyclefold_control import (
    ADDRESS, LAMBDA, PRECISION, RATIO_CODE, calibration, digital, leaky, leaky_reader, pulse_area, service, settling,
)
from analysis.cassette_cyclefold_cost import ledger
from analysis.cassette_cyclefold_integer import integer, positive, retain
from analysis.cassette_cyclefold_reader import GRID, HISTORY, LEVEL, audit, background, fit, nominal, remainder
from analysis.cassette_cyclefold_repeat import LENGTHS, amplitude, classes, collision, leak, nearest
from analysis.cassette_cyclefold_select import compile_rule, gaps, select, single_pole
from analysis.cassette_cyclefold_study import EXPECTED, initial, main, reconcile
from analysis.cassette_cyclefold_threshold import Threshold, cascade, design as thresholds, extremes, witnesses
from analysis.cassette_cyclefold_running import ALLOWANCE, commission, dense_target, ideal_reference, project, score, weights
from analysis.cassette_cyclefold_validation import SIZES, analog, cases, inputs, mechanical, summarize, validate
from analysis.cassette_cyclefold_windows import LENGTH, design as coincidence, margins
from analysis.cassette_stencil_echo import TARGET
from simulations.cassette_cyclefold import LAPS, PERIOD as TURN, SLOTS, WINDOW, decay, response, slots
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import waves


def test_two_laps_are_a_different_question_on_exactly_the_same_samples():
    assert np.isclose(2 * DEVICE.length / DEVICE.line.speed, PERIOD * SLOT)
    np.testing.assert_array_equal(abs(MEAN).sum(axis=1), 1.)
    assert not (TARGET * OLDER).any()
    records = list(limits())
    assert len(records) == 138
    for original, folded in zip(records[::2], records[1::2]):
        np.testing.assert_array_equal(original[1], folded[1])
        assert abs(folded[0]['upper'] - folded[0]['lower']) < 1e-6
    assert records[0][0]['lower'] > .99 and records[1][0]['upper'] < .001


def test_two_events_or_one_double_and_opposite_or_quiet():
    np.testing.assert_array_equal((histories() @ MEAN.T)[:, 0], [.5, .5, .5, 0., 0.])
    entries = list(ambiguity())
    assert len(entries) == 15
    assert all(row['same'] and row['separation'] < 1e-10 for row, _ in entries if row['model'] != 'loaded')


def test_fading_changes_only_the_requested_observable():
    assert .8 < THROUGH < DECAY < 1.
    records = list(fading())
    assert len(records) == 46
    for row, matrix, fit in records:
        assert abs(row['upper'] - row['lower']) < 1e-6
        if row['model'] == 'string':
            assert row['lower'] >= (1 - row['ratio']) / (1 + row['ratio']) - 1e-6
        assert abs(matrix @ fit.witnesses.T).max() < .000345


def test_age_lookup_has_no_ideal_access_to_individual_events():
    choices = []
    records = list(resolve(choices))
    assert len(records) == 90 and len(choices) == 812
    assert (templates('triple') @ MEAN[0]).tolist() == [.5, .5]
    for row, matrix, fit in records:
        if row['model'] == 'string' and row['request'] != 'mean':
            assert row['lower'] > .99
        assert matrix.shape[1] == (76 if row['pattern'] == 'single' else 72)
        assert np.max(fit.upper - fit.lower) < 1e-6
    for pattern in ('single', 'triple'):
        assert len({row['indices'] for row, _, _ in records if row['pattern'] == pattern and row['reads'] == 2}) == 1


def test_running_tail_requires_actual_dissipation_and_covers_all_slots():
    proof = decay(DEVICE)
    indices = slots()
    np.testing.assert_array_equal(np.sort(indices), np.arange(4 - LAPS * SLOTS, 12))
    age = WAKE - (indices.min() - 1) * SLOT - SLOT
    assert 0. < proof.tail(age, SLOT) < 1e-6
    assert 0. < proof.alias(WINDOW * TURN, indices.max() * SLOT, len(indices)) < 1e-8
    assert proof.lower < 1. < proof.upper and 0. < proof.rate < DEVICE.line.damping
    with pytest.raises(ValueError, match='dissipative'):
        decay(DEVICE._replace(line=DEVICE.line._replace(damping=0.)))
    with pytest.raises(ValueError, match='spacing'):
        proof.tail(age, 0.)


def test_long_impulse_train_matches_previous_cold_solver_and_causality():
    starts = INDICES * SLOT
    timing = WAKE + .17e-6
    expected = next(waves(DEVICE, ['ordinary'])).sample(wake=timing, starts=starts)[0]
    wave = response(DEVICE)
    actual = wave.sample(starts, wake=timing)
    np.testing.assert_allclose(actual, expected, rtol=0., atol=1e-6)
    np.testing.assert_array_equal(wave.sample(starts, np.array([0.])), 0.)
    with pytest.raises(ValueError, match='window'):
        wave.sample(np.array([-wave.period]))


def test_all_turns_use_correct_ages_and_future_columns_have_zero_target():
    series, missing = weights('running', 7)
    target = dense_target(series)
    clock = slots(7)
    assert series.sum() + missing == pytest.approx(1.)
    assert target.shape == (4, len(clock)) and not target[:, -8:].any()
    np.testing.assert_allclose(project(target, 'triple')[0], series[0])
    np.testing.assert_allclose(project(target, 'single')[0], series[0] / 4)
    np.testing.assert_allclose(target @ clock, 0., atol=1e-13)
    for job in ('recent', 'contrast', 'ordered', 'mean'):
        current, tail = weights(job, 7)
        assert not tail and not current[:, 2:].any()
    with pytest.raises(ValueError):
        weights('running', ratio=1.)


def test_tail_and_decoder_amplification_are_not_free():
    result, _ = score(np.eye(4) / 10., np.eye(4), .002, .01)
    assert result['upper'] - result['numerical'] == pytest.approx(.03)
    model = ideal_reference()
    assert model['equal_pair'] == pytest.approx((1 - THROUGH) * model['one_current'])
    assert model['one_current'] <= 1. < model['one_previous']
    checks = list(commission())
    assert len(checks) == 3 and max(row['aggregate'] for row in checks) < ALLOWANCE


def test_phase_specific_reader_preserves_all_turns_and_charges_other_slots():
    wave = response(DEVICE)
    matrix, span = nominal(wave)
    row, reader, witness = fit(matrix, GRID, span)
    assert .0029 < row['upper'] < .003 and abs(witness).max() <= 1.
    actual = reader.vector() @ matrix
    assert actual.shape == HISTORY.shape and abs(actual - LEVEL).sum() < .003
    worst, example = audit(matrix, reader.inverse, LEVEL, remainder() / span)
    assert example <= worst == pytest.approx(row['upper'])
    result, = background(wave, {len(GRID): reader})
    assert result['base'] == pytest.approx(worst, abs=1e-8)
    assert result['at_one_pct'] > worst and result['available'] > 0.
    overflow, example = audit(2 * np.eye(2), np.ones(2), np.ones(2), 0.)
    assert overflow > 1. and example is None


def test_passive_integrator_matches_direct_pulse_and_receiver_integrals():
    area = quad(lambda time: LAMBDA * np.sin(np.pi * time / SLOT) ** 2 * np.exp(LAMBDA * time), 0., SLOT)[0]
    assert pulse_area(LAMBDA) == pytest.approx(area, abs=1e-12)
    numerator, denominator = butter(4, 2 * np.pi * LOWPASS, analog=True)
    coefficients, poles, _ = residue(numerator, denominator)
    for elapsed in SAMPLES[[0, ADDRESS, -1]]:
        integral = quad(lambda age: np.exp(-LAMBDA * age) * (np.exp(poles * (elapsed - age)) @ coefficients).real,
                        0., elapsed)[0]
        assert settling(LAMBDA, np.array([elapsed]), LOWPASS)[0] == pytest.approx(integral, abs=1e-10)
    design = leaky_reader()
    live = leaky(-TURN * HISTORY)
    np.testing.assert_allclose(live.matrix[ADDRESS] * design.inverse[0], LEVEL, rtol=0., atol=1e-12)
    assert live.peak < 1.


def test_known_level_has_an_unknown_past_and_calibration_is_not_oracle_gain():
    live = leaky(-TURN * HISTORY)
    design = leaky_reader()
    long, _ = calibration(design, live, 64)
    short, _ = calibration(design, live, 10)
    assert short[0] == long[0]
    assert long[0] <= long[1] <= long[2] < short[2]
    history = (-1.) ** HISTORY
    for count in (0, 64):
        row, evidence = service(design, live, live, history, np.zeros(len(SAMPLES)), count)
        assert row['passed'] and evidence['pilot'].shape == (3, 1)
        assert row['upper'] == pytest.approx(row['mismatch'] + row['electronics'] + row['omitted'])
        assert row['answer'] == pytest.approx((1 - THROUGH) / (1 + THROUGH), abs=.001)
    clipped = live._replace(matrix=2 * live.matrix)
    row, evidence = service(design, live, clipped, history, np.zeros(len(SAMPLES)))
    assert row['overload'] and not row['passed'] and evidence is None


def test_direct_streaming_uses_a_bounded_word_not_an_unbounded_input_list():
    history = np.random.default_rng(81).uniform(-1., 1., LAPS)
    record, codes = digital(np.zeros(LAPS), np.zeros(LAPS), 1., history, np.zeros(LAPS))
    state = 0
    for code in codes[::-1]:
        state = round((RATIO_CODE * state + (PRECISION - RATIO_CODE) * int(code * PRECISION)) / PRECISION)
        assert -PRECISION <= state < PRECISION
    assert record['answer'] == pytest.approx(state * 1.05 / PRECISION)
    assert record['realized'] <= record['upper'] < .001


def test_turn_markers_are_independent_of_amplitudes_and_live_drift():
    record = next(cases(1))
    np.testing.assert_allclose(record.starts(0), -TURN * HISTORY)
    starts = record.starts(5)
    np.testing.assert_allclose(-np.diff(starts - record.launch_us * 1e-6),
                               record.interval(5) + record.interval_us * 1e-6, atol=1e-14, rtol=0.)
    assert not np.array_equal(analog(record, 0).matrix, analog(record, 1).matrix)
    assert inputs([record])['strengths'].shape == (1, LAPS)
    with pytest.raises(ValueError, match='reuse'):
        list(mechanical(record, 1, (0, 1), 3.))


def test_held_out_running_observations_keep_all_guards_and_separate_early_capture():
    records = list(cases(1))
    matrix, span = nominal(response(DEVICE))
    readers = {size: fit(matrix, GRID[:size], span)[1] for size in SIZES}
    readers[3] = fit(matrix, (8, 16, 19), span)[1]
    rows, direct, raw, examples = validate(records, readers)
    assert len(rows) == len(list(summarize(rows))) == 36
    assert len(direct) == 1 and examples['digital'].shape == (1, LAPS)
    assert raw[8]['live5_matrix'].shape == (1, 29, LAPS)
    for row in rows:
        if not row['overload']:
            assert row['corner'] <= row['upper'] + 1e-8
            assert not (row['failed'] and row['passed'])
        else:
            assert row['example_id'] is None and not row['passed']


@pytest.mark.parametrize('length', LENGTHS)
def test_one_level_cannot_tell_equal_sums_apart_but_ordered_readings_can(length):
    repeated, isolated, _, _ = next(classes(length))
    assert LEVEL @ repeated.center == pytest.approx(.9 * LEVEL[0])
    assert 0. < amplitude(length) < .5
    matrix, span = leak(THROUGH)
    assert span == pytest.approx(leaky_reader().span)
    np.testing.assert_allclose(matrix, leaky(-HISTORY * TURN).matrix[ADDRESS], atol=1e-12)
    _, distance, _, pair = nearest(matrix[None], repeated, isolated)
    assert distance < 1e-7 and collision(pair @ matrix[:, None])[0]
    direct = np.eye(2, LAPS) / 1.05
    for positive, negative, _, _ in classes(length):
        margin, value, direction, pair = nearest(direct, positive, negative)
        assert margin == pytest.approx(value, abs=1e-7) and margin > .05
        assert abs(direction).sum() == pytest.approx(1.)
        assert not collision(pair @ direct.T)[0]


def test_one_pole_limit_includes_arbitrary_earlier_motion():
    ratios = np.linspace(0., 1., 10001)
    for length in (16, 32):
        limit = single_pole(length)
        separation = limit['minimum'] * (1 - ratios ** length) - (1 - ratios) - 2 * ratios ** length
        assert separation.max() <= limit['best_gap'] + 1e-12 < 0.
        assert limit['best_gap'] - separation.max() < 1e-6


def test_pair_projection_diamond_matches_independent_lp_and_sign_symmetry():
    from analysis.cassette_flight_history import ERROR

    for matrix in (np.stack([leak(.8)[0], leak(.25)[0]]), np.eye(2, LAPS) / 1.05):
        rule, margins = compile_rule(16, matrix, (0, 1), 1.)
        np.testing.assert_allclose(gaps(matrix, 16, 0.) + ERROR, margins, atol=1e-7)
        if margins.min() > ERROR:
            for positive, negative, _, _ in classes(16):
                for sign in (-1., 1.):
                    assert rule.decision(matrix @ (sign * positive.center))
                    assert not rule.decision(matrix @ (sign * negative.center))


@pytest.mark.parametrize('ratios', ((.8, .8), (.8, .4)))
def test_two_physical_leaks_include_the_double_pole_and_the_cold_receiver(ratios):
    slow, fast = -np.log(ratios) / TURN
    starts = -np.arange(4) * TURN
    values, tail = cascade((slow, fast), starts)
    assert tail > 0.
    numerator, denominator = butter(4, 2 * np.pi * LOWPASS, analog=True)
    coeffs, poles, _ = residue(numerator, denominator)
    elapsed = SAMPLES[7]

    def voltage(time):
        def impulse(offset):
            age = WAKE + time - starts[2] - offset
            decay_pair = (age * np.exp(-slow * age) if slow == fast else
                          (np.exp(-slow * age) - np.exp(-fast * age)) / (fast - slow))
            return np.sin(np.pi * offset / SLOT) ** 2 * slow * fast * decay_pair

        return quad(impulse, 0., SLOT)[0] * (np.exp(poles * (elapsed - time)) @ coeffs).real

    assert values[7, 2] == pytest.approx(quad(voltage, 0., elapsed)[0], rel=1e-9)


def test_threshold_witnesses_charge_the_unrestricted_earlier_history():
    row = np.zeros(LAPS)
    row[:32] = .02
    row[2] = -.012
    row[45] = -.001
    train, single, alternating, earlier = extremes(row, 32)
    assert earlier == .001
    np.testing.assert_allclose(abs(witnesses(row, 32) @ row), [train, single, alternating], atol=1e-12)


def test_one_code_rule_includes_infinite_unknown_predecessors():
    row = np.zeros(LAPS)
    row[:32] = .02
    plan = Threshold(32, 1, 80, 1., ())
    assert (typical(32) @ LEVEL)[0] == pytest.approx((typical(32) @ LEVEL)[1])
    clear, _ = evaluate('beam1', plan, row[None], 0., .7, .0008)
    assert clear['passed'] and not clear['failed']
    row[40] = .1
    hidden, witness = evaluate('beam1', plan, row[None], 0., .8, .0008)
    assert not hidden['passed'] and hidden['failed']
    assert abs(witness[0]).max() <= 1.


def test_disjoint_recurrence_observations_and_signed_examples():
    records, other = cohort(1)
    wave = response(DEVICE)
    matrix, span = nominal(wave)
    _, reader, _ = fit(matrix, (8, 16, 19), span)
    rules = select(wave, reader)[-1]
    plans = thresholds(wave)[2]
    assert plans['beam', 32].index == 15 and plans['beam', 32].threshold == 74
    assert plans['cascade', 32].threshold == 195
    rows, digital, raw, evidence = challenge(records, other, rules, plans)
    assert len(rows) == len(list(summary(rows))) == 34
    assert len(digital) == 2 and all(row['passed'] for row in digital)
    assert raw[1]['live1_matrix'].shape == (1, 29, LAPS)
    assert len(evidence['activity']) == sum(not row['overload'] for row in rows)
    assert not any(row['passed'] and row['failed'] for row in rows)


def test_signed_coincidence_rejects_each_singleton_without_a_projection_bank():
    from analysis.cassette_flight_history import adc

    wave = response(DEVICE)
    options, plan = coincidence(wave)
    assert len(options) == 62 and sum(row['selected'] for row in options) == 1
    matrix = wave.sample(-HISTORY * TURN)[plan.picks] / plan.span
    positive, negative = margins(plan, matrix, remainder() / plan.span)
    assert min(positive.min(), negative.min()) > 0.
    for repeated, rival, kind, _ in classes(LENGTH):
        for orientation in (1., -1.):
            assert plan.accepts(adc(matrix @ repeated.center * orientation))
            event = rival.radius if kind == 'isolated' else rival.center
            assert not plan.accepts(adc(matrix @ event * orientation))
    assert not plan.accepts(np.array([.7, -.7]))


def test_two_code_bounds_and_a_sparse_outside_promise_control():
    wave = response(DEVICE)
    _, plan = coincidence(wave)
    matrix = wave.sample(-HISTORY * TURN)[plan.picks] / plan.span
    row, _ = check(plan, matrix, remainder() / plan.span)
    assert row['passed'] and row['dual_error'] < 1e-7 and not row['failed']
    synthetic = np.zeros_like(matrix)
    synthetic[0, [0, 1]] = .1
    synthetic[1, [3, 4]] = .1
    sparse, details = sparse_copy(synthetic)
    assert np.count_nonzero(sparse) == 2 and details['second'] - details['first'] >= 2
    assert sparse.min() == 0. and sparse.max() <= 1. and details['same']
    np.testing.assert_allclose(synthetic @ sparse, synthetic @ typical(32)[0], atol=1e-10)
    assert sparse_copy(np.zeros_like(matrix)) is None
    for kind, activity in alternatives(matrix):
        if kind == 'fixed':
            np.testing.assert_array_equal(np.flatnonzero(activity), [2, 8])
        elif activity is not None:
            assert abs(activity).max() <= 1. and activity.min() >= 0.
            np.testing.assert_allclose(matrix @ activity, matrix @ typical(LENGTH)[0], atol=1e-10)


def test_two_code_samples_have_the_reserved_independent_seeds():
    assert (*SEEDS, SECOND) == tuple(range(20261291, 20261299))
    first, pole = cohort(1, SEEDS, SECOND)
    second, check_pole = cohort(1, SEEDS, SECOND)
    previous, _ = cohort(1)
    np.testing.assert_array_equal(pole, check_pole)
    np.testing.assert_array_equal(first[0].starts(5), second[0].starts(5))
    assert not np.array_equal(first[0].starts(5), previous[0].starts(5))


def test_integer_thresholds_use_strict_sign_and_only_proven_redundancy():
    masks = {0: (1, 1), 1: (0, 1), 6: (1, 0), 7: (0, 0)}
    assert retain(3, masks) == {0: (0, 1), 1: (1, 0)}
    words = np.arange(-2048, 2049)
    pairs = np.column_stack((words, 2 * words % 4097 - 2048))
    for direction in (np.array([1., 0.]), np.array([-.5, 1.]), np.array([.25, -.5])):
        record = integer(direction, .125)
        np.testing.assert_array_equal(positive(pairs, [record]), pairs @ direction > 256.)


def test_cost_charges_the_actual_detector_and_a_marker_rate_direct_control():
    case = dict(level=1, scale=1, fixtures=1, passed=1)
    direct = ledger('R375', dict(case, plan='direct'), {}, {}, {}, {})
    assert direct['live'] == 0 and direct['direct_bits'] == 16
    assert direct['continuous_sps'] == pytest.approx(12000 / 37)
    voltage = ledger('R375', dict(case, plan='leak', pilot_turns=64), {}, {}, {}, {})
    assert voltage['live'] == 1 and voltage['pilot_ms'] == pytest.approx(64 * TURN * 1e3)
    detection = ledger('R381', dict(case, plan='coincidence', length=32), {}, {}, {}, {})
    assert detection['tests'] == 2 and detection['products'] == 0 and detection['live_bytes'] == 3
    assert detection['cue_us'] == pytest.approx(385.4166666667)
    assert detection['length_mm'] == pytest.approx(213.12)


def test_initial_evidence_preserves_lower_histories_and_the_same_observation():
    files = {key: [] for key in EXPECTED}
    archive = initial(files)
    for key in ('finite', 'fading', 'age', 'ambiguity', 'pairs'):
        assert len(files[key]) == EXPECTED[key]
    for index in range(0, EXPECTED['finite'], 2):
        np.testing.assert_array_equal(archive[f'finite_{index}_matrix'], archive[f'finite_{index + 1}_matrix'])
        assert archive[f'finite_{index}_witness'].shape == (4, 76)
    with pytest.raises(ValueError, match='incomplete tail'):
        reconcile(files)
    files['age'][1] = files['age'][0]
    with pytest.raises(ValueError, match='duplicate age'):
        reconcile(files)


def test_cyclefold_archive_rejects_partial_or_existing_output(tmp_path):
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    with pytest.raises(ValueError, match='incomplete finite'):
        reconcile({name: [] for name in EXPECTED})
    assert not list(tmp_path.iterdir())