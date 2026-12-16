import numpy as np
import pytest

from analysis.cassette_frame_sampling import PHASES
from analysis.cassette_innovation import SENSORS
from analysis.cassette_innovation_window import before_after
from analysis.cassette_presignal import EARLY, times
from analysis.cassette_presignal_clock import LAYOUTS
from analysis.cassette_presignal_direct import direct
from analysis.cassette_synchrony import PRIOR, directions, estimate, rate_weights, replay, timing, weights
from analysis.cassette_synchrony_challenge import consistency, controls, fixtures, relative, sample_times, select, sweep
from analysis.cassette_synchrony_cost import bill, costs
from analysis.cassette_synchrony_loss import audit, hybrids
from analysis.cassette_synchrony_study import EXPECTED, fractions, main, reconcile
from analysis.cassette_synchrony_reader import decoder, early_read, models, replay_readers, scalar_null, signals, switch
from analysis.cassette_synchrony_turn import assemble, sampling, signs, sweep as turns, templates
from analysis.cassette_synchrony_validation import challenge, grids, matched, totals, validate
from analysis.cassette_execution_report import rows as stored
from simulations.cassette_frame_null import FREQUENCY, basis
from simulations.cassette_frame_plate import orbit
from simulations.cassette_presignal import coast
from simulations.cassette_synchrony import boundary, contact, empty_step, installed, patch, receivers


def test_precontact_differential_time_has_unit_response_and_ignores_common_motion():
    ticks = LAYOUTS['span12']
    assert set(ticks).issubset(EARLY) and times(ticks).max() + 1e-6 < .0045
    field = basis(sources=SENSORS)
    installed = np.tile(coast(field, times(ticks)).real, (2, 1))
    taps = weights(ticks)
    live = np.stack([coast(field, times(ticks) + offset).real for offset in (-1e-7, 1e-7)])
    assert estimate(installed, live, taps) == pytest.approx(.2, abs=1e-11)
    assert estimate(installed, live[::-1], taps) == pytest.approx(-.2, abs=1e-11)
    assert estimate(installed, live + np.arange(len(ticks)), taps) == pytest.approx(.2, abs=1e-11)
    assert estimate(installed, installed * [[1.1], [.9]], taps) == pytest.approx(0., abs=1e-11)
    with pytest.raises(ValueError, match='matched pair'):
        estimate(installed, live[:, :-1], taps)


def test_both_prefixes_continue_into_the_frozen_empty_observations():
    pair, delays, checks = replay(2)
    assert pair.early.shape == (2, 2, 2, 200)
    assert pair.observed.shape == (2, 2, 2, 5, 144)
    assert len(checks) == 4 and max(row['peak'] for row in checks) < 1e-7
    rows = list(timing(pair._replace(observed=None, calibration=None), delays))
    assert len(rows) == 5 * 2 * 4 * 3
    assert all(row['clipped'] == 0 for row in rows)


def test_signed_reader_preserves_r300_and_forecasts_without_any_late_label():
    pair, delays, _ = replay(2)
    banks = models()
    entries = list(replay_readers(pair, delays, banks))
    assert len(entries) == 2 * 4 * 4 * 8
    assert all(row.keys() == entries[0].keys() for row in entries)
    frozen = stored(PRIOR / 'interleave.csv', fixture=0, clock='second')
    baseline = [row for row in entries if row['fixture'] == 0 and row['clock'] == 'second' and row['method'] == 'bridge']
    assert [row['answers'] for row in baseline] == [row['answers'] for row in frozen]
    assert [row['passed'] for row in baseline] == [row['passed'] for row in frozen]
    changed = pair._replace(observed=pair.observed[..., ::-1, :])
    reversed_rows = list(replay_readers(changed, delays * 0., banks))
    for original, revised in zip(entries, reversed_rows):
        if original['method'] != 'oracle':
            assert original['estimate_us'] == revised['estimate_us']
        assert (original['early_gain'] > 0) == (original['samples'] > 72)


def test_time_repair_cancels_a_pure_differential_shift_before_calibration():
    pair, _, _ = replay(1)
    for offset, model in models().items():
        calibration, _ = signals(pair.calibration[0], offset)
        mapping, _, delta, _, _ = decoder(model, calibration, 'span12')
        disturbance = np.r_[-model.slope, model.slope] / 2
        np.testing.assert_allclose(mapping @ disturbance + delta, 0., atol=1e-13)
        reject, _ = model.maps['late_null']
        np.testing.assert_allclose(reject @ disturbance, 0., atol=1e-13)


