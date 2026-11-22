"""Numerical falsification checks for the exploratory traveling-wave CAM."""

import numpy as np
import pytest
from dataclasses import replace

from scipy.special import ndtr

from simulations.traveling_wave_cam import (
    design_ceilings,
    distance_from_reference,
    make_codebook,
    make_filter_bank,
    measure_query_energy,
    noise_requirements,
    power_gain_bound,
    reference_relative_variance,
    simulate_lookup,
    simulate_reference_lookup,
)
from simulations.traveling_wave_energy import (
    CircuitBudget,
    circuit_energy,
    digital_index_budget,
    energy_protocol,
    exact_hash_lookup,
    passes_gate,
    simulate_coupled_lookup,
)
from simulations.wave_lookup_dynamics import (
    bitset_partial_lookup,
    optimal_passive_pulses,
    partial_candidate_sets,
    partial_queries,
    resonant_accumulator,
    simulate_accumulated_decision,
    simulate_partial_lookup,
)
from simulations.wave_switch_control import (
    FieldControlBudget,
    constrained_accumulation_case,
    control_energy,
    control_phase_response,
    field_routed_accumulator,
    hold_release_case,
    leaky_integrator,
    peak_limited_pulses,
)


@pytest.fixture
def keys():
    return np.array([
        [1, 1, -1, 1, -1, -1, 1, -1],
        [-1, 1, 1, -1, 1, -1, -1, 1],
        [1, -1, 1, 1, -1, 1, -1, -1],
    ])


@pytest.mark.parametrize("normalization", ["split", "shared"])
def test_peak_is_physical_convolution_and_signed_correlation(keys, normalization):
    bank = make_filter_bank(keys, normalization=normalization, transmission=0.4)
    peaks = bank.peak_response(keys, input_energy_j=3.0)
    expected = keys @ keys.T * np.sqrt(3.0 * 0.4 / (8 * bank.unscaled_power_bound))
    np.testing.assert_allclose(peaks, expected, atol=1e-12)
    for index, query in enumerate(keys):
        waveform = bank.full_response(query, input_energy_j=3.0)
        np.testing.assert_allclose(waveform[:, 7], peaks[index], atol=1e-12)
    np.testing.assert_array_equal(np.argmax(peaks.real, axis=1), np.arange(len(keys)))


@pytest.mark.parametrize("normalization", ["split", "shared"])
@pytest.mark.parametrize("phase_std", [0.0, 0.5])
def test_total_energy_is_passive_including_output_tail(keys, normalization, phase_std):
    bank = make_filter_bank(keys, normalization, 0.3, phase_std)
    random = np.random.default_rng(92)
    for query in np.vstack([keys, random.normal(size=(20, 8))]):
        output = bank.full_response(query, input_energy_j=2.0)
        input_energy = 2.0 * np.sum(np.abs(query) ** 2) / 8
        assert np.sum(np.abs(output) ** 2) <= 0.3 * input_energy * (1 + 1e-12)
    dense_power = np.sum(np.abs(np.fft.fft(bank.taps, n=131072, axis=1)) ** 2, axis=0)
    assert dense_power.max() <= 0.3 * (1 + 1e-12)


def test_bound_covers_between_grid_peaks():
    taps = np.random.default_rng(19).normal(size=(4, 13))
    taps = taps * np.exp(1j * np.random.default_rng(20).normal(size=taps.shape))
    coarse_bound = power_gain_bound(taps, oversampling=2)
    dense_power = np.sum(np.abs(np.fft.fft(taps, n=131072, axis=1)) ** 2, axis=0)
    assert coarse_bound >= dense_power.max()


def test_magnitude_readout_cannot_distinguish_complements(keys):
    key = keys[0]
    bank = make_filter_bank(np.array([-key, key]))
    peaks = bank.peak_response(key[None, :])[0]
    assert peaks[1].real > peaks[0].real
    assert abs(peaks[0]) == pytest.approx(abs(peaks[1]))


def test_linear_energy_scaling_and_zero_signal(keys):
    bank = make_filter_bank(keys)
    np.testing.assert_allclose(bank.peak_response(keys, 4), 2 * bank.peak_response(keys, 1))
    np.testing.assert_array_equal(bank.peak_response(keys, 0), np.zeros((3, 3)))
    np.testing.assert_array_equal(make_filter_bank(keys, transmission=0).peak_response(keys), np.zeros((3, 3)))


def test_repeated_keys_do_not_create_free_fanout(keys):
    single = make_filter_bank(keys[:1])
    repeated = make_filter_bank(np.repeat(keys[:1], 16, axis=0))
    first = single.peak_response(keys[:1])[0, 0]
    many = repeated.peak_response(keys[:1])[0]
    np.testing.assert_allclose(many, first / 4, atol=1e-12)


