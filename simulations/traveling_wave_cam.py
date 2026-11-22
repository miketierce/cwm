"""Exploratory passive traveling-wave CAM model, not a device demonstration.

Keys are fixed signed FIR taps. Queries are length-D packets of orthonormal
symbols; squared sample amplitudes have units of energy. A matched output at
sample D-1 is a correlation, but all other output samples also consume energy.
Passivity therefore constrains the complete multi-output frequency response,
not just the matrix of correlation peaks. Material, retention, radiation and
fabrication performance are deliberately not assumed by this model.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import scipy
from scipy.special import ndtri


def _finite_matrix(values: np.ndarray, name: str) -> np.ndarray:
    array = np.asarray(values, dtype=np.complex128)
    if array.ndim != 2 or min(array.shape) == 0:
        raise ValueError(f"{name} must be a nonempty two-dimensional array")
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must contain finite values")
    return array


def power_gain_bound(taps: np.ndarray, oversampling: int = 64) -> float:
    """Bound max_omega sum_rows |H_row(omega)|^2, including between FFT bins.

The summed tap autocorrelation defines a trigonometric polynomial. Its
derivative is bounded by twice the lag-weighted absolute autocorrelation.
Adding this Lipschitz bound times half a grid interval bounds unsampled peaks.
This is an analytic bound evaluated in floating point, not interval arithmetic.
"""
    taps = _finite_matrix(taps, "taps")
    if not isinstance(oversampling, int) or oversampling < 2:
        raise ValueError("oversampling must be an integer of at least two")
    width = taps.shape[1]
    correlation_size = 1 << (2 * width - 2).bit_length()
    spectra = np.fft.fft(taps, n=correlation_size, axis=1)
    correlation = np.fft.ifft(np.sum(np.abs(spectra) ** 2, axis=0))[:width]
    grid_size = 1 << (oversampling * width - 1).bit_length()
    circular = np.zeros(grid_size, dtype=np.complex128)
    circular[:width] = correlation
    if width > 1:
        circular[-(width - 1):] = np.conjugate(correlation[1:][::-1])
    sampled_peak = float(np.max(np.fft.fft(circular).real))
    derivative_bound = 2 * np.sum(np.arange(1, width) * np.abs(correlation[1:]))
    return float(sampled_peak + derivative_bound * np.pi / grid_size)


@dataclass(frozen=True)
class PassiveFilterBank:
    """Fixed FIR key bank; shared synthesis is a feasibility bound, not a layout."""

    keys: np.ndarray
    taps: np.ndarray
    normalization: str
    unscaled_power_bound: float
    transmission: float

    def peak_response(self, queries: np.ndarray, input_energy_j: float = 1.0) -> np.ndarray:
        """Return signed complex correlation peaks for nominal binary packet energy.

Input noise must be added to queries before this map; detector noise belongs
after it. Inputs are never renormalized capture by capture. For nonbinary
inputs the actual packet energy is input_energy_j * sum(abs(query)^2) / D.
"""
        queries = _finite_matrix(queries, "queries")
        if queries.shape[1] != self.keys.shape[1]:
            raise ValueError("query length must equal key length")
        if not np.isfinite(input_energy_j) or input_energy_j < 0:
            raise ValueError("input_energy_j must be finite and nonnegative")
        return np.sqrt(input_energy_j / self.keys.shape[1]) * queries @ self.taps[:, ::-1].T

    def full_response(self, query: np.ndarray, input_energy_j: float = 1.0) -> np.ndarray:
        """Convolve one complete packet, retaining the complete output tail."""
        query = np.asarray(query)
        if query.ndim != 1:
            raise ValueError("query must be one-dimensional")
        self.peak_response(query[None, :], input_energy_j)
        waveform = query * np.sqrt(input_energy_j / self.keys.shape[1])
        return np.asarray([np.convolve(waveform, row) for row in self.taps])


def make_filter_bank(
    keys: np.ndarray,
    normalization: str = "shared",
    transmission: float = 1.0,
    tap_phase_std_rad: float = 0.0,
    seed: int = 0,
) -> PassiveFilterBank:
    """Construct a passive bank without adapting its taps to query labels.

