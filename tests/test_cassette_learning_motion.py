"""Independent frequency and trajectory checks for the loaded cassette."""

import numpy as np

from simulations import cassette_learning_motion as motion
from simulations import cassette_learning_pack as pack


def test_static_response_is_same_loaded_plate():
    positions = [.34, .6, .37]
    options = dict(offsets=np.array([.001, .002, -.0001, .0002]), strength=np.array([.25, .34, .3]),
                   masses=np.array([.96, .99, 1.03, 1.01]))
    control = pack.response(pack.SLIDE, 4, 4, motion.RATIO, network='hub', positions=positions, **options)
    gate = motion.frame(positions, 4, **options)
    np.testing.assert_allclose(gate.stationary, control[-1, :-1], rtol=1e-9, atol=1e-11)
    assert max(abs(np.linalg.eigvals(gate.idle @ gate.carry))) < 1


def test_slot_composition_under_wrong_feedback():
    gate = motion.frame([.28, .56, .35], 3)
    signal = np.random.default_rng(403).uniform(-1., 1., (32, 3))
    band = np.arange(32) % 2 == 0
    noise = np.zeros(32)
    noise[8] = .5
    actual = motion.sequence(gate, signal, band, noise)
    state = np.zeros(len(gate.sensor))
    previous = False
    for index, triple in enumerate(signal):
        drives = triple * [1, 1, -1 if previous else 1]
        state = gate.carry @ state + gate.excitation @ drives
        value = gate.sensor @ state + noise[index]
        assert abs(value - actual[index, 0]) < 1e-11
        assert drives[2] == actual[index, 1]
        previous = abs(value) < .0312 if band[index] else value >= 0
        state = gate.idle @ state