def test_one_tap_and_zero_taps():
    assert power_gain_bound(np.ones((4, 1))) == pytest.approx(4)
    assert power_gain_bound(np.zeros((2, 3))) == pytest.approx(0)
    bank = make_filter_bank(np.array([[1], [-1]]))
    assert np.sum(np.abs(bank.full_response(np.array([1]))) ** 2) == pytest.approx(1)


def test_keys_are_fixed_and_copied(keys):
    bank = make_filter_bank(keys, tap_phase_std_rad=0.2, seed=9)
    expected = bank.peak_response(keys)
    keys[0, 0] *= -1
    np.testing.assert_allclose(bank.peak_response(bank.keys), expected)
    with pytest.raises(ValueError):
        bank.keys[0, 0] = -1


@pytest.mark.parametrize("invalid", [[], [[0, 1]], [[1, np.nan]], [1, -1]])
def test_invalid_keys_are_rejected(invalid):
    with pytest.raises(ValueError):
        make_filter_bank(invalid)


@pytest.mark.parametrize("parameter,value", [
    ("transmission", -0.1), ("transmission", 1.1),
    ("tap_phase_std_rad", -1), ("normalization", "unbounded"),
])
def test_invalid_model_parameters_are_rejected(keys, parameter, value):
    with pytest.raises(ValueError):
        make_filter_bank(keys, **{parameter: value})


@pytest.mark.parametrize("family", ["random", "near_pairs"])
def test_codebooks_are_distinct_and_seeded(family):
    keys = make_codebook(16, 16, seed=47, family=family)
    np.testing.assert_array_equal(keys, make_codebook(16, 16, seed=47, family=family))
    assert len(np.unique(keys, axis=0)) == 16
    if family == "near_pairs":
        np.testing.assert_array_equal(np.count_nonzero(keys[::2] != keys[1::2], axis=1), np.ones(8))


def test_exact_lookup_bound_covers_all_binary_nonmatches(keys):
    bank = make_filter_bank(keys, tap_phase_std_rad=0.1, seed=91)
    requirements = noise_requirements(bank)
    queries = 2 * ((np.arange(256)[:, None] >> np.arange(8)) & 1) - 1
    scores = bank.peak_response(queries).real
    actual_matches = np.all(queries[:, None, :] == keys[None, :, :], axis=2)
    np.testing.assert_array_equal(scores >= requirements["exact_threshold_per_sqrt_energy"], actual_matches)
    expected_margin = min(
        np.min(scores[actual_matches] - requirements["exact_threshold_per_sqrt_energy"]),
        np.min(requirements["exact_threshold_per_sqrt_energy"] - scores[~actual_matches]),
    )
    assert expected_margin == pytest.approx(requirements["exact_threshold_margin_per_sqrt_energy"])


def test_known_key_recovery_is_easier_than_arbitrary_exact_lookup(keys):
    requirements = noise_requirements(make_filter_bank(keys))
    assert requirements["minimum_hamming_distance"] > 1
    assert requirements["exact_lookup_energy_over_N0_bound"] > requirements["known_key_energy_over_N0_bound"]


def test_noise_bound_scales_inversely_with_transmission(keys):
    original = noise_requirements(make_filter_bank(keys))
    attenuated = noise_requirements(make_filter_bank(keys, transmission=0.01))
    for metric in ("known_key_energy_over_N0_bound", "exact_lookup_energy_over_N0_bound"):
        assert attenuated[metric] == pytest.approx(original[metric] * 100)


def test_no_signal_has_no_finite_noise_bound(keys):
    requirements = noise_requirements(make_filter_bank(keys, transmission=0))
    assert requirements["known_key_energy_over_N0_bound"] is None
    assert requirements["exact_lookup_energy_over_N0_bound"] is None


def test_monte_carlo_matches_two_key_gaussian_probability():
    bank = make_filter_bank(np.array([[1, -1], [-1, 1]]))
    margin = noise_requirements(bank)["ranking_margin_per_sqrt_energy"]
    result = simulate_lookup(bank, 2.0, n_queries=20000, seed=41)
    expected = ndtr(np.sqrt(2.0) * margin / np.sqrt(2.0))
    assert result["known_key_top1"]["rate"] == pytest.approx(expected, abs=0.015)


def test_high_energy_resolves_exact_matches_and_hard_negatives(keys):
    result = simulate_lookup(make_filter_bank(keys), 1e12, n_queries=200, seed=10)
    assert result["known_key_top1"]["rate"] == 1
    assert result["known_key_exact_set"]["rate"] == 1
    assert result["absent_query_false_positive"]["rate"] == 0
    assert result["absent_query_false_positive"]["wilson_95"][1] > 0