``shared`` uses one common scale satisfying the multi-output LTI passivity
bound. It does not establish that an inexpensive physical network exists.
``split`` uses an equal-power splitter and individually passive branches with
a common worst-branch scale, preserving equal nominal gain across keys.
Tap phases are frozen fabrication errors, not newly drawn detector noise.
"""
    keys = _finite_matrix(keys, "keys")
    if not np.isin(keys, (-1, 1)).all():
        raise ValueError("keys must contain only -1 and +1")
    if not np.isfinite(transmission) or not 0 <= transmission <= 1:
        raise ValueError("transmission must be between zero and one")
    if not np.isfinite(tap_phase_std_rad) or tap_phase_std_rad < 0:
        raise ValueError("tap_phase_std_rad must be finite and nonnegative")
    phases = np.random.default_rng(seed).normal(0, tap_phase_std_rad, keys.shape)
    unscaled = np.conjugate(keys * np.exp(1j * phases))[:, ::-1]
    if normalization == "shared":
        bound = power_gain_bound(unscaled)
    elif normalization == "split":
        bound = len(keys) * max(power_gain_bound(row[None, :]) for row in unscaled)
    else:
        raise ValueError("normalization must be 'shared' or 'split'")
    taps = unscaled * np.sqrt(transmission / bound)
    stored_keys = keys.real.copy()
    stored_keys.setflags(write=False)
    taps.setflags(write=False)
    return PassiveFilterBank(stored_keys, taps, normalization, bound, transmission)


def make_codebook(n_words: int, n_bits: int, seed: int, family: str = "random") -> np.ndarray:
    """Generate distinct synthetic keys, optionally in Hamming-distance-one pairs."""
    if not isinstance(n_words, int) or not isinstance(n_bits, int) or min(n_words, n_bits) < 1:
        raise ValueError("codebook dimensions must be positive integers")
    if n_words > 2 ** n_bits:
        raise ValueError("more words requested than distinct binary keys")
    if family not in ("random", "near_pairs"):
        raise ValueError("family must be 'random' or 'near_pairs'")
    if family == "near_pairs" and n_words % 2:
        raise ValueError("near_pairs requires an even number of words")
    random = np.random.default_rng(seed)
    words = []
    seen = set()
    for _ in range(max(1000, n_words * 100)):
        key = random.choice((-1, 1), size=n_bits)
        candidates = [tuple(key)]
        if family == "near_pairs":
            neighbor = key.copy()
            neighbor[random.integers(n_bits)] *= -1
            candidates.append(tuple(neighbor))
        if any(candidate in seen for candidate in candidates):
            continue
        words.extend(candidates)
        seen.update(candidates)
        if len(words) == n_words:
            return np.array(words, dtype=np.float64)
    raise ValueError("could not generate a distinct codebook within the sampling budget")


def _exact_threshold(bank: PassiveFilterBank) -> tuple[float, float]:
    coefficients = bank.taps[:, ::-1].real / np.sqrt(bank.keys.shape[1])
    match_peaks = np.sum(bank.keys * coefficients, axis=1)
    maximum_peaks = np.sum(np.abs(coefficients), axis=1)
    key_maximizes_row = np.all(bank.keys * coefficients >= 0, axis=1)
    largest_nonmatch = np.where(
        key_maximizes_row,
        maximum_peaks - 2 * np.min(np.abs(coefficients), axis=1),
        maximum_peaks,
    )
    threshold = float((match_peaks.min() + largest_nonmatch.max()) / 2)
    margin = float((match_peaks.min() - largest_nonmatch.max()) / 2)
    return threshold, margin


def noise_requirements(bank: PassiveFilterBank, error_probability: float = 1e-6) -> dict:
    """Sufficient Gaussian detector-noise bounds for two different lookup tasks.

N0 is the variance of a signed receiver sample in energy-normalized units.
Known-key recovery uses a union bound on pairwise Gaussian ranking errors.
Exact lookup bounds rejection/acceptance errors over every binary query, using
an optimistic global threshold derived from the frozen tap model. Source noise
is excluded from these bounds. Neither bound certifies a physical error rate.
"""
    n_words, n_bits = bank.keys.shape
    if n_words < 2:
        raise ValueError("noise requirements need at least two stored words")
    if not np.isfinite(error_probability) or not 0 < error_probability < 0.5:
        raise ValueError("error_probability must be between zero and one half")
    coefficients = bank.taps[:, ::-1].real / np.sqrt(n_bits)
    scores = bank.keys @ coefficients.T
    match_peaks = np.diag(scores).copy()
    np.fill_diagonal(scores, -np.inf)
    ranking_margin = float(np.min(match_peaks[:, None] - scores))
    logical_scores = bank.keys @ bank.keys.T
    np.fill_diagonal(logical_scores, -np.inf)
    distance = int(round((n_bits - logical_scores.max()) / 2))

    threshold, threshold_margin = _exact_threshold(bank)
    ranking_quantile = -ndtri(error_probability / (n_words - 1))
    exact_quantile = -ndtri(error_probability / n_words)
    return {
        "n_words": n_words,
        "n_bits": n_bits,
        "normalization": bank.normalization,
        "transmission": bank.transmission,
        "minimum_hamming_distance": distance,
        "minimum_match_peak_energy_fraction": float(np.min(match_peaks ** 2)),
        "ranking_margin_per_sqrt_energy": ranking_margin,
        "exact_threshold_per_sqrt_energy": threshold,
        "exact_threshold_margin_per_sqrt_energy": threshold_margin,
        "target_error_probability": error_probability,
        "known_key_energy_over_N0_bound": (
            float(2 * (ranking_quantile / ranking_margin) ** 2) if ranking_margin > 0 else None
        ),
        "exact_lookup_energy_over_N0_bound": (
            float((exact_quantile / threshold_margin) ** 2) if threshold_margin > 0 else None
        ),
    }


def _hard_negatives(keys: np.ndarray, count: int, random: np.random.Generator) -> np.ndarray:
    stored = {tuple(key) for key in keys}
    if len(stored) == 2 ** keys.shape[1]:
        raise ValueError("a complete codebook has no absent binary queries")
    queries = []
    for _ in range(max(1000, count * 1000)):
        query = keys[random.integers(len(keys))].copy()
        query[random.integers(keys.shape[1])] *= -1
        if tuple(query) not in stored:
            queries.append(query)
            if len(queries) == count:
                return np.array(queries)
    raise ValueError("could not generate enough one-bit-away absent queries")


def _binomial_result(successes: int, count: int) -> dict:
    proportion = successes / count
    quantile = 1.959963984540054
    denominator = 1 + quantile ** 2 / count
    center = (proportion + quantile ** 2 / (2 * count)) / denominator
    radius = quantile * np.sqrt(
        proportion * (1 - proportion) / count + quantile ** 2 / (4 * count ** 2)
    ) / denominator
    return {
        "count": count,
        "events": successes,
        "rate": proportion,
        "wilson_95": [max(0.0, center - radius), min(1.0, center + radius)],
    }


def _lookup_batch(
    bank: PassiveFilterBank,
    energy_over_N0: float,
    n_queries: int,
    source_noise_std: float,
    seed: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.random.Generator]:
    if not isinstance(n_queries, int) or n_queries < 1:
        raise ValueError("n_queries must be a positive integer")
    if not np.isfinite(energy_over_N0) or energy_over_N0 < 0:
        raise ValueError("energy_over_N0 must be finite and nonnegative")
    if not np.isfinite(source_noise_std) or source_noise_std < 0:
        raise ValueError("source_noise_std must be finite and nonnegative")
    random = np.random.default_rng(seed)
    targets = random.integers(len(bank.keys), size=n_queries)
    positives = bank.keys[targets]
    negatives = _hard_negatives(bank.keys, n_queries, random)
    queries = np.vstack([positives, negatives])
    noisy_inputs = queries + random.normal(0, source_noise_std, size=queries.shape)
    samples = bank.peak_response(noisy_inputs, energy_over_N0).real
    samples += random.normal(size=samples.shape)
    return targets, noisy_inputs, samples, random


def _score_lookup(samples: np.ndarray, targets: np.ndarray, threshold: float) -> dict:
    n_queries = len(targets)
    matches = samples >= threshold
    ranked = np.argmax(samples[:n_queries], axis=1)
    positive_matches = matches[:n_queries]
    exact_success = positive_matches[np.arange(n_queries), targets] & (positive_matches.sum(axis=1) == 1)
    false_accept = np.any(matches[n_queries:], axis=1)
    return {
        "known_key_top1": _binomial_result(int(np.count_nonzero(ranked == targets)), n_queries),
        "known_key_exact_set": _binomial_result(int(np.count_nonzero(exact_success)), n_queries),
        "absent_query_false_positive": _binomial_result(int(np.count_nonzero(false_accept)), n_queries),
    }


def simulate_lookup(
    bank: PassiveFilterBank,
    energy_over_N0: float,
    n_queries: int = 512,
    source_noise_std: float = 0.0,
    seed: int = 0,
) -> dict:
    """Recover enrolled keys and reject absent one-bit neighbors with signed readout.

