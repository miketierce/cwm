"""R440. Bounds checked on a known decay and a direct full-state stream."""

import numpy as np

from analysis import cassette_learning_program as program
from simulations import cassette_learning_motion as motion


def test_unknown_history_geometric_tail():
    drive = np.array([[.4, -.6, .5]])
    channel = program.Channel(np.array([[.7]]), drive, np.ones(1))
    reach, observe, kernel, contraction, tail = program.history(channel)
    np.testing.assert_allclose(observe @ reach[:, :3], kernel)
    np.testing.assert_allclose(contraction, .7 ** program.DEPTH)
    assert np.sum(abs(kernel[1:])) + tail >= abs(drive).sum() * .7 / .3
    assert np.isinf(program.history(channel._replace(transition=np.eye(1)))[-1])


def test_read_to_read_map_matches_plate_trajectory():
    points = [.36, .57, .33]
    plate = motion.frame(points, 3)
    channel = program.Channel(plate.carry @ plate.idle, plate.excitation, plate.sensor)
    values = np.random.default_rng(211).uniform(-1., 1., (program.DEPTH, 3))
    records = motion.sequence(plate, values, np.arange(len(values)) % 2 == 0, np.zeros(len(values)))
    values[:, 2] = records[:, 1]
    kernel = program.history(channel)[2]
    expected = [np.sum(kernel[:end] * values[:end][::-1]) for end in range(1, len(values) + 1)]
    np.testing.assert_allclose(expected, records[:, 0], atol=1e-11)