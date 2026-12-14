"""Physical and numerical controls for the PR #18 exploratory model."""

import numpy as np
import pytest
from pathlib import Path
from scipy.integrate import solve_ivp

from simulations.coupled_cassette import complex_envelope, evaluate_case, load_evidence, make_chain


def test_single_mode_decay_matches_q_over_pi_f():
    frequency, quality = 57050.0, 304.0
    chain = make_chain([frequency], [quality], coupling_to_linewidth=0)
    poles = 2 * np.pi * frequency * np.linalg.eigvals(chain.state_matrix)
    np.testing.assert_allclose(-1 / poles.real, quality / (np.pi * frequency), rtol=1e-12)
    np.testing.assert_allclose(chain.response([frequency])[0, 0, 0], -1j * quality)


@pytest.mark.parametrize("coupling", [0.01, 1, 10, 100])
@pytest.mark.parametrize("link_loss", [0, 1, 10])
def test_passivity_reciprocity_and_energy_identity(coupling, link_loss):
    chain = make_chain([56400, 57050, 56600], [94, 304, 270], coupling, link_loss,
                       gate_detuning_linewidths=2, gate_extra_damping=3)
    assert np.linalg.eigvalsh(chain.stiffness).min() > 0
    assert np.linalg.eigvalsh(chain.damping).min() > 0
    assert np.linalg.eigvals(chain.state_matrix).real.max() < 0
    response = chain.response(np.linspace(45000, 70000, 301))
    np.testing.assert_allclose(response, response.transpose(0, 2, 1), atol=1e-11)
    state = np.random.default_rng(18).normal(size=6)
    derivative = chain.state_matrix @ state
    energy_derivative = state[:3] @ chain.stiffness @ derivative[:3] + state[3:] @ derivative[3:]
    np.testing.assert_allclose(energy_derivative, -state[3:] @ chain.damping @ state[3:], atol=1e-13)
    history = chain.free_response(state, np.linspace(0, 0.005, 71))
    assert np.max(np.diff(chain.energy(history))) <= 1e-12


def test_broken_mechanical_path_leaves_only_explicit_feedthrough():
    chain = make_chain([57050] * 3, [304] * 3, coupling_to_linewidth=0)
    np.testing.assert_array_equal(chain.response([55000, 57050, 59000])[:, 2, 0], 0)
    direct = np.zeros((3, 3), dtype=complex)
    direct[2, 0] = 3 + 4j
    np.testing.assert_array_equal(chain.response([55000, 57050, 59000], direct)[:, 2, 0], 3 + 4j)


def test_middle_gate_changes_cross_port_transfer():
    open_chain = make_chain([57050] * 3, [304] * 3, 3)
    loaded_chain = make_chain([57050] * 3, [304] * 3, 3, gate_extra_damping=10)
    assert abs(open_chain.response([57050])[0, 2, 0]) > 2 * abs(loaded_chain.response([57050])[0, 2, 0])


def test_electronic_state_space_matches_independent_ode():
    chain = make_chain([56400, 57050, 56600], [94, 304, 270], 3, 0.3)
    interval = 0.0001
    transition, drive, observe, direct, _ = chain.discrete(interval)
    initial = np.random.default_rng(18).normal(size=6)
    force = np.array([1.0, -0.5, 0.2])
    generator = 2 * np.pi * chain.reference_hz * chain.state_matrix
    input_matrix = 2 * np.pi * chain.reference_hz * np.vstack([np.zeros((3, 3)), np.eye(3)])
    solution = solve_ivp(lambda time, state: generator @ state + input_matrix @ force,
                         (0, interval), initial, rtol=1e-10, atol=1e-12)
    predicted = transition @ initial + drive @ force
    np.testing.assert_allclose(predicted, solution.y[:, -1], rtol=2e-8, atol=2e-8)
    np.testing.assert_allclose(observe @ predicted + direct @ force, predicted[:3])


@pytest.mark.parametrize("value", [-1, np.nan, np.inf])
def test_rejects_nonpassive_or_nonfinite_parameters(value):
    for keyword in ["coupling_to_linewidth", "link_loss_to_intrinsic", "gate_extra_damping"]:
        with pytest.raises(ValueError):
            make_chain([57050] * 3, [304] * 3, **{keyword: value})


