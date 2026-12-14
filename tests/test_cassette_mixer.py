from dataclasses import replace

import numpy as np
import pytest
from scipy.integrate import solve_ivp, trapezoid
from scipy.linalg import expm

from analysis.cassette_adder_echo import replace_old
from analysis.cassette_mixer_geometry import PORTS, collective, overlaps
from analysis.cassette_port_roles import ROLES, TARGET, compare
from analysis.cassette_tail_archive import execute, extrapolate, four_cycles
from analysis.cassette_tail_balance import program
from simulations.cassette_adder import FRAMES, Lane, Workload, add, decode, margin, projected_range
from simulations.cassette_gate import HISTORY, clock_taps, contributions, decision, score, sequence
from simulations.cassette_mixer import DRIVE_TIME, FREE_TIME, block, envelope, metrics, schedules
from simulations.cassette_operands import carrier_maps, line, ports_at_clock
from simulations.cassette_preflight import chain_for
from simulations.cassette_release import chamber, release, propagate_payload
from simulations.cassette_tail import tail_maps


ANCHOR = dict(frequency_hz=74000., quality=300., tau_s=300 / (np.pi * 74000),
              shift_linewidths=.1, paired_tau_ratio=1.06)


def test_timing_maps_match_static_and_step_solutions():
    chain = chain_for(ANCHOR, 4, 3., .3, 0.)
    generator = envelope(chain, 300.)
    transfers = schedules(generator)
    np.testing.assert_allclose(transfers[0], 1j * chain.response([74000])[0] / 300., atol=1e-12)
    index = 87
    steady = np.linalg.inv(-generator)
    driven = (np.eye(4) - expm(generator * DRIVE_TIME[index])) @ steady
    np.testing.assert_allclose(transfers[index], expm(generator * FREE_TIME[index]) @ driven, atol=1e-12)
    for drive, listen in ROLES.values():
        scores = metrics(block(transfers, drive, listen, True))
        expected = compare(transfers[index][np.ix_(listen, drive)], True)
        np.testing.assert_allclose([scores['margin'][index], scores['error'][index]], expected, atol=1e-12)
    assert metrics(2 * TARGET, 1.)['error'] == pytest.approx(1.)


def test_coast_aperture_must_be_after_both_drives():
    chain = line(3., .3).oscillator(ANCHOR)
    np.testing.assert_allclose(chain.state_matrix, chain_for(ANCHOR, 4, 3., .3, 0.).state_matrix)
    with pytest.raises(ValueError, match='after the drive'):
        carrier_maps(chain, 300., .4, 0., np.eye(4), np.eye(4))


def test_face_and_end_alias_is_a_rank_one_null_not_a_matrix():
    np.testing.assert_allclose(overlaps('aligned', .5), overlaps('ends_faces', .5))
    for rail in (None, 2.):
        structure = collective(300., 'ends_faces', .5, .4, 6.75, rail)
        direct, _ = ports_at_clock(structure, ANCHOR, PORTS, np.inf, 0.)
        np.testing.assert_allclose(direct @ TARGET[:, 1], 0., atol=1e-12)
        assert np.linalg.norm(direct @ TARGET[:, 0]) > .1
        assert metrics(direct)['gain'] < 1e-12
    pair = collective(300., 'ends', .5, .4, 6.75)
    direct, _ = ports_at_clock(pair, ANCHOR, PORTS, np.inf, 0.)
    assert compare(direct, True)[1] < .01
    assert compare(direct, False)[1] > .5


def test_only_coherent_sum_has_the_cross_term_for_parity():
    fields = np.zeros((2, 2, HISTORY + 4), complex)
    fields[0, :, HISTORY:] = .5 * np.array([[-1, -1, 1, 1], [-1, 1, -1, 1]])
    np.testing.assert_array_equal(decision(fields, .5), [True, False, False, True])
    assert not decision(fields, .5, coherent=False).any()