def test_real_null_leaves_quadrature_and_common_channel_untouched():
    model = models([2])[2]
    values = np.r_[2. + 1j, (4. + 3j) * model.slope]
    cleaned = scalar_null(values, model.slope)
    np.testing.assert_allclose(cleaned, np.r_[values[0], 3j * model.slope], atol=1e-13)
    np.testing.assert_allclose(scalar_null(cleaned, model.slope), cleaned, atol=1e-13)
    assert np.linalg.norm(cleaned) <= np.linalg.norm(values)


def test_a_new_clock_offset_after_the_prefix_is_not_knowable_early():
    pair, delays, _ = replay(2)
    entries = list(switch(pair, delays, models([2])))
    assert len(entries) == 2 * 4 * 6
    for index in range(2):
        subset = {(row['change'], row['method']): row for row in entries if row['fixture'] == index}
        assert subset['stable', 'span12']['estimate_us'] == subset['removed', 'span12']['estimate_us']
        for method in ('bridge', 'stacked', 'scalar', 'late_null'):
            assert subset['stable', method]['answers'] == subset['onset', method]['answers']
            assert subset['onset', method]['samples'] == 72


def test_affine_fit_recovers_time_and_rate_and_pays_two_independent_noise_balls():
    model = models([0])[0]
    for name in ('affine12', 'affine48'):
        ticks = LAYOUTS[name.replace('affine', 'span')]
        design = np.column_stack(directions(ticks))
        taps = rate_weights(ticks)
        np.testing.assert_allclose(taps @ design, np.eye(3)[1:], atol=1e-11)
        baseline = np.zeros((2, len(EARLY)))
        live = baseline.copy()
        live[1, ticks - EARLY[0]] = design @ [.002, -.7, .12]
        values, clips = early_read(baseline, live, name, taps, 0)
        np.testing.assert_allclose(values, [-.7, .12], atol=1e-12)
        assert clips == 0
        calibration = np.stack((model.blank, model.blank))
        _, _, delta, _, gain = decoder(model, calibration, name)
        _, _, right = np.linalg.svd(np.vstack((delta.real, delta.imag)) @ taps)
        assert 2 * np.sqrt(24.) * np.linalg.norm(delta @ (taps @ right[0])) == pytest.approx(gain)
    with pytest.raises(ValueError, match='rate'):
        rate_weights(EARLY[:2])


def test_fresh_asymmetry_panel_has_shared_positions_but_distinct_clocks_and_controls():
    metadata, checks, shots = fixtures(count=1)
    assert len(checks) == 3 and len(shots) == 3
    initial = shots[0.]
    assert initial.early.shape == (1, 2, 4, 200)
    assert initial.observed.shape == (1, 2, 4, 5, 144)
    assert initial.first().observed.shape == (1, 2, 2, 5, 144)
    assert not np.allclose(shots[.001].calibration, initial.calibration)
    continuous = select(initial, 'drifting')
    changed = select(initial, 'swapped')
    np.testing.assert_array_equal(continuous.observed, changed.observed)
    assert not np.array_equal(continuous.early, changed.early)
    np.testing.assert_array_equal(relative(metadata, 'common_rate'), [[0., 0.]])
    clocks = np.array([[metadata[0]['left_us'], metadata[0]['left_ppm']],
                       [metadata[0]['right_us'], metadata[0]['right_ppm']]])
    actual = np.diff(sample_times(EARLY, clocks), axis=0)[0] * 1e6
    offset, rate = relative(metadata, 'drifting')[0]
    np.testing.assert_allclose(actual, offset + (times(EARLY) * 1000 - 2.5) * rate, atol=1e-10)
    paired = list(sweep(metadata, shots, models([0, 2])))
    single = list(controls(shots))
    assert len(paired) == 3 * 5 * 2 * 8 and len(single) == 3 * 2 * 6
    assert all(row['cases'] == 5 for row in paired + single)
    assert {row['samples'] for row in paired + single} == {36, 72, 84, 96, 168}
    sparse = list(turns(shots))
    assert len(sparse) == 3 * 3 * (4 + 5 * 3)
    assert {row['samples'] for row in sparse} == {18, 36, 60}
    signed = list(signs(shots))
    assert len(signed) == 3 * 4 * (4 + 5)
    assert {row['samples'] for row in signed} == {9, 18, 42}
    for row in signed:
        if row['method'] == 'scalar':
            match, = [item for item in signed if item['method'] == 'late_null' and item['dose'] == row['dose']
                      and item['rule'] == row['rule']]
            assert row['answers'] == match['answers']


