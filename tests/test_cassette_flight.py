import numpy as np
import pytest
from scipy import signal, special
from scipy.integrate import quad, solve_ivp

from analysis.cassette_flight import NOISE, TOLERANCE, ambiguity, apertures, limits, metrics
from analysis.cassette_flight_challenge import challenge, draw, inputs, summary
from analysis.cassette_flight_history import ERROR, adc, block, reconstruct, recover
from analysis.cassette_flight_plate import finite
from analysis.cassette_flight_study import EXPECTED, main, reconcile
from analysis.cassette_flight_taps import budget, compare, rates, readers, ring, taps
from analysis.cassette_flight_tolerance import KEPT, PLANS, check, compile_reader, fixed, perturbed, sweep as tolerances
from analysis.cassette_flight_two import POSITIONS, STRENGTHS, TARGETS, score, sweep
from simulations.cassette_fixed_rom import REFERENCE_Q
from simulations.cassette_flight import (
    BETA, END, FREQUENCIES, LOBE, OMEGA, PATHS, RATE, READS, WAKE, dispersion, late_matrix, plate, read, scales,
)
from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_flight_controls import LENGTH, SPEED, alternatives, line, lobes, resonators
from simulations.cassette_flight_guide import INDICES, RETURNS, combine, paths
from simulations.cassette_flight_open import direct_matrix, green
from simulations.cassette_frame_plate import ALL, SIDE, frequencies
from simulations.cassette_frame_transient import LOWPASS


def test_flight_law_matches_the_actual_plate_modes_and_packet_slope():
    wave, phase, group = dispersion(frequencies(ALL))
    expected = np.linalg.norm(np.pi * np.asarray(ALL) / SIDE, axis=1)
    np.testing.assert_allclose(wave, expected, rtol=1e-12)
    step = wave * 1e-5
    numerical = BETA * ((wave + step) ** 2 - (wave - step) ** 2) / (2 * step)
    np.testing.assert_allclose(group, numerical, rtol=1e-10)
    np.testing.assert_allclose(group, 2 * phase)
    with pytest.raises(ValueError, match='positive'):
        dispersion(0.)


def test_flight_uses_real_chords_and_does_not_sell_a_single_band_delay():
    records = list(scales())
    assert len(records) == len(PATHS) * len(FREQUENCIES) == 20
    assert PATHS['chord'] == pytest.approx(.072)
    assert PATHS['mirror'] == pytest.approx(.018)
    for path in PATHS:
        group = [row for row in records if row['path'] == path]
        assert np.all(np.diff([row['delay_us'] for row in group]) < 0.)
        assert all(0. < row['amplitude'] < 1. for row in group)


def test_cold_receiver_matches_independent_forced_motion_and_filter():
    field = plate(72, 1)
    frequencies = field.frequencies / FREQUENCY
    coefficients = np.array([.8, -.25, .44, -1.])
    count = len(frequencies)
    system, drive, pickup, _ = signal.tf2ss(*signal.butter(4, LOWPASS / FREQUENCY, analog=True))

    def solve(duration, state, amplitude, live=False, ticks=None):
        def derivative(phase, values):
            position, speed = values[:count], values[count:2 * count]
            force = amplitude * np.sin(np.pi * phase / LOBE) ** 2
            acceleration = field.center * force - frequencies ** 2 * position - frequencies / REFERENCE_Q * speed
            output = field.sources[0] @ position if live else 0.
            return np.r_[speed, acceleration, system @ values[-4:] + drive[:, 0] * output]

        return solve_ivp(derivative, (0., duration), state, t_eval=ticks, method='DOP853',
                         rtol=2e-10, atol=2e-12).y

    state = np.zeros(2 * count + 4)
    for amplitude in coefficients:
        state = solve(LOBE, state, amplitude)[:, -1]
    start = solve((WAKE - END) * OMEGA, state, 0.)[:, -1]
    assert not start[-4:].any()
    seconds = np.r_[0., (np.arange(READS) + .5) / RATE]
    output = solve(OMEGA * seconds[-1], start, 0., True, OMEGA * seconds)
    for filtered, expected in ((True, pickup[0] @ output[-4:]), (False, field.sources[0] @ output[:count])):
        actual = read(late_matrix(field, filtered=filtered), seconds) @ coefficients
        np.testing.assert_allclose(actual, expected, atol=1e-8, rtol=0.)
    assert abs(WAKE + READS / RATE - .001) < 1e-15
    with pytest.raises(ValueError, match='four inputs'):
        late_matrix(field, END - 1e-6)


