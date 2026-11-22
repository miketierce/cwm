"""Exploratory wave-lookup dynamics: partial information and energy-accounted echoes.

The resonant accumulator uses a unitary input/output coupler, explicit internal
loss and an optional powered amplifier. It is an ideal scalar-mode model, not
a new memory material or a demonstration of physical nonvolatile programming.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import scipy
from scipy.special import ndtr

from simulations import traveling_wave_cam
from simulations.traveling_wave_cam import (
    PassiveFilterBank,
    _binomial_result,
    _finite_matrix,
    distance_from_reference,
    make_codebook,
    make_filter_bank,
    measure_query_energy,
)


def resonant_accumulator(
    inputs: np.ndarray,
    retention_amplitude: float = 0.99,
    internal_loss_fraction: float = 0.001,
    phase_step_rad: float = 0.0,
    active_gain: float = 1.0,
    initial_amplitude: complex = 0.0,
) -> dict:
    """Evolve one mode with all wave amplitudes in square-root-energy units.

Internal loss acts first, then an optional ideal powered amplifier, then a
unitary two-port coupler mixes the mode with the next injected pulse. Reflected
output is retained in the energy balance. Amplifier-added energy is only a
minimum pump requirement: electrical inefficiency, added noise, saturation,
control and readout are not modeled. No passive gain is hidden in coupling.
"""
    inputs = np.asarray(inputs, dtype=np.complex128)
    if inputs.ndim != 1 or not len(inputs) or not np.isfinite(inputs).all():
        raise ValueError("inputs must be a finite nonempty one-dimensional array")
    if not np.isfinite(retention_amplitude) or not 0 <= retention_amplitude < 1:
        raise ValueError("retention_amplitude must be in [0, 1)")
    if not np.isfinite(internal_loss_fraction) or not 0 <= internal_loss_fraction <= 1:
        raise ValueError("internal_loss_fraction must be in [0, 1]")
    if not np.isfinite(active_gain) or active_gain < 1:
        raise ValueError("active_gain must be finite and at least one")
    if not np.isfinite(phase_step_rad) or not np.isfinite(initial_amplitude):
        raise ValueError("phase and initial amplitude must be finite")
    coupling = np.sqrt(1 - retention_amplitude ** 2)
    propagation = np.sqrt(1 - internal_loss_fraction) * np.exp(1j * phase_step_rad)
    loop = retention_amplitude * active_gain * propagation
    state = complex(initial_amplitude)
    states = []
    outputs = []
    losses = []
    pumps = []
    for pulse in inputs:
        losses.append(internal_loss_fraction * abs(state) ** 2)
        surviving = propagation * state
        pumps.append((active_gain ** 2 - 1) * abs(surviving) ** 2)
        amplified = active_gain * surviving
        outputs.append(-coupling * amplified + retention_amplitude * pulse)
        state = retention_amplitude * amplified + coupling * pulse
        if not np.isfinite(state):
            raise ValueError("linear feedback overflowed; this model has no saturation")
        states.append(state)
    input_energy = float(np.sum(np.abs(inputs) ** 2))
    initial_energy = float(abs(initial_amplitude) ** 2)
    output_energy = float(np.sum(np.abs(outputs) ** 2))
    loss_energy = float(np.sum(losses))
    pump_energy = float(np.sum(pumps))
    final_energy = float(abs(state) ** 2)
    stable = abs(loop) < 1
    reset_steps = (int(np.ceil(np.log(0.01) / (2 * np.log(abs(loop)))))
                   if 0 < abs(loop) < 1 else (1 if abs(loop) == 0 else None))
    return {
        "states": np.array(states),
        "outputs": np.array(outputs),
        "input_energy": input_energy,
        "initial_energy": initial_energy,
        "output_energy": output_energy,
        "internal_loss_energy": loss_energy,
        "minimum_pump_energy": pump_energy,
        "final_stored_energy": final_energy,
        "energy_balance_residual": input_energy + initial_energy + pump_energy - output_energy - loss_energy - final_energy,
        "loop_amplitude_magnitude": float(abs(loop)),
        "linearly_stable": bool(stable),
        "steps_to_one_percent_energy_without_input": reset_steps,
        "steady_input_energy_per_stored_energy_per_step": float(abs(1 - loop) ** 2 / coupling ** 2) if stable else None,
        "retention_amplitude": retention_amplitude,
        "internal_loss_fraction": internal_loss_fraction,
        "phase_step_rad": phase_step_rad,
        "active_gain": active_gain,
    }


def optimal_passive_pulses(
    count: int,
    total_energy: float,
    retention_amplitude: float,
    internal_loss_fraction: float = 0.0,
) -> np.ndarray:
    """Time-reversed decay maximizes final mode amplitude at fixed input energy.

