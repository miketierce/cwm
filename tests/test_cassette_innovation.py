import numpy as np
import pytest
from scipy import signal
from scipy.integrate import solve_ivp

from analysis.cassette_frame_location import POINTS, SHIFT
from analysis.cassette_frame_band import demodulate
from analysis.cassette_frame_sampling import PHASES, WINDOWS
from analysis.cassette_innovation import (
    LABELS, MASSES, READERS, SENSORS, Panel, episode, features, fields, measure, projection,
)
from analysis.cassette_innovation_challenge import PLANS, TRUTH, challenge
from analysis.cassette_innovation_cone import binary, cone, decompose, split
from analysis.cassette_innovation_contact import fixture
from analysis.cassette_innovation_drift import quantized
from analysis.cassette_innovation_margin import lift
from analysis.cassette_innovation_null import METHODS, complement, directions, reader
from analysis.cassette_innovation_prefix import project_samples, sweep as prefix_sweep
from analysis.cassette_innovation_pulse import readings, references, simulate
from analysis.cassette_innovation_study import check_decisions, main, reconcile
from analysis.cassette_innovation_window import before_after, challenge as window_challenge, setup
from simulations.cassette_frame_null import basis
from simulations.cassette_frame_plate import orbit
from simulations.cassette_frame_transient import CHECKPOINTS, WINDOW, one_site
from simulations.cassette_innovation import (
    State, attach, boundaries, carry, consistency, free_contact, histories, impact_checks, response,
)


def test_attachment_conserves_generalized_momentum_not_velocity():
    field = basis(1, receiver=SHIFT)
    before = boundaries(field)[9]
    for point in field.contacts:
        mass, incoming = .05, .003
        actual, loss = attach(before, point, mass, incoming)
        inertia = np.eye(len(point)) + mass * np.outer(point, point)
        expected = np.linalg.solve(inertia, before.velocity + mass * incoming * point)
        assert np.array_equal(actual.position, before.position)
        np.testing.assert_allclose(actual.velocity, expected, atol=1e-12)
        assert loss > 0 and not np.array_equal(before.velocity, actual.velocity)
        initial = before.velocity @ before.velocity + mass * incoming ** 2
        assert .5 * (initial - actual.velocity @ inertia @ actual.velocity) == pytest.approx(loss)
    with pytest.raises(ValueError, match='mass'):
        attach(State(np.zeros(1), np.ones(1)), np.ones(1), -.1)


def test_unloaded_history_reproduces_the_previous_cold_and_ringing_launches():
    field = basis(1, receiver=SHIFT, sources=orbit(POINTS[9]))
    previous = next(one_site(field, 0., np.array([0.])))[:, 0, 0]
    starts = boundaries(field)
    for index, number in enumerate(CHECKPOINTS):
        state = starts[number]
        readout = field.sources[0] @ (state.position - 1j * state.velocity)
        assert readout == pytest.approx(previous[index], abs=1e-9)
    assert not starts[1].velocity.any() and starts[9].velocity.any()
    records = list(impact_checks(field))
    assert len(records) == 19 * 4 * 3
    assert all(row['jump'] == 0 for row in records if row['case'] != 'still')


def test_unchanged_record_continues_both_mechanical_and_filter_states():
    field = basis(1, receiver=SHIFT, sources=orbit(POINTS[9]))
    records = list(consistency(field, PHASES, quality=270., drift=50e-6))
    assert max(row['empty_peak'] for row in records) < 1e-7
    assert max(row['cold_peak'] for row in records) < 1e-7
    assert records[0]['history_peak'] < 1e-10 and records[0]['reset_peak'] < 1e-7
    assert records[1]['reset_peak'] > 1e-3 and records[1]['impulse_peak'] > 1e-5


