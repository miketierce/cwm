import numpy as np
import pytest
from scipy.optimize import linprog

from analysis.cassette_stencil import CENTER, SHIFTS, preferable, program, replay
from analysis.cassette_stencil_bin import LIMIT, certificate, extremum, missing, strip
from analysis.cassette_stencil_contact import evaluate, guide
from analysis.cassette_stencil_cost import adoption, ledger
from analysis.cassette_stencil_drive import FAMILIES, compile_rail, rank, verify
from analysis.cassette_stencil_echo import TARGET, curvature, images, limits
from analysis.cassette_stencil_layout import GAPS, PHASES, best, examine, instants
from analysis.cassette_stencil_refine import updated
from analysis.cassette_stencil_reference import PROBES, bounds, decisions, presets, score
from analysis.cassette_stencil_remote import check, evaluate as check_range, fixtures as remote_fixtures, summary
from analysis.cassette_stencil_service import PILOT, POSITIONS, RINGS, assess, direct, factors, finite, service
from analysis.cassette_stencil_shape import TIMES, compile_pulse, configuration, layout
from analysis.cassette_stencil_study import EXPECTED, main, reconcile
from analysis.cassette_stencil_trim import compare, compare_counts, fixtures as trim_fixtures, refine as trim_fine, sense
from analysis.cassette_stencil_validation import fixture_data, fixtures, lag
from analysis.cassette_stencil_pilot import choose, diagnostic, ratios
from analysis.cassette_rendezvous_phase import grid
from simulations.cassette_flight import RATE, WAKE
from simulations.cassette_flight_guide import INDICES, arriving
from simulations.cassette_rendezvous_filament import Filament, Pinned, Ports, half_line
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import LOADED, TICK, Segment, mobility, waves
from simulations.cassette_stencil_rail import Rail, closed, enclosed, response, returns


def test_phase_sweep_reproduces_original_and_keeps_a_cold_receiver():
    assert SHIFTS[CENTER] == 0.
    times = grid(program().phase)
    assert times.min() + SHIFTS.min() * 1e-6 > 0.
    assert WAKE + times.max() + SHIFTS.max() * 1e-6 < .001
    cases = list(replay(1))
    assert len(cases) == 2 * len(SHIFTS)
    for level in (1, 8):
        group = [entry for entry in cases if entry[0]['level'] == level]
        assert group[CENTER][0]['residual'] < 1e-7
        assert max(entry[0]['latest_us'] for entry in group) <= 1000.
        assert max(entry[0]['install_peak'] for entry in group) < 1. - 2. ** -12
        assert group[CENTER][1].shape == group[CENTER][2].shape == (4, 76)
        assert not np.array_equal(group[0][2], group[-1][2])
        winner = preferable([row for row, _, _ in group])
        assert winner['upper'] <= group[CENTER][0]['upper']
        assert winner['pilots'] == 1
    choices = list(diagnostic(cases))
    assert len(choices) == 8
    for row in choices:
        assert row['served'] <= row['nominal_pass'] <= row['oracle_pass']
        if row['plan'] == 'fixed':
            assert row['shift_us'] == 0. and row['conversions'] == 4
            assert row['worst'] == cases[(0 if row['level'] == 1 else len(SHIFTS)) + CENTER][0]['upper']
    with pytest.raises(ValueError, match='missing'):
        list(diagnostic(cases[1:]))


def test_calibration_never_receives_the_live_label_and_preserves_possible_ties():
    scores = np.ones((len(SHIFTS), 3))
    assert choose(scores, (6, 8, 10)) == (8, [8])
    scores[6] = [.9, 1., 1.1]
    assert choose(scores, (6, 8, 10)) == (8, [6, 8])
    with pytest.raises(ValueError, match='level'):
        ratios(np.zeros((2, 4, 76)))


def test_three_time_function_rejects_affine_but_not_a_change_of_slope():
    np.testing.assert_array_equal(TARGET @ INDICES, 0.)
    np.testing.assert_array_equal(TARGET.sum(axis=1), 0.)
    np.testing.assert_array_equal(TARGET @ INDICES ** 2, np.full(4, 13 ** 2 / 2))
    np.testing.assert_array_equal(abs(TARGET).sum(axis=1), 1.)
    with pytest.raises(ValueError, match='age'):
        curvature(INDICES[1:])


