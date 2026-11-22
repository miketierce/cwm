"""Conditional energy and receiver study for passive traveling-wave lookup.

This module reuses the passive FIR model without treating its feasibility
bounds as a fabricated device. Absolute noise, loss, efficiency and circuit
energy are explicit unmeasured assumptions. Digital lookup is an actual exact
hash lookup on the same noisy input after sign decisions; its energy model
is a separate operation-count envelope, not a Python timing/energy claim.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from simulations import traveling_wave_cam

from simulations.traveling_wave_cam import (
    PassiveFilterBank,
    _binomial_result,
    _finite_matrix,
    _lookup_batch,
    _score_lookup,
    distance_from_reference,
    make_codebook,
    make_filter_bank,
    measure_query_energy,
)


def exact_hash_lookup(keys: np.ndarray, observed_queries: np.ndarray) -> np.ndarray:
    """Threshold identical observed inputs and return exact stored-key indices.

Index construction depends only on stored keys, not query labels. This
baseline does not solve noisy-nearest-neighbor search: it solves binary exact
lookup, which is the task used by the current positive/hard-negative tests.
"""
    keys = _finite_matrix(keys, "keys")
    queries = _finite_matrix(observed_queries, "observed_queries")
    if queries.shape[1] != keys.shape[1] or not np.isin(keys, (-1, 1)).all():
        raise ValueError("keys must be binary and query/key dimensions must agree")
    if np.any(queries.imag):
        raise ValueError("binary threshold baseline requires real observed inputs")
    packed_keys = np.packbits(keys.real > 0, axis=1)
    index = {row.tobytes(): position for position, row in enumerate(packed_keys)}
    if len(index) != len(keys):
        raise ValueError("this baseline requires distinct stored keys")
    packed_queries = np.packbits(queries.real >= 0, axis=1)
    return np.array([index.get(row.tobytes(), -1) for row in packed_queries], dtype=int)


def simulate_coupled_lookup(
    bank: PassiveFilterBank,
    energy_over_N0: float,
    tap_fraction: float,
    adc_bits: int,
    n_queries: int = 1024,
    source_noise_std: float = 0.1,
    reference_noise_ratio: float = 1.0,
    residual_row_gain_std: float = 0.0,
    seed: int = 0,
    digital_receiver_noise_ratio: float = 1.0,
) -> dict:
    """Compare raw, energy-referenced and indexed lookup on paired inputs.