This noiseless, exactly known-mode construction is an upper-bound control,
not a feedback-trained waveform or a claim that all key-bank modes share it.
"""
    if not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive integer")
    if not np.isfinite(total_energy) or total_energy < 0:
        raise ValueError("total_energy must be finite and nonnegative")
    if not np.isfinite(retention_amplitude) or not 0 <= retention_amplitude < 1:
        raise ValueError("retention_amplitude must be in [0, 1)")
    if not np.isfinite(internal_loss_fraction) or not 0 <= internal_loss_fraction <= 1:
        raise ValueError("internal_loss_fraction must be in [0, 1]")
    loop = retention_amplitude * np.sqrt(1 - internal_loss_fraction)
    weights = loop ** np.arange(count - 1, -1, -1)
    return weights * np.sqrt(total_energy / np.sum(weights ** 2))


def _real_matrix(values: np.ndarray, name: str) -> np.ndarray:
    array = _finite_matrix(values, name)
    if np.any(array.imag):
        raise ValueError(f"{name} must be real-valued")
    return array.real


def partial_candidate_sets(keys: np.ndarray, queries: np.ndarray, radius: int = 0) -> np.ndarray:
    """All keys within radius on visible +/-1 symbols; zero means an erasure."""
    keys = _real_matrix(keys, "keys")
    queries = _real_matrix(queries, "queries")
    if keys.shape[1] != queries.shape[1] or not np.isin(keys, (-1, 1)).all():
        raise ValueError("keys must be binary and dimensions must agree")
    if not np.isin(queries, (-1, 0, 1)).all():
        raise ValueError("queries must contain only -1, 0 and +1")
    if not isinstance(radius, int) or radius < 0:
        raise ValueError("radius must be a nonnegative integer")
    visible = np.count_nonzero(queries, axis=1)
    mismatches = (visible[:, None] - queries @ keys.T) / 2
    return mismatches <= radius


def partial_queries(keys: np.ndarray, n_queries: int, visible_bits: int, seed: int, radius: int = 0) -> np.ndarray:
    """Half enrolled-derived, half random queries; hide inputs before any transform.

Enrolled-derived queries receive exactly radius visible bit substitutions.
Gold outputs are full candidate sets, not the chosen parent key. Random queries
may also have valid matches, especially when few bits are visible.
"""
    keys = _real_matrix(keys, "keys")
    if not np.isin(keys, (-1, 1)).all():
        raise ValueError("keys must contain only -1 and +1")
    if not isinstance(n_queries, int) or n_queries < 1:
        raise ValueError("n_queries must be a positive integer")
    if not isinstance(visible_bits, int) or not 0 <= visible_bits <= keys.shape[1]:
        raise ValueError("visible_bits must lie between zero and key length")
    if not isinstance(radius, int) or not 0 <= radius <= visible_bits:
        raise ValueError("radius must be between zero and visible_bits")
    random = np.random.default_rng(seed)
    count, width = keys.shape
    queries = np.vstack([keys[random.integers(count, size=n_queries)], random.choice((-1, 1), size=(n_queries, width))])
    order = np.argsort(random.random(queries.shape), axis=1)
    mask = np.zeros(queries.shape, dtype=bool)
    np.put_along_axis(mask, order[:, :visible_bits], True, axis=1)
    if radius:
        changed = order[:n_queries, :radius]
        np.put_along_axis(queries[:n_queries], changed, -np.take_along_axis(queries[:n_queries], changed, axis=1), axis=1)
    return queries * mask


def bitset_partial_lookup(keys: np.ndarray, queries: np.ndarray, radius: int = 0) -> dict:
    """Exact wildcard/radius search using bit-sliced postings and Python integers.