def test_fresh_direct_controls_retain_individual_margins_and_batch_answers():
    _, _, shots = fixtures(count=2, doses=(0.,))
    with np.load(PRIOR / 'model.npz', allow_pickle=False) as model:
        raw = model['nominal'], model['derivatives']
        grouped = list(direct(shots[0.].first(), raw, model['secant'], (12,), (4,), (('time_joint', 9),)))
    single = list(controls(shots))
    for row in grouped:
        clock = 'drifting' if row['delay_us'] else 'fixed'
        records = [entry for entry in single if entry['clock'] == clock and
                   entry['method'] == row['placement'] + '_time_joint']
        assert len(records) == 2 and records[0]['lower'] != records[1]['lower']
        assert min(entry['lower'] for entry in records) == pytest.approx(row['lower'])
        assert ' '.join(entry['answers'] for entry in records) == row['answers']


def test_quarter_period_pairs_keep_both_quadratures_and_bound_noise():
    from analysis.cassette_presignal import POST

    samples = np.cos(times(POST) * 2 * np.pi * FREQUENCY + .47)
    energies = {}
    for placement, rule, schedule, _, model, gain in templates():
        energies[placement, rule] = gain
        np.testing.assert_allclose(schedule.measure(samples)[0], np.exp(.47j), atol=1e-12)
        transform, _ = schedule.measure(np.eye(144))
        real = np.column_stack((transform.real, transform.imag))
        np.testing.assert_allclose(real.T @ real, np.eye(18), atol=1e-12)
        if model is not None:
            _, _, _, cost, _ = decoder(model, np.stack([model.blank] * 2), 'bridge')
            assert cost == pytest.approx(np.sqrt(48.))
    for placement in (0, 1):
        assert energies[placement, 'quiet'] <= energies[placement, 'fixed'] <= energies[placement, 'steep']
    with pytest.raises(ValueError, match='slots'):
        sampling(np.full(9, 12))


def test_real_polarity_is_measured_without_a_quadrature_sample():
    for placement, _, schedule, individual, model, _ in assemble(True):
        source = np.arange(144.)
        mask = np.ones(144, dtype=bool)
        mask[schedule.first] = False
        source[mask] = np.nan
        measured, _ = schedule.measure(source)
        np.testing.assert_array_equal(measured, schedule.first)
        assert np.isrealobj(individual['nominal_control']) and len(measured) == 9
        if not placement:
            mapping, bank, _, gain, _ = decoder(model, np.stack([model.blank] * 2), 'late_null')
            assert np.allclose(mapping.imag, 0.) and np.allclose(bank.imag, 0.)
            assert gain == pytest.approx(np.sqrt(48.))


def test_jitter_is_shared_by_the_five_outcomes_and_does_not_retime_the_bank():
    metadata, jitter, shot = challenge(1)
    assert len(metadata) == 1 and shot.observed.shape == (1, 2, 6, 5, 144)
    early, late = grids(np.zeros((4, 2)), jitter[0])
    for section in (early, late):
        np.testing.assert_allclose(section[4:] - section[:2], 5 * (section[2:4] - section[:2]), atol=1e-16)
    separate = matched(shot, 'drifting')
    common = matched(shot, 'shared')
    np.testing.assert_array_equal(separate.observed[:, 0], common.observed[:, 0])
    assert not np.array_equal(separate.observed[:, 1], common.observed[:, 1])
    np.testing.assert_array_equal(matched(shot, 'jitter250').observed[:, 0], shot.first().observed[:, 2, 0])
    records = list(validate(shot))
    assert len(records) == 7 * (4 * 5 + 3 * 4)
    assert len(list(totals(records, ('points', 'rule', 'method', 'clock')))) == len(records)
    with pytest.raises(ValueError, match='repeated'):
        list(totals([records[0], records[0]], ('method',)))
    evidence = list(audit(shot))
    assert len(evidence) == 12 and all(0 <= row['removed'] <= row['total'] + 1e-12 for row in evidence)
    assert len(list(fractions(evidence))) == 12
    variants = list(hybrids(shot))
    assert len(variants) == 32
    for row in variants:
        original, = [entry for entry in records if entry['points'] == 1 and entry['rule'] == row['rule']
                     and entry['clock'] == row['clock'] and entry['method'] == 'late_null']
        assert row['false'] == original['false'] and row['missed'] == original['missed']
        assert row['samples'] == (18 if row['method'] == 'bridge' else 42)
    validation = list(totals(records, ('points', 'sites', 'rule', 'method', 'clock', 'slots')))
    diagnostic = list(totals(variants, ('rule', 'method', 'clock')))
    budgets = list(costs([], [], iter(validation), iter(diagnostic)))
    assert len(budgets) == 7 * 9 + 8
    for row in budgets:
        assert row['samples'] == row['installation'] == row['late'] + row['early']
        assert row['bare_bytes'] == sum(row[key + '_bytes'] for key in (
            'kernel', 'template', 'map', 'correction', 'installed', 'slots', 'tap', 'location'))
        assert row['cached_bytes'] >= row['bare_bytes']
        assert row['served'] == (0 if row['method'].startswith('after_') else row['complete'])
    with pytest.raises(ValueError, match='true clock'):
        bill('R307', dict(method='known_rate'), 2, 4, [0] * 9)