Residual receiver gain errors are fixed per bank, after wave propagation and
additive detector noise. The decoder retains nominal calibration. They do not
change the stored keys and are not a new per-query randomness source.
"""
    if not np.isfinite(residual_row_gain_std) or residual_row_gain_std < 0:
        raise ValueError("residual_row_gain_std must be finite and nonnegative")
    if not np.isfinite(tap_fraction) or not 0 < tap_fraction < 1:
        raise ValueError("tap_fraction must be in (0, 1)")
    if not np.isfinite(digital_receiver_noise_ratio) or digital_receiver_noise_ratio < 0:
        raise ValueError("digital_receiver_noise_ratio must be finite and nonnegative")
    bank_energy = energy_over_N0 * (1 - tap_fraction)
    targets, inputs, samples, _ = _lookup_batch(bank, bank_energy, n_queries, source_noise_std, seed)
    reference = measure_query_energy(inputs, energy_over_N0, tap_fraction, reference_noise_ratio, adc_bits, seed + 10000)
    gains = 1 + np.random.default_rng(seed + 20000).normal(0, residual_row_gain_std, size=len(bank.keys))
    samples = samples * gains
    distances = distance_from_reference(bank, samples, reference["input_norm_squared"], bank_energy)
    distance_threshold = bank.keys.shape[1] * source_noise_std ** 2 + 2
    matched = _score_lookup(-distances, targets, -distance_threshold)
    digital_inputs = inputs + np.random.default_rng(seed + 30000).normal(
        0, np.sqrt(bank.keys.shape[1] * digital_receiver_noise_ratio / energy_over_N0), size=inputs.shape,
    )
    digital_predictions = exact_hash_lookup(bank.keys, digital_inputs)
    positive_correct = np.count_nonzero(digital_predictions[:n_queries] == targets)
    negative_false_accepts = np.count_nonzero(digital_predictions[n_queries:] >= 0)
    return {
        "n_words": len(bank.keys),
        "n_bits": bank.keys.shape[1],
        "energy_over_N0": energy_over_N0,
        "mean_actual_input_energy_over_N0": float(
            energy_over_N0 * np.mean(np.sum(inputs ** 2, axis=1)) / bank.keys.shape[1]
        ),
        "bank_transmission": bank.transmission,
        "tap_fraction": tap_fraction,
        "adc_bits": adc_bits,
        "reference_noise_ratio": reference_noise_ratio,
        "digital_receiver_noise_ratio": digital_receiver_noise_ratio,
        "source_noise_std": source_noise_std,
        "residual_row_gain_std": residual_row_gain_std,
        "seed": seed,
        "reference_analog_relative_rms": float(reference["nominal_analog_relative_rms"]),
        "reference_quantization_relative_rms": float(reference["nominal_quantization_relative_rms"]),
        "reference_measured_relative_rmse": float(np.sqrt(np.mean(
            ((reference["input_norm_squared"] - np.sum(inputs ** 2, axis=1)) / bank.keys.shape[1]) ** 2
        ))),
        "reference_adc_clip_count": reference["adc_clip_count"],
        "referenced_distance": matched,
        "digital_threshold_hash": {
            "known_key_exact_set": _binomial_result(int(positive_correct), n_queries),
            "absent_query_false_positive": _binomial_result(int(negative_false_accepts), n_queries),
        },
    }


@dataclass(frozen=True)
class CircuitBudget:
    """Unmeasured scenario parameters; not specifications of a real circuit."""

    row_noise_j: float = 1e-18
    launch_efficiency: float = 0.1
    reference_fom_j_per_conversion_step: float = 20e-15
    reference_frontend_j: float = 10e-12
    row_readout_j: float = 1e-12
    reference_distribution_j_per_row: float = 0.05e-12
    selector_j_per_node: float = 0.2e-12
    encoder_j_per_bit: float = 0.2e-12
    control_j: float = 10e-12
    idle_power_w: float = 0.0
    query_rate_hz: float = 1e6
    program_energy_j: float = 0.0
    searches_per_program: float = 1e6
    calibration_energy_j: float = 0.0
    searches_per_calibration: float = 1e6


def circuit_energy(result: dict, budget: CircuitBudget) -> dict:
    """Sum charged readout costs and launch energy for a simulated result.

Reference ADC energy uses the declared Walden-form scaling F*2^bits for one
scalar conversion, not one conversion per input bit. Per-row sensing includes
the signed detection/comparison; distribution and address selection are extra.
The assumed row noise and frontend energy are not technology-coupled here.
"""
    parameters = asdict(budget)
    if any(not np.isfinite(value) or value < 0 for value in parameters.values()):
        raise ValueError("budget parameters must be finite and nonnegative")
    if not 0 < budget.launch_efficiency <= 1 or budget.row_noise_j <= 0:
        raise ValueError("noise energy and launch efficiency must be positive")
    if min(budget.query_rate_hz, budget.searches_per_program, budget.searches_per_calibration) <= 0:
        raise ValueError("amortization denominators must be positive")
    count = result["n_words"]
    width = result["n_bits"]
    components = {
        "launch": result["mean_actual_input_energy_over_N0"] * budget.row_noise_j / budget.launch_efficiency,
        "reference_adc": budget.reference_fom_j_per_conversion_step * 2 ** result["adc_bits"],
        "reference_frontend": budget.reference_frontend_j,
        "row_readout": count * budget.row_readout_j,
        "reference_distribution": count * budget.reference_distribution_j_per_row,
        "selector": (count - 1) * budget.selector_j_per_node,
        "encoder": width * budget.encoder_j_per_bit,
        "control": budget.control_j,
        "idle_amortized": budget.idle_power_w / budget.query_rate_hz,
        "program_amortized": budget.program_energy_j / budget.searches_per_program,
        "calibration_amortized": budget.calibration_energy_j / budget.searches_per_calibration,
    }
    total = sum(components.values())
    return {
        "parameters": parameters,
        "components_j": components,
        "total_j": total,
        "physical_input_readout_j": total - components["launch"] - components["encoder"],
    }


def digital_index_budget(
    n_words: int,
    n_bits: int,
    energy_per_word_operation_j: float,
    energy_per_read_bit_j: float,
    input_decision_j_per_bit: float = 0.0,
    assumed_probes: float = 2.0,
) -> dict:
    """Conditional digital exact-index budget, not a measured implementation.