Source noise is independent per input symbol and propagates to all receivers
through the same bank. Detector noise is independent per physical receiver,
with unit variance. This is not a general approximate-nearest-neighbor task:
positive queries are stored keys, possibly corrupted by source noise.
"""
    targets, noisy_inputs, samples, _ = _lookup_batch(bank, energy_over_N0, n_queries, source_noise_std, seed)
    threshold = np.sqrt(energy_over_N0) * _exact_threshold(bank)[0]
    return {
        "energy_over_N0": energy_over_N0,
        "mean_actual_input_energy_over_N0": float(
            energy_over_N0 * np.mean(np.sum(np.abs(noisy_inputs) ** 2, axis=1)) / bank.keys.shape[1]
        ),
        "source_noise_std": source_noise_std,
        "seed": seed,
        **_score_lookup(samples, targets, threshold),
    }


def distance_from_reference(
    bank: PassiveFilterBank,
    correlation_peaks: np.ndarray,
    input_norm_squared: np.ndarray,
    energy_over_N0: float,
) -> np.ndarray:
    """Model ||x-k||^2 from correlation and one independent input-energy reference.

The reference represents an additional physical measurement, not free access
to the digital input at inference. Only ideal equal-gain signed taps are
supported. Phase errors need a separate calibration/receiver design.
"""
    if not np.isfinite(energy_over_N0) or energy_over_N0 <= 0 or bank.transmission <= 0:
        raise ValueError("referenced distance requires positive signal energy and transmission")
    gain = np.sqrt(bank.transmission / bank.unscaled_power_bound)
    if not np.allclose(bank.taps, gain * bank.keys[:, ::-1], rtol=1e-12, atol=0):
        raise ValueError("referenced distance currently requires ideal signed taps")
    peaks = _finite_matrix(correlation_peaks, "correlation_peaks")
    norms = np.asarray(input_norm_squared, dtype=float)
    if peaks.shape[1] != len(bank.keys) or norms.shape != (len(peaks),) or not np.isfinite(norms).all():
        raise ValueError("reference and correlation dimensions must agree and be finite")
    n_bits = bank.keys.shape[1]
    scale = gain * np.sqrt(energy_over_N0 / n_bits)
    return norms[:, None] + n_bits - 2 * peaks.real / scale


def reference_relative_variance(
    n_bits: int,
    energy_over_N0: float,
    tap_fraction: float,
    reference_noise_ratio: float = 1.0,
) -> float:
    """Variance of an unbiased tapped-energy estimate relative to clean energy.