def test_synchrony_archive_checks_plan_identity_and_refuses_an_existing_target(tmp_path):
    empty, = fractions([dict(rule='fixed', kind='jitter', total=0., removed=0.)])
    assert empty['fraction'] is None and empty['fixtures'] == 1
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    files = {name: [] for name in EXPECTED}
    with pytest.raises(ValueError, match='incomplete continuity'):
        reconcile(files)
    files['continuity'] = [dict(channel=0, fixture=0)] * EXPECTED['continuity']
    with pytest.raises(ValueError, match='duplicate condition'):
        reconcile(files)


def test_installed_basis_preserves_the_inertia_and_the_drive_to_pickup_transfer():
    field = receivers(basis(1, sources=SENSORS), basis(1, sources=orbit(SENSORS[1])))
    profile = patch(1, [.009, .056])
    altered, transform = installed(field, profile, .001)
    identity = np.eye(len(profile))
    mass = identity + .001 * np.outer(profile, profile)
    stiffness = np.diag((field.frequencies / FREQUENCY) ** 2)
    diagonal = (altered.frequencies / FREQUENCY) ** 2
    np.testing.assert_allclose(transform.T @ mass @ transform, identity, atol=1e-11)
    np.testing.assert_allclose(transform.T @ stiffness @ transform, np.diag(diagonal), atol=1e-10)
    direct = field.sources @ np.linalg.solve(stiffness - .87 ** 2 * mass, field.center)
    reconstructed = altered.sources @ (altered.center / (diagonal - .87 ** 2))
    np.testing.assert_allclose(reconstructed, direct, atol=1e-9)
    assert abs(direct[0] - direct[1]) > 1e-6
    assert installed(field, profile, 0.)[0] is field
    with pytest.raises(ValueError, match='dose'):
        installed(field, profile, -.001)


def test_direct_two_receiver_solver_matches_the_prior_mirrored_solver_at_both_clocks():
    left = basis(1, sources=SENSORS)
    right = basis(1, sources=orbit(SENSORS[1] + [.00003, -.00005]))
    field = receivers(left, right)
    quality = np.linspace(280., 315., len(field.frequencies))
    ppm = np.linspace(30., -35., len(quality))
    settings = dict(mass=.013, quality=quality, ppm=ppm, lead=125., gain=1.001 - .003j)
    phases = np.r_[PHASES, PHASES + 2 * np.pi * FREQUENCY * 1e-6]
    start = boundary(field, settings['lead'], quality, ppm * 1e-6)
    expected = [before_after(pickup, settings) for pickup in (left, right)]
    for site in range(4):
        passive, active = contact(field, site, .013, .4, phases, quality, ppm * 1e-6, start)
        for index, signals in enumerate(expected):
            blank, moving, post = np.moveaxis(signals[:, :, site + 1], 1, 0)
            np.testing.assert_allclose((passive[index] * settings['gain']).real, (.6 * blank + .4 * moving).ravel(),
                                       atol=1e-7, rtol=0.)
            np.testing.assert_allclose((active[index] * settings['gain']).real, post.ravel(), atol=1e-7, rtol=0.)


def test_no_new_contact_carries_the_filter_on_a_broken_mirror():
    original = receivers(basis(1, sources=SENSORS), basis(1, sources=orbit(SENSORS[1])))
    field, _ = installed(original, patch(1, [.009, .056]), .001)
    start = boundary(field, 213., 309., -13e-6)
    passive, active = contact(field, 2, 0., 0., PHASES, 309., -13e-6, start)
    step = empty_step(field, 309., -13e-6)
    np.testing.assert_allclose(active, step.pulse(PHASES, 0.), atol=1e-7, rtol=0.)
    np.testing.assert_allclose(passive, step.pulse(PHASES, -5.), atol=1e-7, rtol=0.)


def test_full_order_paired_sampler_recovers_unperturbed_r299_records():
    checks = list(consistency())
    assert len(checks) == 7 and max(row['peak'] for row in checks) < 1e-7