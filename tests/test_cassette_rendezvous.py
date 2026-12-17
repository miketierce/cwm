import numpy as np
import pytest
from scipy import signal
from scipy.integrate import quad, solve_ivp
from scipy.optimize import linprog

from analysis.cassette_flight_history import ERROR, adc, reconstruct
from analysis.cassette_flight_taps import taps
from analysis.cassette_flight_tolerance import TARGET
from analysis.cassette_flight_two import POSITIONS
from analysis.cassette_rendezvous import compile_reader, nominal, solve
from analysis.cassette_rendezvous_bin import LIMIT, extreme, realize, reflected_cases, strip
from analysis.cassette_rendezvous_challenge import challenge, controls, draw, observations, physical, summary
from analysis.cassette_rendezvous_cost import budget, missing
from analysis.cassette_rendezvous_design import FAMILIES, basis_waves, choose, design, polarities, reference, verify
from analysis.cassette_rendezvous_end import exact, geometry as end_geometry, single_optimum
from analysis.cassette_rendezvous_error import GROUPS, counterfactuals, decomposition
from analysis.cassette_rendezvous_image import compile_pin, pinned
from analysis.cassette_rendezvous_load import survey
from analysis.cassette_rendezvous_phase import PHASES, grid, scan, select, time_test
from analysis.cassette_rendezvous_pilot import PATTERNS, TRAINING, calibrated, gains
from analysis.cassette_rendezvous_return import hardware, refine as refine_pin, validate as validate_pin
from analysis.cassette_rendezvous_shape import shapes
from analysis.cassette_rendezvous_study import EXPECTED, main, reconcile
from analysis.cassette_rendezvous_validation import LEVELS, refine, totals, validate
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import COMMON, DIFFERENCE, FAR, NEAR, geometry, pair
from simulations.cassette_rendezvous_causal import trace
from simulations.cassette_rendezvous_filament import (
    DISTANCES, Filament, Pinned, Ports, arrivals, green, half_line, mobility, transfer, transit,
)
from simulations.cassette_rendezvous_shape import (
    CAP, SHAPES, coefficients, effort, response, shaped_pair, waveform,
)


def test_lag_alignment_cancels_common_values_and_keeps_signed_changes():
    assert (NEAR, FAR) == (23, 75)
    np.testing.assert_allclose(pair(25, 75), taps(), atol=1e-12)
    labels = np.arange(4)
    np.testing.assert_array_equal(DIFFERENCE @ INDICES, np.full(4, 6.5))
    np.testing.assert_array_equal(COMMON @ INDICES, labels - 6.5)
    rows = list(geometry())
    assert len(rows) == 6
    for row, matrix in rows:
        assert matrix.shape == (29, 76)
        cancelled, retained = ('common', 'opposite') if row['sign'] == -1 else ('opposite', 'common')
        if row['lag'] == pytest.approx(13.):
            assert row[cancelled] < 1e-11 and row[retained + '_min'] > .01
        else:
            assert row[cancelled] > .01


def test_linear_target_certificate_matches_previous_coordinate_problem():
    matrix = np.vstack(taps()) / 1.1
    result = solve(matrix, TARGET)
    prior = reconstruct(matrix, POSITIONS)
    np.testing.assert_allclose(result.upper, prior.upper, atol=1e-8)
    np.testing.assert_allclose(result.lower, prior.lower, atol=1e-8)
    with pytest.raises(ValueError, match='observation'):
        solve(matrix[:, :-1])


def test_a_change_is_observable_when_the_eight_inputs_are_not():
    channels = pair()
    reader, fit = compile_reader(channels, 'difference', 29)
    matrix = reader.measure(channels)
    assert fit.upper.max() < .05
    assert solve(matrix, COMMON).lower.min() > .99
    assert solve(matrix, TARGET).lower.min() > .99
    examples = np.random.default_rng(329).uniform(-1., 1., (256, len(INDICES)))
    recovered = adc(examples @ matrix.T) @ reader.inverse.T
    assert (abs(recovered - examples @ DIFFERENCE.T) <= fit.upper + 1e-10).all()
    records = [row for row, _, _ in nominal()]
    assert len(records) == 3 * 3 * 11 + 3
    assert all(not (row['passed'] and row['impossible']) for row in records)


