import numpy as np
import pytest
import torch
from scipy import signal
from scipy.integrate import solve_ivp

from analysis.cassette_frame import SIGNS, ambiguity, bank, frame, geometry, pairs
from analysis.cassette_frame_aperture import footprints, inspect, layouts, masks, orders, quadrants, witness
from analysis.cassette_frame_balance import (
    PLANS, balance, boundary, direct_controls, fixtures, radii, settings, sign_radii, sweep as balance_sweep,
)
from analysis.cassette_frame_echo import (
    LABELS, LEAKS, TEST_LABELS, anchor_map, classify as echo_classify, combine, costs as echo_costs, leakage,
    null_checks, polarity, switched,
)
from analysis.cassette_frame_host import PLANS as HOST_PLANS, compressed, prepare
from analysis.cassette_frame_location import POINTS, challenge as location_challenge, projections, readings, received
from analysis.cassette_frame_precision import PRIOR, THRESHOLDS, Planes
from analysis.cassette_frame_sampling import PHASES, VECTORS, WINDOWS, inventory, read_train, sample, schedules
from analysis.cassette_frame_study import main, reconcile
from analysis.cassette_frame_transient import decide
from analysis.cassette_logit import frozen_model
from analysis.cassette_factor_tie import natural_inputs
from analysis.cassette_restore_order import different
from simulations.cassette_frame import complete_triplets, possible_masks, ring, violations, wired
from simulations.cassette_frame_null import (
    PARITIES, basis, channel, classify, drives, loaded_solve, observe, scattered, signs,
)
from simulations.cassette_frame_plate import (
    ACTIVE, CENTER, GRID, PILOT, complete, footprint, layout, modes, orbit, pickup, sites, transients,
)
from simulations.cassette_frame_transient import (
    CHECKPOINTS, STATES, WINDOW, analytic_record, multipliers, one_site, repeated, response, train,
)


def test_opposite_reference_is_visible_in_separate_rows_but_not_the_pair_sum():
    data = bank(frozen_model())
    assert np.linalg.norm(data.source @ data.normal) < 1e-12
    assert np.array_equal(pairs(SIGNS), np.zeros((2080, 1)))
    result = ambiguity(data)
    assert result['incidence_rank'] == 96
    assert result['separate_peak'] > .01 and result['pair_peak'] < 1e-10
    with pytest.raises(ValueError, match='responses'):
        pairs(data.source[:-1])


def test_same_total_drive_and_same_pair_action_do_not_require_the_same_rank():
    data = bank(frozen_model())
    records = list(geometry(data))
    assert records[0]['rank'] == 63 and records[0]['weight_peak'] > 1e-5
    for record in records:
        assert record['drive'] == pytest.approx(np.sum(data.source ** 2))
        assert record['pair_rank'] == 63 and record['pair_peak'] < 1e-10
        if record['level']:
            assert record['rank'] == 64 and record['weight_peak'] < 1e-10
    active, scale = frame(data)
    np.testing.assert_allclose(pairs(active) / scale, pairs(data.source), rtol=0., atol=1e-12)


def test_circular_sampling_is_tight_and_all_masks_use_the_same_energy():
    data = bank(frozen_model())
    designs = layouts(data)
    for design in designs.values():
        assert np.linalg.norm(design) == pytest.approx(np.linalg.norm(data.source))
    for name in ('contiguous', 'spread', 'random'):
        design = designs[name]
        np.testing.assert_allclose(design.T @ design, np.eye(64) * np.sum(data.source ** 2) / 64, atol=1e-10)
    assert len(set(orders(True))) == 32
    kept = masks(97, 3, 'arc')
    assert kept.shape == (97, 94) and set(kept[96]) == set(range(2, 96))
    assert np.array_equal(masks(97, 8, 'scattered'), masks(97, 8, 'scattered'))
    assert inspect(designs['spread'], masks(97, 34, 'arc'))['deficient'] == 97


def test_losing_one_concentrated_reference_leaves_a_witness_null_direction():
    data = bank(frozen_model())
    design = layouts(data)['concentrated']
    kept = masks(98, 1, 'arc')
    record = inspect(design, kept)
    assert record['deficient'] == 1 and record['worst'] == 97
    example = witness(design, kept[record['worst']], data.weight)
    assert example['weakest'] < 1e-10 and example['perturbed'] is None and example['clean'] > 0