def test_input_noise_is_not_removed_by_more_launch_energy(keys):
    bank = make_filter_bank(keys)
    result = simulate_lookup(bank, 1e12, n_queries=1000, source_noise_std=2, seed=12)
    assert result["known_key_top1"]["rate"] < 0.99


def test_simulations_are_deterministic_and_do_not_rewrite_keys(keys):
    bank = make_filter_bank(keys)
    first = simulate_lookup(bank, 100, n_queries=20, seed=43)
    second = simulate_lookup(bank, 100, n_queries=20, seed=43)
    assert first == second
    np.testing.assert_array_equal(bank.keys, keys)


@pytest.mark.parametrize("dimensions", [(0, 8), (5, 2), (1.5, 8)])
def test_invalid_codebooks_are_rejected(dimensions):
    with pytest.raises(ValueError):
        make_codebook(*dimensions, seed=1)


@pytest.mark.parametrize("parameter,value", [
    ("energy_over_N0", -1), ("energy_over_N0", np.nan),
    ("n_queries", 0), ("source_noise_std", -1),
])
def test_invalid_noise_experiments_are_rejected(keys, parameter, value):
    arguments = {"energy_over_N0": 10, "n_queries": 20}
    arguments[parameter] = value
    with pytest.raises(ValueError):
        simulate_lookup(make_filter_bank(keys), **arguments)


def test_design_ceilings_account_for_launch_efficiency_and_all_rows(keys):
    requirements = noise_requirements(make_filter_bank(keys))
    ceilings = design_ceilings(requirements, total_search_budget_j=1e-9, launch_efficiency=0.1)
    assert ceilings["receiver_selector_ceiling_j_per_word"] == pytest.approx(1e-9 / len(keys))
    for task in ("known_key", "exact_lookup"):
        ratio = requirements[f"{task}_energy_over_N0_bound"]
        noise = ceilings[f"{task}_sufficient_N0_j_ceiling"]
        assert ratio * noise / 0.1 == pytest.approx(1e-9)


@pytest.mark.parametrize("budget,efficiency", [(0, 0.1), (1, 0), (1, 1.1), (np.nan, 0.1)])
def test_invalid_design_budgets_are_rejected(keys, budget, efficiency):
    with pytest.raises(ValueError):
        design_ceilings(noise_requirements(make_filter_bank(keys)), budget, efficiency)


def test_source_noise_energy_is_counted(keys):
    clean = simulate_lookup(make_filter_bank(keys), 100, n_queries=100, seed=12)
    noisy = simulate_lookup(make_filter_bank(keys), 100, n_queries=100, source_noise_std=2, seed=12)
    assert clean["mean_actual_input_energy_over_N0"] == pytest.approx(100)
    assert noisy["mean_actual_input_energy_over_N0"] > 400


def test_reference_reconstructs_squared_distance_without_test_labels(keys):
    bank = make_filter_bank(keys, transmission=0.2)
    queries = np.random.default_rng(31).normal(size=(7, 8))
    peaks = bank.peak_response(queries, 23)
    norms = np.sum(queries ** 2, axis=1)
    distances = distance_from_reference(bank, peaks, norms, 23)
    expected = np.sum((queries[:, None, :] - keys[None, :, :]) ** 2, axis=2)
    np.testing.assert_allclose(distances, expected, atol=1e-12)


def test_reference_does_not_claim_to_correct_tap_phase_errors(keys):
    bank = make_filter_bank(keys, tap_phase_std_rad=0.3)
    with pytest.raises(ValueError, match="ideal signed taps"):
        distance_from_reference(bank, bank.peak_response(keys), np.full(3, 8), 1)


def test_reference_improves_rejection_but_cannot_change_ranking():
    bank = make_filter_bank(make_codebook(16, 64, seed=31))
    result = simulate_reference_lookup(bank, 1e10, n_queries=1000, seed=31)
    assert result["bank_energy_over_N0"] == pytest.approx(0.99e10)
    assert result["raw_score"]["known_key_top1"] == result["referenced_distance"]["known_key_top1"]
    assert result["referenced_distance"]["known_key_exact_set"]["rate"] > 0.99
    assert result["raw_score"]["absent_query_false_positive"]["rate"] > 0.05
    assert result["referenced_distance"]["absent_query_false_positive"]["rate"] < 0.01


def test_reference_precision_is_not_free():
    bank = make_filter_bank(make_codebook(16, 64, seed=31))
    precise = simulate_reference_lookup(bank, 1e10, n_queries=1000, seed=31)
    imprecise = simulate_reference_lookup(bank, 1e10, n_queries=1000, reference_relative_noise_std=0.1, seed=31)
    assert precise["referenced_distance"]["absent_query_false_positive"]["rate"] < 0.01
    assert imprecise["referenced_distance"]["absent_query_false_positive"]["rate"] > 0.2


