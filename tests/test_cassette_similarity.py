from dataclasses import replace

import numpy as np
import pytest

from analysis.cassette_history_tail import extended
from analysis.cassette_similarity_bands import off_taps, separate
from analysis.cassette_similarity_challenge import analog_flags, dual_pilots, predictor, ratio, route_pair
from analysis.cassette_similarity_rise import agreement
from analysis.cassette_similarity_study import count_control
from analysis.cassette_word_challenge import signal
from simulations.cassette_similarity import (
    BASE_US, BLOCK, OFFSETS, SEED, WARMUP, WORD, LEVELS, calibrated, code_pair, decode, distance,
    experiment, frames, noise_factor, paired, projection_weights, score, sign_table, taps,
)


def fixture():
    times = np.arange(300, 2501, 10)
    pole = -.0008 + .00021j
    response = np.exp(times * pole)[:, None]
    template = dict(times=times, train=response, test=response)
    current = (response[5::25][:8] - response[25::25][:8])[:, 0]
    command = WORD * np.min(abs(current)) / current
    return template, command, pole


def test_echo_uses_same_causal_taps_as_history_study():
    template, command, pole = fixture()
    expected = extended(template, 250, 7, np.array([pole]), 1000, 1.5)[1]['test'][:, :, 0] * command
    np.testing.assert_allclose(taps(template, command, pole, 1000, 1.5)[0], expected)
    with pytest.raises(ValueError):
        taps(template, command, pole, 1000, 1., (0, 210))


def test_golay_sum_is_zero_but_not_each_frame():
    first, second = code_pair('golay', 8)
    summed = np.correlate(first, first, 'full') + np.correlate(second, second, 'full')
    np.testing.assert_array_equal(summed, 16 * (np.arange(15) == 7))
    assert np.any(first[1:] * first[:-1] + second[1:] * second[:-1])


def test_causal_code_cancels_only_odd_age_and_powers_keep_both():
    template, command, pole = fixture()
    path = taps(template, command, pole, 0, 1.)[0]
    stream = frames(73000, 0., SEED, blocks=64)
    size = len(stream.other_noise)
    even = signal(path * (np.arange(len(path)) % 2 == 0)[:, None], stream.inputs, size)
    odd = signal(path * (np.arange(len(path)) % 2 == 1)[:, None], stream.inputs, size)
    plain = paired(path, path, stream, 'plain')
    alternative = paired(path, path, stream, 'alternating')
    np.testing.assert_allclose(plain[0], even + odd, atol=1e-12)
    np.testing.assert_allclose(alternative[0], even, atol=1e-12)
    np.testing.assert_allclose(alternative[2], abs(even) ** 2 + abs(odd) ** 2, atol=1e-12)
    changed = stream.inputs.copy()
    changed[WARMUP + 11:] *= -1
    replay = paired(path, path, replace(stream, inputs=changed), 'alternating')
    np.testing.assert_allclose(replay[0][:11], alternative[0][:11])


def test_all_distances_global_inversion_and_binary_screens():
    truth = distance(sign_table(8))
    np.testing.assert_array_equal(np.bincount(truth), [2, 16, 56, 112, 70])
    np.testing.assert_array_equal(truth, distance(-sign_table(8)))
    assert score(truth, decode(LEVELS[truth]))['five_ok']
    predicted = truth.copy()
    predicted[truth == 1] = 0
    report = score(truth, predicted)
    assert report['near_ok'] and not report['exact_ok'] and not report['three_ok']
    predicted[np.flatnonzero(truth == 2)[0]] = 1
    assert not score(truth, predicted)['near_ok']
    np.testing.assert_array_equal(decode(LEVELS, 8), np.arange(5))


def test_pilot_only_affects_its_own_following_block():
    stream = frames(73000, .001, SEED, blocks=64)
    values = np.ones(len(stream.other_noise))
    values[stream.pilots[1]] = 2
    ratio = calibrated(values, stream)
    np.testing.assert_array_equal(ratio[:BLOCK], 1)
    np.testing.assert_array_equal(ratio[BLOCK:2 * BLOCK], .5)
    np.testing.assert_array_equal(ratio[2 * BLOCK:], 1)
    np.testing.assert_array_equal(stream.signs.shape, (BLOCK * 64, 8))