State d holds candidates with exactly d mismatches so far. All layers are
updated with AND/OR operations; no enumeration of completions is needed.
Word-operation counts are conservative 64-bit equivalents, not CPU timings.
The visible mask is known to both physical and digital paths and costs must
include supplying that side information in a real implementation.
"""
    keys = _real_matrix(keys, "keys")
    queries = _real_matrix(queries, "queries")
    if keys.shape[1] != queries.shape[1] or not np.isin(keys, (-1, 1)).all():
        raise ValueError("keys must be binary and dimensions must agree")
    if not np.isin(queries, (-1, 0, 1)).all() or not isinstance(radius, int) or radius < 0:
        raise ValueError("queries must be ternary and radius a nonnegative integer")
    all_keys = (1 << len(keys)) - 1
    postings = [sum(1 << int(index) for index in np.flatnonzero(keys[:, bit] > 0)) for bit in range(keys.shape[1])]
    masks = []
    word_operations = []
    posting_reads = []
    for query in queries:
        visible = np.flatnonzero(query)
        if radius >= len(visible):
            masks.append(all_keys)
            word_operations.append(0)
            posting_reads.append(0)
            continue
        states = [all_keys] + [0] * radius
        operations = 0
        reads = 0
        for bit in visible:
            matching = postings[int(bit)] if query[bit] > 0 else all_keys ^ postings[int(bit)]
            mismatching = all_keys ^ matching
            words = (len(keys) + 63) // 64
            reads += words
            operations += words * (2 + 3 * radius)
            for distance in range(radius, 0, -1):
                states[distance] = (states[distance] & matching) | (states[distance - 1] & mismatching)
            states[0] &= matching
            if not any(states):
                break
        answer = 0
        for state in states:
            answer |= state
        operations += words * len(states)
        masks.append(answer)
        word_operations.append(operations)
        posting_reads.append(reads)
    candidates = np.array([[(mask >> index) & 1 for index in range(len(keys))] for mask in masks], dtype=bool)
    return {"candidates": candidates, "word_operations": np.array(word_operations), "posting_word_reads": np.array(posting_reads)}


def _set_metrics(predicted: np.ndarray, expected: np.ndarray) -> dict:
    counts = np.count_nonzero(expected, axis=1)
    correct = np.all(predicted == expected, axis=1)
    empty = counts == 0
    return {
        "exact_candidate_set": _binomial_result(int(np.count_nonzero(correct)), len(correct)),
        "empty_query_false_accept": (_binomial_result(int(np.count_nonzero(np.any(predicted[empty], axis=1))),
                                                       int(np.count_nonzero(empty))) if np.any(empty) else None),
        "mean_candidate_count": float(np.mean(counts)),
        "empty_query_count": int(np.count_nonzero(empty)),
        "unique_query_count": int(np.count_nonzero(counts == 1)),
        "ambiguous_query_count": int(np.count_nonzero(counts > 1)),
    }


def simulate_partial_lookup(
    bank: PassiveFilterBank,
    visible_bits: int,
    radius: int = 0,
    n_queries: int = 1024,
    energy_over_N0: float = 1e8,
    source_noise_std: float = 0.1,
    residual_gain_std: float = 0.0,
    seed: int = 0,
) -> dict:
    """Physical erasure queries versus hard bitsets and a soft digital control.

The source mask removes hidden inputs before excitation and before noise.
Noisy inactive source slots are not simulated; receiver noise remains present.
Visible-symbol amplitude is fixed, so packet energy drops with visible count.
The reference is fixed at a 1% tap and 8-bit scalar ADC before any queries.
The analog decision requires all match-line bits, not only a winner address.
"""
    if not np.isfinite(energy_over_N0) or energy_over_N0 <= 0:
        raise ValueError("energy_over_N0 must be finite and positive")
    if any(not np.isfinite(value) or value < 0 for value in (source_noise_std, residual_gain_std)):
        raise ValueError("noise and gain errors must be finite and nonnegative")
    queries = partial_queries(bank.keys, n_queries, visible_bits, seed, radius)
    expected = partial_candidate_sets(bank.keys, queries, radius)
    mask = queries != 0
    random = np.random.default_rng(seed + 100)
    inputs = (queries + random.normal(0, source_noise_std, size=queries.shape)) * mask
    bank_energy = energy_over_N0 * 0.99
    samples = bank.peak_response(inputs, bank_energy).real + random.normal(size=(len(inputs), len(bank.keys)))
    samples *= 1 + np.random.default_rng(seed + 200).normal(0, residual_gain_std, size=len(bank.keys))
    reference = measure_query_energy(inputs, energy_over_N0, 0.01, adc_bits=8, seed=seed + 300)
    distances = distance_from_reference(bank, samples, reference["input_norm_squared"], bank_energy)
    distances -= bank.keys.shape[1] - visible_bits
    threshold = visible_bits * source_noise_std ** 2 + 4 * radius + 2
    physical = distances <= threshold

    received = inputs + random.normal(0, np.sqrt(bank.keys.shape[1] / energy_over_N0), size=inputs.shape)
    received *= mask
    hard_queries = np.where(received >= 0, 1, -1) * mask
    digital = bitset_partial_lookup(bank.keys, hard_queries, radius)
    digital_distances = np.sum(received ** 2, axis=1)[:, None] + visible_bits - 2 * received @ bank.keys.T
    soft = digital_distances <= threshold
    return {
        "visible_bits": visible_bits, "radius": radius, "n_words": len(bank.keys), "n_bits": bank.keys.shape[1],
        "energy_over_N0": energy_over_N0, "source_noise_std": source_noise_std, "residual_gain_std": residual_gain_std,
        "seed": seed, "queries_per_source_class": n_queries,
        "mean_actual_packet_energy_over_N0": float(energy_over_N0 * np.mean(np.sum(inputs ** 2, axis=1)) / bank.keys.shape[1]),
        "reference_adc_clip_count": reference["adc_clip_count"],
        "physical_reference": _set_metrics(physical, expected),
        "digital_bitset": _set_metrics(digital["candidates"], expected),
        "digital_soft_distance": _set_metrics(soft, expected),
        "digital_mean_word_operations": float(np.mean(digital["word_operations"])),
        "digital_mean_posting_word_reads": float(np.mean(digital["posting_word_reads"])),
        "index_bits": int(bank.keys.size),
    }


def simulate_accumulated_decision(
    retention_amplitude: float,
    rounds: int,
    total_energy_over_N0: float,
    margin_per_sqrt_energy: float,
    n_trials: int = 20000,
    internal_loss_fraction: float = 0.001,
    phase_step_rad: float = 0.0,
    seed: int = 0,
) -> dict:
    """Best-case accumulation of a known signed pairwise score before one read.