def test_compensated_launch_returns_the_causal_filter_to_rest():
    drive = coefficients('reset')
    target = coefficients('narrow')
    fractions = np.linspace(0., 2., 81)
    expected = waveform(target, fractions) * (drive[0] / target[0]).real
    actual = response([0.], 'reset', wake=0., samples=fractions * SLOT)[:, 0]
    np.testing.assert_allclose(actual, expected, atol=1e-11)
    system, force, pickup, _ = signal.tf2ss(*signal.butter(4, 2 * np.pi * SLOT * LOWPASS, analog=True))

    def derivative(time, state):
        return system @ state + force[:, 0] * waveform(drive, time)

    result = solve_ivp(derivative, (0., 1.), np.zeros(4), t_eval=fractions[:41], method='DOP853',
                       rtol=1e-11, atol=1e-13)
    assert result.success
    np.testing.assert_allclose(result.y[:, -1], 0., atol=1e-10)
    np.testing.assert_allclose(pickup[0] @ result.y, expected[:41], atol=1e-10)
    for name in SHAPES:
        record = effort(name)
        assert record['peak'] <= 1. + 1e-12 and record['mean_square'] <= CAP + 1e-12


def test_ordinary_launch_reproduces_the_original_before_shaping():
    np.testing.assert_allclose(shaped_pair(23, 'ordinary'), pair(), atol=1e-11)
    entries = list(shapes())
    assert len(entries) == 18
    for row, _, reader in entries:
        assert row['upper'] >= row['lower'] - 1e-8
        if row['method'] == 'scalar':
            np.testing.assert_allclose(reader.inverse, np.eye(4) * reader.inverse[0, 0])


def test_same_phase_freedom_keeps_ordinary_baseline_and_cold_start():
    entries = list(scan())
    assert len(entries) == 3 * 128 and grid(PHASES).min() > 1e-6
    for row, _, _ in shapes():
        if row['near'] == 22 and row['method'] == 'scalar':
            phase = 2.5 if row['shape'] == 'reset' else 3.5
            found, = [entry for entry in entries if entry['phase'] == phase and entry['shape'] == row['shape']]
            assert found['scalar'] == pytest.approx(row['upper'], abs=1e-10)
    assert select(entries, 'reset', 'scalar') == pytest.approx(2.)
    trials = list(time_test(entries))
    assert len(trials) == 45
    for row in trials:
        if not row['shift_us']:
            found, = [entry for entry in entries if entry['shape'] == row['shape'] and entry['phase'] == row['phase']]
            assert row['upper'] == pytest.approx(found[row['method']], abs=1e-10)


def test_filament_green_matches_real_axis_integration_and_the_string_limit():
    line = Filament(25., damping=30.)
    rate = 2100.
    for distance in (0., DISTANCES[0], DISTANCES[1]):
        def integrand(wave):
            denominator = rate * (rate + 2 * line.damping) + (line.speed * wave) ** 2 + (line.beta * wave ** 2) ** 2
            return 2 * line.speed * rate / (np.pi * denominator)

        options = dict(weight='cos', wvar=distance) if distance else {}
        direct = quad(integrand, 0., np.inf, epsabs=1e-11, epsrel=1e-11, limit=500, **options)[0]
        assert green(line, rate, distance) == pytest.approx(direct, abs=1e-9)
    rates = 1200. + 2j * np.pi * np.arange(-30000., 31000., 3000.)
    np.testing.assert_allclose(transfer(Filament(), rates), np.exp(-np.outer(DISTANCES, rates) / line.speed), atol=1e-12)
    assert len(list(transit())) == 28


def test_first_tap_load_changes_the_downstream_wave_and_both_balance():
    line = Filament(10., damping=35., mass_us=(2., 3.), drag=(.05, .13))
    rates = 500. + 2j * np.pi * np.linspace(0, 100000., 64)
    values = transfer(line, rates)
    np.testing.assert_allclose(transfer(line, rates.conj()), values.conj(), atol=1e-11)
    free = transfer(line._replace(mass_us=(0., 0.), drag=(0., 0.)), rates)
    assert abs(values[1] - transfer(line._replace(mass_us=(0., 3.)), rates)[1]).max() > .01
    for index, distance in enumerate(DISTANCES):
        response = free[index].copy()
        for source, position in enumerate(DISTANCES):
            load = line.mass_us[source] * 1e-6 * rates + line.drag[source]
            response -= green(line, rates, position - distance) * values[source] * load
        np.testing.assert_allclose(response, values[index], atol=1e-12)
    with pytest.raises(ValueError, match='pickup'):
        transfer(line._replace(drag=(-.05, 0.)), rates)


