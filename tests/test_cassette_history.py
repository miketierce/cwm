from itertools import product

import numpy as np
import pytest

from analysis.cassette_history_archive import burst_response
from analysis.cassette_history_tail import estimate, extended
from analysis.cassette_word_carriers import quantized
from analysis.cassette_word_challenge import signal, suppress_echo
from analysis.cassette_word_replay import frame_stream
from simulations.cassette_history import (
    SAMPLES, SEED, WARMUP, age_grid, coefficients, observations, project, schedules,
    sign_table, spectrum, stream_signs, study_case, swap_test,
)
from simulations.cassette_word import WORD, detector, errors, patterns, sequence, vocabulary


def synthetic():
    times = np.arange(300, 2501, 10)
    decay = np.exp(times[:, None] * np.array([-.0008 + .0002j, -.001 - .0001j]))
    return dict(times=times, train=decay, test=decay)


def test_support_and_filter_guard():
    template = synthetic()
    assert age_grid(template, 250, 8) is None
    assert age_grid(template, 400, 7) is None
    frame, times, measured, paths = coefficients(template, 250, 7)
    assert frame == 2500 and times.shape == (1, 8) and measured.all()
    assert paths['train'].shape == (1, 8, 2)
    for ages in ([295], [2310], [351]):
        with pytest.raises(ValueError):
            burst_response(template, 'train', ages)
    np.testing.assert_allclose(burst_response(template, 'train', [350])[0],
                               template['train'][5] - template['train'][25])


@pytest.mark.parametrize('lag', [1, 2, 3, 4, 7])
def test_nulls_and_conjugation_use_training_only(lag):
    _, _, _, paths = coefficients(synthetic(), 250, lag)
    table = schedules(paths['train'][0])
    for weights in table.values():
        assert np.max(np.linalg.norm(weights, axis=1)) <= 1. + 1e-12
    response = project(paths['train'], table['coded'])[0]
    np.testing.assert_allclose(response[1:-1], 0, atol=1e-14)
    assert response[0] == pytest.approx(response[-1])
    np.testing.assert_allclose(response, project(paths['train'], table['blank'])[0], atol=1e-14)
    stats = spectrum(response)
    assert stats['isolated_ba'] == 1
    assert stats['desired_share'] == pytest.approx(1.)


def test_intensity_walsh_coefficients_are_pairwise_and_inversion_blind():
    taps = np.random.default_rng(SEED).normal(size=(2, 8))
    taps = taps[0] + 1j * taps[1]
    report = spectrum(taps)
    assert report['bias'] == pytest.approx(np.vdot(taps, taps).real)
    assert report['contrast'] == pytest.approx(2 * (taps[0] * taps[-1].conjugate()).real)
    assert report['other_order_max'] < 1e-12
    assert report['inversion_delta'] < 1e-12
    assert len(sign_table(8)) == 256


def test_previous_frame_is_carried_where_supported():
    _, _, measured, paths = coefficients(synthetic(), 250, 2)
    assert measured[1].any()
    weights = schedules(paths['train'][0])['coded']
    signals = stream_signs(3, SEED)
    response = project(paths['train'], weights)
    terms = observations(response, signals)
    for frame, age in product(range(2), range(3)):
        assert terms[frame, 0, age] == pytest.approx(signals[WARMUP - frame, age] * response[frame, age])
    assert np.linalg.norm(terms[1]) > 0
    result = study_case(paths['train'], paths['test'], weights, 90000, .001, SEED, 'variable')
    assert result['matched_error'] < 1e-12
    assert result['accuracy'] == (result['correct_same'] + result['correct_opposite']) / SAMPLES


def test_order_pair_changes_nothing_except_the_permutation():
    signs = stream_signs(4, SEED)
    noise = np.zeros(SAMPLES)
    for response, expected in [([1, 0, 0, 1], 1.), ([1, 0, 1, 1], .5)]:
        taps = np.array([response], complex)
        assert swap_test(observations(taps, signs), signs[WARMUP:], noise, taps) == expected


@pytest.mark.parametrize('channels', [1, 2])
def test_continuous_tail_shape_and_measured_taps(channels):
    template = synthetic()
    for split in ('train', 'test'):
        template[split] = template[split][:, :channels]
    poles, score = estimate(template)
    assert max(score['held_relative_complex_error']) < 1e-12
    duration, result = extended(template, 250, 7, poles, 1000, 1.)
    actual = result['test']
    assert actual.shape == (WARMUP + 1, 8, channels)
    np.testing.assert_allclose(actual[1], actual[0] * np.exp(poles * duration), atol=1e-12)
    if channels == 2:
        weights = suppress_echo(result['train'])
        assert np.max(np.linalg.norm(weights, axis=1)) <= 1. + 1e-12
        np.testing.assert_allclose(project(actual, weights)[1], 0., atol=1e-12)


def test_matched_word_all_patterns_and_single_flip_counts():
    words, labels = vocabulary()
    assert [sum(labels == name) for name in ('target', 'flip', 'permutation', 'rest')] == [2, 16, 68, 170]
    response = coefficients(synthetic(), 250, 7)[3]['train']
    for name, commands in patterns(response[0]).items():
        assert max(np.linalg.norm(commands, axis=1)) <= 1. + 1e-12
        if name in ('both', 'first', 'second'):
            taps = project(response, commands)[0]
            polarity, cutoff, margin = detector(taps)
            assert polarity == 1 and margin > 0
            accepted = abs(words @ taps) ** 2 > cutoff
            np.testing.assert_array_equal(accepted, labels == 'target')
            assert errors(accepted, labels, words)['precision'] == 1.
    flips = (labels == 'flip') & (words[:, 0] * WORD[0] != np.sign(words @ WORD))
    metrics = errors((labels == 'target') | flips, labels, words)
    assert metrics['flip'] == .125 and metrics['worst_slot'] == 1.
    assert metrics['precision'] == pytest.approx(.5)


def test_pilot_is_separate_and_cannot_change_previous_decisions():
    inputs, noise, labels, truth, pilots, unknown, monitor = frame_stream(73000., 1., SEED)
    expected = sequence(SEED)
    np.testing.assert_array_equal(truth, expected[0][WARMUP:])
    np.testing.assert_array_equal(labels, expected[1])
    assert len(pilots) == len(monitor) == len(labels) // 68
    assert len(set(pilots) & set(unknown)) == 0
    assert np.all(unknown > np.repeat(pilots, 68))
    taps = np.stack([WORD, .25 * WORD])
    baseline = signal(taps, inputs, len(noise))
    inputs[WARMUP + pilots[1]] *= -1
    changed = signal(taps, inputs, len(noise))
    np.testing.assert_array_equal(baseline[:pilots[1]], changed[:pilots[1]])
    assert changed[pilots[1] + 1] != baseline[pilots[1] + 1]
    np.testing.assert_allclose(baseline[pilots[0]], taps[0] @ inputs[WARMUP] + taps[1] @ inputs[WARMUP - 1])


def test_steady_carrier_rounding_preserves_joint_budget():
    desired = .5 * np.exp(1j * np.linspace(-np.pi, np.pi, 8))
    commands = np.array([quantized(desired, hz) for hz in (73727, 90582, 105088, 116451)])
    assert max(np.linalg.norm(commands, axis=0)) <= 1. + 1e-12
    assert np.max(abs(np.angle(commands / desired))) < .004