def test_late_error_budget_covers_all_four_coefficients_and_any_sample_signs():
    assert len(list(apertures())) == 9
    matrix = read(late_matrix(plate(72)))
    result = metrics(matrix)
    inverse = np.linalg.pinv(matrix)
    worst = np.argmax(abs(inverse).sum(axis=1))
    disturbance = NOISE * np.sign(inverse[worst])
    assert abs(inverse @ disturbance).max() == pytest.approx(result['gain'] * NOISE)
    assert metrics(np.zeros_like(matrix))['passed'] == 0


def test_open_plate_against_direct_wavenumber_integration_and_lossless_limit():
    quality = 12.
    damping = .5 / quality
    oscillation = np.sqrt(1. - damping ** 2)
    seconds = .0005
    for radius in (0., .006, .036, .072):
        def integrand(argument):
            bessel = special.j0(radius * np.sqrt(argument / (BETA * seconds)))
            return bessel * np.exp(-damping * argument) * np.sin(oscillation * argument) / argument

        integral, error = quad(integrand, 0., 1000., epsabs=1e-12, epsrel=1e-12, limit=500)
        assert error < 1e-11
        direct = integral / (4 * np.pi * BETA * oscillation)
        assert green(radius, seconds, quality=quality) == pytest.approx(direct, abs=1e-10)
        limit = (np.pi / 2 - special.sici(radius ** 2 / (4 * BETA * seconds))[0]) / (4 * np.pi * BETA)
        assert green(radius, seconds, quality=1e10) == pytest.approx(limit, abs=1e-9)
    np.testing.assert_array_equal(green(.01, [-1., 0.]), 0.)


def test_open_point_retains_area_only_but_separated_histories_are_distinct():
    local = direct_matrix(0, order=32)
    assert np.linalg.matrix_rank(local) == 1
    np.testing.assert_allclose(local @ [1., -1., -1., 1.], 0., atol=1e-12)
    distant = direct_matrix(72, order=128)
    np.testing.assert_allclose(distant, direct_matrix(72, order=192), atol=1e-7, rtol=0.)
    assert np.linalg.matrix_rank(distant) == 4


def test_witness_is_a_feasible_pair_of_indistinguishable_events():
    np.testing.assert_allclose(np.diag(ambiguity(np.eye(4))), NOISE, atol=1e-10)
    records = list(limits(dict(identical=np.ones((8, 4)), exact=np.eye(4))))
    assert len(records) == 4
    assert all(record['impossible'] == (record['design'] == 'identical') for record in records)
    assert all(record['passed'] == (record['design'] == 'exact') for record in records)
    source = direct_matrix(72, BETA * 16., order=64)
    witness = ambiguity(source)
    fine = direct_matrix(72, BETA * 16., order=96)
    assert abs(fine @ witness.T).max() <= NOISE * (1 + 1e-8)
    assert np.diag(witness).max() > TOLERANCE


def test_transit_is_a_window_not_an_unqualified_speed_advantage():
    controls = {name: (matrix, info) for name, matrix, info in alternatives()}
    assert len(controls) == 12
    assert controls['line_1'][1]['whole'] == 1
    assert controls['line_0.5'][1]['whole'] == 0
    assert controls['line_2'][1]['whole'] == 0
    np.testing.assert_array_equal(controls['wire'][0], 0.)
    np.testing.assert_array_equal(controls['line_0.5'][0], 0.)
    np.testing.assert_allclose(controls['long_wire'][0], controls['line_1'][0], atol=1e-11)
    assert np.linalg.matrix_rank(controls['line_1'][0]) == 4
    assert np.linalg.matrix_rank(controls['line_4'][0]) < 4
    assert np.linalg.matrix_rank(controls['modes1_q10'][0]) == 2
    assert np.linalg.matrix_rank(controls['modes2_q10'][0]) == 4
    np.testing.assert_allclose(controls['ring4'][0], np.eye(4) * np.sin(3 * np.pi / 8) ** 2)


