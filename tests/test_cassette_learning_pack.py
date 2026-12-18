"""Independent coordinate-space and reciprocity checks on the distributed model."""

from dataclasses import replace

import numpy as np
import pytest

from simulations import cassette_learning_pack as pack


@pytest.mark.parametrize('network', ['chain', 'hub', 'twin', 'opposed', 'guide'])
def test_patch_reduction_matches_full_equations(network):
    settings = dict(plate=pack.SLIDE, count=4, order=5, ratio=pack.SLIDE.carrier(), network=network,
                    layout='ends', offsets=np.array([-.002, .001, .003, 0]), positions=[.35, .63, .52])
    result = pack.response(**settings)
    np.testing.assert_allclose(result, pack.response(**settings, direct=True), rtol=1e-9, atol=1e-11)
    np.testing.assert_allclose(result, result.T, atol=1e-11)


def test_unconnected_and_face_polarity():
    settings = dict(plate=pack.SLIDE, count=4, order=4, ratio=.96)
    open_path = pack.response(**settings, strength=0., loss=0.)
    np.testing.assert_allclose(open_path, np.diag(np.diag(open_path)), atol=1e-12)
    signs = np.diag([1, -1, 1, -1])
    np.testing.assert_allclose(pack.response(**settings, layout='faces'),
                               signs @ pack.response(**settings) @ signs, atol=1e-12)


def test_footprint_and_guide():
    with pytest.raises(ValueError):
        replace(pack.SILICA, patch=.020).carrier()
    assert 0 < pack.SLIDE.carrier() < 1
    np.testing.assert_allclose(pack.string(1e-7), [[1, -1], [-1, 1]], atol=1e-12)
    assert np.linalg.eigvalsh(pack.string(np.pi / 2 - .08j).imag).min() >= 0