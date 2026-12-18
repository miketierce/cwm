"""Independent direct and limiting-case checks on the loaded joint."""

import numpy as np
from scipy.linalg import block_diag

from simulations import cassette_learning_pack as pack
from simulations import cassette_learning_saddle as saddle


POINTS = np.array([.32, .61, .38])


def test_rigid_hub_reduces_to_previous_displacement_model():
    ratio = pack.SLIDE.carrier()
    config = saddle.Config(strain=False, loading=False, series=False, saddle_mg=0., shunt=False)
    actual = saddle.transfer(POINTS, ratio, 24, config)
    expected = pack.response(pack.SLIDE, 4, 24, ratio, network='hub', positions=POINTS)[-1, :-1]
    np.testing.assert_allclose(actual, expected, atol=1e-11, rtol=0.)


def test_dynamic_condensation_matches_explicit_saddle():
    config = saddle.Config(completion=False)
    draw = np.random.default_rng(14).normal(size=(5, 14))
    pole, shape, loads, links, joint, conversion, _ = saddle.assembly(POINTS, .96, 5, config, draw, True, 2.)
    operator = np.diag(np.r_[pole.ravel(), joint])
    patches = np.pad(block_diag(*shape), ((0, 0), (0, 1)))
    junctions = patches[2::3].copy()
    junctions[:, -1] = -1
    operator += (patches.T * loads.ravel()) @ patches + (junctions.T * links) @ junctions
    assert np.linalg.eigvalsh(operator.imag).min() > 0.
    ports = patches[1::3]
    driven = np.linalg.solve(operator, ports[:3].T * conversion[:3] / pack.SLIDE.quality)
    expected = conversion[-1] * ports[3] @ driven
    np.testing.assert_allclose(saddle.transfer(POINTS, .96, 5, config, draw, True, 2.), expected, atol=1e-11)


def test_port_completion_is_convergent_and_positive():
    config = saddle.Config(completion=False)
    reference = saddle.transfer(POINTS, .96, 96)
    with_tail = saddle.transfer(POINTS, .96, 24)
    without_tail = saddle.transfer(POINTS, .96, 24, config)
    assert np.linalg.norm(reference - with_tail) < np.linalg.norm(reference - without_tail)
    assert np.all(saddle.properties(np.full((5, 14), -10.), True)[1] > 0.)