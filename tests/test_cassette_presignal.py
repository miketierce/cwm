import numpy as np
import pytest

from analysis.cassette_innovation_contact import fixture
from analysis.cassette_presignal import EARLY, POST, PREFIX, prefix, previous, times
from analysis.cassette_presignal_aperture import banks, nominal_samples, sweep as apertures
from analysis.cassette_presignal_challenge import cohort, comparison, shifted, specimen
from analysis.cassette_presignal_clock import LAYOUTS, clock_columns, clock_operators, reject_clock, sweep
from analysis.cassette_presignal_cost import budget, costs
from analysis.cassette_presignal_direct import direct, time_secant
from analysis.cassette_presignal_forecast import archived_bank, cycles, operators, real_gain, score
from analysis.cassette_presignal_interleave import identity, sweep as interleaves
from analysis.cassette_presignal_mirror import PAIRS, REFLECTED, compare, pair_model, second, signed_location
from analysis.cassette_presignal_retry import trial
from analysis.cassette_presignal_study import EXPECTED, main, reconcile
from analysis.cassette_presignal_validation import controls, fixtures, readings, window_summary
from analysis.cassette_innovation_window import before_after
from simulations.cassette_frame_null import basis
from simulations.cassette_frame_plate import orbit
from analysis.cassette_presignal_veto import calibration, residual, summary, veto
from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_innovation import histories
from simulations.cassette_presignal import coast, components


def test_one_cycle_coasts_through_the_guard_without_using_a_future_contact():
    assert len(PREFIX) == 48 and times(PREFIX)[-1] < .0045 < .00475
    assert len(POST) == 144 and times(POST)[0] > .005
    seconds = times(np.r_[EARLY, POST])
    phases = 2 * np.pi * FREQUENCY * seconds
    field = fixture(1, 0.)
    _, step = histories(field, 0., phases, 270., 50e-6)
    expected = step.pulse(phases, 0.)[0]
    np.testing.assert_allclose(coast(field, seconds, 270., 50.), expected, rtol=0., atol=1e-8)
    np.testing.assert_array_equal(coast(fixture(1, 3.), seconds), coast(field, seconds))
    with pytest.raises(ValueError, match='after'):
        coast(field, np.array([0.]))


def test_empty_prefix_extends_the_actual_predecessor_trajectories():
    data, records = previous()
    assert data.current.shape == (48, 3, 200)
    assert data.before.shape == (48, 200)
    assert data.query.shape == (48, 3, 5, 144)
    assert len(records) == 144
    assert max(max(row['baseline'], row['unchanged']) for row in records) < 1e-7
    decisions = list(veto(data))
    assert len(decisions) == 288
    for row in summary(decisions):
        assert row['accepted'] * 5 + row['refused'] == 240
    withheld = data._replace(query=None, calibration=None)
    assert decisions == list(veto(withheld))


def test_veto_is_a_contractive_projection_and_cannot_read_later_ticks():
    generator = np.random.default_rng(36)
    installed = generator.normal(size=len(PREFIX))
    for _, axes, threshold in calibration():
        assert threshold > 0
        assert residual(installed, axes, installed * 2.) < 1e-12
        noise = generator.normal(size=len(PREFIX))
        assert residual(installed, axes, installed + noise) <= np.linalg.norm(noise)
    with pytest.raises(ValueError, match='outside'):
        prefix(np.zeros(len(EARLY)), np.array([216]))


def test_each_empty_mode_includes_the_receiver_and_the_same_drive_release():
    field = fixture(1, 0.)
    seconds = times(np.r_[PREFIX, POST])
    nominal = components(field, seconds)
    np.testing.assert_allclose(nominal.sum(axis=1), coast(field, seconds), atol=1e-11)
    for index in (0, 17, 48):
        changes = np.zeros(len(field.frequencies))
        changes[index] = 1.
        actual = coast(field, seconds, ppm=changes) - coast(field, seconds)
        expected = components(field, seconds, ppm=1.)[:, index] - nominal[:, index]
        np.testing.assert_allclose(actual, expected, atol=1e-11)