def test_one_third_missing_is_recoverable_only_if_triplets_remain_observable():
    design = ring()
    np.testing.assert_allclose(design.T @ design, np.eye(64), atol=1e-12)
    np.testing.assert_allclose(design @ design.T, wired() @ wired().T, atol=1e-12)
    assert possible_masks(2) == 4560 - 96 and possible_masks(33) == 0
    for start in range(96):
        holes = (np.arange(96) - start) % 96 < 32
        observed = design.copy()
        observed[holes] = np.nan
        np.testing.assert_allclose(complete_triplets(observed, holes), design, atol=1e-12)
    with pytest.raises(ValueError, match='ambiguous'):
        complete_triplets(design, np.isin(np.arange(96), [7, 39]))


def test_field_sign_and_symmetry_matter_but_common_rotation_does_not():
    cases = {row['kind']: row for row in violations(bank(frozen_model()).weight)}
    assert cases['rotated']['missing_peak'] < 1e-12
    assert all(cases[name]['missing_peak'] > 1e-5 for name in ('shifted', 'order3', 'squared'))
    for case in cases.values():
        assert case['null_peak'] == pytest.approx(case['missing_peak'])


def test_mirror_sign_uses_the_signed_mode_shape_not_its_power():
    assert GRID == (6, 14) and len(ACTIVE) == 63
    fields = modes(sites(), ACTIVE)
    np.testing.assert_allclose(fields.sum(axis=0), 0., atol=1e-13)
    np.testing.assert_allclose(modes(CENTER, ACTIVE), 0., atol=1e-13)
    np.testing.assert_allclose(modes(CENTER, [PILOT]), 1.)
    np.testing.assert_allclose(layout(False).T @ layout(False), 105 / 4 * np.eye(63), atol=1e-12)
    with pytest.raises(ValueError, match='quadrants'):
        complete(fields, 4)


def test_quadrant_completion_is_instantaneous_and_requires_a_known_symmetric_component():
    for row in quadrants(bank(frozen_model())):
        if row['quadrant'] >= 0:
            insufficient = row['fields'] == 64 and not row['center']
            assert row['rank'] == row['fields'] - int(insufficient)
            if not insufficient:
                assert row['peak'] < 1e-12
    records = {row['case']: row for row in transients()}
    assert max(records[key]['relative'] for key in ('dark', 'pilot', 'drift')) < 1e-12
    assert min(records[key]['relative'] for key in ('skew', 'extra', 'squared')) > 1e-5


def test_area_average_matches_gaussian_quadrature_for_signed_modes():
    points = sites()[0, [0, 8, 20]]
    widths = np.array([.001, .0015, .003])
    nodes, weights = np.polynomial.legendre.leggauss(12)
    offsets = np.stack(np.meshgrid(nodes, nodes), axis=-1).reshape(-1, 2)
    samples = points[:, None] + offsets * widths[:, None, None] / 2
    numeric = np.einsum('ijk,j->ik', modes(samples, ACTIVE), np.outer(weights, weights).ravel() / 4)
    np.testing.assert_allclose(footprint(points, ACTIVE, widths), numeric, atol=1e-13)
    with pytest.raises(ValueError, match='overlapping'):
        pickup(6., True)


def test_footprint_redistribution_preserves_area_and_accounts_for_misplacement():
    records = list(footprints())
    assert len(records) == 48
    for row in records:
        assert row['area_mm2'] == pytest.approx(85 * 1.5 ** 2)
        assert row['upper'] == pytest.approx(row['nominal'] + row['bias'])
        if row['offset_um'] == 0:
            assert row['bias'] == 0 and row['nominal'] == pytest.approx(row['calibrated'])


def test_local_mass_update_matches_the_loaded_equations_including_cross_modes():
    field = basis(1)
    system = channel(field)
    np.testing.assert_allclose(loaded_solve(field), system.baseline + scattered(system), rtol=1e-11, atol=1e-10)
    np.testing.assert_allclose(scattered(system, 0.), 0.)
    np.testing.assert_allclose(system.baseline @ PARITIES.T, 0., atol=1e-11)
    np.testing.assert_allclose(system.local @ PARITIES.T, (system.local[0] @ PARITIES.T) * (2 * PARITIES.T), atol=1e-11)


