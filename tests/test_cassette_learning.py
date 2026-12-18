"""Offline checks on passive learning and attribution."""

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from simulations import cassette_learning as model


CONTACTS = np.array([.33, .64, .45])


def test_finite_burst_against_continuous_force():
    device = model.plant(CONTACTS, model.population(91, 1)[0])
    initial = np.arange(8) / 57
    inputs = np.array([.8, -.2, .4])
    force = np.r_[np.zeros(4), device.transmit * inputs, 0.] / model.QUALITY
    generator = device.chain.state_matrix
    duration = 5.25

    def derivative(time, state):
        return generator @ state + (np.exp(1j * (time + model.PHASE)) * force).real

    exact = solve_ivp(derivative, (0., 2 * np.pi * duration), initial,
                      method='DOP853', atol=1e-13, rtol=1e-12).y[:, -1]
    advance, increment = device.drive(duration)
    np.testing.assert_allclose(advance @ initial + increment.real @ inputs, exact, atol=2e-11, rtol=0.)


def test_reciprocity_and_coast():
    device = model.plant(CONTACTS)
    response = device.chain.response([model.HZ])[0]
    np.testing.assert_allclose(response.T, response, atol=1e-12)
    assert np.min(np.linalg.eigvalsh(device.chain.stiffness)) > 0
    assert np.min(np.linalg.eigvalsh(device.chain.damping)) > 0
    initial = np.arange(8.)
    assert device.chain.energy(device.coast(15) @ initial) < device.chain.energy(initial)
    with pytest.raises(ValueError):
        model.plant(CONTACTS, stiffness=-.1)


def test_true_node_and_signed_contacts():
    forward = model.steady(CONTACTS)
    np.testing.assert_allclose(-forward, model.steady(1 - CONTACTS), atol=1e-12)
    assert abs(model.steady([.5, .45, .6])[0]) < 1e-14
    np.testing.assert_allclose(model.plant(CONTACTS).taps(), forward, atol=.0001)


def test_delayed_tap_uses_free_motion_only():
    device = model.plant(CONTACTS)
    advance, drive = device.drive(model.BURST)
    first = drive.real @ np.array([-.6, 0, 0])
    quiet = device.coast(model.GAP) @ first
    result = advance @ quiet + drive.real @ np.array([0, .2, 0])
    assert np.isclose(device.taps(True).real @ [-.6, .2, .8], result[device.pickup])


def test_observations_pair_builds_with_operations():
    devices = model.population(75, 3)
    taps = model.bank(CONTACTS, devices)
    np.testing.assert_allclose(taps[:, 1], model.steady(CONTACTS, devices), atol=.00015)
    inputs = np.random.default_rng(7).normal(size=(30, 3))
    thermal, phase, noise = live = model.operations(256, 30)
    result = model.observe(taps, inputs, live)
    for index, triple in enumerate(inputs):
        expected = (taps[:, thermal[index]] @ (triple * phase[index])).real + noise[index]
        np.testing.assert_allclose(result[:, index], expected)