def test_fractional_routing_avoids_only_the_first_unwanted_repetition():
    np.testing.assert_allclose(images(22, truncate=True) / 4, TARGET, atol=1e-12)
    np.testing.assert_allclose(images(23) / 4, TARGET, atol=1e-12)
    assert np.linalg.norm(images(22) / 4 - TARGET, ord=np.inf) > .9
    extended = np.r_[0:4, -104:0, 4:12]
    assert np.linalg.norm(images(23, extended) / 4 - curvature(extended), ord=np.inf) > .9
    plans = list(limits())
    assert len(plans) == 21
    for row, matrix, fit in plans:
        assert abs(row['lower'] - row['upper']) < 1e-6
        assert np.max(abs(matrix @ fit.witnesses.T)) < .000345


@pytest.mark.parametrize('distance', (22, 23))
def test_string_crosscheck_with_independent_time_quadrature(distance):
    segment = Segment(Filament(), gap=distance * TICK)
    motion = next(waves(segment, ['ordinary'])).sample()
    reference = images(distance, filtered=True, samples=SAMPLES)
    np.testing.assert_allclose(motion[0], reference, rtol=0., atol=2e-7)
    np.testing.assert_array_equal(motion[1], 0.)


def test_finite_pin_eigenfunction_sum_and_reciprocity():
    line = Filament(10., damping=30.)
    segment = Segment(line, left=.073, right=.076)
    rates = 650. + 2j * np.pi * np.array([20., 3250., 11000., 36000.])
    wave = np.arange(1, 96001) * np.pi / segment.length
    modes = np.sin(np.outer([segment.left, segment.left + segment.gap], wave))
    stiffness = (line.speed * wave) ** 2 + (line.beta * wave ** 2) ** 2
    strength = (4 * line.speed / segment.length) * rates[:, None] / (
        (rates * (rates + 2 * line.damping))[:, None] + stiffness)
    exact = mobility(segment, rates)
    partial = np.einsum('ij,kj,lj->kil', modes[:, :24000], strength[:, :24000], modes[:, :24000])
    predicted = np.einsum('ij,kj,lj->kil', modes, strength, modes)
    assert abs(exact - predicted).max() < abs(exact - partial).max() / 50
    np.testing.assert_allclose(exact, predicted, atol=1e-7, rtol=0.)
    supported = segment._replace(line=LOADED, compliance_us=(.4, 1.9), end_drag=(.11, .03))
    flipped = Segment(LOADED, segment.right, segment.gap, segment.left, (1.9, .4), (.03, .11))
    matrix = mobility(supported, rates)
    np.testing.assert_allclose(matrix, mobility(flipped, rates)[:, ::-1, ::-1], atol=1e-12)
    assert np.linalg.eigvalsh(matrix.real).min() > 0.


def test_half_line_limit_of_a_compliant_finite_beam_and_invalid_inputs():
    rates = 1000. + 2j * np.pi * np.array([30., 9000., 27000.])
    remote = Segment(right=6., compliance_us=(2., 3.), end_drag=(.1, .05))
    single = half_line(Pinned(LOADED, 2., .1), rates, [remote.gap, remote.gap + 2 * remote.left])
    np.testing.assert_allclose(mobility(remote, rates), single, atol=1e-10, rtol=0.)
    for invalid in (Segment(left=-1.), Segment(compliance_us=(0., -.1)), Segment(end_drag=(1.,))):
        with pytest.raises(ValueError):
            mobility(invalid, rates)
    with pytest.raises(ValueError):
        mobility(remote, np.array([0j]))


def test_layout_keeps_fixed_scale_and_counts_every_unknown_input():
    assert instants(GAPS.min(), PHASES).min() > 0.
    assert instants(GAPS.max(), PHASES).max() + WAKE < .001
    records = list(examine(Segment(), 'loaded'))
    choices = [row for row, _, _ in records]
    assert len(choices) == 1 + len(PHASES)
    assert len({row['span'] for row in choices}) == 1
    for row, matrix, fit in records:
        assert matrix.shape == (row['reads'], 76)
        assert row['upper'] == pytest.approx(row['lower'], abs=1e-6)
        assert row['other'] >= row['oldest']
        assert max(row['other'], row['taps']) <= row['upper']
        assert abs(fit.witnesses).max() <= 1.
    assert best(choices, 29) == choices[-1]