def test_continuous_gate_converges_to_carrier_and_respects_transition_gate():
    shape = collective(300., 'ends', .5, .4, 6.75)
    direct, image = clock_taps(shape.oscillator(ANCHOR), 300., shape.ports, PORTS, 48)
    harmonic, _ = ports_at_clock(shape, ANCHOR, PORTS, np.inf, 0.)
    np.testing.assert_allclose(direct.sum(axis=0), harmonic, atol=1e-11)
    np.testing.assert_allclose(image.sum(axis=0), 0., atol=1e-11)
    stream = sequence(74000., 19)
    prediction = stream.truth.copy()
    labels = 2 * (stream.signs[0] > 0).astype(int) + (stream.signs[1] > 0)
    rare = np.flatnonzero((labels[HISTORY - 1:-1] == 0) & (labels[HISTORY:] == 1))
    prediction[rare[:20]] ^= True
    result = score(stream, prediction)
    assert result['balanced'] > .99 and not result['passed'] and result['minimum'] < .95


def test_dark_state_needs_asymmetry_and_a_payload():
    plant = chamber(ANCHOR, 3.)
    symmetric, _ = release(plant, ANCHOR, 95, 'center', .55)
    np.testing.assert_allclose(symmetric, 0., atol=1e-11)
    maps, ledger = release(plant, ANCHOR, 95, 'link_100', .55)
    np.testing.assert_allclose(maps[0], -maps[1], atol=1e-11)
    assert ledger['b_fraction'] < 1e-20 and ledger['d_fraction'] < 1e-20
    assert ledger['gain'] > .05 and ledger['stored_min'] > 0
    assert ledger['open_max'] <= 1e-12 and ledger['restore_min'] >= -1e-12
    actions = np.array([True, False, True])
    values = propagate_payload(maps, actions, np.array([1j, 1j, 0j]))
    np.testing.assert_allclose(values, [maps[0, 1], -maps[0, 1], 0.], atol=1e-11)
    disconnected = chamber(ANCHOR, 3., connected=False)
    np.testing.assert_allclose(release(disconnected, ANCHOR, 95, 'link_100', .55)[0], 0., atol=1e-12)


def test_sequential_operands_match_independent_real_wave_integration():
    shape = collective(300., 'ends', .5, .4, 6.75)
    chain = shape.oscillator(ANCHOR)
    inputs = np.array([[.7 - .2j, -.8 + .1j], [1j, .5 + .6j]])
    maps = tail_maps(chain, 300., shape.ports, (80, 45, 15, 20))
    computed = contributions(maps, inputs).sum(axis=1)
    state = np.zeros(4)
    for index in range(2):
        for cycles, port, value in ((45, 0, inputs[0, index]), (15, 0, 0.), (20, 3, inputs[1, index])):
            force = 1j * shape.ports[:, port] * value / 300.
            duration = 2 * np.pi * cycles
            grid = duration + np.linspace(-8 * np.pi, 0, 2049)

            def derivative(time, current):
                return chain.state_matrix @ current + np.r_[np.zeros(2), (force * np.exp(1j * time)).real]

            trajectory = solve_ivp(derivative, (0., duration), state, t_eval=grid, method='DOP853',
                                   rtol=1e-9, atol=1e-12)
            state = trajectory.y[:, -1]
        measured = shape.ports[:, [1, 2]].T @ trajectory.y[:2]
        expected = trapezoid(measured * np.exp(-1j * grid), grid, axis=1) / (4 * np.pi)
        np.testing.assert_allclose(computed[:, index], expected, atol=1e-7)


def test_archive_phase_recovery_and_bounded_programming():
    times = np.arange(1000) / 781250.
    sample = .6 - .7j
    signal = 12 + (sample * np.exp(2j * np.pi * 74000 * times)).real
    assert four_cycles(signal, times, 74000., .001) == pytest.approx(sample)
    with pytest.raises(ValueError):
        four_cycles(signal, times, 74000., .003)
    training = np.array([2 - 1j, 3 + 1j])
    weights, axis, threshold = program(training, 'both')
    assert max(abs(weights)) <= 1. and threshold == pytest.approx(min(abs(training)))
    np.testing.assert_allclose(training * weights * axis, threshold)