Assume 16 word operations per 64-bit key word for hashing, the declared number
of entry probes, full-key verification per probe, and a 50%-full hash table.
These are disclosed operation-count assumptions, not Python-dict internals.
Both memory-access and arithmetic energy are varied by the study. A digital
input needs no analog decision; a physical input must charge that conversion.
"""
    if not isinstance(n_words, int) or not isinstance(n_bits, int) or min(n_words, n_bits) < 1:
        raise ValueError("digital dimensions must be positive integers")
    values = (energy_per_word_operation_j, energy_per_read_bit_j, input_decision_j_per_bit, assumed_probes)
    if any(not np.isfinite(value) or value < 0 for value in values) or assumed_probes < 1:
        raise ValueError("digital costs must be finite and nonnegative and probes at least one")
    word_count = (n_bits + 63) // 64
    address_bits = max(1, (n_words - 1).bit_length())
    entry_bits = n_bits + address_bits + 1
    components = {
        "hash": 16 * word_count * energy_per_word_operation_j,
        "entry_reads": assumed_probes * entry_bits * energy_per_read_bit_j,
        "key_verification": assumed_probes * word_count * energy_per_word_operation_j,
        "input_decisions": n_bits * input_decision_j_per_bit,
    }
    return {
        "assumed_probes": assumed_probes,
        "energy_per_word_operation_j": energy_per_word_operation_j,
        "energy_per_read_bit_j": energy_per_read_bit_j,
        "input_decision_j_per_bit": input_decision_j_per_bit,
        "index_storage_bits_at_half_occupancy": 2 * n_words * entry_bits,
        "components_j": components,
        "total_j": sum(components.values()),
    }


def passes_gate(result: dict, error_target: float = 0.01) -> bool:
    """Preliminary per-condition Wilson gate; not a familywise reliability claim."""
    if not np.isfinite(error_target) or not 0 < error_target < 0.5:
        raise ValueError("error_target must be in (0, 0.5)")
    metrics = result["referenced_distance"]
    return bool(
        metrics["known_key_exact_set"]["wilson_95"][0] >= 1 - error_target
        and metrics["absent_query_false_positive"]["wilson_95"][1] <= error_target
        and result["reference_adc_clip_count"] == 0
    )


def energy_protocol(seed: int = 20261122, n_queries: int = 1024) -> dict:
    if not isinstance(n_queries, int) or n_queries < 512:
        raise ValueError("n_queries must be at least 512 for the preliminary gate")
    return {
        "status": "EXPLORATORY_SIMULATION_NOT_DEVICE_VALIDATION",
        "seed": seed,
        "validation_seeds": [seed + offset for offset in range(3)],
        "test_seeds": [seed + 1000 + offset for offset in range(3)],
        "validation_queries_per_class": n_queries,
        "test_queries_per_class": max(8192, n_queries),
        "n_words": 256,
        "n_bits": 64,
        "families": ["random", "near_pairs"],
        "energy_ratios": [1e5, 1e6, 1e7, 1e8, 1e9],
        "tap_fractions": [0.001, 0.01, 0.05, 0.2],
        "adc_bits": [6, 8, 10, 12],
        "source_noise_std": 0.1,
        "reference_noise_ratio": 1.0,
        "digital_receiver_noise_ratio": 1.0,
        "error_target": 0.01,
        "selection_rule": "All validation seeds pass Wilson gates; minimize mean conditional energy, then E/N0, tap, bits.",
        "selection_budget": asdict(CircuitBudget(query_rate_hz=5e5)),
        "stress_conditions": [
            {"name": "nominal", "gain_std": 0.0, "source_std": 0.1, "reference_ratio": 1.0, "transmission": 1.0},
            {"name": "gain_0.1pct", "gain_std": 0.001, "source_std": 0.1, "reference_ratio": 1.0, "transmission": 1.0},
            {"name": "gain_0.5pct", "gain_std": 0.005, "source_std": 0.1, "reference_ratio": 1.0, "transmission": 1.0},
            {"name": "gain_1pct", "gain_std": 0.01, "source_std": 0.1, "reference_ratio": 1.0, "transmission": 1.0},
            {"name": "reference_noise_x10", "gain_std": 0.0, "source_std": 0.1, "reference_ratio": 10.0, "transmission": 1.0},
            {"name": "loss_10dB", "gain_std": 0.0, "source_std": 0.1, "reference_ratio": 1.0, "transmission": 0.1},
            {"name": "source_50pct", "gain_std": 0.0, "source_std": 0.5, "reference_ratio": 1.0, "transmission": 1.0},
        ],
        "unmeasured": [
            "physical nonvolatile key writing and retention", "passive shared-network realization and insertion loss",
            "row noise versus sensing energy", "actual launch efficiency", "actual reference integrator and ADC efficiency",
            "calibration bias and drift", "clock and phase-reference cost", "physical-input conversion cost",
            "programming, idle and calibration amortization", "digital hardware operation and memory-read energy",
            "radiation qualification, shielding, thermal control and packaging",
        ],
    }


def run_energy_study(protocol: dict) -> dict:
    """Select using validation only, then expose all predefined held-out stresses."""
    validation = []
    choices = []
    held_out = []
    budget = CircuitBudget(**protocol["selection_budget"])
    for family in protocol["families"]:
        candidates = []
        banks = {seed: make_filter_bank(make_codebook(protocol["n_words"], protocol["n_bits"], seed, family))
                 for seed in protocol["validation_seeds"]}
        for ratio in protocol["energy_ratios"]:
            for fraction in protocol["tap_fractions"]:
                for bits in protocol["adc_bits"]:
                    rows = []
                    for code_seed, bank in banks.items():
                        result = simulate_coupled_lookup(
                            bank, ratio, fraction, bits, protocol["validation_queries_per_class"],
                            protocol["source_noise_std"], protocol["reference_noise_ratio"], seed=code_seed + 200,
                            digital_receiver_noise_ratio=protocol["digital_receiver_noise_ratio"],
                        )
                        result.update({"family": family, "codebook_seed": code_seed, "split": "validation"})
                        result["gate_pass"] = passes_gate(result, protocol["error_target"])
                        result["conditional_energy"] = circuit_energy(result, budget)
                        rows.append(result)
                        validation.append(result)
                    if all(row["gate_pass"] for row in rows):
                        candidates.append({
                            "family": family, "energy_over_N0": ratio, "tap_fraction": fraction, "adc_bits": bits,
                            "mean_validation_energy_j": float(np.mean([row["conditional_energy"]["total_j"] for row in rows])),
                        })
            print(f"Validation: {family}, E/N0={ratio:g}", flush=True)
        if not candidates:
            choices.append({"family": family, "status": "NO_VALIDATION_CONFIGURATION_PASSED"})
            continue
        winner = min(candidates, key=lambda row: (row["mean_validation_energy_j"], row["energy_over_N0"],
                                                  row["tap_fraction"], row["adc_bits"]))
        winner["status"] = "SELECTED_ON_VALIDATION_ONLY"
        winner["passing_configurations"] = len(candidates)
        choices.append(winner)
        for condition in protocol["stress_conditions"]:
            for code_seed in protocol["test_seeds"]:
                bank = make_filter_bank(make_codebook(protocol["n_words"], protocol["n_bits"], code_seed, family),
                                        transmission=condition["transmission"])
                result = simulate_coupled_lookup(
                    bank, winner["energy_over_N0"], winner["tap_fraction"], winner["adc_bits"],
                    protocol["test_queries_per_class"], condition["source_std"], condition["reference_ratio"],
                    condition["gain_std"], seed=code_seed + 200,
                    digital_receiver_noise_ratio=protocol["digital_receiver_noise_ratio"],
                )
                result.update({"family": family, "codebook_seed": code_seed, "condition": condition["name"], "split": "test"})
                result["gate_pass"] = passes_gate(result, protocol["error_target"])
                result["conditional_energy"] = circuit_energy(result, budget)
                held_out.append(result)
            print(f"Held out: {family}, {condition['name']}", flush=True)

    cost_sweep = []
    for result in held_out:
        if result["condition"] != "nominal":
            continue
        for row_noise in (1e-20, 1e-18, 1e-16):
            for row_readout in (0.1e-12, 1e-12, 10e-12):
                for efficiency in (0.1, 0.5):
                    parameters = dict(protocol["selection_budget"], row_noise_j=row_noise,
                                      row_readout_j=row_readout, launch_efficiency=efficiency)
                    energy = circuit_energy(result, CircuitBudget(**parameters))
                    cost_sweep.append({"family": result["family"], "codebook_seed": result["codebook_seed"], **energy})
    digital_budgets = []
    for word_energy in (0.1e-12, 1e-12, 10e-12):
        for bit_energy in (10e-15, 100e-15, 1000e-15):
            for ingress_energy in (0.0, 0.2e-12):
                digital_budgets.append(digital_index_budget(protocol["n_words"], protocol["n_bits"], word_energy,
                                                          bit_energy, ingress_energy))
    return {
        "status": protocol["status"], "schema_version": 2, "protocol": protocol,
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
        "source_hashes": {
            "traveling_wave_energy.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "traveling_wave_cam.py": hashlib.sha256(Path(traveling_wave_cam.__file__).read_bytes()).hexdigest(),
        },
        "validation": validation, "choices": choices, "held_out": held_out,
        "conditional_cost_sweep": cost_sweep, "digital_budget_envelopes": digital_budgets,
    }


def render_energy_report(study: dict) -> str:
    protocol = study["protocol"]
    lines = [
        "# Energy-coupled traveling-wave lookup", "",
        "**EXPLORATORY SIMULATION. No device, radiation tolerance, physical retention or energy advantage is demonstrated.**", "",
        "## What changed", "",
        "The previous reference study assigned reference precision independently of tap power. Here the reference is a noisy",
        "I/Q energy integrator followed by a finite-resolution scalar ADC. The detector statistics are noncentral chi-square,",
        "including signal/noise cross terms and integrated noise energy. Known mean noise energy is subtracted; bias calibration is assumed.",
        "For a clean D-symbol packet, relative reference variance is 4*r/E_ref + 4*D*(r/E_ref)^2, with E_ref in units of row-detector N0.",
        "Reference ADC quantization and clipping are simulated. Noise factor r, frontend efficiency and row noise remain assumptions.", "",
        "A second change is a binary threshold plus exact hash lookup on the same noisy input. Its index is built only from stored keys.",
        "It also has its own signed receiver noise: variance N0 per input-symbol measurement before thresholding. It receives the unsplit",
        "input packet, so symbol-referred variance is D/(E/N0). Neither a perfect source read nor arbitrary noiseless ADCs are assumed.",
        "The energy of that receiver is still an unmeasured cost assumption, and digital-native inputs do not require this analog path.",
        "This tests exact binary lookup, not general analog similarity search or noisy nearest-neighbor recovery.", "",
        "## Protocol and reproducibility", "",
        "`protocol.json` was written before the campaign, with local timestamps only. It contains all candidate settings, seeds and gates.",
        "The validation stage uses three codebook seeds. Candidates must have a Wilson 95% lower bound >=99% on positive exact success,",
        "a Wilson 95% upper bound <=1% on absent-query false accepts, and no reference ADC clipping on every validation seed.",
        "The least-energy passing candidate under the explicitly assumed selection budget is frozen before three different test seeds.",
        "This 1% gate is preliminary and not space-grade reliability. Wilson intervals are per condition, not familywise intervals.",
        "Only two families of synthetic 256-key, 64-bit banks are studied: random keys and keys with one-bit-away stored neighbors.",
        "Conditions share random seeds for paired comparisons; do not pool conditions as independent observations.", "",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider",
        f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.traveling_wave_energy --seed {protocol['seed']} --queries {protocol['validation_queries_per_class']} --output data/results/traveling_wave_cam/energy_coupled_rerun",
        "```", "",
        "The result bundle also includes the exact two modules under `snapshot/simulations/`; run from `snapshot/` to use them.",
        "The JSON records their SHA-256 hashes and environment versions. Existing output bundles are never overwritten.", "",
        "## Frozen operating points", "",
        "Selection uses N0=1e-18 J, launch efficiency 10%, and the circuit assumptions below. Those are illustrative, not measured.",
        "Different circuit costs can choose a different optimum. Test data never select or retune this operating point.", "",
        "| Family | Passing validation settings | E/N0 | Tap (%) | Reference ADC bits | Conditional validation energy (nJ) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for choice in study["choices"]:
        if choice["status"] != "SELECTED_ON_VALIDATION_ONLY":
            lines.append(f"| {choice['family']} | none | - | - | - | - |")
        else:
            lines.append(f"| {choice['family']} | {choice['passing_configurations']} | {choice['energy_over_N0']:.3g} | "
                         f"{100 * choice['tap_fraction']:g} | {choice['adc_bits']} | {1e9 * choice['mean_validation_energy_j']:.4f} |")
    lines += [
        "", "## Held-out results", "",
        "Ranges span the three independent held-out codebooks; each has "
        f"{protocol['test_queries_per_class']} positive and as many one-bit-away absent queries.",
        "Source-noise standard deviation is 0.1 relative to +/-1 symbols except in the 0.5 stress case.",
        "Receiver gain errors are fixed per row with the specified Gaussian standard deviation. Ideal signed taps are still assumed.",
        "The loss stress charges 10 dB in the bank without increasing launch energy. The decoder knows that uniform attenuation.",
        "The source-50% stress assumes its variance is known for the fixed analytic distance threshold; it is not blind drift testing.", "",
        "| Family | Condition | Analog exact success (%) | Analog false accept (%) | Hash exact success (%) | Hash false accept (%) | Analog gates passed |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for family in protocol["families"]:
        for condition in protocol["stress_conditions"]:
            rows = [row for row in study["held_out"] if row["family"] == family and row["condition"] == condition["name"]]
            if not rows:
                continue
            ranges = []
            for arm in ("referenced_distance", "digital_threshold_hash"):
                for metric in ("known_key_exact_set", "absent_query_false_positive"):
                    rates = [100 * row[arm][metric]["rate"] for row in rows]
                    ranges.append(f"{min(rates):.3f}-{max(rates):.3f}")
            lines.append(f"| {family} | {condition['name']} | " + " | ".join(ranges) +
                         f" | {sum(row['gate_pass'] for row in rows)}/{len(rows)} |")
    lines += ["", "![Held-out errors](energy_lookup.png)", "", "## Conditional circuit budget", "",
              "Every number in this section is a model input or consequence, not measured chip energy.", "",
              "| Component | Assumed cost |", "| --- | --- |"]
    for parameter, value in protocol["selection_budget"].items():
        lines.append(f"| {parameter} | {value:.6g} |")
    lines += [
        "", "Reference conversion costs F*2^bits joules for one scalar conversion. This is a Walden-form cost model,",
        "not a claim that an ADC with that resolution, noise, speed and energy exists. The I/Q integration frontend is charged separately.",
        "Per-row readout includes signed sensing/comparison. Reference distribution and an N-1-node address selector are additional.",
        "Program, calibration and idle terms are zero in the optimistic active-search table; they are unmeasured, not physically absent.",
        "At 500,000 queries/s, 1 mW idle adds 2 nJ/search. A 1 uJ rewrite every 1,000 searches adds 1 nJ/search.",
        "The assumed query rate is below the 64-symbol FIR's 787,000 isolated packets/s at 10 ns/symbol, but peripheral timing is unverified.", "",
        "| Family, nominal held out | Launch (nJ) | Reference ADC + frontend (pJ) | All row readout (pJ) | Distribution + selector (pJ) | Total (nJ) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for family in protocol["families"]:
        rows = [row for row in study["held_out"] if row["family"] == family and row["condition"] == "nominal"]
        if not rows:
            continue
        components = [row["conditional_energy"]["components_j"] for row in rows]
        med = lambda *fields: float(np.median([sum(part[field] for field in fields) for part in components]))
        total = np.median([row["conditional_energy"]["total_j"] for row in rows])
        lines.append(f"| {family} | {1e9 * med('launch'):.4f} | {1e12 * med('reference_adc', 'reference_frontend'):.2f} | "
                     f"{1e12 * med('row_readout'):.2f} | {1e12 * med('reference_distribution', 'selector'):.2f} | {1e9 * total:.4f} |")
    lines += [
        "", "## Digital comparison and break-even", "",
        "The executed functional baseline adds its own physical receiver noise, thresholds the observed input, packs bits and uses a Python dictionary for exact lookup.",
        "Its results are not attributed to a physical CAM or to nonvolatile Python memory. A real digital implementation needs persistent",
        "storage or a restored/cached index; cold-start, radiation protection and update costs are not measured for either architecture.",
        "The separate energy envelope assumes 16 word operations per 64-bit word for hashing, two full-entry probes and key verification.",
        "It is an operation-count model, not a timing or power measurement of Python's dictionary implementation.",
        "A 50%-occupied 256-key, 64-bit index takes 37,376 modeled bits including key, 8-bit address and validity flag; ECC is extra.",
        "Word-operation cost spans 0.1-10 pJ; entry-read cost spans 10-1000 fJ/bit; ingress decisions cost either zero for digital input",
        "or an assumed 0.2 pJ/bit for a physical input. These ranges are sensitivity assumptions, not confidence intervals.", "",
        "Input boundaries must match: analog total_j assumes digital-native queries and charges encoding and wave launch. For an",
        "already-physical input, physical_input_readout_j excludes those two external-source terms from the analog budget too.",
        "Only that readout subtotal should be compared with the physical-ingress digital column, at the same incoming signal energy.", "",
        "| Word operation (pJ) | Read bit (fJ) | Digital-input index (pJ/search) | With physical ingress (pJ/search) |",
        "| --- | --- | --- | --- |",
    ]
    for word_energy in (0.1e-12, 1e-12, 10e-12):
        for bit_energy in (10e-15, 100e-15, 1000e-15):
            base = digital_index_budget(256, 64, word_energy, bit_energy)
            ingress = digital_index_budget(256, 64, word_energy, bit_energy, 0.2e-12)
            lines.append(f"| {1e12 * word_energy:g} | {1e15 * bit_energy:g} | {1e12 * base['total_j']:.2f} | {1e12 * ingress['total_j']:.2f} |")
    lines += [
        "", "The analog cost sweep varies N0 from 1e-20 to 1e-16 J, readout from 0.1 to 10 pJ/row, and launch efficiency from 10% to 50%.",
        "Costs are recomputed at the frozen operating point, not reoptimized for each scenario. Noise and sensing energy are not yet",
        "tied to a real technology, so combinations may be physically unattainable. Full per-component results are in the JSON.",
        "", "| Family | Minimum conditional analog cost (pJ) | Maximum (nJ) | Minimum with zero launch cost, fixed other overheads (pJ) |",
        "| --- | --- | --- | --- |",
    ]
    for family in protocol["families"]:
        rows = [row for row in study["conditional_cost_sweep"] if row["family"] == family]
        if rows:
            minimum = min(row["total_j"] for row in rows)
            maximum = max(row["total_j"] for row in rows)
            floor = min(row["total_j"] - row["components_j"]["launch"] for row in rows)
            lines.append(f"| {family} | {1e12 * minimum:.2f} | {1e9 * maximum:.2f} | {1e12 * floor:.2f} |")
    lines += [
        "", "A conditional analog value below a conditional digital value is a candidate design constraint, not a demonstrated win.",
        "The stronger functional question is whether binary thresholding already solves the declared workload without analog correlation.",
        "That comparison should steer the next workload choice; no more complex workload is claimed to have been solved by this study.",
        "", "## Open requirements", "",
        "- Calibrate the noise/energy tradeoff and gain stability of a real signed receiver and reference integrator.",
        "- Design or replace the per-row readout and selector; their O(number of keys) cost does not disappear with a shared reference.",
        "- Test actual persistent programming and retention separately from the fixed-key simulation.",
        "- Use an orbital workload and matched input domain before choosing exact indexing versus analog candidate retrieval.",
        "- Do not infer radiation hardness or commercial value from these signal and circuit-budget models.",
        "", "Unmeasured: " + "; ".join(protocol["unmeasured"]) + ".", "",
    ]
    return "\n".join(lines)


def plot_energy_study(study: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(1, 2, figsize=(13, 4.8), constrained_layout=True)
    labels = [condition["name"] for condition in study["protocol"]["stress_conditions"]]
    for axis, family in zip(axes, study["protocol"]["families"]):
        for arm, color, offset in (("referenced_distance", "#167d9a", -0.18), ("digital_threshold_hash", "#ba3854", 0.18)):
            means = []
            for label in labels:
                rows = [row for row in study["held_out"] if row["family"] == family and row["condition"] == label]
                errors = [(1 - row[arm]["known_key_exact_set"]["rate"] + row[arm]["absent_query_false_positive"]["rate"]) / 2
                          for row in rows]
                means.append(100 * np.mean(errors) if errors else np.nan)
            axis.bar(np.arange(len(labels)) + offset, means, width=0.36, color=color, label=arm)
        axis.set_xticks(np.arange(len(labels)))
        axis.set_xticklabels(labels, rotation=35, ha="right", fontsize=8)
        axis.set_title(f"256 x 64, {family}")
        axis.set_ylabel("Mean positive/negative query error (%)")
        axis.legend(fontsize=8)
        axis.grid(axis="y", alpha=0.2)
    figure.suptitle("Held-out exact lookup: energy-coupled reference versus threshold + hash")
    figure.savefig(output / "energy_lookup.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261122)
    parser.add_argument("--queries", type=int, default=1024)
    parser.add_argument("--output", type=Path, default=Path("data/results/traveling_wave_cam/energy_coupled"))
    arguments = parser.parse_args()
    protocol = energy_protocol(arguments.seed, arguments.queries)
    output = arguments.output
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Choose an empty result directory; preserving {output}")
    output.mkdir(parents=True, exist_ok=True)
    snapshot = output / "snapshot" / "simulations"
    snapshot.mkdir(parents=True)
    (snapshot / "__init__.py").write_text("", encoding="utf-8")
    for source in (Path(__file__), Path(traveling_wave_cam.__file__)):
        (snapshot / source.name).write_bytes(source.read_bytes())
    (output / "protocol.json").write_text(json.dumps(protocol, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    study = run_energy_study(protocol)
    (output / "summary.json").write_text(json.dumps(study, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    plot_energy_study(study, output)
    (output / "report.md").write_text(render_energy_report(study), encoding="utf-8")
    print(f"Saved {len(study['validation'])} validation cases and {len(study['held_out'])} held-out cases to {output}")


if __name__ == "__main__":
    main()