def test_launch_compiler_keeps_the_end_to_end_round_trip_and_charges_gain():
    segment = layout(77, -.25, .25)
    assert segment.length == pytest.approx(77 * TICK)
    synthetic = np.stack([TARGET / 2, -TARGET / 3])
    quality, weights, gain = compile_pulse(synthetic)
    np.testing.assert_allclose(weights, [1., 0.], atol=1e-8)
    assert gain == pytest.approx(2.) and quality['upper'] > 0.
    trials, models = configuration(75, 0., 0.)
    assert len(trials) == len(TIMES)
    assert len(models) == 2
    baseline = list(examine(Segment(), 'loaded'))[-1]
    np.testing.assert_allclose(baseline[1], models[0][1], atol=1e-12)
    assert models[1][0]['power'] <= .375001
    assert all(sum(abs(row[f'weight{index}']) for index in range(5)) <= 1.000001 for row in trials)


def test_contact_ordinary_overlap_and_unchanged_impedance():
    row, matrix, fit = evaluate(75, 1., 1.)
    expected, direct, _ = list(examine(Segment(), 'loaded'))[-1]
    np.testing.assert_allclose(matrix, direct, rtol=0., atol=1e-12)
    assert row['upper'] == pytest.approx(expected['upper'])
    assert 47.7 < row['mass_ng'] < 47.9
    assert fit.inverse.shape == (4, 29)
    quarter = guide(75, .25, .5, (0., 1.))
    assert quarter.line.impedance == LOADED.impedance
    assert quarter.line.mass_us == (.25, .25) and quarter.line.drag == (.01, .01)
    assert quarter.compliance_us == (0., 1.)


def test_same_pin_twice_equals_a_single_ideal_packet_without_a_second_end():
    rail = Rail(Ports(Filament(), 0., 0., False))
    channels = next(returns(rail, ['ordinary'])).sample()
    ideal = images(22, filtered=True, samples=SAMPLES, truncate=True)
    np.testing.assert_allclose(channels[0] - channels[1], ideal, atol=1e-7, rtol=0.)
    assert np.max(abs(ideal - images(22, filtered=True, samples=SAMPLES))) > .2
    with pytest.raises(ValueError, match='source'):
        next(waves(Segment(), [np.ones((2, 4))]))


def test_single_end_three_port_includes_passive_load_and_reciprocity():
    rates = 600. + 2j * np.pi * np.geomspace(10., 96000., 40)
    rail = Rail(compliance_us=.9)
    matrix = response(rail, rates)
    np.testing.assert_allclose(matrix, matrix.swapaxes(1, 2), atol=1e-12)
    assert np.linalg.eigvalsh(matrix.real).min() > 0.
    stripped = LOADED._replace(mass_us=(1., 0.), drag=(.02, 0.))
    two = response(rail._replace(ports=Ports(stripped, opposed=False)), rates)
    reference = half_line(Pinned(LOADED, .9, .05), rates, [rail.near, rail.near + 2 * rail.end])
    np.testing.assert_allclose(two[:, :2, :2], reference, atol=1e-11, rtol=0.)
    assert np.max(abs(matrix[:, 0, 1] - two[:, 0, 1])) > 1e-4
    with pytest.raises(ValueError):
        response(Rail(far=.01), rates)


def test_shared_pin_drives_and_two_general_controls_are_recomputed_under_load():
    trials, general = compile_rail(0., 0.)
    assert len(trials) == len(FAMILIES) * len(TIMES)
    for family, (_, shared) in FAMILIES.items():
        row, plan = min((item for item in trials if item[0]['family'] == family), key=lambda item: rank(item[0]))
        if shared:
            np.testing.assert_array_equal(plan.weights[0], plan.weights[1])
        assert verify(row, plan)['reads'] == 4
    assert [entry[0]['reads'] for entry in general] == [29, 58]
    for row, plan, matrix, fit in general:
        assert verify(row, plan)['reads'] == len(matrix)
        assert abs(fit.upper - fit.lower).max() < 1e-6