def test_electrical_modes_and_transport_match_continuous_driven_odes():
    frequencies = np.array([1500., 4500.]) / FREQUENCY
    system, drive, pickup, _ = signal.tf2ss(*signal.butter(4, LOWPASS / FREQUENCY, analog=True))
    coefficients = np.array([.2, -.3, .75, .5])
    transit = LENGTH / SPEED

    def derivative(phase, state):
        seconds = phase / OMEGA
        forcing = lobes(seconds) @ coefficients
        acceleration = frequencies ** 2 * (forcing - state[:2]) - frequencies * state[2:4] / 10.
        outputs = np.array([state[:2].mean(), lobes(seconds - transit) @ coefficients])
        change = system @ state[4:].reshape(4, 2) + drive * outputs * (seconds >= WAKE)
        return np.r_[state[2:4], acceleration, change.ravel()]

    times = WAKE + (np.arange(READS) + .5) / RATE
    result = solve_ivp(derivative, (0., times[-1] * OMEGA), np.zeros(12), t_eval=times * OMEGA,
                       max_step=.025, method='DOP853', atol=1e-12, rtol=1e-10)
    assert result.success
    for index, matrix in enumerate((resonators(), line(transit))):
        np.testing.assert_allclose(matrix @ coefficients, pickup[0] @ result.y[4 + index::2], atol=1e-7, rtol=0.)


def test_noise_and_rounding_duality_when_predecessors_can_hide_an_event():
    matrix = np.column_stack((np.eye(4), np.eye(4))) / 2.1
    result = recover(matrix)
    assert result.lower.min() > .99
    assert np.allclose(result.lower, result.upper)
    plain = recover(np.eye(4) / 2.)
    np.testing.assert_allclose(plain.upper, 2 * ERROR)
    np.testing.assert_allclose(plain.inverse, 2 * np.eye(4))
    with pytest.raises(ValueError, match='overload'):
        adc(np.array([1.]))
    with pytest.raises(ValueError, match='columns'):
        recover(np.zeros((4, 3)))


def test_history_uses_the_same_cold_wake_for_the_earlier_lobes():
    for name in ('plate6', 'plate72', 'modes10', 'line', 'ring4'):
        matrix = np.column_stack((block(name, 0), block(name, 1)))
        measured = matrix / (1.05 * np.linalg.norm(matrix, ord=np.inf))
        result = recover(measured)
        examples = np.random.default_rng(318).uniform(-1., 1., (300, 8))
        observed = adc(examples @ measured.T)
        assert np.all(abs(observed @ result.inverse.T - examples[:, :4]) <= result.upper + 1e-10)
    assert abs(block('line', 1)).max() > 0.
    np.testing.assert_array_equal(block('line', 2), 0.)
    assert abs(block('plate72', 2)).max() > 0.


def test_velocity_is_a_pre_filter_observable_not_a_switching_impulse():
    delta = 2e-9
    for name, measurement in (('plate72', lambda wake: read(late_matrix(plate(72), wake))),
                              ('modes10', lambda wake: resonators(wake=wake)),
                              ('open72', lambda wake: direct_matrix(72, wake=wake))):
        centered = (measurement(WAKE + delta) - measurement(WAKE - delta)) / (2 * delta * OMEGA)
        np.testing.assert_allclose(block(name, 0, True), centered, atol=1e-7, rtol=1e-7)
    np.testing.assert_allclose(block('open72', 0, True), direct_matrix(72, velocity=True, order=192), atol=1e-7)
    with pytest.raises(ValueError, match='velocity'):
        block('wire', 0, True)