@pytest.mark.parametrize("parameter,value", [
    ("energy_over_N0", 0), ("reference_tap_fraction", 0),
    ("reference_tap_fraction", 1), ("reference_relative_noise_std", -1),
])
def test_invalid_reference_parameters_are_rejected(keys, parameter, value):
    arguments = {"energy_over_N0": 10, "n_queries": 20}
    arguments[parameter] = value
    with pytest.raises(ValueError):
        simulate_reference_lookup(make_filter_bank(keys), **arguments)


def test_energy_reference_noise_matches_analytic_variance():
    queries = np.ones((40000, 16))
    result = measure_query_energy(queries, 100, 0.2, reference_noise_ratio=0.3, adc_bits=None, seed=52)
    relative_error = result["input_norm_squared"] / 16 - 1
    expected = reference_relative_variance(16, 100, 0.2, reference_noise_ratio=0.3)
    assert np.mean(relative_error) == pytest.approx(0, abs=0.005)
    assert np.var(relative_error) == pytest.approx(expected, rel=0.03)


def test_energy_reference_measures_actual_query_not_nominal_one():
    queries = np.array([[1, -1, 1, -1], [0.1, 0.2, 0.3, 0.4], [2, -1, 0, 1]])
    result = measure_query_energy(queries, 100, 0.1, reference_noise_ratio=0, adc_bits=None)
    np.testing.assert_allclose(result["input_norm_squared"], np.sum(queries ** 2, axis=1))


def test_more_tapped_energy_reduces_analog_reference_noise():
    original = reference_relative_variance(64, 1e8, 0.01)
    higher_energy = reference_relative_variance(64, 4e8, 0.01)
    larger_tap = reference_relative_variance(64, 1e8, 0.04)
    assert higher_energy == pytest.approx(larger_tap)
    assert higher_energy == pytest.approx(original / 4, rel=1e-4)


def test_reference_adc_resolution_creates_a_precision_floor():
    low = measure_query_energy(np.ones((2, 64)), 1e12, 0.01, adc_bits=6)
    high = measure_query_energy(np.ones((2, 64)), 1e12, 0.01, adc_bits=12)
    assert low["nominal_quantization_relative_rms"] > 0.005
    assert high["nominal_quantization_relative_rms"] < 0.0002


def test_reference_adc_clipping_is_reported():
    result = measure_query_energy(np.full((3, 4), 3.0), 100, 0.1, reference_noise_ratio=0)
    assert result["adc_clip_count"] == 3
    assert np.max(result["input_norm_squared"]) <= 8


@pytest.mark.parametrize("parameter,value", [
    ("energy_over_N0", 0), ("tap_fraction", 0), ("tap_fraction", 1),
    ("reference_noise_ratio", -1), ("adc_bits", 0), ("adc_bits", 25),
])
def test_invalid_energy_reference_parameters_are_rejected(parameter, value):
    arguments = {"energy_over_N0": 100, "tap_fraction": 0.1}
    arguments[parameter] = value
    with pytest.raises(ValueError):
        measure_query_energy(np.ones((2, 4)), **arguments)


def test_exact_hash_baseline_is_label_free_and_rejects_absent_words(keys):
    queries = np.vstack([keys, np.ones(8), -np.ones(8)])
    np.testing.assert_array_equal(exact_hash_lookup(keys, queries), [0, 1, 2, -1, -1])
    np.testing.assert_array_equal(exact_hash_lookup(keys[::-1], queries[:3]), [2, 1, 0])
    np.testing.assert_array_equal(exact_hash_lookup(keys, 0.2 * queries), [0, 1, 2, -1, -1])


def test_coupled_reference_and_hash_both_work_at_high_signal():
    bank = make_filter_bank(make_codebook(16, 64, seed=31))
    result = simulate_coupled_lookup(bank, 1e10, 0.01, 12, n_queries=1000, seed=52)
    for arm in ("referenced_distance", "digital_threshold_hash"):
        assert result[arm]["known_key_exact_set"]["rate"] > 0.99
        assert result[arm]["absent_query_false_positive"]["rate"] < 0.01
    assert result["reference_adc_clip_count"] == 0
    assert result["reference_measured_relative_rmse"] < 0.001


