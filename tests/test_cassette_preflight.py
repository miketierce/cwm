import numpy as np
import pytest

from analysis.cassette_port_roles import ROLES, TARGET, compare
from simulations.cassette_challenge import pickup
from simulations.cassette_preflight import (
    BAND, SIZES, chain_for, decode, drive, impulse_samples, joint_sweep,
    placement, receive, responses, score, summarize_windows,
)
from simulations.cassette_shunts import network, probe_network, shunts


ANCHOR = {'frequency_hz': 90000., 'quality': 400.}


def test_port_comparison_requires_mixing_and_both_outputs():
    assert compare((2 - 3j) * TARGET) == pytest.approx((1., 0.))
    assert compare(np.eye(2)) == pytest.approx((0., 1.))
    assert compare(np.zeros((2, 2))) == pytest.approx((0., 1.))
    assert compare(TARGET[::-1])[0] == pytest.approx(-1.)
    dark = TARGET.copy()
    dark[1] = 0.
    margin, error = compare(dark)
    assert margin <= 0 and error == pytest.approx(1 / np.sqrt(2))


def test_quarter_turn_has_a_fixed_phase_convention():
    hybrid = np.array([[1., -1j], [-1j, 1.]]) / np.sqrt(2)
    assert compare(hybrid)[0] == pytest.approx(0.)
    assert compare(hybrid, quarter_turn=True) == pytest.approx((1., 0.))


def test_only_one_mechanical_channel_crosses_the_middle_bond():
    chain = chain_for(ANCHOR, 4, 3., .3, 1.)
    response = chain.response(ANCHOR['frequency_hz'] * (1 + BAND / ANCHOR['quality']))
    for name, (drive, listen) in ROLES.items():
        singular = np.linalg.svd(response[:, listen][:, :, drive], compute_uv=False)
        ratio = singular[:, 1] / singular[:, 0]
        if name == 'AB->CD':
            assert np.all(ratio < 1e-12)
        else:
            assert np.all(ratio > 1e-10)


def test_board_limits_and_electrical_only_false_positive():
    corner = 1e9 / (2 * np.pi * 4 * 220)
    result = drive(corner, 4, 220)
    assert result['loss_db'] == pytest.approx(10 * np.log10(2))
    assert result['lag_deg'] == pytest.approx(45)
    assert result['step_initial_ma'] == pytest.approx(15)
    np.testing.assert_allclose(receive(corner, 4, np.inf, 0), (1, 0))
    signal = np.zeros((3, 2, len(BAND)), dtype=complex)
    broken = score(signal, .001, np.array([1., 2.5])[:, None])
    assert broken['contrast'] and not broken['visible'] and not broken['candidate']
    assert not any(row['visible'] for _, row in joint_sweep(ANCHOR, 4, signal))


@pytest.mark.parametrize('size', SIZES)
def test_rank_one_update_matches_full_solve_at_B(size):
    chain = chain_for(ANCHOR, size, 1, .3, 1)
    quality = ANCHOR['quality']
    ratio = 1 + np.linspace(-1, 1, size)[1] / quality
    chain.stiffness[1, 1] += (ratio + .5 / quality) ** 2 - ratio ** 2
    chain.damping[1, 1] += ratio / quality
    actual = responses(ANCHOR, size, 1, .3, 1, [0], [(.5, 2)])
    expected = chain.response(ANCHOR['frequency_hz'] * (1 + BAND / quality))
    np.testing.assert_allclose(actual[0, 0, 1], expected[:, -1, 0] / quality, atol=1e-12)
    assert placement(ANCHOR, size, 1, .3, 1)['sign_error'] < 1e-12


def test_drift_and_two_band_requirements():
    signal = np.ones((3, 2, len(BAND)), dtype=complex)
    signal[:, 1] *= np.exp(1j * np.pi / 3)
    clear = score(signal, .01)
    assert clear['candidate'] and clear['visible']
    assert not summarize_windows({}, [clear])['g4']
    assert summarize_windows({}, [clear, clear])['g4']
    signal[1] *= .5
    assert not score(signal, .01)['candidate']
    signal[1] = signal[0].conj()
    assert not score(signal, .01)['contrast']
    assert not score(signal, 1)['visible']


def test_history_equivalence_and_complete_dropout():
    chain = chain_for(ANCHOR, 4, 3, .3, 0)
    modal, digital = impulse_samples(chain, .0002)
    np.testing.assert_allclose(modal, digital, atol=1e-8)
    labels = np.array([-1, 1, 1, -1])
    assert decode(np.eye(4), np.zeros((4, 4)), labels, labels) == .5


@pytest.mark.parametrize('ratio', [.9, 1, 1.1])
def test_shunt_with_rail_matches_direct_solve(ratio):
    anchor = dict(**ANCHOR, window='test', shift_linewidths=.15, paired_tau_ratio=1.06,
                  between_run_frequency_displacement_hz=1.)
    labels, changes, _ = shunts(anchor, 4, ratio)
    center = len(BAND) // 2
    if ratio == 1:
        assert abs(changes[labels.index('R220'), center]) < 1e-12
    topology = network(4, 1, .3, 1, 1, 42)
    response = probe_network(anchor, topology, changes)
    offsets, stiffness, damping = topology
    sites = 1 + offsets / anchor['quality']
    matrix = stiffness + 1j * damping + np.diag(anchor['quality'] * (sites ** 2 - 1) + 1j * sites)
    for index, delta in enumerate(changes):
        altered = matrix.copy()
        altered[1, 1] += delta[center]
        assert np.linalg.eigvalsh(altered.imag).min() > 0
        assert response[index, 0, center] == pytest.approx(np.linalg.inv(altered)[-1, 0])


def test_pickup_matches_nodal_equations():
    probes = np.array([90000., 116400.])
    zero, loaded = pickup(probes, 4, 1., 0.)
    np.testing.assert_array_equal(zero, 0)
    np.testing.assert_allclose(loaded[0], receive(probes, 4, 1e6, 100)[0])
    leak, transfer = pickup(probes, 4, .9, 10.)
    for index, frequency in enumerate(probes):
        angular = 2j * np.pi * frequency
        mutual = angular * 10e-12
        matrix = [[angular * 3.6e-9 + 2 * mutual + 1 / (22 + angular * 470e-6), -mutual],
                  [-mutual, angular * 4.1e-9 + 2 * mutual + 1e-6]]
        expected = np.linalg.solve(matrix, [[mutual, 0], [mutual, angular * 4e-9]])
        np.testing.assert_allclose([leak[1, index], transfer[1, index]], expected[1])