def test_forecast_uses_only_the_prefix_and_pays_the_induced_noise():
    data, _ = previous()
    bank = archived_bank()
    predictors = operators()
    assert predictors['physical'].shape == (9, 48)
    assert cycles(data.query[0, 0]).shape == (5, 9)
    records = list(score(data, bank, predictors))
    assert len(records) == 48 * 3 * 6
    assert all(row['certified'] <= row['correct'] <= 5 for row in records)
    static = [entry for entry in records if entry['method'] == 'static' and entry['condition'] == 2]
    assert [row['fixture'] for row in static if row['false']] == [12, 47]
    assert all(row['early_gain'] == 0 for row in static)
    assert real_gain(np.array([[1., 1j]])) == pytest.approx(1.)


def test_fresh_pairing_has_one_pre_event_record_per_fixture_and_clock():
    fixtures, samples = cohort(count=1)
    assert len(fixtures) == 1 and samples.early.shape == (1, 2, 200)
    assert samples.observed.shape == (1, 2, 2, 5, 144)
    np.testing.assert_array_equal(samples.select(1, 0).query, samples.select(0, 0).query)
    decisions = list(comparison(samples))
    assert len(decisions) == 4 * 7 + 6 * 4
    for row in decisions:
        assert row['cases'] == row['correct'] + row['false'] + row['missed'] + row['wrong'] + row['ties']
        if row['placement'] == 'after':
            assert row['samples'] == row['early_gain'] == 0


def test_clock_estimator_preserves_the_original_plan_without_its_time_column():
    columns = clock_columns()
    assert columns.shape == (344, 677)
    assert reject_clock(columns).encoder.shape == (6, 9)
    predictors = clock_operators(columns, PREFIX)
    np.testing.assert_allclose(predictors['physical'], operators()['physical'], atol=1e-9)
    for ticks in LAYOUTS.values():
        assert (np.diff(ticks) > 0).all() and set(ticks).issubset(EARLY)
    records = list(sweep(cohort(count=1)[1], columns))
    assert len(records) == (1 + 4 * len(LAYOUTS)) * 6
    assert {row['samples'] for row in records} == {0, 6, 12, 16, 24, 48}


def test_x_reflection_reverses_only_the_odd_part_of_the_ideal_bridge():
    from analysis.cassette_innovation import SENSORS

    settings = dict(mass=.001, quality=300., ppm=0., lead=0., gain=1.)
    original = before_after(basis(sources=SENSORS), settings)
    reflected = before_after(basis(sources=orbit(SENSORS[1])), settings)
    np.testing.assert_allclose(original[:, :, REFLECTED[:5]], reflected, rtol=0., atol=1e-7)
    for name, indices in PAIRS.items():
        if name == 'stacked':
            continue
        _, operator, rays = pair_model(archived_bank(), name, indices)
        np.testing.assert_allclose(operator @ operator.conj().T, np.eye(len(operator)), atol=1e-12)
        np.testing.assert_allclose(rays[:, 0], rays[REFLECTED, 0], atol=1e-12)
        np.testing.assert_allclose(rays[:, 1:], -rays[REFLECTED, 1:], atol=1e-12)
        assert np.min(abs(rays[:, 0])) > 0.


def test_second_pickup_uses_its_own_gain_and_only_the_selected_cycles():
    _, samples = cohort(count=1)
    _, other = second(count=1)
    assert not np.allclose(samples.calibration[0, 0], other.calibration[0])
    rows = list(compare(samples, other))
    assert len(rows) == 16
    assert {row['samples'] for row in rows} == {96, 128, 288}
    assert all(row['cases'] == 5 for row in rows)
    assert len(list(compare(samples, other, rules=('joint', 'phase')))) == 24