def test_circuit_budget_sums_all_declared_components():
    result = {"n_words": 256, "n_bits": 64, "adc_bits": 10, "mean_actual_input_energy_over_N0": 1e7}
    budget = CircuitBudget()
    energy = circuit_energy(result, budget)
    assert energy["components_j"]["launch"] == pytest.approx(1e-10)
    assert energy["components_j"]["reference_adc"] == pytest.approx(20e-15 * 1024)
    assert energy["components_j"]["selector"] == pytest.approx(255 * 0.2e-12)
    assert energy["total_j"] == pytest.approx(sum(energy["components_j"].values()))
    assert energy["physical_input_readout_j"] == pytest.approx(
        energy["total_j"] - energy["components_j"]["launch"] - energy["components_j"]["encoder"]
    )
    expensive = circuit_energy(result, replace(budget, idle_power_w=0.001, program_energy_j=1e-6,
                                              searches_per_program=1000, calibration_energy_j=2e-6,
                                              searches_per_calibration=1000))
    assert expensive["total_j"] - energy["total_j"] == pytest.approx(4e-9)


def test_reference_adc_energy_rises_with_precision():
    result = {"n_words": 16, "n_bits": 64, "adc_bits": 8, "mean_actual_input_energy_over_N0": 1e7}
    original = circuit_energy(result, CircuitBudget())
    result["adc_bits"] = 12
    precise = circuit_energy(result, CircuitBudget())
    assert precise["components_j"]["reference_adc"] == pytest.approx(original["components_j"]["reference_adc"] * 16)


def test_digital_budget_is_indexed_not_a_full_bank_scan():
    small = digital_index_budget(64, 64, 1e-12, 20e-15)
    large = digital_index_budget(1024, 64, 1e-12, 20e-15)
    assert large["total_j"] < 1.1 * small["total_j"]
    assert large["index_storage_bits_at_half_occupancy"] > 16 * small["index_storage_bits_at_half_occupancy"]


@pytest.mark.parametrize("field,value", [("row_noise_j", 0), ("launch_efficiency", 0),
                                        ("row_readout_j", -1), ("query_rate_hz", 0)])
def test_invalid_circuit_assumptions_are_rejected(field, value):
    result = {"n_words": 16, "n_bits": 64, "adc_bits": 8, "mean_actual_input_energy_over_N0": 1e7}
    with pytest.raises(ValueError):
        circuit_energy(result, replace(CircuitBudget(), **{field: value}))


def test_energy_protocol_locks_disjoint_seeds_and_complete_costs():
    protocol = energy_protocol()
    assert set(protocol["validation_seeds"]).isdisjoint(protocol["test_seeds"])
    assert protocol["test_queries_per_class"] >= 8192
    assert len(protocol["energy_ratios"]) * len(protocol["tap_fractions"]) * len(protocol["adc_bits"]) == 80
    assert protocol["selection_budget"]["reference_distribution_j_per_row"] > 0
    assert protocol["selection_budget"]["selector_j_per_node"] > 0


def test_confidence_gate_does_not_treat_small_zero_error_runs_as_proof():
    from simulations.traveling_wave_cam import _binomial_result

    def result(count):
        return {"reference_adc_clip_count": 0, "referenced_distance": {
            "known_key_exact_set": _binomial_result(count, count),
            "absent_query_false_positive": _binomial_result(0, count),
        }}

    assert not passes_gate(result(20))
    assert passes_gate(result(1024))
    clipped = result(1024)
    clipped["reference_adc_clip_count"] = 1
    assert not passes_gate(clipped)


def test_digital_receiver_is_not_a_free_noiseless_oracle():
    bank = make_filter_bank(make_codebook(16, 64, seed=31))
    strong = simulate_coupled_lookup(bank, 1e8, 0.01, 10, n_queries=1000, source_noise_std=0, seed=52)
    weak = simulate_coupled_lookup(bank, 1, 0.01, 10, n_queries=1000, source_noise_std=0, seed=52)
    assert strong["digital_receiver_noise_ratio"] == 1
    assert strong["digital_threshold_hash"]["known_key_exact_set"]["rate"] == 1
    assert weak["digital_threshold_hash"]["known_key_exact_set"]["rate"] < 0.1


@pytest.mark.parametrize("gain", [1.0, 1.01, 1.05])
@pytest.mark.parametrize("phase", [0.0, 0.2])
def test_echo_loop_accounts_for_input_output_loss_and_pump(gain, phase):
    pulses = np.random.default_rng(17).normal(size=100) / 10
    result = resonant_accumulator(pulses, phase_step_rad=phase, active_gain=gain, initial_amplitude=0.3)
    total_supplied = result["input_energy"] + result["initial_energy"] + result["minimum_pump_energy"]
    assert abs(result["energy_balance_residual"]) < 1e-11 * max(1, total_supplied)
    assert result["final_stored_energy"] <= total_supplied * (1 + 1e-12)
    if gain == 1:
        assert result["minimum_pump_energy"] == 0


def test_passive_accumulation_has_no_energy_creation():
    result = resonant_accumulator(np.full(100, 0.1), internal_loss_fraction=0)
    assert result["final_stored_energy"] > 0.5
    assert result["final_stored_energy"] <= 1
    assert result["linearly_stable"]


