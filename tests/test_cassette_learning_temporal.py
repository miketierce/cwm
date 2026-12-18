"""Chronological labels, sufficient state and decoder isolation."""

import numpy as np
import pytest

from analysis import cassette_learning_temporal as temporal


@pytest.mark.parametrize('clock', temporal.CLOCKS)
def test_filter_and_causality(clock):
    signal = np.random.default_rng(29).normal(size=80)
    advance, drive = temporal.transition([.4, .3, .5], clock)
    states = temporal.evolve(signal, advance, drive)
    np.testing.assert_allclose(temporal.matched(signal, advance, drive), states, atol=1e-12)
    assert max(abs(np.linalg.eigvals(advance))) < 1
    np.testing.assert_allclose(states[1:] - signal[1:, None] * drive, states[:-1] @ advance.T, atol=1e-14)


def test_labels_have_no_lookahead():
    values = np.random.default_rng(126).uniform(-1, 1, 90)
    changed = values.copy()
    changed[40:] *= -1
    expected = temporal.targets(values)
    np.testing.assert_array_equal(expected[:40], temporal.targets(changed)[:40])
    np.testing.assert_array_equal(expected[22, :10], values[12:22][::-1])
    assert expected[22, 21] == -np.sign(values[22] * values[21])
    assert expected[22, 23] == np.sign(values[22] - values[21])
    assert temporal.delays(values, 10)[0, 1:].sum() == 0


def test_readout_no_hidden_label_channel():
    state = np.random.default_rng(92).normal(size=(100, 8))
    assert temporal.features(state, 'quadratic').shape == (100, 44)
    before = temporal.features(state, 'square')
    state[:, :3] = 0.
    np.testing.assert_array_equal(before, temporal.features(state, 'square'))