The cavity is downstream of the same bank, uses ideal matched pulse shaping,
and has no extra bath noise or electronic costs. Independent direct reads use
the same total input energy and their correct combined detector-noise variance.
One direct full-energy read is also compared. Source noise is omitted, so this
is an optimistic discrimination bound, not an end-to-end CAM implementation.
"""
    if not isinstance(n_trials, int) or n_trials < 1:
        raise ValueError("n_trials must be a positive integer")
    if not np.isfinite(total_energy_over_N0) or total_energy_over_N0 < 0:
        raise ValueError("total_energy_over_N0 must be finite and nonnegative")
    if not np.isfinite(margin_per_sqrt_energy) or margin_per_sqrt_energy <= 0:
        raise ValueError("margin_per_sqrt_energy must be finite and positive")
    pulses = optimal_passive_pulses(rounds, 1, retention_amplitude, internal_loss_fraction)
    capture = resonant_accumulator(pulses, retention_amplitude, internal_loss_fraction, phase_step_rad)
    recovery_gain = abs(capture["states"][-1])
    random = np.random.default_rng(seed)
    ideal_difference = margin_per_sqrt_energy * np.sqrt(total_energy_over_N0)
    direct = ideal_difference + np.sqrt(2) * random.normal(size=n_trials)
    per_round_difference = ideal_difference / np.sqrt(rounds)
    sum_of_direct_reads = rounds * per_round_difference + np.sqrt(2 * rounds) * random.normal(size=n_trials)
    accumulated = recovery_gain * ideal_difference + np.sqrt(2) * random.normal(size=n_trials)
    return {
        "retention_amplitude": retention_amplitude, "rounds": rounds,
        "phase_step_rad": phase_step_rad, "internal_loss_fraction": internal_loss_fraction,
        "total_energy_over_N0": total_energy_over_N0, "margin_per_sqrt_energy": margin_per_sqrt_energy,
        "recovery_energy_fraction": float(recovery_gain ** 2),
        "one_direct_read_error": _binomial_result(int(np.count_nonzero(direct < 0)), n_trials),
        "repeated_direct_reads_error": _binomial_result(int(np.count_nonzero(sum_of_direct_reads < 0)), n_trials),
        "accumulated_read_error": _binomial_result(int(np.count_nonzero(accumulated < 0)), n_trials),
        "one_direct_read_error_analytic": float(ndtr(-ideal_difference / np.sqrt(2))),
        "accumulated_error_analytic": float(ndtr(-recovery_gain * ideal_difference / np.sqrt(2))),
        "settling_reset_steps": capture["steps_to_one_percent_energy_without_input"],
    }


def dynamics_protocol(seed: int = 20261122, queries: int = 2048) -> dict:
    if not isinstance(queries, int) or queries < 1:
        raise ValueError("queries must be a positive integer")
    return {
        "status": "EXPLORATORY_SIMULATION_NOT_DEVICE_VALIDATION", "seed": seed,
        "codebook_seeds": [seed + 3000 + offset for offset in range(3)],
        "n_words": 256, "n_bits": 64, "queries_per_source_class": queries,
        "visible_bits": [4, 8, 16, 32, 64], "radii": [0, 1, 2], "families": ["random", "near_pairs"],
        "profiles": [
            {"name": "nominal", "source_noise_std": 0.1, "gain_std": 0.0},
            {"name": "gain_0.5pct", "source_noise_std": 0.1, "gain_std": 0.005},
            {"name": "source_50pct", "source_noise_std": 0.5, "gain_std": 0.0},
        ],
        "energy_over_N0_full_query": 1e8, "reference_tap": 0.01, "reference_adc_bits": 8,
        "accumulator_retentions": [0.0, 0.9, 0.99, 0.999],
        "accumulator_rounds": [1, 10, 100, 1000],
        "accumulator_losses": [0.0, 0.001, 0.01],
        "decision_phases_rad": [0.0, 0.01, 0.1],
        "decision_trials": 20000,
        "assumptions": [
            "The task is full wildcard/Hamming-radius candidate retrieval, not unique-parent recovery.",
            "Hidden source slots are zero before excitation; visibility mask is available to both paths.",
            "Fixed symbol amplitude: partial queries cost proportionately less launch energy, no hidden renormalization.",
            "Analog readout returns every candidate flag; no free winner-take-all or compressed address selector is assumed.",
            "The bit-sliced digital index is a functional baseline with word-operation counts, not a measured circuit.",
            "Soft digital distances use independently noisy observed inputs; source variance is assumed known in both distance thresholds.",
            "Scalar accumulator has a unitary coupler, explicit internal loss and minimum amplifier energy; no saturation or amplifier noise.",
            "Accumulator discrimination is an optimistic pairwise-score bound, not a physical bank with synchronized accumulators.",
            "No material-specific programming, retention, radiation qualification, magnetic switching or heat engine is simulated.",
        ],
    }


def run_dynamics_study(protocol: dict) -> dict:
    partial = []
    for family in protocol["families"]:
        banks = {seed: make_filter_bank(make_codebook(protocol["n_words"], protocol["n_bits"], seed, family))
                 for seed in protocol["codebook_seeds"]}
        for radius in protocol["radii"]:
            for visible in protocol["visible_bits"]:
                for profile in protocol["profiles"]:
                    for code_seed, bank in banks.items():
                        result = simulate_partial_lookup(
                            bank, visible, radius, protocol["queries_per_source_class"], protocol["energy_over_N0_full_query"],
                            profile["source_noise_std"], profile["gain_std"], code_seed + 100,
                        )
                        result.update({"family": family, "profile": profile["name"], "codebook_seed": code_seed})
                        partial.append(result)
            print(f"Partial lookup: {family}, radius={radius}", flush=True)

    echoes = []
    for retention in protocol["accumulator_retentions"]:
        for count in protocol["accumulator_rounds"]:
            for loss in protocol["accumulator_losses"]:
                for shape in ("uniform", "matched"):
                    pulses = (np.ones(count) / np.sqrt(count) if shape == "uniform"
                              else optimal_passive_pulses(count, 1, retention, loss))
                    result = resonant_accumulator(pulses, retention, loss)
                    result = {key: value for key, value in result.items() if key not in ("states", "outputs")}
                    result.update({"rounds": count, "pulse_shape": shape})
                    echoes.append(result)
    active = []
    for gain in (1.0, 1.005, 1.02, 1.05):
        result = resonant_accumulator(np.full(100, 0.1), active_gain=gain)
        active.append({key: value for key, value in result.items() if key not in ("states", "outputs")})

    discrimination = []
    for retention in (0.9, 0.99, 0.999):
        for count in (10, 100, 1000):
            for phase in protocol["decision_phases_rad"]:
                discrimination.append(simulate_accumulated_decision(
                    retention, count, 1000, 0.1, protocol["decision_trials"], 0.001, phase, protocol["seed"],
                ))
    hold = resonant_accumulator(np.zeros(100), retention_amplitude=0.999, initial_amplitude=1)
    release = resonant_accumulator(np.zeros(10), retention_amplitude=0.2, initial_amplitude=hold["states"][-1])
    switched_boundary = {
        "initial_stored_energy": 1,
        "hold_steps": 100, "hold_retention": 0.999,
        "energy_after_hold": hold["final_stored_energy"],
        "energy_lost_during_hold": hold["internal_loss_energy"] + hold["output_energy"],
        "release_steps": 10, "release_retention": 0.2,
        "released_output_energy": release["output_energy"],
        "release_internal_loss": release["internal_loss_energy"],
        "residual_stored_energy": release["final_stored_energy"],
        "switching_energy": None,
        "mechanism_status": "Ideal variable coupler only; no magnetic control or nonvolatile latch modeled.",
    }
    print("Echo and switched-boundary studies complete", flush=True)
    return {
        "status": protocol["status"], "schema_version": 1, "protocol": protocol,
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
        "source_hashes": {
            "wave_lookup_dynamics.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "traveling_wave_cam.py": hashlib.sha256(Path(traveling_wave_cam.__file__).read_bytes()).hexdigest(),
        },
        "partial_queries": partial, "passive_accumulation": echoes,
        "active_feedback": active, "equal_energy_discrimination": discrimination,
        "switched_boundary": switched_boundary,
    }


def render_dynamics_report(study: dict) -> str:
    protocol = study["protocol"]
    lines = [
        "# Partial-query lookup and energy-accounted echoes", "",
        "**EXPLORATORY SIMULATION. No physical nonvolatile memory, magnetic switching, radiation tolerance or energy advantage is demonstrated.**", "",
        "## Questions", "",
        "Can partial or similarity queries favor a passive wave bank over competent digital lookup? Can timed pushes, echoes or active",
        "feedback improve discrimination at fixed supplied energy? Can a boundary switch retain and then release stored wave energy?", "",
        "The protocols and all seeds are saved before execution with local timestamps only. No cases are selected for a headline result.",
        "The partial-query workload is explicitly different from exact full-key lookup. It returns all keys within a Hamming radius on",
        "visible bits; ambiguous inputs do not magically recover a unique hidden parent. Half the queries come from stored keys with",
        "radius visible substitutions, half from random words. Both sets may have zero, one or many compatible keys.", "",
        "## Reproduce", "",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider",
        f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.wave_lookup_dynamics --seed {protocol['seed']} --queries {protocol['queries_per_source_class']} --output data/results/traveling_wave_cam/dynamics_rerun",
        "```", "",
        "Frozen modules are under `snapshot/simulations/`; run from `snapshot/` to use them. Hashes, versions and all per-bank results",
        "are in summary.json. Prior result bundles are not overwritten.", "",
        "## Physically partial queries", "",
        "Erased input symbols are zero before the bank and before source noise. No normalization restores full packet energy.",
        "At fixed symbol amplitude, a query with V of D visible bits supplies V/D as much nominal wave energy. Mask side information",
        "is shared by both paths. Receiver noise remains present. The analog reference uses a 1% tap and an 8-bit ADC.",
        "Masked squared distance is reference_energy + V - 2*correlation; the fixed threshold is V*sigma_source^2 + 4*radius + 2.",
        "The hard digital baseline intersects bit-sliced key postings with dynamic mismatch layers; it does not enumerate missing-bit completions.",
        "A soft digital distance control evaluates the same statistic from an independently noisy source receiver.", "",
        "Tables use 256 random stored 64-bit keys at full-query E/N0=1e8 and 10% source-noise standard deviation.",
        "Ranges span three fresh codebooks. Correct means the entire candidate set is correct, not merely that the parent is present.", "",
        "| Visible bits | Radius | Analog exact sets (%) | Hard digital exact sets (%) | Soft digital exact sets (%) | Mean candidates | Mean digital 64-bit operations |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for visible in protocol["visible_bits"]:
        for radius in protocol["radii"]:
            rows = [row for row in study["partial_queries"] if row["family"] == "random" and row["profile"] == "nominal"
                    and row["visible_bits"] == visible and row["radius"] == radius]
            ranges = []
            for arm in ("physical_reference", "digital_bitset", "digital_soft_distance"):
                values = [100 * row[arm]["exact_candidate_set"]["rate"] for row in rows]
                ranges.append(f"{min(values):.2f}-{max(values):.2f}")
            candidates = np.mean([row["physical_reference"]["mean_candidate_count"] for row in rows])
            operations = np.mean([row["digital_mean_word_operations"] for row in rows])
            lines.append(f"| {visible} | {radius} | " + " | ".join(ranges) + f" | {candidates:.2f} | {operations:.1f} |")
    lines += [
        "", "Near-pair banks, 0.5% residual row-gain error, and 50% source-noise stress cases are all retained in the JSON.",
        "This study counts digital logical work but does not measure energy or claim the bitset is globally optimal. Hashing may be",
        "cheaper for unmasked radius-zero queries. The analog path now requires all N candidate flags; the previous winner-selector",
        "energy budget cannot be reused without modification. Both implementations must pay to report large candidate sets.",
        "", "![Partial lookup](partial_lookup.png)", "", "## Timed pushes and passive accumulation", "",
        "The coupler is unitary: existing mode energy plus injected pulse energy equals new mode energy plus reflected output energy.",
        "Internal loss is separately removed. Repeated small inputs may create a large internal amplitude, but total supplied energy",
        "is counted. The table supplies exactly one unit of total wave energy, irrespective of the number of pushes.",
        "Matched pulses are the exactly known time-reversed decay, an optimistic upper-bound control. Internal loss is 0.1% per step.", "",
        "| Amplitude retention | Pushes | Uniform pulses: final energy | Matched pulses: final energy | Steps to 1% remaining energy | Maintenance input / stored energy per step |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for retention in (0.9, 0.99, 0.999):
        for count in (10, 100, 1000):
            rows = [row for row in study["passive_accumulation"] if row["retention_amplitude"] == retention
                    and row["rounds"] == count and row["internal_loss_fraction"] == 0.001]
            uniform = next(row for row in rows if row["pulse_shape"] == "uniform")
            matched = next(row for row in rows if row["pulse_shape"] == "matched")
            lines.append(f"| {retention} | {count} | {uniform['final_stored_energy']:.4f} | {matched['final_stored_energy']:.4f} | "
                         f"{matched['steps_to_one_percent_energy_without_input']} | {matched['steady_input_energy_per_stored_energy_per_step']:.6g} |")
    lines += [
        "", "A lower maintenance input is useful only after charging the startup and idle-maintenance energy. Long retention slows",
        "reset and mixing of new queries. Stored vibration is volatile; it is not the persistent key state.", "",
        "## Equal-energy discrimination", "",
        "This is an optimistic scalar pairwise-score model downstream of an unchanged bank, not a built resonant CAM. It compares one",
        "full-energy read, many smaller direct reads combined digitally, and coherent physical accumulation before one final read.",
        "All three use the same total launch energy. No extra bath noise or electronics cost is charged to the cavity, favoring it.",
        "The analytic error uses the known score margin and Gaussian row-detector noise. Monte Carlo outcomes are also saved.", "",
        "| Retention | Pushes | Phase error/step (rad) | Energy recovered | Direct analytic error (%) | Accumulated analytic error (%) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in study["equal_energy_discrimination"]:
        if row["rounds"] == 100:
            lines.append(f"| {row['retention_amplitude']} | {row['rounds']} | {row['phase_step_rad']} | "
                         f"{row['recovery_energy_fraction']:.4f} | {100 * row['one_direct_read_error_analytic']:.3f} | "
                         f"{100 * row['accumulated_error_analytic']:.3f} |")
    lines += [
        "", "Accumulation can reduce how often a receiver is used when peak input power is constrained, but does not create an",
        "equal-energy signal-to-noise benefit over the ideal one-shot comparison here. These are different system constraints.",
        "Phase detuning reduces coherent buildup; feedback must stabilize phase as well as amplitude, at an unmeasured cost.",
        "", "## Powered feedback", "",
        "The amplifier multiplies the surviving field. Its increase in field energy is charged as minimum pump energy.",
        "The table includes no amplifier-added noise, electrical inefficiency or saturation: this is a best-case accounting bound.", "",
        "| Amplifier amplitude gain | Effective loop gain | Stable linear loop? | Input energy | Minimum pump energy | Final stored energy |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in study["active_feedback"]:
        lines.append(f"| {row['active_gain']} | {row['loop_amplitude_magnitude']:.5f} | {row['linearly_stable']} | "
                     f"{row['input_energy']:.3f} | {row['minimum_pump_energy']:.3f} | {row['final_stored_energy']:.3f} |")
    boundary = study["switched_boundary"]
    lines += [
        "", "![Echo accounting](echo_accounting.png)", "", "## Reflect, absorb, release", "",
        f"An ideal variable coupler holds one initial energy unit for {boundary['hold_steps']} steps at amplitude retention 0.999,",
        f"leaving {boundary['energy_after_hold']:.4f}. Switching retention to 0.2 releases {boundary['released_output_energy']:.4f}",
        f"to the output over {boundary['release_steps']} steps; residual energy is {boundary['residual_stored_energy']:.3g}.",
        "Switch energy is unknown, not zero. This models a variable boundary, not a magnet acting on glass or a demonstrated latch.",
        "An absorbing termination dissipates energy; a controlled output coupler routes some of it to a receiver. Those are not equivalent.",
        "", "## How the observations map", "",
        "- Conference-call echo: active positive feedback; large sound is powered by the amplifier. Relevant to regenerative readout, with pump/noise/stability costs.",
        "- Swing: coherent resonant energy accumulation and loss compensation. Relevant to pulse shaping, maintenance and reset timing; not free energy or nonvolatile storage.",
        "- Wall versus shoreline: reflection, dissipation and controllable coupling. Potentially relevant to routing, readout and reset; magnetic switching needs a specified coupling material.",
        "- Opposing currents: flow-biased/nonreciprocal wave propagation. A separate possible mechanism requiring an energy source or bias; not simulated here.",
        "- Bubble colors: wavelength-dependent thin-film interference, not transparency alone. Relevant to phase/path encoding; bandwidth, fabrication and stability still count.",
        "- Car recharge: generator power comes from the engine; energy recovery can reduce losses but cannot repay computation without a source.",
        "- Evaporative bobbing toy: a heat engine driven by evaporation and the environment. Relevant only with an explicit heat/humidity gradient and power budget; deferred.",
        "", "## Interpretation boundary", "",
        "These experiments test mechanisms, not novelty, radiation hardness or commercial value. A failed scalar echo or binary partial",
        "query case is not a no-go theorem for active nonlinear networks, analog similarity search, or all physical compute architectures.",
        "The next justified choice must follow the functional comparison and complete energy/latency constraints, not internal amplitude alone.", "",
    ]
    return "\n".join(lines)


def plot_dynamics(study: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(1, 3, figsize=(13, 4.2), constrained_layout=True)
    for axis, radius in zip(axes, study["protocol"]["radii"]):
        for arm, color in (("physical_reference", "#167d9a"), ("digital_bitset", "#ba3854"), ("digital_soft_distance", "#397b44")):
            values = []
            for visible in study["protocol"]["visible_bits"]:
                rows = [row for row in study["partial_queries"] if row["family"] == "random" and row["profile"] == "nominal"
                        and row["radius"] == radius and row["visible_bits"] == visible]
                values.append(100 * np.mean([row[arm]["exact_candidate_set"]["rate"] for row in rows]))
            axis.plot(study["protocol"]["visible_bits"], values, "o-", color=color, label=arm)
        axis.set_title(f"Allowed mismatches: {radius}")
        axis.set_xlabel("Visible bits of 64")
        axis.set_ylabel("Correct complete candidate sets (%)")
        axis.set_ylim(-1, 101)
        axis.grid(alpha=0.2)
        axis.legend(fontsize=7)
    figure.suptitle("Physically partial binary queries, 256 keys: no hidden input completion")
    figure.savefig(output / "partial_lookup.png", dpi=160)
    plt.close(figure)

    figure, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
    for retention, color in ((0.9, "#167d9a"), (0.99, "#ba3854"), (0.999, "#397b44")):
        for shape, style in (("uniform", "--"), ("matched", "-")):
            rows = [row for row in study["passive_accumulation"] if row["retention_amplitude"] == retention
                    and row["internal_loss_fraction"] == 0.001 and row["pulse_shape"] == shape]
            axes[0].semilogx([row["rounds"] for row in rows], [row["final_stored_energy"] for row in rows],
                             style, marker="o", color=color, label=f"retention {retention}, {shape}")
    axes[0].set_xlabel("Input pulses at fixed total energy")
    axes[0].set_ylabel("Final mode energy / total supplied energy")
    axes[0].set_ylim(0, 1.03)
    axes[0].legend(fontsize=7)
    gains = [row["active_gain"] for row in study["active_feedback"]]
    for field, color in (("minimum_pump_energy", "#ba3854"), ("final_stored_energy", "#167d9a")):
        axes[1].semilogy(gains, [max(1e-4, row[field]) for row in study["active_feedback"]], "o-", label=field, color=color)
    axes[1].axhline(1, color="#333333", linestyle="--", label="total injected energy = 1")
    axes[1].set_xlabel("Powered amplifier amplitude gain")
    axes[1].set_ylabel("Energy units (zero pump shown at 1e-4)")
    axes[1].legend(fontsize=8)
    for axis in axes:
        axis.grid(alpha=0.2)
    figure.suptitle("Resonant buildup and powered echoes: energy sources retained")
    figure.savefig(output / "echo_accounting.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261122)
    parser.add_argument("--queries", type=int, default=2048)
    parser.add_argument("--output", type=Path, default=Path("data/results/traveling_wave_cam/dynamics"))
    arguments = parser.parse_args()
    protocol = dynamics_protocol(arguments.seed, arguments.queries)
    output = arguments.output
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Preserving {output}; choose a new result directory")
    output.mkdir(parents=True, exist_ok=True)
    snapshot = output / "snapshot" / "simulations"
    snapshot.mkdir(parents=True)
    (snapshot / "__init__.py").write_text("", encoding="utf-8")
    for source in (Path(__file__), Path(traveling_wave_cam.__file__)):
        (snapshot / source.name).write_bytes(source.read_bytes())
    (output / "protocol.json").write_text(json.dumps(protocol, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    study = run_dynamics_study(protocol)
    (output / "summary.json").write_text(json.dumps(study, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    plot_dynamics(study, output)
    (output / "report.md").write_text(render_dynamics_report(study), encoding="utf-8")
    print(f"Saved {len(study['partial_queries'])} partial-query cases, {len(study['passive_accumulation'])} passive cases, "
          f"{len(study['active_feedback'])} active loops and {len(study['equal_energy_discrimination'])} discrimination cases to {output}")


if __name__ == "__main__":
    main()