def test_powered_echo_amplifies_using_supply_energy():
    result = resonant_accumulator(np.full(100, 0.1), active_gain=1.05)
    assert not result["linearly_stable"]
    assert result["final_stored_energy"] > result["input_energy"]
    assert result["minimum_pump_energy"] > result["input_energy"]
    assert result["steps_to_one_percent_energy_without_input"] is None


def test_passive_pulse_shaping_matches_cauchy_schwarz_bound():
    count = 100
    retention = 0.99
    loss = 0.001
    pulses = optimal_passive_pulses(count, 1, retention, loss)
    result = resonant_accumulator(pulses, retention, loss)
    loop_squared = retention ** 2 * (1 - loss)
    expected = (1 - retention ** 2) * (1 - loop_squared ** count) / (1 - loop_squared)
    assert result["input_energy"] == pytest.approx(1)
    assert result["final_stored_energy"] == pytest.approx(expected)


def test_smaller_maintenance_pushes_trade_for_longer_reset():
    moderate = resonant_accumulator(np.zeros(1), retention_amplitude=0.9)
    high = resonant_accumulator(np.zeros(1), retention_amplitude=0.999)
    assert high["steady_input_energy_per_stored_energy_per_step"] < moderate["steady_input_energy_per_stored_energy_per_step"]
    assert high["steps_to_one_percent_energy_without_input"] > moderate["steps_to_one_percent_energy_without_input"]


def test_timed_pushes_need_phase_alignment():
    aligned = resonant_accumulator(np.full(100, 0.1))
    detuned = resonant_accumulator(np.full(100, 0.1), phase_step_rad=0.2)
    assert detuned["final_stored_energy"] < aligned["final_stored_energy"] / 10


@pytest.mark.parametrize("parameter,value", [("retention_amplitude", 1), ("internal_loss_fraction", -0.1),
                                          ("active_gain", 0.9), ("phase_step_rad", np.nan)])
def test_invalid_echo_models_are_rejected(parameter, value):
    with pytest.raises(ValueError):
        resonant_accumulator(np.ones(4), **{parameter: value})


@pytest.mark.parametrize("radius", [0, 1, 2])
def test_bitset_partial_search_matches_exhaustive_distance(radius):
    import itertools

    keys = make_codebook(12, 4, seed=97)
    queries = np.array(list(itertools.product((-1, 0, 1), repeat=4)))
    expected = partial_candidate_sets(keys, queries, radius)
    actual = bitset_partial_lookup(keys, queries, radius)
    np.testing.assert_array_equal(actual["candidates"], expected)


def test_partial_queries_omit_inputs_before_any_transform(keys):
    queries = partial_queries(keys, n_queries=30, visible_bits=3, seed=91)
    np.testing.assert_array_equal(np.count_nonzero(queries, axis=1), np.full(60, 3))
    assert np.isin(queries, (-1, 0, 1)).all()
    expected = partial_candidate_sets(keys, queries)
    assert np.all(np.any(expected[:30], axis=1))


def test_ambiguity_is_reported_as_a_set_not_a_wrong_parent():
    keys = np.array([[1, 1, 1], [1, 1, -1], [-1, -1, -1]])
    queries = np.array([[1, 1, 0], [0, 0, 0], [-1, 1, 0]])
    expected = np.array([[True, True, False], [True, True, True], [False, False, False]])
    np.testing.assert_array_equal(partial_candidate_sets(keys, queries), expected)
    np.testing.assert_array_equal(bitset_partial_lookup(keys, queries)["candidates"], expected)


def test_partial_physical_lookup_does_not_use_hidden_energy():
    bank = make_filter_bank(make_codebook(16, 64, seed=39))
    partial = simulate_partial_lookup(bank, visible_bits=16, n_queries=200, source_noise_std=0, seed=82)
    full = simulate_partial_lookup(bank, visible_bits=64, n_queries=200, source_noise_std=0, seed=82)
    assert partial["mean_actual_packet_energy_over_N0"] == pytest.approx(full["mean_actual_packet_energy_over_N0"] / 4)
    for arm in ("physical_reference", "digital_bitset", "digital_soft_distance"):
        assert partial[arm]["exact_candidate_set"]["rate"] == 1


def test_partial_noise_does_not_make_bitsets_require_enumerating_completions():
    bank = make_filter_bank(make_codebook(256, 64, seed=31))
    result = simulate_partial_lookup(bank, visible_bits=4, n_queries=100, seed=79)
    assert result["digital_bitset"]["ambiguous_query_count"] > 0
    assert result["digital_mean_posting_word_reads"] <= 4 * 4
    assert result["digital_bitset"]["exact_candidate_set"]["rate"] == 1