def test_odd_readout_needs_the_common_phase_and_ignores_shared_gain():
    _, _, bank = pair_model(archived_bank(), 'bridge9', PAIRS['bridge9'])
    observations = bank[:5].copy()
    labels, margins = signed_location(observations * (1.2 - .5j), bank)
    np.testing.assert_array_equal(labels[1:], [0, 1, 2, 3])
    assert (margins[1:] > 0.).all()
    observations[:, 1:] *= -1
    np.testing.assert_array_equal(signed_location(observations, bank)[0][1:], [1, 0, 3, 2])
    observations[:, 0] = 0.
    labels, margins = signed_location(observations, bank)
    assert (labels == -1).all() and (margins[1:] == 0.).all()


def test_phase_margin_matches_the_quadratic_boundary():
    from analysis.cassette_frame_balance import boundary

    _, _, bank = pair_model(archived_bank(), 'bridge4', PAIRS['bridge4'])
    anchor = bank[1:, :1]
    directions = bank[1:, 1:] / np.linalg.norm(bank[1:, 1:], axis=1, keepdims=True) * anchor.conj() / abs(anchor)
    forms = np.zeros((12, bank.shape[1], bank.shape[1]), complex)
    forms[:, 0, 1:] = directions.conj() / 2
    forms[:, 1:, 0] = directions / 2
    for index in range(4):
        alternatives = np.arange(12) % 4 != index
        surfaces = forms[index] - forms[alternatives]
        expected = boundary(bank[index + 1][None, None], surfaces[None])[0].min()
        assert signed_location(bank[:5], bank)[1][index + 1] == pytest.approx(expected, abs=1e-10)