def test_reflected_attachment_against_piecewise_plate_and_filter_integration():
    field = basis(1, receiver=SHIFT, sources=orbit(POINTS[9]))
    site = 2
    point = field.contacts[site]
    count = len(point)
    ratio = field.frequencies / 3000.
    lowpass = signal.butter(4, 4., analog=True)
    matrix, source, sensor, _ = signal.tf2ss(*lowpass)
    inertia = np.eye(count) + .01 * np.outer(point, point)
    inverse = np.linalg.inv(inertia)

    def integrate(state, duration, loaded, driving, times=None):
        def derivative(time, current):
            position, velocity = np.split(current[:-4], 2)
            force = -ratio ** 2 * position - ratio / 300 * velocity
            if driving:
                force += field.center * np.cos(time)
            receiver = matrix @ current[-4:] + source[:, 0] * (field.sources[0] @ position)
            return np.r_[velocity, inverse @ force if loaded else force, receiver]

        solution = solve_ivp(derivative, (0., duration), state, method='DOP853', t_eval=times,
                             rtol=1e-10, atol=1e-12)
        assert solution.success
        return solution.y

    first = integrate(np.zeros(2 * count + 4), 4 * WINDOW, False, True)
    prior = integrate(first[:, -1], WINDOW, False, False)[:, -1].copy()
    prior[count:2 * count] = np.linalg.solve(inertia, prior[count:2 * count])
    model = response(field, .01, PHASES)
    for drive in (False, True):
        state = integrate(prior, 4 * WINDOW, True, drive, PHASES)
        output = sensor @ state[-4:] - 1j * sensor @ (matrix @ state[-4:] + source * (field.sources[0] @ state[:count]))
        expected = model.ringing[1, site] + drive * model.cold[site]
        np.testing.assert_allclose(output[0], expected, atol=1e-7, rtol=1e-8)
    passive = integrate(prior, 2.5 * WINDOW, True, False)[:, -1]
    pulse = integrate(passive, 2 * np.pi, True, True)[:, -1]
    stop = 2.5 * WINDOW + 2 * np.pi
    active = PHASES > stop
    state = integrate(pulse, 4 * WINDOW - stop, True, False, PHASES[active] - stop)
    output = sensor @ state[-4:] - 1j * sensor @ (matrix @ state[-4:] + source * (field.sources[0] @ state[:count]))
    _, step = histories(field, .01, PHASES)
    addition = step.pulse(PHASES, 2.5)[site]
    assert not addition[PHASES < 2.5 * WINDOW].any()
    np.testing.assert_allclose(output[0], model.ringing[1, site, active] + addition[active], atol=1e-7, rtol=1e-8)
    lead = .1 * WINDOW
    single = integrate(np.zeros(2 * count + 4), 2 * np.pi, False, True)[:, -1]
    early = integrate(single, 5 * WINDOW - 2 * np.pi - lead, False, False)[:, -1].copy()
    early[count:2 * count] = inverse @ early[count:2 * count]
    state = integrate(early, 4 * WINDOW + lead, True, False, PHASES + lead)
    measured = sensor @ state[-4:] - 1j * sensor @ (matrix @ state[-4:] + source * (field.sources[0] @ state[:count]))
    fixed_clock = free_contact(field, .01, PHASES, [0., 100., 250.])
    np.testing.assert_allclose(measured[0], fixed_clock[1, 0, site], atol=1e-7, rtol=1e-8)


def test_prediction_cancels_the_empty_future_but_keeps_a_nonzero_reference():
    panel = measure(fields(basis(1, sources=SENSORS), MASSES), 1.)
    installed = Panel(*(values[..., :1, :] for values in panel))
    observed = Panel(*(values[None] for values in panel))
    assert panel.ringing.shape == (len(CHECKPOINTS), 13, 9)
    for launch in (2, 9, 'limit'):
        for drive in (0, 1):
            ref, empty, current = (episode(source, launch, drive) for source in (panel, installed, observed))
            for name in READERS:
                values, templates, gain = features(ref, empty, current, name)
                assert gain > 0 and np.isfinite(gain)
                np.testing.assert_allclose(values[0], templates, atol=1e-12)
                if name == 'prediction':
                    np.testing.assert_allclose(templates[0, :-1], 0., atol=1e-12)
                    assert abs(templates[0, -1]) > .001
    with pytest.raises(ValueError, match='prior'):
        projection('prediction', np.ones(9), np.zeros(9))
    with pytest.raises(ValueError, match='rest'):
        episode(panel, 1, 0)


def test_temporal_null_removes_only_the_indicated_empty_plate_changes():
    generator = np.random.default_rng(20261235)
    current = generator.normal(size=(9, 4)) + 1j * generator.normal(size=(9, 4))
    previous = generator.normal(size=(9, 4)) + 1j * generator.normal(size=(9, 4))
    for method in METHODS:
        operator = reader(method, current, previous)
        values = current if method.startswith('dark') else np.vstack((current, previous))
        projected = operator @ values
        count = int(method[-1])
        np.testing.assert_allclose(projected[:, 1:count + 1], 0., atol=1e-12)
        assert np.linalg.norm(projected[:, 0]) > 1e-6
        if method.startswith('predict'):
            np.testing.assert_allclose(projected[:-1, 0], 0., atol=1e-12)
    basis_rows = complement(np.column_stack((current[:, 1], current[:, 1])))
    assert basis_rows.shape == (8, 9)
    np.testing.assert_allclose(basis_rows @ basis_rows.conj().T, np.eye(8), atol=1e-12)