def test_equal_energy_accumulation_has_no_free_discrimination_gain():
    result = simulate_accumulated_decision(0.99, 100, 1000, 0.1, seed=47)
    assert result["recovery_energy_fraction"] <= 1
    assert result["accumulated_error_analytic"] >= result["one_direct_read_error_analytic"]
    assert result["one_direct_read_error"]["rate"] == pytest.approx(result["one_direct_read_error_analytic"], abs=0.005)
    assert result["repeated_direct_reads_error"]["rate"] == pytest.approx(result["one_direct_read_error_analytic"], abs=0.005)
    assert result["accumulated_read_error"]["rate"] == pytest.approx(result["accumulated_error_analytic"], abs=0.005)


def test_boundary_switch_releases_only_the_remaining_stored_energy():
    hold = resonant_accumulator(np.zeros(100), retention_amplitude=0.999, initial_amplitude=1)
    release = resonant_accumulator(np.zeros(10), retention_amplitude=0.2, initial_amplitude=hold["states"][-1])
    assert release["output_energy"] > 0.99 * hold["final_stored_energy"]
    total = hold["output_energy"] + hold["internal_loss_energy"] + release["output_energy"] + release["internal_loss_energy"] + release["final_stored_energy"]
    assert total == pytest.approx(1)


def test_field_phase_routes_without_mechanical_motion_or_signal_gain():
    phases = np.r_[np.zeros(50), np.pi]
    result = field_routed_accumulator(np.zeros(51), phases, internal_loss_fraction=0, initial_amplitude=1)
    np.testing.assert_allclose(result["states"][:50], 1)
    np.testing.assert_allclose(result["outputs"][:50], 0)
    assert result["output_energy"] == pytest.approx(1)
    assert result["final_stored_energy"] == pytest.approx(0)
    assert result["energy_balance_residual"] == pytest.approx(0, abs=1e-12)


@pytest.mark.parametrize("visibility", [1.0, 0.99, 0.5])
def test_field_coupler_retains_energy_balance_with_imperfect_contrast(visibility):
    random = np.random.default_rng(41)
    inputs = random.normal(size=100) + 1j * random.normal(size=100)
    phases = random.uniform(-np.pi, np.pi, size=100)
    result = field_routed_accumulator(inputs, phases, visibility, 0.01, 0.3)
    assert result["energy_balance_residual"] == pytest.approx(0, abs=1e-10)
    assert result["final_stored_energy"] <= result["input_energy"] + result["initial_energy"]


def test_field_contrast_leaks_even_without_internal_loss():
    result = field_routed_accumulator(np.zeros(1000), np.zeros(1000), visibility=0.99,
                                      internal_loss_fraction=0, initial_amplitude=1)
    assert result["final_stored_energy"] == pytest.approx(0.995 ** 1000)
    assert result["final_stored_energy"] < 0.01


def test_finite_control_response_delays_opening():
    instant = control_phase_response(np.full(10, np.pi), response_steps=0)
    slow = control_phase_response(np.full(10, np.pi), response_steps=10)
    assert np.all(slow < instant)
    assert np.all(np.diff(slow) > 0)


def test_peak_limited_pulse_optimizer_obeys_both_constraints():
    weights = 0.99 ** np.arange(99, -1, -1)
    pulses = peak_limited_pulses(weights, total_energy=1, peak_energy_per_step=0.015)
    assert np.max(np.abs(pulses) ** 2) <= 0.015 * (1 + 1e-12)
    assert np.sum(np.abs(pulses) ** 2) == pytest.approx(1)
    uniform = np.full(100, 0.1)
    assert abs(np.dot(weights, pulses)) >= abs(np.dot(weights, uniform))


def test_unconstrained_peak_limit_recovers_matched_pulses():
    weights = (0.99 * np.sqrt(0.999)) ** np.arange(99, -1, -1)
    actual = peak_limited_pulses(weights, 1, 1)
    expected = optimal_passive_pulses(100, 1, 0.99, 0.001)
    np.testing.assert_allclose(actual, expected, atol=1e-12)


def test_finite_time_peak_constraint_limits_available_energy():
    pulses = peak_limited_pulses(np.ones(10), total_energy=1, peak_energy_per_step=0.01)
    assert np.sum(np.abs(pulses) ** 2) == pytest.approx(0.1)
    np.testing.assert_array_equal(peak_limited_pulses(np.zeros(10), 1, 0.01), np.zeros(10))


def test_electronic_integrator_can_implement_same_linear_operator():
    retention = 0.99
    loss = 0.001
    inputs = np.random.default_rng(44).normal(size=100)
    wave = resonant_accumulator(inputs, retention, loss)["states"][-1]
    electronic = leaky_integrator(inputs, retention * np.sqrt(1 - loss), np.sqrt(1 - retention ** 2))
    assert electronic == pytest.approx(wave)