def test_reduced_aperture_uses_matching_nominal_phases_and_noise_gains():
    raw = nominal_samples()
    for bank, placement in zip(banks(raw, 1), ('before', 'after')):
        frozen = archived_bank(placement)
        np.testing.assert_allclose(bank.reference, frozen.reference, atol=1e-10)
        np.testing.assert_allclose(bank.encoder.conj().T @ bank.encoder,
                                   frozen.encoder.conj().T @ frozen.encoder, atol=1e-9)
    for stride in (1, 2, 4):
        projected = cycles(np.eye(144 // stride), stride=stride)
        gain = real_gain(projected.T)
        assert gain == pytest.approx(np.sqrt(stride / 8))
    with pytest.raises(ValueError, match='stride'):
        cycles(np.zeros(18), stride=8)
    rows = list(apertures(cohort(count=1)[1], second(count=1)[1], raw, clock_columns()))
    assert len(rows) == 3 * 6 * 4
    for row in rows:
        extra = {'span12': 12, 'span48': 48}.get(row['method'], 0)
        assert row['samples'] == row['sites'] * 144 // row['stride'] + extra


def test_two_bursts_have_the_actual_history_and_the_gate_cannot_see_the_label():
    from analysis.cassette_innovation import MASSES, SENSORS, episode
    from analysis.cassette_innovation_pulse import simulate
    from analysis.cassette_frame_sampling import WINDOWS

    raw = nominal_samples()
    panel = simulate(basis(sources=SENSORS), MASSES, cycles=1)
    expected = episode(panel, 2, 'early')[0].real[:, WINDOWS.ravel()]
    np.testing.assert_allclose(raw[0].sum(axis=0), expected, atol=1e-11)
    _, samples = cohort(count=1)
    data = samples.select(0, 0)
    arguments = (samples.calibration[:, 1], samples.observed[:, :1, 1], raw, 12, list(calibration()))
    valid = list(trial(data, *arguments))
    scrambled = list(trial(data._replace(query=data.query[:, :, ::-1]), *arguments))
    assert len(valid) == 4
    assert [row['extra'] for row in valid] == [row['extra'] for row in scrambled]
    assert valid[0]['cycles'] == 1 and valid[1]['cycles'] == 2
    assert valid[1]['peak'] == pytest.approx(abs(data.query + arguments[1]).max())


def test_direct_ablations_reproduce_the_same_two_axis_decisions_and_noise_bills():
    samples = cohort(count=1)[1]
    raw = nominal_samples()
    records = list(direct(samples, raw, time_secant()))
    assert len(records) == 3 * 2 * 7 * 4
    assert {row['dimension'] for row in records} == {4, 6, 7, 9}
    paired = list(apertures(samples, second(count=1)[1], raw, clock_columns()))
    for row in records:
        if row['method'] != 'null_split':
            continue
        name = 'static' if row['placement'] == 'before' else 'after'
        match, = [entry for entry in paired if entry['method'] == name and
                  all(row[key] == entry[key] for key in ('stride', 'bits', 'delay_us'))]
        assert row['answers'] == match['answers'] and row['passed'] == match['passed']
        assert row['lower'] == pytest.approx(match['lower'])
        assert row['max_gain'] == pytest.approx(match['gain'])


def test_continuous_clock_and_unseen_fixture_accounting():
    field, _, changed = specimen(np.random.default_rng(36))
    np.testing.assert_allclose(shifted(field, changed, 1.), before_after(field, changed), atol=1e-10)
    with pytest.raises(ValueError, match='clock'):
        shifted(field, changed, -1.1)
    metadata, samples, other = fixtures(count=1)
    assert -1. < metadata[0]['delay_us'] < 1.
    assert not np.array_equal(samples.early[0, 0], samples.early[0, 1])
    raw = nominal_samples()
    trials = list(readings(samples, other, raw, clock_columns()))
    direct_rows = list(controls(samples, raw, time_secant()))
    totals = list(window_summary(trials, direct_rows))
    assert len(trials) == 84 and len(direct_rows) == 72
    assert len(totals) == 156
    assert all(0 <= row['robust'] <= row['windows'] <= 1 for row in totals)
    assert all(row['cases'] == 5 for row in totals)
    bills = list(costs(totals))
    assert len(bills) == 36
    for row in bills:
        assert row['samples'] == row['install_samples'] == row['early'] + row['late']
        assert row['bare_bytes'] == sum(row[field] for field in ('map_bytes', 'template_bytes', 'kernel_bytes',
                                                                  'predictor_bytes', 'installed_bytes'))
        assert row['cached_bytes'] >= row['bare_bytes']
        assert row['read_off'] == (0 if row['method'].startswith('after') else row['arrival_off'])
    with pytest.raises(ValueError, match='bill'):
        budget(dict(totals[0], samples=-1))
    assert len(list(identity(samples, other, raw))) == 10
    phases = list(interleaves(samples, other, raw))
    assert len(phases) == 12
    for row in phases:
        if row['offset'] == 0:
            previous_row, = [entry for entry in trials if entry['clock'] == row['clock'] and entry['bits'] == 12
                             and entry['method'] == 'bridge9' and entry['stride'] == 4]
            assert previous_row['answers'] == row['answers']
            assert previous_row['lower'] == pytest.approx(row['lower'])


def test_carrier_is_the_same_at_all_four_interleave_offsets():
    carrier = np.cos(times(POST) * 2 * np.pi * FREQUENCY + .36)
    for offset in range(4):
        np.testing.assert_allclose(cycles(carrier[offset::4], stride=4, offset=offset), np.exp(.36j), atol=1e-12)
    with pytest.raises(ValueError, match='offset'):
        cycles(carrier, offset=1)


def test_reference_archive_requires_fresh_output_and_unique_complete_tables(tmp_path):
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    empty = {name: [] for name in EXPECTED}
    with pytest.raises(ValueError, match='incomplete continuity'):
        reconcile(empty)
    empty['continuity'] = [dict(fixture=0, condition=0)] * EXPECTED['continuity']
    with pytest.raises(ValueError, match='duplicate plan'):
        reconcile(empty)