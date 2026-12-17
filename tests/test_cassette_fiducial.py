from itertools import product

import numpy as np
import pytest
from scipy.integrate import quad_vec

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_cost as cost
from analysis import cassette_fiducial_depth as depth
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_live as live
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_phase as phase
from analysis import cassette_fiducial_return as late
from analysis import cassette_fiducial_shape as shapes
from analysis import cassette_fiducial_strike as strike
from analysis import cassette_fiducial_study as study
from analysis import cassette_fiducial_width as width
from analysis.cassette_cyclefold_validation import cases
from simulations import cassette_fiducial as contact


def test_frozen_envelopes_replay_moved_contact_trials():
    rows = list(fid.replay())
    assert len(rows) == 384
    assert [sum(row['passed'] for row in rows if (row['level'], row['scale']) == setting)
            for setting in product((1, 8), (1, 5))] == [96, 96, 61, 57]


@pytest.mark.parametrize('common', (False, True))
def test_early_and_late_envelopes_match_exhaustive_small_history(common):
    bank = np.random.default_rng(404).uniform(-.08, .08, (2, 4, 5))
    bank[:, fid.AGES, fid.AGES] += .4
    edges, guard = fid.envelope(bank, fid.AGES, common)
    choices = [(0,) * 5, (1,) * 5] if common else list(product(range(2), repeat=5))
    matrices = np.stack([bank[list(choice), :, np.arange(5)].T for choice in choices])
    histories = np.array(list(product((-1., 0., .25, 1.), repeat=5)))
    traces = matrices @ histories.T
    np.testing.assert_allclose(guard, abs(traces).max(axis=(0, 2)))
    for age in fid.AGES:
        assert edges[0, age] == pytest.approx(traces[:, age, histories[:, age] == 0].max())
        assert edges[1, age] == pytest.approx(traces[:, age, histories[:, age] > 0].min())


def test_independent_timing_can_defeat_a_common_phase_certificate():
    bank = np.array([np.eye(4) * .6, np.eye(4) * .3])
    bank[0, 3, 0] = .04
    common, _ = fid.evaluate(bank, 0., True, fid.AGES, fid.DIRECT)
    varying, example = fid.evaluate(bank, 0., False, fid.AGES, fid.DIRECT)
    assert common['passed'] and not common['failed']
    assert varying['failed'] and varying['present'] and example['history'][3] == .25
    assert example['choices'][0] != example['choices'][3]
    assert abs(example['digits'][3]) <= fid.DIRECT[3]


def test_timing_distinguishes_a_false_absence_from_range_denial():
    results = {(row['shift_us'], row['common']): (row, example) for row, example, bank in fid.timing()
               if bank is not None}
    assert results[4., 0][0]['passed'] and results[8., 1][0]['passed']
    row, example = results[8., 0]
    assert row['failed'] and row['age'] == 3 and row['present'] and not row['overload']
    assert example['history'][3] == .25 and abs(example['digits'][3]) <= fid.LIMITS[3]
    denied, _ = results[16., 0]
    assert denied['overload'] and not denied['failed']


@pytest.mark.parametrize('name', contact.AREA)
def test_force_integrals_include_dc_harmonics_and_complex_rates(name):
    width = 1.13 * fid.SLOT
    rates = np.array([0., 31., 1j * np.pi, 2j * np.pi, .01 + 18j, .02 + 73j]) / width
    actual = contact.transform(name, width, rates) / width
    integral, _ = quad_vec(lambda phase: contact.profile(name, 2 * phase - 1) * np.exp(-rates * width * phase),
                           0., 1., epsabs=1e-13, epsrel=1e-12)
    energy, _ = quad_vec(lambda phase: contact.profile(name, 2 * phase - 1) ** 2, 0., 1.)
    np.testing.assert_allclose(actual, integral, rtol=1e-10, atol=1e-12)
    assert actual[0] == pytest.approx(contact.AREA[name])
    assert energy == pytest.approx(contact.ENERGY[name])


def test_reference_response_and_truncation_match_r369():
    wave = contact.kernel(fid.GUIDE, window=32).impulse('square', fid.SLOT)
    baseline = fid.response(fid.GUIDE, window=32)
    starts = -fid.PERIOD * fid.HISTORY[:15] + 2e-6
    np.testing.assert_allclose(wave.sample(starts), baseline.sample(starts), rtol=0., atol=1e-10)
    proof = contact.decay(fid.GUIDE)
    older = proof.tail(fid.WAKE + 15 * fid.PERIOD - fid.SLOT - 2e-6, fid.PERIOD)
    images = proof.alias(wave.period, 2e-6, 15)
    assert contact.truncation(fid.GUIDE, fid.SLOT + 2e-6, fid.SLOT * 3 / 8,
                              laps=15, window=32) == pytest.approx(older + images, rel=1e-12)