def test_capacitive_field_cycle_has_no_free_charging():
    energy = control_energy("capacitive_field", 1e-6, FieldControlBudget())
    assert energy["total_j"] == pytest.approx(9e-12)
    recovered = control_energy("capacitive_field", 1e-6, replace(FieldControlBudget(), recoverable_fraction=0.5))
    assert recovered["total_j"] == pytest.approx(4.5e-12)


def test_magnetic_and_pump_controls_pay_for_maintained_field():
    budget = FieldControlBudget()
    coil = control_energy("coil_field", 100e-9, budget)
    pump = control_energy("pump_wave", 100e-9, budget)
    assert coil["switching_j"] == pytest.approx(5e-12)
    assert coil["maintained_field_j"] == pytest.approx(100e-12)
    assert pump["total_j"] == pytest.approx(1e-9)


def test_latched_control_is_not_continuously_pumped():
    short = control_energy("latched_field", 100e-9, FieldControlBudget())
    long = control_energy("latched_field", 1, FieldControlBudget())
    assert short["total_j"] == long["total_j"] == 2e-12


def test_hold_release_metrics_include_leakage_and_response_time():
    ideal = hold_release_case(100, 10, 1, 0, 0, 0)
    limited = hold_release_case(100, 10, 0.99, 0.001, 10, 0.01)
    assert ideal["retrieved_energy"] == pytest.approx(1)
    assert limited["retrieved_energy"] < ideal["retrieved_energy"]
    assert limited["energy_balance_residual"] == pytest.approx(0, abs=1e-12)
    assert limited["control_return_steps_to_one_percent_phase"] == 47


def test_equal_noise_peak_limited_electronic_and_wave_decisions_match():
    result = constrained_accumulation_case(100, 0.99, 0.001, 0.015, seed=47)
    assert result["operator_difference"] < 1e-12
    assert result["wave_errors"] == result["electronic_errors"]
    assert result["actual_peak_energy"] <= 0.015 * (1 + 1e-12)
    assert result["actual_input_energy"] <= 1 + 1e-12


@pytest.mark.parametrize("field,value", [("capacitance_f", -1), ("recoverable_fraction", 1.1),
                                        ("pump_source_efficiency", 0), ("driver_cycle_j", np.nan)])
def test_invalid_field_energy_assumptions_are_rejected(field, value):
    with pytest.raises(ValueError):
        control_energy("capacitive_field", 1e-6, replace(FieldControlBudget(), **{field: value}))


def test_peak_optimizer_handles_long_fast_decay_without_extreme_brackets():
    weights = 0.9 ** np.arange(999, -1, -1)
    pulses = peak_limited_pulses(weights, 1, 0.01)
    assert np.sum(np.abs(pulses) ** 2) == pytest.approx(1)
    assert np.max(np.abs(pulses) ** 2) <= 0.01 * (1 + 1e-12)


def test_field_hold_matches_closed_form_loss_budget():
    row = hold_release_case(1000, 10, 0.999, 1e-5, 0, 0.01)
    survival = (1 - 1e-5) * (1 + 0.999 * np.cos(0.01)) / 2
    assert row["energy_after_hold"] == pytest.approx(survival ** 1000)


@pytest.mark.parametrize("energy", [-1, np.nan, np.inf])
def test_invalid_accumulation_energy_cannot_report_zero_errors(energy):
    with pytest.raises(ValueError, match="total_energy_over_N0"):
        simulate_accumulated_decision(0.99, 10, energy, 0.1, n_trials=100)


def test_zero_energy_accumulation_is_chance_not_invalid():
    result = simulate_accumulated_decision(0.99, 10, 0, 0.1, seed=47)
    assert result["one_direct_read_error_analytic"] == pytest.approx(0.5)
    assert result["accumulated_error_analytic"] == pytest.approx(0.5)
    assert result["one_direct_read_error"]["rate"] == pytest.approx(0.5, abs=0.02)


@pytest.mark.parametrize("lookup", [partial_candidate_sets, bitset_partial_lookup])
def test_binary_partial_lookup_does_not_discard_imaginary_inputs(lookup):
    keys = np.array([[1, -1], [-1, 1]])
    with pytest.raises(ValueError, match="real-valued"):
        lookup(keys, np.array([[1 + 5j, -1]]))
    with pytest.raises(ValueError, match="real-valued"):
        lookup(keys + 1j, keys[:1])


def test_partial_query_generation_rejects_complex_keys():
    with pytest.raises(ValueError, match="real-valued"):
        partial_queries(np.array([[1 + 1j, -1]]), 10, 1, seed=1)