def test_coherent_two_shot_quadrant_code_is_not_two_power_readings():
    system = channel(basis())
    plans = drives(system)
    for drive in plans.values():
        np.testing.assert_allclose(np.linalg.norm(drive, axis=1), 1.)
    direct = loaded_solve(basis()) @ plans['balanced'].T
    for gain in (1., 1j, -.07 + 3j):
        np.testing.assert_array_equal(signs(direct * gain), np.arange(4))
    np.testing.assert_array_equal(classify(abs(direct) ** 2, abs(direct) ** 2), -1)
    pure = observe(system, plans['pure'])
    np.testing.assert_array_equal(classify(pure, pure), -1)


def test_unloaded_complex_null_preserves_normalization_and_port_count():
    plans = settings(channel(basis()))
    for _, field, gains in fixtures():
        empty = channel(field).baseline * gains
        for name in ('triad', 'balanced'):
            corrected = balance(plans[name], empty)
            np.testing.assert_allclose(corrected @ empty, 0., atol=1e-12)
            np.testing.assert_allclose(np.linalg.norm(corrected, axis=1), 1.)
            assert np.array_equal(np.any(plans[name] != 0, axis=0), np.any(corrected != 0, axis=0))


def test_radius_is_projective_and_cannot_approve_wrong_classes():
    system = channel(basis())
    signals = observe(system, drives(system)['balanced'])
    np.testing.assert_allclose(radii(signals * 2j, signals), 2 * radii(signals, signals), atol=1e-10)
    assert not radii(np.roll(signals, 1, axis=0), signals).any()
    records = list(balance_sweep())
    expected = {(fixture, scenario, name) for fixture in ('ideal', 'offset')
                for scenario in ('nominal', 'drift') for name in PLANS}
    assert len(records) == len(expected) == 36
    assert {(row['fixture'], row['scenario'], row['plan']) for row in records} == expected
    for row in records:
        assert row['cases'] == (216 if row['scenario'] == 'drift' else 12)
        assert row['guaranteed'] + row['wrong'] + row['ambiguous'] <= row['cases']
        assert row['guaranteed'] <= row['certified'] <= row['cases'] - row['wrong'] - row['ambiguous']
        assert row['equality'] < 1e-10
    assert all(row['certified'] <= row['cases'] - row['wrong'] for row in direct_controls())


def test_closest_perturbation_reaches_bisector_and_preserves_unused_coordinates():
    form = np.diag([1., -1., 0.])
    query = np.array([3j, -1., 4.])
    radius, change = boundary(query, form)
    assert radius == pytest.approx(np.sqrt(2.)) and np.linalg.norm(change) == pytest.approx(radius)
    assert change[-1] == 0
    assert abs(np.vdot(query + change, form @ (query + change))) < 1e-12
    system = channel(basis())
    signals = observe(system, drives(system)['balanced'])
    assert (sign_radii(signals) > 0).all()
    assert (sign_radii(signals.conj()) < 0).all()


def test_transient_lockin_matches_independent_time_step_at_a_reflected_site():
    field = basis(1, receiver=CENTER + [1e-5, -1e-5])
    index = 3
    point = field.contacts[index]
    ratio = field.frequencies / 3000.
    inverse = np.linalg.inv(np.eye(len(point)) + .01 * np.outer(point, point))

    def derivative(time, state):
        position, velocity = np.split(state[:-8], 2)
        force = field.center * np.cos(time) - ratio ** 2 * position - ratio / 300 * velocity
        readout = field.sources @ position
        return np.r_[velocity, inverse @ force, readout * np.cos(time), -readout * np.sin(time)]

    result = solve_ivp(derivative, (0., WINDOW), np.zeros(2 * len(point) + 8),
                       method='DOP853', rtol=1e-10, atol=1e-12)
    assert result.success
    actual = (result.y[-8:-4, -1] + 1j * result.y[-4:, -1]) * (2 / WINDOW)
    np.testing.assert_allclose(actual, response(field, .01, deadlines=[1])[0, index], atol=1e-9, rtol=1e-9)


def test_center_launch_is_dark_in_all_unloaded_time_windows():
    field = basis(1)
    empty = response(field, 0.)
    np.testing.assert_allclose(empty @ PARITIES.T, 0., atol=1e-10)
    signals = response(field, .01, deadlines=[4]) @ PARITIES.T
    result, distance = decide(signals, signals)
    np.testing.assert_array_equal(result, np.arange(4))
    assert (distance > 0).all()
    assert (decide(signals[..., :1], signals[..., :1])[0] == -1).all()