def test_overlapping_apertures_are_correlated_and_projection_is_frozen():
    template, command, pole = fixture()
    weights = projection_weights(template, command, pole)
    shifted = dict(template, test=template['test'] * 9j)
    np.testing.assert_array_equal(weights, projection_weights(shifted, command, pole))
    factor = noise_factor()
    covariance = factor @ factor.T
    np.testing.assert_allclose(np.diag(covariance), 1.)
    assert 0 < covariance[0, 2] < covariance[0, 1] < 1
    traffic = frames(73000, .001, SEED, blocks=64)
    readings, _ = experiment(template, dict(command=command, poles=[pole]), traffic, 0, 1., weights)
    assert all(len(values) == len(traffic.signs) for values in readings.values())
    assert len(OFFSETS) == 3


def test_route_matches_phase_code_with_equal_paths_and_no_noise():
    template, command, pole = fixture()
    path = taps(template, command, pole, 0, 1.)[0]
    stream = dual_pilots(frames(73000., 0., SEED, blocks=64))
    coded = route_pair(path, path, stream, 0., True)
    routed = route_pair(path, path, stream, 0., False)
    np.testing.assert_allclose(coded, routed, atol=1e-12)
    pilots = np.tile(stream.pilots.reshape(-1, 2), (1, BLOCK)).ravel()
    assert np.all(pilots < stream.unknown)
    np.testing.assert_array_equal(pilots % 2, stream.unknown % 2)
    np.testing.assert_allclose(ratio(routed, stream), abs(routed[stream.unknown] / routed[pilots]) ** 2)
    np.testing.assert_array_equal(stream.inputs[WARMUP + stream.unknown].shape, stream.signs.shape)


def test_three_bit_transitions_and_count_bias():
    levels = np.linspace(0., 1.5, 10001)
    np.testing.assert_array_equal(analog_flags(levels), np.minimum(2, decode(levels, 3)))
    bounds = count_control()
    assert bounds['exact']['accepted_counts'] == [4]
    assert bounds['near']['accepted_counts'] == [3, 5]
    assert bounds['near']['ba'] < .75


def test_predictor_is_the_causal_best_single_coefficient():
    template, command, pole = fixture()
    response = taps(template, command, pole, 0, 1.)[0]
    optimal = predictor(response)
    np.testing.assert_allclose(optimal, np.exp(BASE_US * pole), atol=1e-11)
    np.testing.assert_allclose(response[1:], optimal * response[:-1], atol=1e-12)


@pytest.mark.parametrize('band', [0, 1])
def test_alternate_carrier_matches_full_rate_convolution(band):
    template, command, pole = fixture()
    templates, configs, streams, cross = {}, [], [], {}
    for index, carrier in enumerate((73727., 90582.)):
        templates[index] = dict(template, frequency=carrier, test_captures=template['test'][None])
        configs.append(dict(window=index, command=command, poles=np.array([pole])))
        streams.append(dual_pilots(frames(carrier, 0., SEED, blocks=64)))
        cross[index] = template['test'].T
    own, leaked = list(separate(streams, (0, 0), configs, cross, templates, 'captured', 1., 0))[band]
    count = len(streams[band].other_noise)
    timeline = np.arange(-WARMUP, count)
    inputs = streams[band].inputs * (timeline % 2 == band)[:, None]
    response = taps(template, command, pole, 0, 1.)[0]
    np.testing.assert_allclose(own, signal(response, inputs, count)[band::2], atol=1e-11)
    origin, recipient = templates[band], templates[1 - band]
    diff = 2j * np.pi * (origin['frequency'] - recipient['frequency']) * 1e-6
    phases = np.exp(diff * BASE_US * timeline)
    off = off_taps(origin, recipient, command, pole, cross[band][0], 1., BASE_US)
    contributions = signal(np.vstack([np.zeros((1, 8)), off]), inputs * phases[:, None], count)
    np.testing.assert_allclose(leaked, contributions[1 - band::2], atol=1e-11)
    same = off_taps(origin, origin, command, pole, cross[band][0], 1., BASE_US)
    np.testing.assert_allclose(same, response[1:], atol=1e-11)


def test_rise_fall_diagnostic_removes_only_global_gain():
    response = np.array([1j, .5, 1., -.5j])
    same_shape = agreement(response * 2j, response)
    assert same_shape['shape_error'] < 1e-12 and same_shape['raw_error'] > 1
    assert agreement(response[::-1], response)['shape_error'] > .1