The receiver integrates D orthogonal complex samples with independent I/Q
noise of variance reference_noise_ratio * N0 per quadrature. For a clean
binary packet, Var(E_hat)/E_ref^2 = 4*r/E_ref + 4*D*(r/E_ref)^2,
where E_ref and r are expressed in units of row-detector N0. This is one
receiver model, not a universal thermal or quantum detection limit.
"""
    if not isinstance(n_bits, int) or n_bits < 1:
        raise ValueError("n_bits must be a positive integer")
    if not np.isfinite(energy_over_N0) or energy_over_N0 <= 0:
        raise ValueError("reference requires finite positive packet energy")
    if not np.isfinite(tap_fraction) or not 0 < tap_fraction < 1:
        raise ValueError("tap_fraction must be in (0, 1)")
    if not np.isfinite(reference_noise_ratio) or reference_noise_ratio < 0:
        raise ValueError("reference_noise_ratio must be finite and nonnegative")
    ratio = reference_noise_ratio / (energy_over_N0 * tap_fraction)
    return float(4 * ratio + 4 * n_bits * ratio ** 2)


def measure_query_energy(
    queries: np.ndarray,
    energy_over_N0: float,
    tap_fraction: float,
    reference_noise_ratio: float = 1.0,
    adc_bits: int | None = 10,
    seed: int = 0,
) -> dict:
    """Simulate a physical I/Q energy integrator and optional scalar ADC.

An exact noncentral chi-square draw accounts for signal/noise cross terms
and noise energy. The known mean noise energy is subtracted after detection.
ADC full scale is twice nominal clean signal energy plus mean noise energy,
fixed independently of actual query values. No per-query gain normalization
is available. Integrator electronics and gain calibration are not supplied
by this statistical model; a system budget must charge them separately.
"""
    queries = _finite_matrix(queries, "queries")
    width = queries.shape[1]
    variance = reference_relative_variance(width, energy_over_N0, tap_fraction, reference_noise_ratio)
    if adc_bits is not None and (not isinstance(adc_bits, int) or not 1 <= adc_bits <= 24):
        raise ValueError("adc_bits must be None or an integer from 1 to 24")
    reference_energy = energy_over_N0 * tap_fraction
    signal_energy = reference_energy * np.sum(np.abs(queries) ** 2, axis=1) / width
    noise_bias = 2 * width * reference_noise_ratio
    random = np.random.default_rng(seed)
    if reference_noise_ratio:
        measured_energy = reference_noise_ratio * random.noncentral_chisquare(
            2 * width, signal_energy / reference_noise_ratio,
        )
    else:
        measured_energy = signal_energy.copy()
    full_scale = 2 * reference_energy + noise_bias
    clipped = measured_energy > full_scale
    quantization_rms = 0.0
    if adc_bits is not None:
        step = full_scale / (2 ** adc_bits - 1)
        measured_energy = np.rint(np.clip(measured_energy, 0, full_scale) / step) * step
        quantization_rms = step / (np.sqrt(12) * reference_energy)
    return {
        "input_norm_squared": (measured_energy - noise_bias) * width / reference_energy,
        "reference_energy_over_N0": reference_energy,
        "reference_noise_ratio": reference_noise_ratio,
        "nominal_analog_relative_rms": np.sqrt(variance),
        "nominal_quantization_relative_rms": quantization_rms,
        "adc_bits": adc_bits,
        "adc_clip_count": int(np.count_nonzero(clipped)) if adc_bits is not None else 0,
    }


def simulate_reference_lookup(
    bank: PassiveFilterBank,
    energy_over_N0: float,
    n_queries: int = 4096,
    source_noise_std: float = 0.1,
    reference_relative_noise_std: float = 0.0,
    reference_tap_fraction: float = 0.01,
    seed: int = 0,
) -> dict:
    """Paired raw-score/reference comparison with a charged source-energy tap.

The reference has additive error relative to nominal clean packet energy.
Its electronics, calibration and reference-power/precision relation remain
unmodeled. Zero reference error is explicitly an ideal upper-bound control.
Both arms receive the same attenuated wave and same detector noise.
The distance threshold D*sigma_source^2+2 is fixed analytically before queries;
it assumes source variance is independently known, not learned from test labels.
"""
    if not np.isfinite(reference_relative_noise_std) or reference_relative_noise_std < 0:
        raise ValueError("reference_relative_noise_std must be finite and nonnegative")
    if not np.isfinite(reference_tap_fraction) or not 0 < reference_tap_fraction < 1:
        raise ValueError("reference_tap_fraction must be in (0, 1)")
    if not np.isfinite(energy_over_N0) or energy_over_N0 <= 0:
        raise ValueError("referenced lookup requires finite positive energy")
    bank_energy = energy_over_N0 * (1 - reference_tap_fraction)
    targets, noisy_inputs, samples, random = _lookup_batch(bank, bank_energy, n_queries, source_noise_std, seed)
    n_bits = bank.keys.shape[1]
    reference = np.sum(noisy_inputs ** 2, axis=1)
    reference += random.normal(0, n_bits * reference_relative_noise_std, size=len(reference))
    distances = distance_from_reference(bank, samples, reference, bank_energy)
    raw_threshold = np.sqrt(bank_energy) * _exact_threshold(bank)[0]
    distance_threshold = n_bits * source_noise_std ** 2 + 2
    return {
        "energy_over_N0_before_tap": energy_over_N0,
        "bank_energy_over_N0": bank_energy,
        "source_noise_std": source_noise_std,
        "reference_relative_noise_std": reference_relative_noise_std,
        "reference_tap_fraction": reference_tap_fraction,
        "source_variance_assumed_known": True,
        "distance_threshold": distance_threshold,
        "seed": seed,
        "mean_actual_input_energy_over_N0": float(
            energy_over_N0 * np.mean(np.sum(noisy_inputs ** 2, axis=1)) / n_bits
        ),
        "raw_score": _score_lookup(samples, targets, raw_threshold),
        "referenced_distance": _score_lookup(-distances, targets, -distance_threshold),
    }


def design_ceilings(
    requirements: dict,
    total_search_budget_j: float,
    launch_efficiency: float,
) -> dict:
    """Illustrative budget envelopes, NOT a predicted complete search energy.