def test_rejects_invalid_frequency_and_quality():
    for frequencies, quality in [([], []), ([0], [304]), ([57050], [0]),
                                 ([57050], [np.nan]), ([57050j], [304]),
                                 ([57050, 56000], [304])]:
        with pytest.raises(ValueError):
            make_chain(frequencies, quality)


def test_passive_reduction_of_middle_damping():
    chain = make_chain([57050], [304], gate_damping_scale=1 / 1.15)
    poles = 2 * np.pi * chain.reference_hz * np.linalg.eigvals(chain.state_matrix)
    np.testing.assert_allclose(-1 / poles.real, 1.15 * 304 / (np.pi * 57050))
    for value in [0, -1, np.nan, np.inf]:
        with pytest.raises(ValueError):
            make_chain([57050], [304], gate_damping_scale=value)


def test_historical_calibration_preserves_exclusions_and_duplicate_control():
    evidence = load_evidence(Path(__file__).resolve().parents[1])
    assert evidence["historical_q"]["plate_I"]["input_records"] == 9
    assert evidence["historical_q"]["plate_I"]["retained_records"] == 8
    assert evidence["historical_q"]["25mm_short_wire"]["retained_records"] == 9
    assert sum(mode["passed_historical_cut"] for mode in evidence["ringdown_modes"]) == 9
    assert evidence["termination"]["verdict"] == "small"
    assert len(evidence["termination"]["gates"]) == 4
    stable = evidence["e3"]["historically_selected_stable"]
    expected_drift = np.linalg.norm([100, 200, 350, 50, 0])
    assert stable["mean_separation_over_drift"] == pytest.approx(769.2886655906783 / expected_drift)
    assert stable["minimum_separation_over_drift"] < 1
    assert max(stable["absolute_drift_in_linewidths"]) > 5


@pytest.mark.parametrize("phase", [0, 0.7, 2.5])
def test_phase_free_envelope_recovers_synthetic_amplitude(phase):
    sample_rate = 781250.0
    time = np.arange(3968) / sample_rate
    signal = 2.0 * np.cos(2 * np.pi * 58522.991 * time + phase) + 17.0
    envelope = complex_envelope(signal, 58522.991, sample_rate)
    np.testing.assert_allclose(abs(envelope[400:-400]), 2.0, atol=0.0001)


def test_sweep_keeps_disconnected_and_no_gate_controls():
    anchor = {"frequency_hz": 57050, "quality": 304, "window": "synthetic",
              "shift_linewidths": 0.1, "paired_tau_ratio": 1.065,
              "between_run_frequency_displacement_hz": 1.0}
    disconnected = evaluate_case(anchor, 0, 0, 0)
    assert disconnected["relative_cross_response_at_carrier"] == 0
    assert not disconnected["fixed_band_or_phase_screen"]
    assert disconnected["effective_complex_port_rank"] == pytest.approx(3)
    assert disconnected["frozen_three_input_decode_error_after_one_port_loss"] == pytest.approx(1 / np.sqrt(3))
    unchanged = evaluate_case(anchor, 3, 0, 0, gate_shift=0, gate_scale=1)
    assert unchanged["band_change_db"] == pytest.approx(0)
    assert unchanged["carrier_phase_change_deg"] == pytest.approx(0)
    assert not unchanged["fixed_band_or_phase_screen"]
    assert unchanged["orientation_sign_only_singular_error"] < 1e-12
    assert unchanged["reciprocity_relative_error"] < 1e-12


def test_dissipative_link_is_a_real_path_even_without_spring():
    anchor = {"frequency_hz": 57050, "quality": 304, "window": "synthetic",
              "shift_linewidths": 0.1, "paired_tau_ratio": 1.065,
              "between_run_frequency_displacement_hz": 1.0}
    connected = evaluate_case(anchor, 0, 1, 0)
    assert connected["relative_cross_response_at_carrier"] > 0
    assert connected["reciprocity_relative_error"] < 1e-12