def test_held_out_support_is_changed_only_after_calibration():
    case = next(fixtures(1))
    assert fixture_data([case])['history'].shape == (1, 76)
    np.testing.assert_array_equal(case.errors(False).input_us, 0.)
    np.testing.assert_allclose(case.ends(8, True)[0], 8 * case.ends(1, False)[0] * (1 + case.flex))
    assert case.ends(1, True)[0][0] != case.ends(1, False)[0][0]
    entries, trials, decisions, raw = lag([case])
    assert (len(entries), len(trials), len(decisions)) == (10, 34, 8)
    for level in (1, 8):
        unchanged, = [row for row in decisions if row['plan'] == 'fixed' and row['level'] == level]
        shape, = [row for row in entries if row['plan'] == 'shape' and row['level'] == level]
        assert unchanged['worst'] == shape['upper']
        np.testing.assert_allclose(raw[f'timing_{level}_matrix'][0, CENTER], raw[f'shape_{level}_matrix'][0])
    np.testing.assert_allclose(raw['electrical_0_matrix'], raw['balance_0_matrix'], atol=1e-9)


def test_direct_age_addresses_and_known_level_do_not_depend_on_live_values():
    case = next(fixtures(1))
    np.testing.assert_array_equal(TARGET @ PILOT, 1.)
    assert len(np.unique(POSITIONS)) == 12 and (POSITIONS.min(), POSITIONS.max()) == (0, 29)
    for ticks in RINGS.values():
        stored = direct(case, False, ticks)
        scales, pilots = factors(stored.inverse, stored.matrix)
        assert pilots.shape == (3, 12)
        assert np.all(np.diff(scales) >= 0.)
        np.testing.assert_allclose((stored.inverse @ stored.matrix) * scales[1], TARGET, atol=.0003)
        assert stored.latest_us < 333.34
        with pytest.raises(ValueError, match='calibration'):
            factors(stored.inverse, -stored.matrix)


def test_calibrated_corner_is_a_lower_bound_not_a_service_certificate():
    inverse = np.eye(4) * 2
    scales = np.array([.97, 1., 1.04])
    matrix = TARGET / 2
    result, answer = assess(inverse, matrix, scales, np.zeros(4), np.zeros(76))
    np.testing.assert_array_equal(answer, 0.)
    assert .039 < result['corner'] <= result['upper'] < .05
    matrix[0, 20] = .1
    missed, _ = assess(inverse, matrix, scales, np.zeros(4), np.zeros(76))
    assert missed['failed'] and missed['correct'] and not missed['served']


def test_live_service_includes_nominal_mass_drift_and_both_reciprocal_directions():
    case = next(fixtures(1))
    segment = guide(77, .25, .25)
    actual, ratio = finite(case, 1, True, segment)
    assert actual.length == pytest.approx(segment.length)
    assert actual.line.mass_us[0] == pytest.approx(.25 * ratio * (1 + case.initial.mass[0]))
    assert actual.compliance_us[0] * ratio == pytest.approx(case.ends(1, True)[0][0])
    row, matrix, fit = evaluate(77, .25, .25)
    trials, general = compile_rail(0., 0.)
    plans = {entry[0]['family']: entry[1] for entry in general}
    plans['balance'] = min((item for item in trials if item[0]['family'] == 'balance'),
                           key=lambda item: rank(item[0]))[1]
    records, raw = service([case], {'light': (segment, row['span'], matrix, fit)}, plans)
    assert len(records) == 24
    for level in (1, 8):
        np.testing.assert_allclose(raw[f'electrical_{level}_matrix'], raw[f'balance_{level}_matrix'], atol=1e-9)
    for result in records:
        assert not (result['served'] and result['failed'])