@pytest.mark.parametrize('rotate', (False, True))
def test_feedback_matches_literal_causal_convolution(rotate):
    random = np.random.default_rng(103)
    rotation = (1j if rotate else 1.) ** (np.arange(HISTORY + 60) % 4)
    inputs = random.normal(size=(2, len(rotation))) * rotation
    noise = .03j * random.normal(size=len(rotation))
    taps = np.zeros((HISTORY + 1, 2), complex)
    taps[:3] = [[1, 1], [.25j, .35], [.12, -.15j]]
    axis = np.exp(.2j)
    actions, answers = execute(taps, (inputs, rotation, noise), axis, 1.)
    expected = []
    for index in range(HISTORY, len(rotation)):
        if index % 2:
            inputs[1, index] *= 1 if expected[-1] else -1
        value = (inputs[:, index - HISTORY:index + 1][:, ::-1].T * taps).sum() + noise[index]
        expected.append(abs((axis * value / rotation[index]).real) > 1.)
    np.testing.assert_array_equal(actions, expected[::2])
    np.testing.assert_array_equal(answers, expected[1::2])


def test_addition_propagates_computed_carry_and_retains_overflow():
    values = np.array([[255, 0, 1], [255, 255, 1], [127, 1, 0], [170, 85, 1], [0, 0, 0]])
    count = HISTORY + FRAMES * len(values)
    stream = Workload(*values.T, np.ones((count, 2)), np.zeros(count))
    taps = np.zeros((HISTORY + 1, 2), complex)
    taps[0] = 1.
    ideal = Lane(taps, 0., 1., 1., False)
    actual = decode(add(stream, [ideal, replace(ideal, rotate=True), replace(ideal, forget=True)]))
    np.testing.assert_array_equal(actual[:2], np.tile(values.sum(axis=1), (2, 1)))
    assert actual[2, 0] == 254 and actual[2, 0] != actual[0, 0]


def test_rolling_adder_matches_convolution_when_echoes_change_the_answer():
    random = np.random.default_rng(71)
    words = 12
    frames = HISTORY + FRAMES * words
    left, right = random.integers(256, size=(2, words))
    initial = random.integers(2, size=words)
    stream = Workload(left, right, initial, random.uniform(.8, 1.2, (frames, 2)), np.zeros(frames))
    ratio = .2 + .04j
    taps = np.ones((HISTORY + 1, 2), complex)
    taps[1:] = ratio ** np.arange(HISTORY)[:, None] * np.array([.8j, .4j])
    lane = Lane(taps, ratio, 1., 1., True)
    result = add(stream, [lane])[0]
    assert np.any(decode(result) != left + right + initial)
    phase = 1j ** (np.arange(frames) % 4)
    samples = stream.drive * phase[:, None]

    def gate(index, first, second):
        samples[index] *= np.where([first, second], 1., -1.)
        return ((samples[index - HISTORY:index + 1][::-1] * taps).sum() / phase[index]).real

    for word in range(words):
        carry = initial[word]
        for bit in range(8):
            index = HISTORY + word * FRAMES + 3 * bit
            pair = gate(index, left[word] >> bit & 1, right[word] >> bit & 1)
            total = gate(index + 1, carry, abs(pair) <= 1)
            carry = gate(index + 2, pair > 1, total > 1) >= -1
            assert result[word, bit] == int(abs(total) <= 1) + 2 * int(carry)


def test_projected_bound_includes_extrema_and_previous_frames():
    coefficients = np.array([1., -1., 1j, -1j, .5 + .2j, -.9 + .12j])
    lower, upper = projected_range(coefficients, .3)
    sample = (coefficients[:, None] * np.exp(1j * np.linspace(-.3, .3, 10001))).real
    np.testing.assert_allclose(lower, np.minimum(.9 * sample, 1.1 * sample).min(axis=1), atol=1e-8)
    np.testing.assert_allclose(upper, np.maximum(.9 * sample, 1.1 * sample).max(axis=1), atol=1e-8)
    timing = dict(frame=180, probe=50, wait=15)
    taps = extrapolate([1., 1.], 1., timing, 90000., -.0005, 1.)
    lane = Lane(taps, np.exp(-1.), 1., 1., False)
    before = margin(lane, 90000., .01)
    revised = replace_old(lane, {1: 2.}, np.ones(2))
    np.testing.assert_array_equal(revised.taps[0], taps[0])
    np.testing.assert_array_equal(revised.taps[:, 0], taps[:, 0])
    assert revised.taps[2, 1] == pytest.approx(2 * lane.decay)
    assert margin(revised, 90000., .01)['slack_mv'] < before['slack_mv']