def test_empty_cone_and_residual_location_do_not_use_query_mass_or_phase():
    basis_rows = np.eye(5, dtype=complex)
    reference = np.vstack([basis_rows[-1], *(basis_rows[-1] + mass * basis_rows[:4] for mass in MASSES)])
    signals = 2j * reference[None]
    for light in (True, False):
        result = cone(signals, reference, 1., light=light, labels=LABELS)
        assert result['detected'] == result['certified'] == result['cases'] == 13
        assert result['false'] == result['missed'] == result['ties'] == 0
    _, residual = decompose(signals, reference[0])
    np.testing.assert_array_equal(residual[..., -1], 0.)


def test_presence_ignores_load_identity_and_location_ignores_empty_component():
    basis_rows = np.eye(5, dtype=complex)
    reference = np.vstack([basis_rows[-1], *(basis_rows[-1] + mass * basis_rows[:4] for mass in MASSES)])
    values = np.vstack((reference[0], .4 * reference[0] + .002j * basis_rows[3]))
    decision, margin = binary(reference, LABELS, reference)
    assert np.array_equal(decision, LABELS != 4) and margin.min() > 0
    for mode in ('light', 'all', 'mixed', 'tangent'):
        result = split(reference[None], reference, 1., mode, labels=LABELS, tangent=reference[:5])
        assert result['certified'] == result['binary_clear'] == 13
    tied = split(values[:1, None] * 0., reference, 1., 'light', labels=np.array([4]))
    assert tied['ties'] == 1 and not tied['certified']
    with pytest.raises(ValueError, match='tangent'):
        split(values[None], reference, 1., 'tangent', labels=np.array([4, 3]))


def test_real_input_noise_reaches_all_nine_complex_coordinates_with_the_claimed_norm():
    generator = np.random.default_rng(17)
    changes = generator.normal(size=(2, 9)) + 1j * generator.normal(size=(2, 9))
    traces = lift(changes)
    np.testing.assert_allclose(demodulate(traces, 9), changes, atol=1e-13)
    np.testing.assert_allclose(np.linalg.norm(traces, axis=1), np.sqrt(8.) * np.linalg.norm(changes, axis=1))
    assert not traces[:, np.setdiff1d(np.arange(192), WINDOWS)].any()


def test_challenge_holds_calibration_and_unchanged_state_fixed_for_both_laws():
    nominal = measure(fields(basis(sources=SENSORS), MASSES), 1.)
    fixtures, rows, samples = challenge(nominal, directions(), count=1)
    assert .001 < fixtures[0]['mass'] < .05
    assert len(rows) == 1 + 16 * 2 * len(PLANS)
    assert samples['records'].shape == (1, 16, 144) and samples['calibration'].shape == (1, 4, 144)
    np.testing.assert_allclose(samples['records'][0, 6], samples['records'][0, 11])
    for row in rows:
        answers = np.fromstring(row['answers'], sep=' ', dtype=int)
        assert len(answers) == row['cases'] and (answers == TRUTH).sum() == row['correct']
        assert row['certified'] == sum(map(int, row['passed'].split())) <= row['correct']
    for still, moving in zip(rows[1::2], rows[2::2]):
        assert still['answers'].split()[0] == moving['answers'].split()[0]


def test_average_inertia_changes_the_velocity_jump_and_preserves_mirror_signs():
    point = fixture(1, 0.)
    patch = fixture(1, 3.)
    np.testing.assert_array_equal(point.frequencies, patch.frequencies)
    np.testing.assert_allclose(patch.contacts[0] ** 2, patch.contacts[3] ** 2, atol=1e-13)
    assert np.linalg.norm(patch.contacts) < np.linalg.norm(point.contacts)
    before = boundaries(patch)[9]
    for coupling in patch.contacts:
        after, _ = attach(before, coupling, .01)
        ratio = (coupling @ after.velocity) / (coupling @ before.velocity)
        assert ratio == pytest.approx(1 / (1 + .01 * (coupling @ coupling)))
    with pytest.raises(ValueError, match='width'):
        fixture(1, -1.)


def test_probe_changes_only_the_future_and_preserves_the_previous_full_launch():
    values = readings(simulate(fixture(1, 0.), (.01,)), 1.)
    for onset in (2, 9, 'limit'):
        for wave in ('silent', 'late', 'reverse', 'early', 'full'):
            current, previous = episode(values, onset, wave)
            index = CHECKPOINTS.index(onset)
            before = -1 if onset == 'limit' else index - 1
            np.testing.assert_allclose(previous, values.ringing[before, 0] + values.cold[0])
            addition = {'silent': 0., 'late': values.late, 'reverse': -values.late,
                        'early': values.early, 'full': values.cold}[wave]
            np.testing.assert_allclose(current, values.ringing[index] + addition)
    assert not values.late[:, :6].any()