def test_empty_is_a_competing_ray_not_a_magnitude_threshold():
    generator = np.random.default_rng(4)
    reference = generator.normal(size=(len(LABELS), 3, 4)) + 1j * generator.normal(size=(len(LABELS), 3, 4))
    bank = reference.reshape(len(LABELS), -1)
    answers, margins = echo_classify(-3j * bank, LABELS, bank)
    np.testing.assert_array_equal(answers, LABELS)
    assert (margins > 0).all()
    data = reference[np.arange(len(TEST_LABELS)) % len(LABELS)][None]
    results = list(echo_costs(data, reference, data[0, 0], 'test', 'example'))
    assert len(results) == 32
    for record in results:
        assert record['certified'] <= record['correct'] <= record['cases']
        if record['phasors'] == 1:
            assert record['ambiguous'] == record['cases']
        elif record['group'] == 'known':
            assert record['correct'] == 13


def test_a_perfect_spatial_null_destroys_the_projective_direction_label():
    generator = np.random.default_rng(11)
    fields = generator.normal(size=(3, 3, 4)) + 1j * generator.normal(size=(3, 3, 4))
    loads = np.stack([fields[:, :, np.arange(4) ^ label] for label in range(4)], axis=1).reshape(12, 3, 4)
    reference = np.concatenate([np.ones((1, 3, 4)), loads])
    for row in null_checks(reference):
        if row['leak'] == 0.:
            assert row['minimum'] == pytest.approx(1.) and row['reversed_peak'] < 1e-12
    np.testing.assert_array_equal(combine(reference, 1.), reference[..., 0])
    traces = reference[np.arange(len(TEST_LABELS)) % len(LABELS)][None]
    records = list(leakage(traces, reference, reference[0], 'fixture', 'example'))
    assert len(records) == 4 * len(LEAKS)
    assert all(not row['valid'] and not row['certified'] for row in records if not row['leak'])


def test_switched_aperture_has_no_extra_measurement_and_matches_the_unswitched_limit():
    generator = np.random.default_rng(16)
    reference = generator.normal(size=(13, 3, 4)) + 1j * generator.normal(size=(13, 3, 4))
    traces = reference[np.arange(len(TEST_LABELS)) % 13][None] * (1.1 + .3j)
    args = (traces, reference, traces[0, 0], 'test', 'example')
    records = list(switched(*args))
    assert len(records) == 40
    primary = next(row for row in records if row['sequence'] == 'AB' and not row['phase_deg'] and row['group'] == 'known')
    assert primary['switches'] == 1 and primary['slack_ms'] == 2 and primary['samples'] == 96
    assert primary['certified'] == 13 and primary['allowance_deg'] > 0
    controls = list(echo_costs(*args))
    for row in records:
        if row['sequence'] in ('AA', 'AAA'):
            control = next(item for item in controls if item['receivers'] == 1 and item['calibrated']
                           and item['deadline_ms'] == 4 and item['group'] == row['group']
                           and item['phasors'] == row['phasors'])
            assert control['lower'] == pytest.approx(row['lower'])


def test_calibration_uses_one_nonzero_phase_anchor_not_a_division_by_the_null():
    ideal = np.array([1j, 0., 0.])
    measured = np.array([2. + 1j, .01j, -.04])
    operator = anchor_map(ideal, measured, 0)
    np.testing.assert_allclose(operator @ measured, ideal, atol=1e-14)
    np.testing.assert_allclose(operator[:, 1:], np.eye(3)[:, 1:])
    with pytest.raises(ValueError, match='silent'):
        anchor_map(ideal, ideal, 1)
    generator = np.random.default_rng(42)
    template = generator.standard_normal((13, 3, 4)) + 1j * generator.standard_normal((13, 3, 4))
    template[0] = 1.
    traces = template[np.arange(len(TEST_LABELS)) % len(LABELS)][None]
    rows = list(polarity(traces, template, template[0], 'test', 'example'))
    assert len(rows) == 40
    assert all(row['correct'] == 13 for row in rows if row['group'] == 'known' and not row['phase_deg'])