The noise ceilings spend the entire electrical budget on wave launch; the
per-row ceiling spends it entirely on receivers/selection. They cannot be
achieved simultaneously and omit no cost by claiming it is physically zero.
"""
    if not np.isfinite(total_search_budget_j) or total_search_budget_j <= 0:
        raise ValueError("total_search_budget_j must be finite and positive")
    if not np.isfinite(launch_efficiency) or not 0 < launch_efficiency <= 1:
        raise ValueError("launch_efficiency must be in (0, 1]")
    ceilings = {
        "assumed_total_search_budget_j": total_search_budget_j,
        "assumed_launch_efficiency": launch_efficiency,
        "receiver_selector_ceiling_j_per_word": total_search_budget_j / requirements["n_words"],
    }
    for task in ("known_key", "exact_lookup"):
        ratio = requirements[f"{task}_energy_over_N0_bound"]
        ceilings[f"{task}_sufficient_N0_j_ceiling"] = (
            total_search_budget_j * launch_efficiency / ratio if ratio is not None else None
        )
    return ceilings


def run_study(seed: int = 20261122, n_queries: int = 512) -> dict:
    """Fixed study design: three codebook seeds, no search for favorable seeds."""
    if not isinstance(n_queries, int) or n_queries < 1:
        raise ValueError("n_queries must be a positive integer")
    seeds = [seed + offset for offset in range(3)]
    dimensions = [(count, 64) for count in (4, 16, 64, 256, 1024)]
    dimensions += [(256, width) for width in (16, 256)]
    requirements = []
    for family in ("random", "near_pairs"):
        for n_words, n_bits in dimensions:
            for code_seed in seeds:
                keys = make_codebook(n_words, n_bits, code_seed, family)
                for topology in ("split", "shared"):
                    bank = make_filter_bank(keys, normalization=topology)
                    result = noise_requirements(bank)
                    result.update({"family": family, "codebook_seed": code_seed})
                    result["design_ceilings"] = design_ceilings(result, 1e-9, 0.1)
                    requirements.append(result)
            print(f"Bounds: {family}, {n_words} words x {n_bits} bits", flush=True)

    profiles = [
        ("ideal", 0.0, 0.0),
        ("source_10pct", 0.1, 0.0),
        ("source_50pct", 0.5, 0.0),
        ("tap_phase_0.1rad", 0.0, 0.1),
        ("tap_phase_0.3rad", 0.0, 0.3),
    ]
    energy_ratios = [float(10 ** exponent) for exponent in range(2, 11)]
    trials = []
    robustness_bounds = []
    for family in ("random", "near_pairs"):
        for profile, source_std, phase_std in profiles:
            for code_seed in seeds:
                keys = make_codebook(256, 64, code_seed, family)
                bank = make_filter_bank(keys, tap_phase_std_rad=phase_std, seed=code_seed + 100)
                bounds = noise_requirements(bank)
                bounds.update({"family": family, "profile": profile, "codebook_seed": code_seed})
                robustness_bounds.append(bounds)
                for ratio in energy_ratios:
                    result = simulate_lookup(bank, ratio, n_queries, source_std, seed=code_seed + 200)
                    result.update({"family": family, "profile": profile, "codebook_seed": code_seed})
                    trials.append(result)
            print(f"Monte Carlo: {family}, {profile}", flush=True)
    reference_trials = []
    reference_queries = max(4096, n_queries)
    for family in ("random", "near_pairs"):
        for source_std in (0.1, 0.5):
            for code_seed in seeds:
                keys = make_codebook(256, 64, code_seed, family)
                bank = make_filter_bank(keys)
                for ratio in (1e7, 1e10):
                    for reference_std in (0.0, 0.001, 0.01):
                        result = simulate_reference_lookup(
                            bank, ratio, reference_queries, source_std, reference_std, seed=code_seed + 200,
                        )
                        result.update({"family": family, "codebook_seed": code_seed})
                        reference_trials.append(result)
            print(f"Reference follow-up: {family}, source noise {source_std}", flush=True)
    return {
        "status": "EXPLORATORY_SIMULATION_NOT_DEVICE_VALIDATION",
        "schema_version": 2,
        "model_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
        "config": {
            "seed": seed,
            "codebook_seeds": seeds,
            "queries_per_class_per_seed": n_queries,
            "reference_queries_per_class_per_seed": reference_queries,
            "dimensions": dimensions,
            "energy_ratios": energy_ratios,
            "transmission": 1.0,
            "target_detector_error_bound": 1e-6,
            "profiles": [{"name": name, "source_noise_std": source, "tap_phase_std_rad": phase}
                         for name, source, phase in profiles],
        },
        "assumptions": [
            "Binary fixed keys; persistence is stipulated, not physically demonstrated.",
            "Orthonormal input symbols; FIR tails retained for passivity and timing.",
            "Shared synthesis is an optimistic passive-LTI feasibility bound, not a fabricated network.",
            "Ideal transmission; material/transducer insertion loss must be added for a device.",
            "Signed coherent receivers with a stable phase reference and additive independent Gaussian noise.",
            "N0 is detector quadrature variance in energy-normalized units, not an assumed kBT floor.",
            "Common exact-match threshold is derived from frozen tap coefficients, not held-out query labels.",
            "Source noise enters before the bank and is therefore correlated across receiver outputs.",
            "Tap phase errors are fixed per bank; no phase tracking or drift compensation is simulated.",
            "Trials measure known-key recovery and exact hard-negative rejection, not general ANN search.",
            "Bounds target 1e-6 under their Gaussian assumptions; Monte Carlo does not validate that error rate.",
            "Conditions reuse seeds for paired comparisons; observations across conditions are not independent trials.",
            "Reference follow-up adds one physical query-energy measurement, assuming known source variance and ideal taps.",
            "A 1% energy tap is charged; reference precision and electronic energy are independent unvalidated assumptions.",
        ],
        "unmeasured": [
            "fabrication and persistent programming", "retention and write endurance", "radiation response",
            "actual detector N0 and source/tap errors", "insertion loss and launch efficiency",
            "encoder, receiver, phase reference and selector energy", "idle and control power",
            "programming and calibration energy and amortization", "dispersion and timing jitter",
            "packaging, thermal stabilization, shielding, footprint and radiation recovery",
            "optimized digital exact index and approximate-search baselines",
        ],
        "requirements": requirements,
        "robustness_bounds": robustness_bounds,
        "trials": trials,
        "reference_trials": reference_trials,
    }


def render_report(study: dict) -> str:
    """Describe numerical results without relabeling idealized bounds as hardware."""
    requirements = study["requirements"]
    trials = study["trials"]

    def selected(rows, **criteria):
        return [row for row in rows if all(row.get(key) == value for key, value in criteria.items())]

    def median(rows, field):
        values = [row[field] for row in rows if row[field] is not None]
        return float(np.median(values)) if values else None

    lines = [
        "# Passive traveling-wave CAM: first feasibility study",
        "",
        "**EXPLORATORY SIMULATION. No device, nonvolatile storage, radiation tolerance or energy advantage is demonstrated.**",
        "",
        "## Question and model",
        "",
        "Can a persistent signed-tap filter bank perform lookup without hiding fan-out or readout costs?",
        "A length-D binary query has nominal total input energy E. Each stored key defines a reversed FIR filter.",
        "Its sample D-1 gives a signed correlation. All other output samples also carry energy.",
        "For every frequency the bank satisfies sum_r |H_r|^2 <= transmission; the bound includes gaps between FFT bins.",
        "",
        "Two normalizations are compared: equal-power splitting into individually passive branches, and an optimistic",
        "shared passive network with one common scale. The latter satisfies a necessary energy constraint but has no physical layout.",
        "N0 is the variance of one signed detector sample in energy-normalized units. E/N0 is dimensionless.",
        "All energy bounds use ideal transmission; additional power loss by a factor eta multiplies required E by 1/eta.",
        "",
        "## Reproduction",
        "",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider",
        f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.traveling_wave_cam --seed {study['config']['seed']} --queries {study['config']['queries_per_class_per_seed']} --output data/results/traveling_wave_cam_rerun",
        "```",
        "",
        f"Model SHA-256: `{study['model_sha256']}`. Versions and all seeds are in `summary.json`.",
        "The bundle includes `model_snapshot.py`, a frozen standalone copy of the model matching that hash.",
        "Three fixed codebook seeds are used; all cases are retained. Report tables show medians across banks unless stated otherwise.",
        "The command intentionally names a new output directory: existing result bundles are never overwritten.",
        "",
        "## Scaling at 64 bits",
        "",
        "Bounds below are sufficient for detector-error probability <= 1e-6 under the assumed Gaussian model, not measured error rates.",
        "Known-key recovery only ranks enrolled queries. Exact lookup also rejects any absent binary word, including one-bit neighbors.",
        "",
        "| Keys | Family | Closest keys (bits) | Correct peak, shared (% input energy) | Known-key E/N0 | Exact E/N0 | Split/shared energy bound |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for count in (4, 16, 64, 256, 1024):
        for family in ("random", "near_pairs"):
            shared = selected(requirements, n_words=count, n_bits=64, family=family, normalization="shared")
            split = selected(requirements, n_words=count, n_bits=64, family=family, normalization="split")
            known = median(shared, "known_key_energy_over_N0_bound")
            factor = median(split, "known_key_energy_over_N0_bound") / known
            lines.append(
                f"| {count} | {family} | {median(shared, 'minimum_hamming_distance'):.0f} | "
                f"{100 * median(shared, 'minimum_match_peak_energy_fraction'):.4f} | {known:.3g} | "
                f"{median(shared, 'exact_lookup_energy_over_N0_bound'):.3g} | {factor:.2f} |"
            )
    lines += [
        "", "![Scaling](scaling.png)", "", "## Key length at 256 keys", "",
        "| Bits | Family | Closest keys (bits) | Known-key E/N0 | Exact E/N0 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for width in (16, 64, 256):
        for family in ("random", "near_pairs"):
            rows = selected(requirements, n_words=256, n_bits=width, family=family, normalization="shared")
            lines.append(
                f"| {width} | {family} | {median(rows, 'minimum_hamming_distance'):.0f} | "
                f"{median(rows, 'known_key_energy_over_N0_bound'):.3g} | {median(rows, 'exact_lookup_energy_over_N0_bound'):.3g} |"
            )
    lines += [
        "", "## Noise and fixed tap errors", "",
        "The following 256-key, 64-bit shared-bank results use E/N0 = 1e10, where the ideal detector noise is small.",
        "Ranges are the minimum and maximum observed rates across the three seeds. Each seed also has Wilson intervals in the JSON.",
        "Input-noise standard deviation is relative to a +/-1 symbol. Tap phase is in radians and fixed throughout a bank's queries.",
        "The threshold uses ideal knowledge of the frozen tap coefficients; physical calibration and phase-reference costs remain open.",
        "",
        "| Family | Profile | Known-key top-1 (%) | Exact positive success (%) | Hard-negative false accept (%) | Finite exact bound, banks/3 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for family in ("random", "near_pairs"):
        for profile in study["config"]["profiles"]:
            rows = selected(trials, family=family, profile=profile["name"], energy_over_N0=1e10)
            values = []
            for metric in ("known_key_top1", "known_key_exact_set", "absent_query_false_positive"):
                rates = [100 * row[metric]["rate"] for row in rows]
                values.append(f"{min(rates):.1f}-{max(rates):.1f}")
            bounds = selected(study["robustness_bounds"], family=family, profile=profile["name"])
            finite = sum(row["exact_lookup_energy_over_N0_bound"] is not None for row in bounds)
            lines.append(f"| {family} | {profile['name']} | " + " | ".join(values) + f" | {finite}/3 |")
    lines += [
        "", "The finite-bound column excludes source noise, even for source-noise profiles. It tests only frozen tap separability.",
        "A missing finite bound means this bank has no global signed threshold separating every binary match/nonmatch",
        "under its frozen coefficients. It is not a proof that per-row calibration or another circuit cannot work.",
        "", "![Lookup curves](lookup_curves.png)", "", "## Shared query-energy reference", "",
        "The raw-threshold floor is challenged with a receiver change, not accepted as a universal limit.",
        "For an actual noisy query x and a stored binary key k, ||x-k||^2 = ||x||^2 + D - 2<x,k>.",
        "Correlation comes from the passive bank; ||x||^2 would need one additional physical energy measurement shared by all rows.",
        "This is additional observable information, not offline normalization of already hidden inputs and not a demonstrated receiver.",
        "",
        "The follow-up charges a 1% source-energy tap to both paired arms, assumes ideal signed taps and known source variance,",
        "and fixes the distance threshold to D*sigma_source^2+2. Reference RMS error is a fraction of clean packet energy.",
        "The zero-error reference is an ideal control; 0.1% and 1% reference errors are sensitivity assumptions, not measurements.",
        "Rows below use E/N0 = 1e10 before the tap; lower-energy cases at 1e7 are also saved in the JSON.",
        "",
        "| Family | Source std | Reference RMS (% packet) | Raw exact success (%) | Referenced exact success (%) | Referenced false accept (%) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for family in ("random", "near_pairs"):
        for source_std in (0.1, 0.5):
            for reference_std in (0.0, 0.001, 0.01):
                rows = selected(study["reference_trials"], family=family, source_noise_std=source_std,
                                reference_relative_noise_std=reference_std, energy_over_N0_before_tap=1e10)
                ranges = []
                for arm, metric in (("raw_score", "known_key_exact_set"), ("referenced_distance", "known_key_exact_set"),
                                    ("referenced_distance", "absent_query_false_positive")):
                    rates = [100 * row[arm][metric]["rate"] for row in rows]
                    ranges.append(f"{min(rates):.3f}-{max(rates):.3f}")
                lines.append(f"| {family} | {source_std} | {100 * reference_std:g} | " + " | ".join(ranges) + " |")
    lines += [
        "",
        f"Each seed has {study['config']['reference_queries_per_class_per_seed']} positive and as many negative queries.",
        "Zero observed errors do not establish a 1e-6 error rate. The shared reference cannot improve top-1 ranking because it adds",
        "the same offset to every row; its purpose is better rejection. Calibration, a practical square-law/integrating reference,",
        "reference noise versus tap power, and the energy of distributing/comparing that reference all remain open.",
        "The detector-noise bounds above are for raw correlation, not new bounds for the referenced receiver.",
        "", "## Budget ceilings, not predicted energy", "",
        "As an illustrative design target only, allocate 1 nJ per complete search and assume 10% launch efficiency.",
        "The N0 columns below allocate ALL of that budget to launch. The receiver column instead allocates ALL of it to readout/selection.",
        "These are separate ceilings and cannot be spent simultaneously. They are not estimates of achievable component performance.",
        "The N0 ceiling is sufficient for the conservative detector bound, not a necessary fundamental minimum.",
        "",
        "| Random 64-bit keys | Known-key N0 ceiling (J) | Exact N0 ceiling (J) | Readout/selection ceiling per key (pJ) |",
        "| --- | --- | --- | --- |",
    ]
    for count in (64, 256, 1024):
        rows = selected(requirements, n_words=count, n_bits=64, family="random", normalization="shared")
        limits = [row["design_ceilings"] for row in rows]
        lines.append(
            f"| {count} | {median(limits, 'known_key_sufficient_N0_j_ceiling'):.3g} | "
            f"{median(limits, 'exact_lookup_sufficient_N0_j_ceiling'):.3g} | "
            f"{1e12 * median(limits, 'receiver_selector_ceiling_j_per_word'):.3g} |"
        )
    lines += [
        "", "A complete budget must satisfy:", "",
        "```text",
        "E_search = E_wave / launch_efficiency + E_encoder + E_receivers + E_selector",
        "           + E_reference/control + P_idle / query_rate",
        "           + E_program / searches_between_updates + E_calibrate / searches_between_calibrations",
        "```",
        "", "No term above has been measured here. Insertion loss belongs in E_wave; launch efficiency is a separate transduction cost.",
        "Exact lookup must be compared with a competent hash/index implementation, not just a full digital scan.",
        "A filter/candidate-retrieval task needs its own approximate-search baseline and realistic query distribution.",
        "", "## Timing and delay footprint", "",
        "A D-symbol query and a D-tap FIR produce 2D-1 output symbols. Independent queries in this model require that full",
        "window or an explicit inter-packet interference solution. Peak latency is not complete-system throughput.",
        "For an illustrative 10 ns symbol period and D=64, the input lasts 640 ns and the isolated output window 1.27 us.",
        "The longest relative delay is 630 ns: 1.89 mm at an assumed acoustic speed of 3000 m/s, or 126 m at an assumed",
        "optical group speed of 2e8 m/s. These are path lengths, not device footprints. Spatial optical encoding is a different model.",
        "", "## What this can and cannot decide", "",
        "- A passive FIR can compute signed correlation; magnitude-only readout cannot distinguish complementary keys.",
        "- Fan-out, codebook geometry and exact-rejection precision must be counted, even with perfect material transmission.",
        "- Source noise and frozen tap errors are distinct from detector noise; more launch energy need not remove their error floors.",
        "- Raw-correlation lookup favors well-separated codebooks; shared-reference distance scoring is a concrete competing hypothesis for exact rejection.",
        "- Next compare both receivers with real source/reference noise and full readout cost before choosing exact CAM versus candidate filtering.",
        "- No power-off test occurred: nonvolatile keys are an assumption. No radiation, fabrication or commercial benefit is inferred.",
        "- These are three synthetic banks per condition, not a representative workload or a search over all wave architectures.",
        "", "Unmeasured requirements: " + "; ".join(study["unmeasured"]) + ".", "",
    ]
    return "\n".join(lines)


def plot_study(study: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    requirements = study["requirements"]
    figure, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
    counts = np.array([4, 16, 64, 256, 1024])
    for family, color in (("random", "#167d9a"), ("near_pairs", "#ba3854")):
        for topology, style in (("shared", "-"), ("split", "--")):
            rows = [row for row in requirements if row["family"] == family and row["normalization"] == topology and row["n_bits"] == 64]
            for axis, field in zip(axes, ("minimum_match_peak_energy_fraction", "known_key_energy_over_N0_bound")):
                values = [np.median([row[field] for row in rows if row["n_words"] == count]) for count in counts]
                axis.loglog(counts, values, style, marker="o", color=color, label=f"{family}, {topology}")
    exact = [np.median([row["exact_lookup_energy_over_N0_bound"] for row in requirements
                       if row["n_words"] == count and row["n_bits"] == 64 and row["family"] == "random" and row["normalization"] == "shared"])
             for count in counts]
    axes[1].loglog(counts, exact, ":", marker="s", color="#333333", label="arbitrary exact lookup, shared")
    axes[0].set_ylabel("Correct peak energy / total input energy")
    axes[1].set_ylabel("Sufficient E/N0 for detector error <= 1e-6")
    for axis in axes:
        axis.set_xlabel("Stored 64-bit keys")
        axis.grid(True, which="both", alpha=0.2)
        axis.legend(fontsize=8)
    figure.suptitle("Passive FIR bounds: simulated, ideal transmission")
    figure.savefig(output / "scaling.png", dpi=160)
    plt.close(figure)

    figure, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
    for axis, family in zip(axes, ("random", "near_pairs")):
        for profile, color in (("ideal", "#167d9a"), ("source_10pct", "#ba3854"), ("tap_phase_0.3rad", "#397b44")):
            rows = [row for row in study["trials"] if row["family"] == family and row["profile"] == profile]
            for metric, style, label in (("known_key_top1", "-", "top-1 error"), ("absent_query_false_positive", "--", "false accept")):
                rates = []
                for ratio in study["config"]["energy_ratios"]:
                    rate = np.mean([row[metric]["rate"] for row in rows if row["energy_over_N0"] == ratio])
                    rates.append(100 * (1 - rate if metric == "known_key_top1" else rate))
                axis.semilogx(study["config"]["energy_ratios"], rates, style, color=color, label=f"{profile}: {label}")
        axis.set_title(f"256 x 64, {family}")
        axis.set_xlabel("Nominal packet energy / detector N0")
        axis.set_ylabel("Simulated query error (%)")
        axis.set_ylim(-1, 101)
        axis.grid(True, alpha=0.2)
        axis.legend(fontsize=8)
    figure.suptitle("Input noise and fixed tap error need not vanish with launch energy")
    figure.savefig(output / "lookup_curves.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261122)
    parser.add_argument("--queries", type=int, default=512, help="queries of each class per codebook seed")
    parser.add_argument("--output", type=Path, default=Path("data/results/traveling_wave_cam"))
    arguments = parser.parse_args()
    output = arguments.output
    output.mkdir(parents=True, exist_ok=True)
    summary_path = output / "summary.json"
    if summary_path.exists():
        raise FileExistsError(f"Choose a new output directory; preserving {summary_path}")
    study = run_study(arguments.seed, arguments.queries)
    (output / "model_snapshot.py").write_bytes(Path(__file__).read_bytes())
    summary_path.write_text(json.dumps(study, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    plot_study(study, output)
    (output / "report.md").write_text(render_report(study), encoding="utf-8")
    print(
        f"Saved {len(study['requirements'])} bounds, {len(study['trials'])} baseline cases and "
        f"{len(study['reference_trials'])} reference comparisons to {output}"
    )


if __name__ == "__main__":
    main()