def test_three_age_strip_matches_a_full_76_variable_program():
    from analysis.cassette_flight_history import ERROR

    generator = np.random.default_rng(23)
    row = .28 * TARGET[2] + generator.uniform(-.001, .001, 76)
    codes = np.array([-1200, -444, -3, 0, 3, 190, 333, 587, 1900])
    costs, points = strip(row, TARGET[2], codes)
    for code, cost, point in zip(codes, costs, points):
        fit = linprog(TARGET[2], np.stack((row, -row)), ERROR + np.array([code, -code]) / LIMIT,
                      bounds=(-1., 1.), method='highs')
        assert fit.success == np.isfinite(cost)
        if fit.success:
            assert cost == pytest.approx(fit.fun, abs=1e-8)
            assert abs(point).max() <= 1.000001
    with pytest.raises(ValueError, match='headroom'):
        extremum(TARGET, np.array([1.]))


def test_rounded_curvature_witness_and_every_three_read_ambiguity():
    matrix = TARGET / 4
    matrix[3, 24] += .014
    calibration = TARGET / 4
    inverse = np.eye(4) * 4
    scales, _ = factors(inverse, calibration)
    row, _ = assess(inverse, matrix, scales, np.zeros(4), np.zeros(76))
    row.update(plan='test', level=1, fixture=0)
    bounds, example = certificate(row, matrix, calibration, inverse)
    assert bounds['lower'] > .05 and bounds['failed'] and not bounds['passed']
    assert bounds['upper'] - bounds['lower'] < 1e-6
    assert example['samples'][bounds['output']] * LIMIT == bounds['code']
    failures = list(missing(matrix))
    assert len(failures) == 4
    assert all(result['change'] == 1. for result, _ in failures)


def test_refined_threshold_uses_the_same_installed_reader_at_both_resolutions():
    case = next(fixtures(1))
    row, matrix, fit = evaluate(77, .25, .25)
    design = {'light': (guide(77, .25, .25), row['span'], matrix, fit)}
    coarse, fine = [updated(case, 'light', 1, {}, design, {}, steps) for steps in (256, 512)]
    assert abs(coarse[0]['upper'] - fine[0]['upper']) <= 1e-6
    assert coarse[0]['factor'] == fine[0]['factor']
    assert coarse[2] == fine[2]


def test_reference_uses_one_inverted_arrival_and_the_direct_time_standard():
    np.testing.assert_allclose((WAKE + PROBES) * RATE, [25., 27.], atol=1e-10)
    signals = np.array([[.08, .125], [.063, .082]])
    assert score(signals) == pytest.approx(score(signals * np.array([.8, 1.1])[:, None]))
    scores, samples = bounds(signals)
    assert samples.shape == (3, 2, 2) and scores[0] <= scores[1] <= scores[2]
    assert decisions(np.arange(3), np.array([.49, .5, .51])) == (0, (0, 1))
    assert decisions(np.arange(3), np.array([.5, .5, .5])) == (0, (0,))
    with pytest.raises(ValueError, match='non-monotone'):
        decisions(np.array([0., 2., 1.]), scores)
    with pytest.raises(ValueError, match='missing'):
        score(-signals)


def test_support_reference_is_blind_to_fresh_history_and_post_installation_change():
    trials, _ = compile_rail(-.125, 0.)
    _, original = min((item for item in trials if item[0]['family'] == 'balance'), key=lambda item: rank(item[0]))
    records, knots, plans = presets(original)
    assert sum(row['selected'] for row in records) == 3
    assert np.all(np.diff(knots) > 0.)
    cases = trim_fixtures(1)
    case = cases[0]
    assert not np.array_equal(case.history, next(fixtures(1)).history)
    changed = case._replace(flex=case.flex + .1, history=-case.history, noise=-case.noise)
    before, after = [sense(item, 8, original, knots)[0] for item in (case, changed)]
    assert before['live'] != after['live']
    assert all(before[key] == after[key] for key in ('preset', 'possible', 'estimate', 'score'))
    tested, choices, bins, raw = compare(cases, plans, knots)
    assert len(choices) == 2 and len(bins) == 8 and raw['samples'].shape == (2, 3, 2, 2)
    for row in compare_counts(choices, tested):
        assert row['served'] - row['original'] == row['better'] - row['worse']
        assert row['served'] <= row['passed'] and row['passed'] + row['failed'] <= row['fixtures']
    fine = list(trim_fine(cases, plans, knots, choices))
    assert len(fine) == 4 and all(row['same'] for row in fine)