def test_all_retarded_routes_use_the_same_filter_wake_and_history():
    for ticks in (18, 24, 25, 32):
        routes = paths(ticks)
        np.testing.assert_allclose(combine(routes, 0.)[:, :4], line(ticks / RATE), atol=1e-11)
        for reflection, matrix in enumerate(routes):
            delay = (2 * reflection + 1) * ticks / RATE
            for first in (-64, -12, -4, 0, 4, 8):
                section = np.flatnonzero(INDICES == first)[0]
                expected = line(delay, wake=WAKE - first * 4 / RATE)
                np.testing.assert_allclose(matrix[:, section:section + 4], expected, atol=1e-11)
        assert ((2 * len(routes) + 1) * ticks - 64 * 4) / RATE >= .001 - 1e-12
    with pytest.raises(ValueError, match='stable'):
        combine(paths(), 1.)


def test_commensurate_echo_is_a_real_collision_with_older_slots():
    for ticks, roundtrip, slot in ((24, 1, -12), (25, 2, -25)):
        routes = paths(ticks)
        first = np.flatnonzero(INDICES == slot)[0]
        np.testing.assert_allclose(routes[0, :, :4], routes[roundtrip, :, first:first + 4], atol=1e-11)
    assert np.linalg.matrix_rank(np.column_stack((routes[0, :, :4], routes[1, :, 56:60]))) > 4


def test_dual_ages_include_all_unknowns_and_agree_with_the_last_four_alone():
    np.testing.assert_array_equal(INDICES[POSITIONS], TARGETS)
    matrix = combine(paths(), .2)
    record, result = score(matrix)
    assert result.inverse.shape == (8, READS) and result.witnesses.shape == (8, 76)
    normalized = matrix / record['span']
    np.testing.assert_allclose(recover(normalized).upper, result.upper[:4], atol=1e-10)
    examples = np.random.default_rng(321).uniform(-1., 1., (1000, len(INDICES)))
    samples = adc(examples @ normalized.T)
    assert np.all(abs(samples @ result.inverse.T - examples[:, POSITIONS]) <= result.upper + 1e-10)
    assert score(combine(paths(), 0.))[1].lower[4:].min() > .99
    assert result.lower.min() >= .2 ** 2 - 1e-7
    with pytest.raises(ValueError, match='indices'):
        reconstruct(matrix, [0, 0])
    rows = [row for row, _, _ in sweep()]
    assert len(rows) == 6 * len(STRENGTHS)
    assert len([row for row in rows if row['echo'] in RETURNS]) == 30


def test_perturbations_use_a_fixed_reader_and_count_real_corner_errors():
    entries = list(tolerances())
    assert len(entries) == 3 * (1 + 4 * 7 + 5 + 4 + 6 + 6)
    for row in entries:
        assert not (row['served'] and (row['late'] or row['overload'] or row['failed_example']))
        if row['kind'] == 'nominal':
            assert row['upper'] == pytest.approx(score(combine(paths(), row['echo']))[0]['upper'])
    expected = (perturbed(transit_us=-2.) + perturbed(transit_us=2.)) / 2
    np.testing.assert_allclose(perturbed(width_us=2.), expected, atol=1e-11)
    assert check(np.ones((30, 76)), np.zeros((8, 30)))['overload'] == 1


def test_two_taps_are_two_distinct_ages_with_no_hidden_readout():
    pair = taps()
    np.testing.assert_allclose(pair, paths()[:2, :KEPT], atol=1e-11)
    plans = readers()
    assert len(list(compare(plans))) == 16
    assert len(plans['peaks'].indices) == 8 and len(plans['compact'].indices) == 16
    assert len(plans['separate'].indices) == 2 * KEPT
    assert plans['ring'].measure(ring()).shape == (8, 76)
    np.testing.assert_allclose(plans['ring'].measure(ring())[:, POSITIONS], np.eye(8) / 1.05)
    for name in ('peaks', 'compact', 'sum', 'separate'):
        reader = plans[name]
        assert reader.measure(pair).shape == (len(reader.indices), 76)
        assert np.linalg.norm(reader.measure(pair), ord=np.inf) <= 1. / 1.05 + 1e-12


