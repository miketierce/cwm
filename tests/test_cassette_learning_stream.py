"""R435: reconstruct a moving cartridge independently, including wrong votes."""

import numpy as np

from analysis import cassette_learning_stream as stream
from simulations import cassette_learning as model


def test_uninterrupted_state_and_actual_latch():
    positions = np.array([[.41, .65, .39]])
    inputs = np.random.default_rng(100).uniform(-1., 1., (48, 3))
    mask = np.arange(48) % 3 == 0
    build = model.population(101, 1)
    thermal, phase, noise = live = model.operations(102, len(inputs))
    noise[3] = .9
    traces, examples = stream.evolve(positions, build, inputs, mask, live, inputs[:, :2], surgery=True)
    state = np.zeros(8)
    previous = False
    for index, triple in enumerate(inputs):
        device = model.plant(positions[0], build[0], temperature=(thermal[index] - 1) * .5)
        advance, excitation = device.drive(93)
        force = (excitation * phase[index]).real
        np.testing.assert_allclose(state, examples[index, 0], atol=1e-12)
        history = device.coast(9) @ (advance @ state + force[:, :2] @ triple[:2])
        newer = force[:, 2] * triple[2] * (-1 if previous else 1)
        final = advance @ history + newer
        sample = final[3] * device.receive + noise[index]
        assert abs(sample - traces['intact'][0, index]) < 1e-11
        assert abs(traces['erase'][0, index] - newer[3] * device.receive - noise[index]) < 1e-11
        previous = abs(sample) < .0312 if mask[index] else sample >= 0
        state = device.coast(285) @ final
    np.testing.assert_allclose(traces['replace'], traces['intact'], atol=1e-12)
    assert np.all(np.linalg.norm(examples[1:, 0], axis=1) > 0)


def test_future_and_counterfactuals_do_not_enter_controller():
    positions = np.array([[.37, .62, .33]])
    inputs = np.random.default_rng(61).uniform(-1., 1., (32, 3))
    changed = inputs.copy()
    changed[18:] *= -1
    modes = np.arange(32) % 2 == 0
    settings = model.operations(124, 32)
    original, _ = stream.evolve(positions, model.EMPTY[None], inputs, modes, settings, None)
    alternative, _ = stream.evolve(positions, model.EMPTY[None], changed, modes, settings, -inputs[:, :2], surgery=True)
    np.testing.assert_array_equal(original['intact'][:, :18], alternative['intact'][:, :18])
    np.testing.assert_array_equal(stream.truth(inputs, modes)[:, :18], stream.truth(changed, modes)[:, :18])


def test_cold_transfer_keeps_both_earlier_channels():
    positions = np.array([[.33, .67, .4]])
    inputs = np.array([[.4, -.3, -.22]])
    live = np.ones(1, int), np.ones((1, 3), complex), np.zeros(1)
    traces, _ = stream.evolve(positions, model.EMPTY[None], inputs, [False], live, -inputs[:, :2], surgery=True)
    np.testing.assert_allclose(traces['intact'][0], inputs @ stream.cold(positions[0]))
    np.testing.assert_allclose(traces['reverse'], traces['replace'])
    np.testing.assert_allclose(2 * traces['erase'], traces['intact'] + traces['reverse'])