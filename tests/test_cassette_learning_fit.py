"""Independent perturbations and shape checks for physical gradients."""

import numpy as np
import pytest

from analysis import cassette_learning_fit as fit
from simulations import cassette_learning as model


@pytest.mark.parametrize('variant', list(fit.VARIANTS))
def test_contact_gradient(variant):
    draws = model.population(283, 5)
    values = dict(p=[.31, .51, .64], m=[.09, -.13, .1], g=[.22, .28, .4], l=[.04, .005, .012], b=[.01])
    vector = np.concatenate([values[key] for key in fit.VARIANTS[variant]])

    def actual(current):
        positions, options, bias = fit.unpack(current, 3, variant)
        return model.steady(positions, draws, **options).real

    output, jacobian, bias = fit.differential(vector, draws, variant)
    np.testing.assert_allclose(actual(vector), output, atol=2e-13)
    assert bias == (.01 if variant == 'E' else 0.)
    step = 1e-5
    finite = np.stack([(actual(vector + step * axis) - actual(vector - step * axis)) / (2 * step)
                       for axis in np.eye(len(vector))[:jacobian.shape[-1]]], axis=-1)
    np.testing.assert_allclose(jacobian, finite, atol=2e-8, rtol=2e-6)


def test_class_loss_decreases_without_electronic_fit():
    inputs = np.random.default_rng(500).normal(size=(150, 3))
    labels = inputs.argmax(axis=1)
    trace, history = [], {}
    vector, info = fit.multiple('fixture', np.zeros((3, 1, 4, 13)), inputs, labels, trace, history)
    assert info['loss'] < .25 * trace[0]['loss']
    assert vector.size == 9
    assert history['fixture_steps'].shape == (info['calls'], 9)