@pytest.mark.parametrize('cycles', [1, 3, 12])
def test_empty_conditioning_is_the_sum_of_every_finite_release(cycles):
    poles = np.array([-.002 + .32j, -.01 - 1j, -.003 + 1.91j])
    factors = carry(poles, cycles)
    for launch in (2, 9, 16, 64):
        prior = np.arange(1, launch)[:, None] * 5 * WINDOW
        terms = np.exp(prior * poles) - np.exp((prior - cycles * 2 * np.pi) * poles)
        np.testing.assert_allclose(terms.sum(axis=0), factors[CHECKPOINTS.index(launch)], atol=1e-12)
    pulses = readings(simulate(fixture(1, 0.), (), cycles=cycles), 1.)
    now, previous = episode(pulses, 2, 'silent')
    np.testing.assert_allclose(previous, pulses.cold[0])
    np.testing.assert_allclose(now, pulses.ringing[1])
    assert not np.array_equal(now, previous[None])


def test_unknown_early_arrival_is_not_visible_to_the_empty_control():
    field = fixture(1, 0.)
    samples = free_contact(field, 0., PHASES, [0., 1., 100., 1000.])
    np.testing.assert_allclose(samples, np.broadcast_to(samples[0, 0, 0], samples.shape), atol=1e-8)
    with pytest.raises(ValueError, match='gap'):
        free_contact(field, .01, PHASES, [-50.])


def test_window_trial_has_same_samples_for_all_unchanged_attachment_velocities():
    field, conditions = setup(np.random.default_rng(8))
    assert 0 < conditions['width'] < 3 and 0 < conditions['lead'] < 250
    assert 0 < conditions['fraction'] < 1
    samples = before_after(field, conditions)
    assert samples.shape == (2, 3, 5, 192)
    np.testing.assert_allclose(samples[:, 0, 0], samples[:, 1, 0], atol=1e-9)
    assert not np.allclose(samples[:, 0, 1:], samples[:, 1, 1:])
    assert not np.allclose(samples[0], samples[1])


def test_short_prefix_cannot_see_samples_after_the_decision():
    generator = np.random.default_rng(41)
    traces = generator.normal(size=(4, 192))
    ticks = WINDOWS.ravel()
    archive = dict(ticks=ticks)
    expected = demodulate(traces, 9)
    for count in range(2, 10):
        visible = traces[:, ticks].copy()
        visible[:, 16 * count:] = np.nan
        np.testing.assert_allclose(project_samples(archive, count, visible), expected[:, :count], atol=1e-12)


def test_actual_window_archive_supports_every_prefix_and_the_full_reader():
    conditions, _, archive = window_challenge(*references(1), count=1)
    rows = list(prefix_sweep(conditions, archive))
    assert len(rows) == 4 * (8 + 7 + 6 + 5 + 5)
    assert all(row['samples'] == row['cycles'] * 16 for row in rows)
    assert all(row['certified'] <= row['correct'] <= 5 for row in rows)


def test_conversion_uses_signed_codes_and_counts_clipping_on_both_rails():
    scale = 16. / 2048
    inputs = np.array([-17., -16., -1.5 * scale, -.5 * scale, 1.5 * scale, 16., 20.])
    result, clipped = quantized(inputs, 12)
    np.testing.assert_array_equal(result / scale, [-2048, -2048, -2, 0, 2, 2047, 2047])
    assert clipped == 3 and quantized(inputs, 0)[1] == 0


def test_independent_mode_changes_preserve_empty_symmetry_and_history():
    field = fixture(1, 1.5)
    offsets = np.linspace(-1., 1., len(field.frequencies))
    quality = 300 * (1 + .05 * offsets)
    drift = 25e-6 * offsets[::-1]
    jittered = free_contact(field, 0., PHASES, [0., 200.], quality, drift)
    expected = histories(field, 0., PHASES, quality, drift, cycles=1)[0].ringing[1]
    np.testing.assert_allclose(jittered[1, 0], expected, atol=1e-7)


def test_evidence_gate_rejects_dropped_or_wrong_decisions_and_reused_paths(tmp_path):
    example = dict(cases=5, answers='4 0 1 2 2', passed='1 1 1 1 0', certified=4, correct=4)
    check_decisions(example, TRUTH)
    with pytest.raises(ValueError, match='inconsistent'):
        check_decisions(dict(example, passed='1 1 1 0 1'), TRUTH)
    with pytest.raises(ValueError, match='incomplete'):
        check_decisions(dict(example, answers='4 0'), TRUTH)
    with pytest.raises(ValueError, match='impact'):
        reconcile({'impact': []})
    with pytest.raises(SystemExit, match='2'):
        main(['--output', str(tmp_path)])
    assert not list(tmp_path.iterdir())