def test_real_sampler_recovers_steady_phasors_and_prices_switches():
    reference = np.array([1 + .2j, -.4 + .7j])
    trace = (np.exp(1j * PHASES[:, None]) * reference).real
    costs = {}
    for name, plan in schedules():
        actual, _ = sample(trace, plan)
        np.testing.assert_allclose(actual, [reference @ VECTORS[letter] for letter, _ in plan], atol=1e-13)
        costs[name] = inventory(name, plan)
    assert costs['SDD']['switches'] == 1 and costs['SDD']['slack_us'] == 250
    assert costs['split']['samples'] == 128 and costs['split']['switches'] == 1
    assert costs['mux2']['samples'] == 96 and costs['mux2']['switches'] == 95
    assert costs['parallel']['streams'] == 2 and costs['parallel']['switches'] == 0


def test_from_rest_sampled_field_converges_to_the_continuous_integral():
    field = basis(1)
    phases = WINDOW * (np.arange(4096) + .5) / 4096
    measured = analytic_record(field, .01, phases).real
    estimate = 2 * np.einsum('t,tij->ij', np.exp(-1j * phases), measured) / len(phases)
    np.testing.assert_allclose(estimate, response(field, .01, deadlines=[1])[0], atol=2e-6, rtol=1e-6)


def test_second_launch_is_the_sum_of_the_new_response_and_the_previous_release():
    field = basis(1)
    times = np.r_[0., PHASES[::13]]
    actual, maximum = repeated(field, .01, times)
    np.testing.assert_allclose(actual[0, :, 0], 0., atol=1e-10)
    expected = analytic_record(field, .01, times).real
    expected += analytic_record(field, .01, times + 8 * WINDOW).real
    expected -= analytic_record(field, .01, times + 4 * WINDOW).real
    np.testing.assert_allclose(actual[STATES.index(('second', 8))].real.transpose(1, 0, 2), expected, atol=1e-9)
    index = STATES.index(('periodic', 4))
    assert maximum[index] == pytest.approx(0., abs=1e-12)
    steady = loaded_solve(field)
    np.testing.assert_allclose(actual[index], steady[:, None] * np.exp(1j * times)[None, :, None], atol=1e-9)


def test_train_retains_all_prior_releases_and_matches_the_known_checkpoints():
    field = basis(1)
    checkpoints = train(field, .01, PHASES)[0]
    previous = repeated(field, .01, PHASES)[0]
    for number, state in ((1, ('cold', 0)), (2, ('second', 5)), ('limit', ('periodic', 5))):
        np.testing.assert_allclose(checkpoints[CHECKPOINTS.index(number)], previous[STATES.index(state)], atol=1e-10)
    direct = analytic_record(field, .01, PHASES).real
    for step in range(1, 4):
        direct += analytic_record(field, .01, PHASES + 5 * step * WINDOW).real
        direct -= analytic_record(field, .01, PHASES + (5 * step - 4) * WINDOW).real
    np.testing.assert_allclose(checkpoints[3].real.transpose(1, 0, 2), direct, atol=1e-9)
    results = read_train(checkpoints.real)
    assert results['SDD'].shape == results['mux_signed'].shape == (len(CHECKPOINTS), 4, 3)