def test_mixed_and_equal_impulse_choices_are_explicit():
    plans = list(shapes.groups())
    assert len(plans) == 31
    assert [len(options) for _, _, options in plans[-4:]] == [9, 27, 3, 9]
    for _, _, choices in plans[-2:]:
        for index in choices:
            name, width = shapes.SHAPES[index // 3]
            assert contact.AREA[name] * width == pytest.approx(.5)


def test_trigger_is_nuisance_not_an_erased_or_requested_column():
    reader = strike.Reader(10, fid.PICKS, fid.LIMITS)
    pulse = fid.response(fid.GUIDE)
    bank = strike.strike_bank({1.: pulse}, (1.,), 2., 2., -1., reader.wake)
    assert np.array_equal(strike.ORDER[:6], [1, 2, 3, 4, 0, 5])
    for choice, delay in enumerate((-2., 0., 2.)):
        starts = -fid.HISTORY * fid.PERIOD + (delay - 1.) * 1e-6
        starts[0] = 1e-6
        truth = fid.GAIN * pulse.sample(starts, fid.SAMPLES, reader.wake)
        np.testing.assert_array_equal(bank[choice], truth[:, strike.ORDER])
    _, proof = fid.evaluate(bank, 0.)
    assert abs(proof['history'][4]) == 1.


def test_indexed_half_sine_peak_is_measured_from_its_center():
    pulses = {1.: fid.response(fid.GUIDE)}
    comparison = strike.indexed(pulses)
    next(comparison)
    row, proof, _ = next(comparison)
    assert row['reader'] == 'direct0' and row['passed']
    np.testing.assert_allclose(proof['selected'], np.eye(4) / strike.CAPTURE_SPAN, atol=1e-12)


def test_elapsed_timer_distinguishes_all_four_slots_and_saturates():
    variation = 9e-6
    shortest, longest = .99 * fid.PERIOD, 1.01 * fid.PERIOD
    assert strike.gap_slack(shortest, longest, variation) > 0.
    for word in product((-1, 0, 1), repeat=4):
        events = [0] + [age for age, sign in enumerate(word, 1) if sign] + [5]
        for interval, direction in product((shortest, longest), (-1., 1.)):
            durations = np.diff(events) * interval + direction * (2 * variation + 1 / strike.RATE)
            decoded = np.cumsum(np.rint(durations / fid.PERIOD).astype(int))
            assert np.array_equal(decoded, events[1:])
    assert strike.gap_slack(.89 * fid.PERIOD, longest, variation) < 0.


def test_event_triggered_hold_counts_width_capture_and_aging():
    reader = strike.Reader(10, fid.PICKS, fid.LIMITS)
    rows = list(strike.event_controls(reader, strike.RATIOS, 2., 1.))
    assert all(row['passed'] for row in rows)
    assert rows[0]['weakest_code'] > rows[1]['weakest_code'] > rows[2]['weakest_code']
    assert rows[0]['gap_us'] == pytest.approx(1e6 * (fid.PERIOD / 2 - 1 / strike.RATE) - 6)


def test_conservative_envelope_contains_primary_trigger_offsets():
    assert loss.device(*loss.SOURCE) == fid.GUIDE
    assert {prior - current - edge for prior, current, edge in product(
        strike.shifts(2.), strike.shifts(2.), strike.shifts(1.))} == set(range(-5, 6))
    bank, extra = loss.independent(fid.GUIDE)
    assert bank.shape[:2] == (33, 29)
    old, _ = loss.assess(loss.SOURCE, bank, extra, loss.PREVIOUS)
    assert old['margin_codes'] <= -17.29 and old['passed'] == 0
    program = loss.select(bank, extra)
    edges, _ = fid.envelope(bank, program.picks)
    endpoints = np.rint((edges + np.array([[1.], [-1.]]) * (extra + fid.NOISE)) * fid.CODES)
    assert np.array_equal(program.levels, endpoints.sum(axis=0) // 2)


def test_async_query_has_a_blank_phase_ambiguity():
    first, second = edge.ambiguity()
    assert first['onset_us'] == second['onset_us']
    assert first['word'] == '0 1 0 0' and second['word'] == '1 0 0 0'


def test_edge_bounds_span_the_continuous_contact_family():
    primary, uncompensated, late, false = edge.edges()
    assert primary['passed'] and primary['residual_us'] < .816
    assert not uncompensated['passed'] and not late['passed'] and false['false_possible']
    for width, strength, gain, disturbance in product(np.linspace(.95, 1.05, 9), (.25, .5, 1.),
                                                      (.98, 1.02), (-edge.EDGE_ERROR, edge.EDGE_ERROR)):
        time = edge.crossing(edge.THRESHOLD, width, strength, gain, disturbance)
        peak = strength * gain / (width * strike.CAPTURE_SPAN)
        assert peak * np.sin(np.pi * time * 1e-6 / (strike.DURATION * width)) + disturbance == pytest.approx(.01)
        assert primary['earliest_us'] <= time <= primary['latest_us']


def test_curvature_encloses_intermediate_displacements_including_filter_startup():
    pulse = contact.kernel(fid.GUIDE, window=32).impulse('half', strike.DURATION)
    starts = -fid.PERIOD * fid.HISTORY[:12]
    times = fid.SAMPLES + np.linspace(-.05, .05, len(fid.SAMPLES)) * 1e-6
    radius = np.full(len(starts), 5e-6)
    bound = edge.interpolation(pulse, loss.WAKE - starts, times, radius, 1e-6)
    for start in (-5., 0., 4.):
        base, end = [pulse.sample(starts + point * 1e-6, times, loss.WAKE) for point in (start, start + 1.)]
        for weight in (.2, .5, .7):
            actual = pulse.sample(starts + (start + weight) * 1e-6, times, loss.WAKE)
            assert np.all(abs(actual - base * (1 - weight) - end * weight) <= bound + 1e-12)


def test_interpolated_grid_encloses_every_finer_sample_with_the_same_gain():
    options = edge.check_nominal()
    coarse, base = next(options)
    fine, refined = next(options)
    np.testing.assert_allclose(base['bank'], refined['bank'].reshape(3, 21, 29, -1)[:, ::2].reshape(
        base['bank'].shape), atol=1e-12, rtol=0.)
    assert coarse['grid_margin'] == pytest.approx(4.1534259, abs=1e-5)
    assert coarse['margin_codes'] <= fine['grid_margin']
    assert fine['grid_peak'] <= coarse['peak']
    assert fine['interpolation'] == pytest.approx(coarse['interpolation'] / 4)


def test_width_polynomial_hull_contains_mixed_outputs_and_both_endpoints():
    domain = (width.nodes(32) - 1.) / .05
    values = np.column_stack((domain ** 4, 2. + domain, -domain ** 3, np.ones_like(domain)))
    lower, upper = width.hull(values)
    np.testing.assert_allclose(lower, [3 / 8 - 1 / 2 - 1 / 8, 1., -1., 1.], atol=1e-12)
    np.testing.assert_allclose(upper, [1., 3., 1., 1.], atol=1e-12)
    truth = np.linspace(-1., 1., 101) ** 4
    assert lower[0] <= truth.min() and truth.max() <= upper[0] + 1e-12


def test_interval_rule_agrees_with_finite_options_without_padding():
    random = np.random.default_rng(410)
    samples = random.uniform(-.002, .002, size=(3, 29, 12))
    samples[:, edge.READER.picks, fid.AGES] += .15
    intervals = dict(lower=samples.min(0), upper=samples.max(0), timing=np.zeros((29, 12)),
                     spectral=np.zeros(29))
    row = width.certify(intervals, .0001)
    trial, _ = fid.evaluate(samples, .0001, picks=edge.READER.picks, limits=edge.READER.levels)
    assert row['margin_codes'] == pytest.approx(trial['margin_codes'])
    assert row['peak'] == pytest.approx(trial['peak'])


def test_shared_width_inversion_preserves_distinct_short_timing_histories():
    guide = contact.kernel(loss.device(*edge.NOMINEE), window=32)
    clocks = [-fid.HISTORY[:16] * fid.PERIOD * scale for scale in (1., 1.0005)]
    args = guide, 32, 1, fid.GAIN, loss.WAKE, fid.SAMPLES
    base, stress = width.paired(*args, clocks)
    solo, = width.paired(*args, [clocks[1]])
    assert not np.array_equal(base['upper'], stress['upper'])
    for field in solo:
        np.testing.assert_array_equal(stress[field], solo[field])
    assert stress['upper'].shape == (29, 16)


def test_live_comparison_uses_one_source_jitter_budget_and_charges_older_expiry():
    record = next(cases(1, live.SEEDS))
    for scale in (1, 5):
        np.testing.assert_allclose(live.clock(record, scale), record.starts(scale) - record.launch_us * 1e-6,
                                   rtol=0., atol=5e-16)
    controls = list(live.direct(record))
    assert len(controls) == 6 and all(row['polarity_pass'] and row['passed'] for row in controls)
    assert all(0. < row['stale_us'] < row['gap_us'] for row in controls)


def test_live_digit_witness_uses_the_triggering_force_itself():
    record = next(cases(1, live.SEEDS))
    (row, proof), = live.evaluate(record, 1, (1,))
    assert row['tail'] < row['extra']
    assert abs(proof['history'][4]) == 1. and proof['choices'][4] == 4
    digits = np.rint(fid.CODES * (proof['selected'] @ proof['history'] + proof['noise']))
    assert np.array_equal(digits, proof['digits'])
    assert row['passed'] + row['failed'] + row['unresolved'] + row['overload'] == 1


def test_shared_shift_cells_keep_the_entire_trigger_interval():
    values = np.repeat(np.arange(-5., 5.5, .5)[:, None, None], 7, axis=2)
    rows = list(depth.cells(dict(lower=values, upper=values)))
    for index, row in enumerate(rows):
        assert row['lower'][0, 0] == index - 5 and row['upper'][0, 0] == index
        assert row['lower'][0, 4] == -5 and row['upper'][0, 4] == 5
    for shared in np.linspace(-3., 3., 601):
        assert any(row['lower'][0, 1] <= shared - 2 and shared + 2 <= row['upper'][0, 1] for row in rows)


def test_late_range_denial_cannot_revoke_the_separate_early_gate():
    bank = np.zeros((34, 6))
    bank[late.PICKS, late.TARGETS] = .7
    record = dict(lower=bank, upper=bank)
    before = late.assess(record, 0., loss.WAKE, late.TIMES)
    assert before['signed'] and before['passed']
    bank[30, 4] = 1.
    after = late.assess(record, 0., loss.WAKE, late.TIMES)
    assert after['passed'] and after['late_denied'] and not after['signed']


def test_delayed_answer_uses_current_sign_not_fourth_previous():
    record = next(cases(1, late.SEEDS))
    (row, raw), = late.evaluate(record, 1, late.extensions(1)[0], (1,))
    assert raw['lower'].shape[0] == 34
    assert np.sign(raw['digits'][-1]) == np.sign(raw['history'][4])
    assert row['early_us'] < 800. < row['latest_us'] < 1000.


def test_phase_shift_moves_all_launches_including_trigger_and_initial_filter_state():
    pulse = contact.kernel(loss.device(*edge.NOMINEE), window=32).impulse('half', strike.DURATION)
    starts = -fid.HISTORY[:18] * fid.PERIOD
    for _, early, last in phase.plans():
        for delay in (early, last):
            direct = pulse.sample(starts, late.TIMES, loss.WAKE + delay)
            moved = pulse.sample(starts - delay, late.TIMES, loss.WAKE)
            np.testing.assert_allclose(direct, moved, atol=1e-11, rtol=0.)


def test_elapsed_recorder_reproduces_each_legal_word_without_blank_markers():
    rows = list(cost.timer_check())
    assert len(rows) == 8 * (3 ** 3 + 3 ** 4)
    assert all(row['prior'] == row['answer'] for row in rows)
    assert cost.update((1, -1, -1), 148 * 100, -1) == ((0, 0, 0), (-1, 0, 0))


def test_costs_distinguish_retained_polarity_and_delayed_read():
    charges = [cost.bill('R414', 'word', 3, name, 1, 1, 96, 96, 900.)
               for name in ('hybrid', 'delayed', 'timer', 'hold100', 'peak')]
    assert [row['current_polarity'] for row in charges] == [1, 0, 1, 1, 1]
    assert [row['timer_bits'] for row in charges] == [0, 0, 10, 10, 10]
    assert [row['reads'] for row in charges] == [3, 4, 0, 3, 0]
    assert [row['packed_bytes'] for row in charges] == [5, 6, 0, 5, 0]
    assert charges[3]['holds'] == 4 and charges[4]['at_ten'] == pytest.approx(12000 / 37)


def test_study_inherits_the_frozen_source_chain_and_refuses_overwrite(tmp_path):
    paths = study.sources()
    assert len(paths) == len(set(paths)) == 436
    assert all(path.is_file() for path in paths)
    assert len(study.EXPECTED) == 33 and sum(study.EXPECTED.values()) == 5809
    assert set(live.SEEDS).isdisjoint((*late.SEEDS, late.JITTER_SEED))
    with pytest.raises(SystemExit):
        study.main(['--output', str(tmp_path)])
    assert not list(tmp_path.iterdir())