def test_causal_inversion_matches_direct_cold_filter_for_irregular_times():
    seconds = np.r_[0., np.arange(1, 30) * 20.81e-6]
    starts = INDICES * SLOT + .17e-6
    for shape in ('ordinary', 'reset'):
        computed = trace(Filament(), shape)
        measured = computed.sample(seconds, starts=starts)
        for index, position in enumerate(DISTANCES):
            actual = response(starts + position / Filament().speed, shape, wake=WAKE, samples=seconds)
            np.testing.assert_allclose(measured[index], actual, atol=1e-6, rtol=0.)
        np.testing.assert_allclose(measured[:, 0], 0., atol=1e-10)
        with pytest.raises(ValueError, match='causal'):
            computed.sample(np.array([-1.]))


def test_filter_before_wake_would_supply_unearned_information():
    computed = trace(Filament(), 'ordinary')
    assert abs(computed.sample() - computed.sample(cold=False)).max() > .1
    early = computed.sample(np.array([.1e-6]), starts=np.array([WAKE + 1e-6]))
    np.testing.assert_array_equal(early, 0.)


def test_load_survey_reproduces_the_ideal_design_before_adding_loads():
    phases = list(scan())
    settings = list(survey(phases, (0., 10.), ('free', 'both')))
    assert len(settings) == 48
    for row in settings:
        assert not row['passed'] or not row['overload'] and not row['failed_example']
        if row['diameter_um'] == 0. and row['load'] == 'free' and row['plan'] in ('ideal', 'fit'):
            selected, = [case for case in phases if case['shape'] == row['shape'] and case['phase'] == row['phase']]
            key = 'scalar' if row['plan'] == 'ideal' else 'four'
            assert row['upper'] == pytest.approx(selected[key], abs=1e-6)
        if row['plan'].startswith('pair'):
            assert row['streams'] == 2 and row['reads'] in (16, 58)


def test_three_port_reciprocity_preserves_the_loads_and_differential_sign():
    rates = 600. + 2j * np.pi * np.linspace(0., 120000., 65)
    line = Filament(10., damping=30., mass_us=(1., 2.), drag=(.02, .04))
    both = mobility(Ports(line), rates)
    assert abs(both - mobility(Ports(line, opposed=False), rates)).max() > .001
    near, far = DISTANCES
    positions = np.array([0., -near, far])
    for index, rate in enumerate(rates):
        free = np.array([[green(line, rate, abs(first - second)) for first in positions] for second in positions])
        load = np.diag([1., 1., 2.]) * (rate * 1e-6 + .02)
        actual = both[index]
        np.testing.assert_allclose(actual, free @ (np.eye(3) - load @ actual), atol=1e-11)
        assert np.linalg.eigvalsh(actual.real).min() > -1e-10
        for drive in ([0., .5, -.5], [0., .5, .5], [0., 1., 0.], [0., -.5, .5]):
            assert (actual @ drive)[0] == pytest.approx(np.array(drive) @ actual[:, 0], abs=1e-11)
    reference = Filament(10., damping=30.)
    ideal = transfer(reference, rates) / (1. + green(reference, rates, 0.) * (.02 + rates * 1e-6))
    np.testing.assert_allclose(arrivals(Ports(reference), rates), ideal, atol=1e-11)
    np.testing.assert_allclose(arrivals(Ports(line, 0., 0., False), rates), transfer(line, rates), atol=1e-11)