@pytest.mark.parametrize('bits', THRESHOLDS)
@torch.inference_mode()
def test_single_image_can_restore_exact_weights_after_source_is_removed(bits):
    model = frozen_model()
    reader = Planes.compile(model, bits)
    weight = model.layers[0].self_attn.in_proj_weight
    original = weight.clone()
    tokens = torch.from_numpy(natural_inputs()['compilation'][60933].copy())[None]
    expected = model(tokens)[:, -1]
    weight.fill_(torch.nan)
    decoded = reader.decode()
    assert reader.inventory()['retained'] == 260868
    assert len(reader.tail) == original.numel() * ((32 - bits) // 8)
    reader.restore(decoded)
    assert different(decoded, original) == 0
    _, selected, restored = reader.evaluate(tokens)
    assert selected.tolist() == [0] and different(restored, expected) == 0
    corrupted = Planes(model, reader.prefix + reader.front, reader.tail)
    corrupted.front = corrupted.front[:-1]
    with pytest.raises(ValueError, match='front'):
        corrupted.decode()
    if bits < 32:
        reader.tail = bytes(len(reader.tail))
        with pytest.raises(ValueError, match='checksum'):
            reader.restore(reader.decode())


@torch.inference_mode()
def test_host_readers_keep_original_requests_and_compare_with_the_same_load_image():
    model, destination = frozen_model(), frozen_model()
    assert compressed(model)[1] == (PRIOR / 'live16_direct.bin').read_bytes()
    destination.layers[0].self_attn.in_proj_weight.fill_(torch.nan)
    tokens = torch.from_numpy(natural_inputs()['compilation'][60933].copy()).repeat(257, 1)
    for plan in HOST_PLANS:
        engine = prepare(plan, model, destination)
        result, selected, batches = engine.request(tokens)
        assert (result == 43).all() and len(engine.request(tokens[:0])[0]) == 0
        if plan != 'original':
            assert selected == 257 and batches == 2


def test_position_scan_matches_reciprocal_record_for_both_original_lobes():
    field = basis(1, receiver=CENTER + [1e-5, -1e-5])
    expected = repeated(field, .01, PHASES)[0][0, :, :, :2]
    sampled = readings(1, True, (.01,))
    np.testing.assert_allclose(sampled[1:][:, :, [0, -1]], expected, atol=1e-9, rtol=1e-10)
    values = received(sampled, True)
    for count in (3, 9):
        result = projections(values, count)
        assert result.shape == (5, len(POINTS) + 2, count)
        direct = sample(values[:, :, [0, -1]], [('A', ticks) for ticks in WINDOWS.reshape(count, -1)])[0]
        np.testing.assert_allclose(result[:, 0], direct, atol=1e-12)
        averaged = result.reshape(5, len(POINTS) + 2, 3, -1).mean(axis=-1)
        np.testing.assert_allclose(averaged, projections(values, 3), atol=1e-12)


def test_separate_challenge_preserves_both_timing_and_phase_ablation_cases():
    np.testing.assert_allclose(POINTS[[9, 18]], [[.012, .012], [.018, .024]])
    conditions, results, samples = location_challenge(1)
    assert len(conditions) == 1 and .001 <= conditions[0]['mass'] <= .05
    assert samples['records'].shape == (1, 2, 5, 144) and samples['empty'].shape == (1, 144)
    np.testing.assert_array_equal(samples['ticks'], WINDOWS.ravel())
    assert len({(row['site'], row['cycles'], row['delay_us'], row['method']) for row in results}) == 32
    for row in results:
        answers = np.fromstring(row['answers'], dtype=int, sep=' ')
        assert row['correct'] == int((answers == [4, 0, 1, 2, 3]).sum())
        assert row['certified'] == sum(map(int, row['passed'].split())) <= row['correct']


def test_causal_filter_matches_augmented_modal_ode_and_unbroken_tone():
    field = basis(1, sources=orbit(POINTS[9]), receiver=CENTER + [1e-5, -1e-5])
    phases = PHASES[:48]
    direct, filtered = one_site(field, .01, phases, factors=multipliers)
    spatial = readings(1, True, (.01,))[1:, :48, 9]
    np.testing.assert_allclose(direct[0], spatial, atol=1e-9)
    numerator, denominator = signal.butter(4, 4., analog=True)
    transfer = numerator[0] / np.polyval(denominator, 1j)
    limit = STATES.index(('periodic', 4))
    np.testing.assert_allclose(filtered[limit], transfer * direct[limit], atol=1e-10)
    state_matrix, drive, output, _ = signal.tf2ss(numerator, denominator)
    point = field.contacts[2]
    ratio = field.frequencies / 3000.
    inverse = np.linalg.inv(np.eye(len(point)) + .01 * np.outer(point, point))

    def derivative(time, state):
        position, velocity = np.split(state[:-4], 2)
        force = field.center * np.cos(time) - ratio ** 2 * position - ratio / 300 * velocity
        receiver = state_matrix @ state[-4:] + drive[:, 0] * (field.sources[0] @ position)
        return np.r_[velocity, inverse @ force, receiver]

    result = solve_ivp(derivative, (0., WINDOW), np.zeros(2 * len(point) + 4), t_eval=phases,
                       method='DOP853', rtol=1e-10, atol=1e-12)
    assert result.success
    np.testing.assert_allclose(filtered[0, 2].real, (output @ result.y[-4:])[0], atol=1e-8, rtol=1e-8)


def test_archive_requires_complete_panel_counts_and_a_fresh_location(tmp_path):
    with pytest.raises(ValueError, match='incomplete geometry'):
        reconcile({'geometry': []})
    with pytest.raises(SystemExit, match='2'):
        main(['--output', str(tmp_path)])
    assert not list(tmp_path.iterdir())