def test_remote_end_with_all_three_loaded_sites_and_two_port_limit():
    rail = Rail(end=25.875 * TICK, compliance_us=.2)
    rates = 1200. + 2j * np.pi * np.geomspace(1., 72000., 61)
    np.testing.assert_allclose(enclosed(rail, rates, 6.), response(rail, rates), rtol=0., atol=1e-10)
    length = rail.sites[2] + 26 * TICK
    unloaded = rail._replace(ports=Ports(LOADED._replace(mass_us=(1., 0.), drag=(.02, 0.)), opposed=False))
    segment = Segment(LOADED, rail.end, rail.near, length - rail.sites[1], (.2, 0.), (.05, 0.))
    np.testing.assert_allclose(enclosed(unloaded, rates, length)[:, :2, :2], mobility(segment, rates), atol=1e-11)
    with pytest.raises(ValueError):
        enclosed(rail, rates, rail.sites[2])


def test_closed_three_port_string_has_all_image_arrivals():
    rail = Rail(Ports(Filament(), 0., 0., False), end=25.875 * TICK)
    length = rail.sites[2] + 26 * TICK
    full = closed(rail, length, 'ordinary').sample()
    pickup, near, far = rail.sites
    for observed, source in zip(full, (near, far)):
        reference = np.zeros_like(observed)
        for copy in range(-2, 3):
            for sign in (-1., 1.):
                delay = abs(pickup - (2 * copy * length + sign * source)) / (TICK * RATE)
                reference += sign * arriving(INDICES * 4 / RATE + delay, samples=SAMPLES)
        np.testing.assert_allclose(observed, reference, atol=1e-7, rtol=0.)


def test_finite_length_does_not_grant_free_range_or_change_the_reader():
    cases = remote_fixtures(1)
    record = direct(cases[0], False, 2.)
    clipped = record._replace(peak=1.4, matrix=2 * record.matrix)
    audit = check_range(record, clipped, cases[0].history, cases[0].noise)
    assert audit['schedule_overload'] and not audit['served'] and audit['upper'] is None
    guard = check_range(record, record._replace(peak=1.4), cases[0].history, cases[0].noise)
    assert guard['overload'] and not guard['served'] and guard['upper'] is not None
    trials, _ = compile_rail(-.125, 0.)
    _, plan = min((item for item in trials if item[0]['family'] == 'balance'), key=lambda item: rank(item[0]))
    entries, raw = check(cases, plan)
    assert len(entries) == len(list(summary(entries))) == 5
    np.testing.assert_array_equal(raw['long_inverse'], raw['matched_inverse'])
    assert np.max(abs(raw['short_matrix'] - raw['matched_matrix'])) > 1e-3


def test_resource_comparison_includes_continuous_readout_and_cold_state():
    reference = dict(plan='ring', level=0, pilots=1, served=96, fixtures=96)
    for study, words, payload, pilot in (('R358', 17, 26, 8), ('R359', 30, 45, 12)):
        ring = ledger(study, reference, {}, {}, {})
        assert ring['retained'] == words and ring['ring_bytes'] == payload
        assert ring['continuous_sps'] == 12000 and ring['late'] == ring['cold'] == 0
        assert ring['pilot_values'] == pilot and ring['pilot_buffer'] == words
    shape = ledger('R358', dict(reference, plan='three', level=1, pilots=6), {}, {}, {})
    assert shape['pilot_values'] == 24 and shape['cold'] == 96 and shape['late_bytes'] == 6
    assert shape['pickups'] == shape['launch_sites'] == shape['supports'] == 1
    assert 0. < shape['slack_us'] < 666.67
    fixed = [dict(reference, level=1, served=80)]
    decision = adoption([dict(better=7, worse=4, original=80, served=83)], fixed)
    assert decision['rule'] and .05 < decision['sign_p'] <= 1.


def test_inventory_requires_fresh_output_and_a_complete_protocol(tmp_path):
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    with pytest.raises(ValueError, match='incomplete replay'):
        reconcile({key: [] for key in EXPECTED})
    assert not list(tmp_path.iterdir())