def test_zero_combined_errors_reproduce_the_original_observations():
    values = draw(np.random.default_rng(1))
    empty = type(values)(*(np.zeros_like(entry) for entry in values))
    data = inputs(empty)
    np.testing.assert_allclose(data['taps'], taps(), atol=1e-10)
    np.testing.assert_allclose(data['stray'], taps(), atol=1e-10)
    np.testing.assert_allclose(data['ring'], ring(), atol=1e-10)
    np.testing.assert_allclose(data['echo'][0], combine(paths(), .1)[:KEPT], atol=1e-10)


def test_unseen_histories_compare_the_same_lobes_at_both_ages():
    plans = readers()
    settings, records, raw = challenge(plans, 2)
    assert len(settings) == 2 and len(records) == 24 and len(list(summary(records))) == 12
    for row in records:
        key = row['plan'] + '_' + row['path']
        index = row['fixture']
        estimate = raw[key + '_answer'][index]
        np.testing.assert_allclose(plans[row['plan']].inverse @ raw[key + '_capture'][index], estimate)
        assert abs(estimate - raw['history'][index, POSITIONS]).max() == pytest.approx(row['realized'])
        assert not row['served'] or row['correct'] and row['deadline_us'] <= 1000. and not row['overload']
    with pytest.raises(ValueError, match='repeated'):
        list(summary(records + records))
    bills = list(budget(plans, summary(records)))
    loads = list(rates(bills))
    assert len(bills) == 12 and len(loads) == 60
    for row in bills:
        assert row['cue_to_data_us'] <= (1e-3 - END) * 1e6
        assert row['late'] <= row['full']
        if row['plan'] == 'compact':
            assert row['slots'] == pytest.approx(18.75)
            assert row['late'] == 16 and row['crossover_hz'] == 750.
        if row['plan'] == 'ring':
            assert row['always_sps'] == 12000 and row['ring_bytes'] == 26
    assert all(row['gated_sps'] == 12000 for row in loads if row['plan'] == 'ring')


def test_bounded_control_preserves_the_absolute_ages_of_both_target_groups():
    for velocity in (True, False):
        matrix = finite(72, 2, velocity)
        assert matrix.shape == (KEPT, 68)
        for lag in (0, 1, 3, 4, 16):
            indices = np.flatnonzero(np.isin(INDICES, np.arange(4) - 4 * lag))
            np.testing.assert_allclose(matrix[:, indices], block('plate72', lag, velocity)[:KEPT], atol=1e-12)
        result = reconstruct(matrix / (1.05 * np.linalg.norm(matrix, ord=np.inf)), POSITIONS)
        assert np.max(abs(result.upper - result.lower)) < 1e-6


def test_flight_archive_refuses_overwrites_and_incomplete_or_duplicate_plans(tmp_path):
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    files = {name: [] for name in EXPECTED}
    with pytest.raises(ValueError, match='incomplete scales'):
        reconcile(files)
    files['scales'] = [dict(path='edge', hz=3000)] * EXPECTED['scales']
    with pytest.raises(ValueError, match='duplicate scales'):
        reconcile(files)


def test_fixed_guide_reconstruction_does_not_use_the_last_sample_or_query_settings():
    span, readers = compile_reader(.1)
    assert tuple(readers) == PLANS and KEPT == 29
    nominal = combine(paths(), .1)[:KEPT] / span
    original = reconstruct(nominal, POSITIONS)
    np.testing.assert_allclose(readers['nominal'], original.inverse)
    for inverse in readers.values():
        assert inverse.shape == (8, 29)
        assert check(nominal, inverse)['upper'] >= original.lower.max() - 1e-7
    records = list(fixed({.1: (span, readers)}))
    assert len(records) == 150
    assert all(not (row['passed'] and row['failed_example']) for row in records)