def test_bounded_harmonics_and_path_programs_reproduce_the_fit():
    slots = np.linspace(0., 1., 65)
    envelope = np.sin(np.pi * slots) ** 2
    for index, pulse in enumerate(basis_waves()):
        phase = 2 * np.pi * ((index + 1) // 2) * slots
        modulation = np.cos(phase) if index in (0, 1, 3) else np.sin(phase)
        np.testing.assert_allclose(waveform(pulse, slots), envelope * modulation, atol=1e-13)
    ports = reference()
    candidates = list(design(ports, phases=np.array([2., 3.5, 4.])))
    assert len(candidates) == 3 * len(FAMILIES)
    programs = choose(candidates)
    for row in verify(ports, programs):
        name = row['family']
        selected, = [item for item, _ in candidates if item['phase'] == row['phase'] and item['family'] == name]
        assert row['upper'] == pytest.approx(selected['upper'], abs=1e-7)
        assert np.linalg.norm(programs[name].weights, ord=np.inf) <= 1 + 1e-7
        if FAMILIES[name][1]:
            np.testing.assert_allclose(*programs[name].weights)
    for phase in (2., 3.5, 4.):
        errors = {row['family']: row['upper'] for row, _ in candidates if row['phase'] == phase}
        assert errors['two36'] <= min(errors.values()) + 1e-6
    signs = list(polarities(programs['ordinary']))
    assert len(signs) == 8
    for reads in (4, 29):
        direct, reverse = [entry for entry in signs if entry['reads'] == reads and
                           entry['launch'] in ('difference', 'reverse')]
        assert direct['upper'] == pytest.approx(reverse['upper'], abs=1e-8)


def test_combined_challenge_does_not_renormalize_the_force_or_retime_the_reader():
    errors = draw(np.random.default_rng(337))
    empty = type(errors)(*(np.zeros_like(item) for item in errors))
    line, positions, ratio = physical(empty)
    assert line == reference() and ratio == pytest.approx(1.)
    np.testing.assert_array_equal(positions, DISTANCES)
    _, _, ratio = physical(empty._replace(diameter=.01))
    assert ratio == pytest.approx(1 / 1.01 ** 2)
    programs = choose(design(line, np.array([3.5, 4.])))
    baseline = controls()
    nominal_results = {row['family']: row for row in verify(line, programs)}
    for name, reader, channels, _ in observations(programs, baseline, empty):
        if name in programs:
            result = reader.inverse @ reader.measure(channels)
            assert np.linalg.norm(result - DIFFERENCE, ord=np.inf) <= nominal_results[name]['upper'] + 1e-8
        if name == 'ring':
            np.testing.assert_allclose(reader.inverse @ reader.measure(channels), DIFFERENCE, atol=1e-11)
    metadata, records, raw = challenge(programs, baseline, 2)
    assert len(metadata) == 2 and len(records) == 16 and len(list(summary(records))) == 8
    assert all(row['equal'] <= row['upper'] + 1e-10 for row in records)
    assert raw['two36_matrix'].shape == (2, 4, 76)
    assert raw['pair_full_matrix'].shape == (2, 58, 76)
    with pytest.raises(ValueError, match='repeated'):
        list(summary(records + records))
    pieces = list(decomposition(programs, raw))
    assert len(pieces) == 10 and sorted(sum(GROUPS.values(), ())) == sorted(errors._fields)
    for item, (_, _, capture, failure) in pieces:
        row, = [record for record in records if record['plan'] == item['plan'] and record['fixture'] == item['fixture']]
        assert item['total'] == pytest.approx(row['upper']) and item['corner'] == pytest.approx(row['corner'])
        assert capture.shape == failure.shape == (4, 4)
    altered = list(counterfactuals(programs['two36'], [0], raw))
    assert len(altered) == 7
    assert next(item['upper'] for item in altered if item['removed'] == 'nominal') == pytest.approx(
        nominal_results['two36']['upper'], abs=1e-8)


def test_signed_pilot_is_independent_of_the_query_and_bounds_reachable_noise():
    from itertools import product

    np.testing.assert_array_equal(TRAINING @ DIFFERENCE.T, PATTERNS)
    matrix = .63 * DIFFERENCE + .001 * np.roll(DIFFERENCE, 1, axis=0)
    inverse = np.eye(4) / .6
    factors, samples = gains(inverse, matrix, 1)
    assert samples.shape == (1, 4)
    perturbations = np.array(list(product((-1e-4, 1e-4), repeat=4)))
    possible = 1. / ((adc(TRAINING[:1] @ matrix.T + perturbations) @ inverse.T).mean(axis=1))
    np.testing.assert_allclose(factors[::2], [possible.min(), possible.max()], atol=1e-12)
    full, _ = gains(inverse, matrix, 4)
    assert full[1] == pytest.approx(.6 / .63, abs=.001)
    result, _, answer = calibrated(inverse, matrix, matrix, 4, TRAINING[2], np.zeros(4))
    assert result['served'] and abs(answer - PATTERNS[2]).max() <= result['upper']
    with pytest.raises(ValueError, match='pilot'):
        gains(inverse, matrix, 2)


def test_fresh_calibration_is_shared_across_both_live_drift_levels():
    programs = choose(design(reference(), np.array([3.5625, 4.125])))
    records, raw = validate(programs, controls(), 1)
    assert len(records) == len(LEVELS) * 8 * 3 and len(list(totals(records))) == 48
    assert raw['two36_install'].shape == (1, 4, 76)
    assert raw['two36_pilot1'].shape == (1, 1, 4)
    assert raw['pair_full_pilot4'].shape == (1, 4, 58)
    assert not np.allclose(raw['two36_1_matrix'], raw['two36_3_matrix'])
    for row, history in missing(raw['two36_1_matrix'][0]):
        assert row['residual'] < 1e-10 and row['change'] == pytest.approx(1.)
        assert abs(DIFFERENCE @ history).max() == pytest.approx(1.)
    for row in records:
        assert row['calibration'] == row['pilots'] * row['reads']
        assert not row['served'] or row['correct'] and not row['failed'] and not row['overload']
        if row['plan'] == 'electrical':
            paired, = [item for item in records if item['plan'] == 'balance' and item['level'] == row['level']
                       and item['pilots'] == row['pilots']]
            assert paired['upper'] == pytest.approx(row['upper'], abs=1e-9)
    assert all(row['same'] for row in refine(programs, records))
    with pytest.raises(ValueError, match='duplicate'):
        list(totals(records + records))


def test_scalar_bin_vertices_match_full_history_linear_programs():
    matrix = .43 * DIFFERENCE + np.random.default_rng(341).normal(0., .0004, DIFFERENCE.shape)
    upper, _ = extreme(matrix, 2.3)
    lower, (index, code, pair_values) = extreme(matrix, 2.3, inset=1e-9)
    history, noise = realize(matrix[index], index, code, pair_values)
    assert upper == pytest.approx(lower, abs=1e-6)
    assert adc(np.array([matrix[index] @ history + noise]))[0] == code / LIMIT
    codes = np.arange(code - 1, code + 2)
    values = strip(matrix[index], index, codes, 0.)[0]
    for actual, word in zip(values, codes):
        fitted = linprog(DIFFERENCE[index], A_ub=np.stack([matrix[index], -matrix[index]]),
                         b_ub=[word / LIMIT + ERROR, -word / LIMIT + ERROR], bounds=(-1., 1.), method='highs')
        if fitted.success:
            assert actual == pytest.approx(fitted.fun, abs=1e-7)
        else:
            assert np.isinf(actual)
    with pytest.raises(ValueError, match='clip'):
        extreme(matrix * 10, 1.)


def test_image_force_reproduces_a_single_pin_with_mirrored_passive_loads():
    ports = pinned(10., 5.)
    line = ports.line
    near, far = DISTANCES
    physical_positions = np.array([(far - near) / 2, (far + near) / 2])
    points = np.r_[physical_positions, -physical_positions]
    for frequency in (0., 3000., 12000., 36000.):
        rate = 500. + 2j * np.pi * frequency
        free = np.array([[green(line, rate, abs(first - second)) for first in points] for second in points])
        load = np.tile(np.array(line.mass_us) * 1e-6 * rate + line.drag, 2)
        applied = np.array([0., 1., 0., -1.])
        response = np.linalg.solve(np.eye(4) + free * load, free @ applied)
        np.testing.assert_allclose(response[:2], half_line(ports, rate)[:, 1], atol=1e-10)
        np.testing.assert_allclose(response[2:], -response[:2], atol=1e-10)
        at_pin = np.array([green(line, rate, abs(point)) for point in points]) @ (applied - load * response)
        assert abs(at_pin) < 1e-11
    ideal = trace(Pinned(Filament()), 'ordinary').sample()
    original = pair(22, 74)
    np.testing.assert_allclose(ideal[0], original[0] - original[1], atol=1e-7)
    np.testing.assert_array_equal(ideal[1], 0.)
    trials, programs = compile_pin(np.array([2., 4., 4.125]))
    assert len(trials) == 6 and set(programs) == {'ordinary', 'shared'}


def test_compliant_string_reduces_to_the_impedance_reflection_law():
    rates = 600. + 2j * np.pi * np.linspace(0., 120000., 257)
    ports = Pinned(Filament(), 2., .1)
    ratio = 1. / (rates * 2e-6) + .1
    reflection = (1 - ratio) / (1 + ratio)
    direct = np.exp(-DISTANCES[0] * rates / ports.line.speed)
    image = np.exp(-DISTANCES[1] * rates / ports.line.speed)
    np.testing.assert_allclose(half_line(ports, rates)[:, 0, 1], direct + reflection * image, atol=1e-12)
    with pytest.raises(ValueError, match='termination'):
        half_line(ports._replace(end_drag=-.2), rates)


def test_bending_end_has_zero_moment_and_balanced_shear():
    ports, distances = end_geometry(2., .1, 2)
    medium = ports.line
    speed, beta = medium.speed, medium.beta
    source = distances.sum() / 2
    for rate in (730. + 1j * 3000., 3200. + 1j * 82000.):
        roots = np.roots([beta ** 2, 0., -speed ** 2, 0., rate * (rate + 2 * medium.damping)])
        roots = roots[roots.real > 0]
        slow, fast = roots[np.argsort(abs(roots))]
        delta = fast ** 2 - slow ** 2
        rates = np.array([slow, fast])
        launched = speed * rate / (beta ** 2 * delta) * np.array([1. / slow, -1. / fast])
        amplitudes = launched * np.exp(-rates * source)
        impedance = 1 / (rate * 2e-6) + .1
        boundary = lambda powers: (beta ** 2 * powers ** 3 - speed ** 2 * powers) / (speed * rate) + impedance
        system = np.vstack((rates ** 2, boundary(-rates)))
        reflected = np.linalg.solve(system, -np.array([amplitudes @ rates ** 2, amplitudes @ boundary(rates)]))
        position = np.diff(distances)[0] / 2
        expected = launched @ np.exp(-rates * (source - position)) + reflected @ np.exp(-rates * position)
        free = ports._replace(line=medium._replace(mass_us=(0., 0.), drag=(0., 0.)))
        assert half_line(free, rate, distances)[0, 1] == pytest.approx(expected, abs=1e-9)


def test_bending_scalar_search_matches_the_linear_program_for_both_polarities():
    line, distances = end_geometry(2., .1, 2)
    measured = trace(line, 'ordinary', distances).sample(grid(4.125))[0] / 2
    matrices = np.stack([measured, -measured, .1 * measured, DIFFERENCE])
    _, errors = single_optimum(matrices)
    for matrix, error in zip(matrices, errors):
        assert exact(matrix)[2] == pytest.approx(error, abs=1e-7)


def test_single_source_stays_at_one_site_with_support_stiffness_fixed_in_si():
    from analysis.cassette_rendezvous_end import adjusted

    errors = draw(np.random.default_rng(344))
    original, distances, _ = hardware(errors, 1, .2, .1)
    changed, shifted, _ = hardware(errors._replace(diameter=.03, speed_ppm=300.), 1, .2, .1)
    np.testing.assert_array_equal(distances, shifted)
    assert original.compliance_us / original.line.impedance == pytest.approx(changed.compliance_us / changed.line.impedance)
    assert original.end_drag * original.line.impedance == pytest.approx(changed.end_drag * changed.line.impedance)
    _, pin_programs = adjusted(dict(compliance_us=0., drag=0., move=2))
    programs = choose(design(reference(), np.array([3.5625, 4.125])))
    entries, raw = validate_pin(programs, pin_programs, controls(), count=1)
    assert len(entries) == 20 and len(list(totals(entries))) == 20
    assert raw['pin_shape_1_matrix'].shape == (1, 4, 76)
    assert raw['pin_reference_8_matrix'].shape == (1, 29, 76)
    assert not np.allclose(raw['pin_shape_1_matrix'], raw['pin_shape_8_matrix'])
    assert all(row['same'] for row in refine_pin(pin_programs, entries))
    bills = list(budget('R344', totals(entries), programs, pin_programs, controls()))
    assert len(bills) == 20
    for row in bills:
        assert row['late'] <= row['full_bins'] and row['slack_us'] > 0.
        if row['plan'] == 'ring':
            assert row['cold_service'] == 0 and row['continuous_sps'] == 12000
        if row['plan'] == 'pin_shape':
            assert row['pickups'] == row['launch_sites'] == 1 and row['late'] == 4
        if row['plan'] == 'electrical':
            assert row['combiner'] == 1 and row['streams'] == 1 and row['pickups'] == 2
    for row, witness in reflected_cases(pin_programs['shared'], entries, raw):
        assert row['upper'] <= row['prior'] + 1e-8
        assert len(witness['history']) == 76 and row['lower'] == pytest.approx(row['upper'], abs=1e-6)


def test_archive_does_not_replace_evidence_or_accept_duplicate_plans(tmp_path):
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    tables = {name: [] for name in EXPECTED}
    with pytest.raises(ValueError, match='incomplete geometry'):
        reconcile(tables)
    tables['geometry'] = [dict(near=23, far=75, sign=-1)] * 6
    with pytest.raises(ValueError, match='duplicate geometry'):
        reconcile(tables)