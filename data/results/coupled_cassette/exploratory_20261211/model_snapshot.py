"""Passive, mass-normalized oscillator-chain sensitivity model for PR #18.

Historical single-plate frequencies and Q can constrain diagonal terms only.
Coupling, link loss and gate authority are scenarios, not fitted cassette data.
Time is normalized by 2*pi*reference_hz; response is displacement per normalized
force, not power transmission or a calibrated PZT voltage transfer.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import sys

import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.linalg import expm
from scipy.signal import cont2discrete


HISTORICAL_Q = {
    "plate_I": "data/results/lab/100mm_plates/q_factor_plate_I_20260605_114525.json",
    "plate_H_short_wire": "data/results/lab/100mm_plates/q_factor_plate_H_20260605_120816.json",
    "25mm_short_wire": "data/results/lab/25mm_plate/q_factor_20260605_121617.json",
}
RING_DIRECTORY = "data/results/k_eff/ringdown_20261029"
TERM_DIRECTORY = "data/results/k_eff/termination_20261029"
NULL_DIRECTORY = "data/results/k_eff/nullring_20261029"
E3_SOURCE = "data/results/lab/25mm_plate/e3/e3_comparison_analysis.json"


@dataclass(frozen=True)
class OscillatorChain:
    stiffness: np.ndarray
    damping: np.ndarray
    reference_hz: float

    @property
    def size(self) -> int:
        return len(self.stiffness)

    @property
    def state_matrix(self) -> np.ndarray:
        return np.block([
            [np.zeros_like(self.stiffness), np.eye(self.size)],
            [-self.stiffness, -self.damping],
        ])

    def response(self, frequency_hz: np.ndarray, feedthrough=None) -> np.ndarray:
        """Return all displacement/force port pairs with optional electrical D."""
        frequency = np.atleast_1d(np.asarray(frequency_hz, dtype=float))
        if frequency.ndim != 1 or not np.isfinite(frequency).all() or np.any(frequency < 0):
            raise ValueError("frequency_hz must be a finite nonnegative vector")
        ratio = frequency / self.reference_hz
        dynamic = (self.stiffness[None, :, :]
                   - ratio[:, None, None] ** 2 * np.eye(self.size)
                   + 1j * ratio[:, None, None] * self.damping)
        response = np.linalg.solve(dynamic, np.broadcast_to(np.eye(self.size), dynamic.shape))
        if feedthrough is not None:
            direct = np.asarray(feedthrough, dtype=complex)
            if direct.shape != self.stiffness.shape or not np.isfinite(direct).all():
                raise ValueError("feedthrough must be a finite port-by-port matrix")
            response = response + direct
        return response

    def energy(self, state: np.ndarray) -> np.ndarray:
        """Stored mechanical energy in normalized mass and time units."""
        state = np.asarray(state, dtype=float)
        position, velocity = state[..., :self.size], state[..., self.size:]
        return 0.5 * (np.einsum("...i,ij,...j->...", position, self.stiffness, position)
                      + np.sum(velocity ** 2, axis=-1))

    def free_response(self, initial: np.ndarray, time_s: np.ndarray) -> np.ndarray:
        generator = 2 * np.pi * self.reference_hz * self.state_matrix
        return np.array([expm(generator * time) @ initial for time in time_s])

    def discrete(self, interval_s: float) -> tuple:
        """Exact zero-order-hold electronic state-space comparator."""
        if not np.isfinite(interval_s) or interval_s <= 0:
            raise ValueError("interval_s must be finite and positive")
        scale = 2 * np.pi * self.reference_hz
        drive = np.vstack([np.zeros((self.size, self.size)), np.eye(self.size)])
        observe = np.hstack([np.eye(self.size), np.zeros((self.size, self.size))])
        return cont2discrete((scale * self.state_matrix, scale * drive,
                             observe, np.zeros_like(self.stiffness)), interval_s)


def make_chain(
    frequency_hz,
    quality_factors,
    coupling_to_linewidth: float = 1.0,
    link_loss_to_intrinsic: float = 0.0,
    gate_detuning_linewidths: float = 0.0,
    gate_extra_damping: float = 0.0,
    gate_damping_scale: float = 1.0,
) -> OscillatorChain:
    """Build a passive nearest-neighbor chain with a phenomenological middle gate.

For equal sites and weak coupling, coupling_to_linewidth approximates g/gamma,
where gamma is amplitude decay rate. Gate detuning is in full f/Q linewidths;
extra damping is a multiple of the original middle-site damping. Neither knob
is a measured electrical-shunt model. Gate states are static: switching work
and switch transients are outside this model.
"""
    if np.iscomplexobj(frequency_hz) or np.iscomplexobj(quality_factors):
        raise ValueError("frequencies and quality factors must be real")
    frequency = np.asarray(frequency_hz, dtype=float)
    quality = np.asarray(quality_factors, dtype=float)
    if (frequency.ndim != 1 or not frequency.size or quality.shape != frequency.shape
            or not np.isfinite(frequency).all() or not np.isfinite(quality).all()
            or np.any(frequency <= 0) or np.any(quality <= 0)):
        raise ValueError("frequencies and quality factors must be matching positive finite vectors")
    nonnegative = [coupling_to_linewidth, link_loss_to_intrinsic, gate_extra_damping]
    if not np.isfinite(nonnegative).all() or np.any(np.asarray(nonnegative) < 0):
        raise ValueError("coupling and added loss must be finite and nonnegative")
    if not np.isfinite(gate_detuning_linewidths):
        raise ValueError("gate detuning must be finite")
    if not np.isfinite(gate_damping_scale) or gate_damping_scale <= 0:
        raise ValueError("gate damping scale must be finite and positive")
    reference = float(np.median(frequency))
    reference_quality = float(np.median(quality))
    ratios = frequency / reference
    tuned = ratios.copy()
    middle = len(frequency) // 2
    tuned[middle] += gate_detuning_linewidths / reference_quality
    if tuned[middle] <= 0:
        raise ValueError("gate tuning must leave a positive natural frequency")
    incidence = np.diff(np.eye(len(frequency)), axis=0)
    laplacian = incidence.T @ incidence
    stiffness = np.diag(tuned ** 2) + coupling_to_linewidth / reference_quality * laplacian
    damping = np.diag(ratios / quality) + link_loss_to_intrinsic / reference_quality * laplacian
    damping[middle, middle] += (gate_damping_scale - 1 + gate_extra_damping) * ratios[middle] / quality[middle]
    return OscillatorChain(stiffness, damping, reference)


def _read_json(path: Path):
    return json.loads(path.read_text())


def _runs(document: dict) -> list:
    runs = document["runs"]
    return list(runs.values()) if isinstance(runs, dict) else runs


def run_entries(root: Path, directory: str) -> list:
    return [entry for line in (root / directory / "log.jsonl").read_text().splitlines()
            if line.strip() for entry in [json.loads(line)] if entry.get("event") == "run"]


def e3_stability(document: dict) -> dict:
    """Descriptive distances only: one observation per position cannot estimate accuracy."""
    modes = document["modes"]
    subsets = {"all": np.arange(len(modes)),
               "historically_selected_stable": np.array(document["stable_mode_indices"])}
    summary = {}
    for name, indices in subsets.items():
        fingerprints = np.array([[modes[index]["delta_" + position] for index in indices]
                                 for position in ["A", "B", "C"]])
        drift = np.array([modes[index]["drift"] for index in indices], dtype=float)
        distances = [float(np.linalg.norm(fingerprints[first] - fingerprints[second]))
                     for first, second in [(0, 1), (0, 2), (1, 2)]]
        drift_norm = float(np.linalg.norm(drift))
        summary[name] = {
            "mode_channel_count": len(indices), "pair_distances_hz": distances,
            "drift_vector_norm_hz": drift_norm,
            "mean_separation_over_drift": float(np.mean(distances) / drift_norm),
            "minimum_separation_over_drift": min(distances) / drift_norm,
            "minimum_separation_over_two_drift_radii": min(distances) / (2 * drift_norm),
            "absolute_drift_in_linewidths": [abs(modes[index]["drift"]) / modes[index]["bw_bare"]
                                             for index in indices],
            "absolute_drift_fraction": [abs(modes[index]["drift"]) / modes[index]["f0_bare"]
                                         for index in indices],
        }
    summary["limitation"] = ("One sequential A/B/C loading series and two bare baselines on one plate. "
                             "Observed drift is not a noise standard deviation or a confidence interval. "
                             "The stable subset was selected historically, not held out here.")
    return summary


def load_evidence(root: Path) -> dict:
    historical = {}
    for name, relative in HISTORICAL_Q.items():
        document = _read_json(root / relative)
        modes, seen = [], set()
        for record in document["results"]:
            key = (record.get("channel", document.get("channel")), record["f0_hz"])
            if record.get("status") != "ok" or key in seen:
                continue
            seen.add(key)
            modes.append({"frequency_hz": record["f0_hz"], "quality": record["Q"],
                          "peak_mV": record["peak_mV"],
                          "tau_ms": 1000 * record["Q"] / (np.pi * record["f0_hz"]),
                          "bandwidth_over_sweep_step": record["bw_hz"] / document["config"]["fine_step_hz"]})
        historical[name] = {"source": relative, "modes": modes,
                            "input_records": len(document["results"]), "retained_records": len(modes),
                            "tau_ms_median": float(np.median([mode["tau_ms"] for mode in modes]))}
    ring = _read_json(root / RING_DIRECTORY / "ring_result.json")
    ring_modes = []
    for run in _runs(ring):
        for name, window in run["windows"].items():
            down = window["down"]
            frequency = window.get("free_decay_hz", window["f_act_hz"])
            ring_modes.append({"window": name, "passed_historical_cut": down["pass"],
                               "frequency_hz": frequency, "tau_ms": down["tau_ms"],
                               "quality_from_decay": np.pi * frequency * down["tau_ms"] / 1000,
                               "r2": down["r2"], "n_captures": down["n_scored"],
                               "tau_q_ms": window["tau_Q_ms"]})
    confirmation = _runs(_read_json(root / TERM_DIRECTORY / "confirm_result.json"))[0]
    reference = _runs(_read_json(root / TERM_DIRECTORY / "term_result.json"))[0]
    gates = []
    for name, window in confirmation["windows"].items():
        if not window["scored"]:
            continue
        grounded = window["down"]["grounded"]
        prior = reference["windows"][name]
        tau = grounded["tau_ms"] / 1000
        gates.append({"window": name, "frequency_hz": grounded["f_free_hz"],
                      "tau_s": tau, "quality": np.pi * grounded["f_free_hz"] * tau,
                      "paired_tau_ratio": window["down"]["paired_ratio"],
                      "frequency_shift_hz": window["f_shift_hz"],
                      "shift_linewidths": np.pi * tau * window["f_shift_hz"],
                      "between_run_shift_difference_hz": window["f_shift_hz"] - prior["f_shift_hz"],
                      "between_run_tau_ratio_difference": window["down"]["paired_ratio"] - prior["down"]["paired_ratio"],
                      "between_run_frequency_displacement_hz": max(
                          abs(window["down"][condition]["f_free_hz"] - prior["down"][condition]["f_free_hz"])
                          for condition in ["grounded", "open"])})
    return {"historical_q": historical, "ringdown_modes": ring_modes,
            "termination": {"verdict": confirmation["verdict"],
                            "median_paired_ratio": confirmation["median_paired_ratio"],
                            "terminal_capacitance_nF": confirmation["held_high"]["terminal_C_nF"],
                            "gates": gates}, "e3": e3_stability(_read_json(root / E3_SOURCE))}


def complex_envelope(signal_mv: np.ndarray, frequency_hz: float, sample_rate_hz: float) -> np.ndarray:
    samples = np.arange(len(signal_mv))
    mixed = (signal_mv - np.mean(signal_mv)) * np.exp(-2j * np.pi * frequency_hz * samples / sample_rate_hz)
    window = np.hanning(int(round(0.0004 * sample_rate_hz)) | 1)
    return 2 * np.convolve(mixed, window / np.sum(window), mode="same")


def reanalyze_null(root: Path) -> list:
    """Post-hoc phase-free per-capture RMS; not the original coherent-mean scorer."""
    entry = next(entry for entry in run_entries(root, NULL_DIRECTORY)
                 if entry["run_id"] == "null_20261029_141642")
    sample_rate = entry["settings"]["sample_rate_hz"]
    with np.load(root / entry["raw_file"], allow_pickle=False) as raw:
        receiver = raw["ring_A"].astype(np.int32) * float(raw["mv_per_count_A"])
        drive = raw["ring_B"].astype(np.int32) * float(raw["mv_per_count_B"])
    with np.load(root / entry["meta_file"], allow_pickle=False) as archive:
        meta = {key: archive[key] for key in archive.files}
    time = np.arange(receiver.shape[1]) / sample_rate
    results = []
    for target in ["58510", "90615"]:
        conditions = {}
        for condition in ["S2", "N"]:
            captures = []
            indices = np.flatnonzero((meta["target"] == target) & (meta["cond"] == condition)
                                     & (meta["ovf"] == 0) & (meta["clipA"] == 0) & (meta["clipB"] == 0))
            for index in indices:
                high = np.flatnonzero(drive[index] > 1000)
                if not high.size:
                    continue
                frequency = float(meta["f_act"][index])
                stop = high[-1] / sample_rate + 0.5 / frequency
                if not 0.0005 <= stop <= 0.002:
                    continue
                envelope = complex_envelope(receiver[index], frequency, sample_rate)
                relative_time = time - stop
                before = (relative_time > -0.00045) & (relative_time < -0.00025)
                after = (relative_time >= 0.0003) & (relative_time <= 0.0015)
                captures.append({"index": int(index),
                                 "drive_rms_mV": float(np.sqrt(np.mean(abs(envelope[before]) ** 2))),
                                 "post_rms_mV": float(np.sqrt(np.mean(abs(envelope[after]) ** 2)))})
            if len(captures) < 5:
                raise ValueError("fewer than five valid null/control captures")
            conditions[condition] = {"captures": captures, "count": len(captures),
                                     "drive_rms_mV": float(np.median([record["drive_rms_mV"] for record in captures])),
                                     "post_rms_mV": float(np.median([record["post_rms_mV"] for record in captures]))}
        drive_ratio = conditions["N"]["drive_rms_mV"] / conditions["S2"]["drive_rms_mV"]
        results.append({"target": target, "conditions": conditions, "drive_amplitude_ratio": drive_ratio,
                        "drive_null_db": float(20 * np.log10(drive_ratio)),
                        "post_stop_amplitude_ratio": conditions["N"]["post_rms_mV"] / conditions["S2"]["post_rms_mV"]})
    return results


def input_manifest(root: Path) -> dict:
    paths = set(HISTORICAL_Q.values()) | {E3_SOURCE, __file__}
    paths.update([RING_DIRECTORY + "/ring_result.json", TERM_DIRECTORY + "/term_result.json",
                  TERM_DIRECTORY + "/confirm_result.json"])
    paths.update([RING_DIRECTORY + "/score_ring.py", RING_DIRECTORY + "/ring_capture.py",
                  TERM_DIRECTORY + "/score_term.py", TERM_DIRECTORY + "/score_confirm.py",
                  TERM_DIRECTORY + "/term_capture.py", "data/results/k_eff/overnight_20261026/fit_zoom.py",
                  "tools/k_eff_ft1_capture.py"])
    for directory in [RING_DIRECTORY, TERM_DIRECTORY, NULL_DIRECTORY]:
        paths.add(directory + "/log.jsonl")
        for entry in run_entries(root, directory):
            for kind in ["raw", "meta"]:
                relative = entry[kind + "_file"]
                digest = hashlib.sha256((root / relative).read_bytes()).hexdigest()
                if digest != entry[kind + "_sha256"]:
                    raise ValueError("capture-time hash mismatch: " + relative)
                paths.add(relative)
    manifest = {}
    for relative in sorted(paths):
        path = root / relative
        manifest[str(path.relative_to(root))] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                               "bytes": path.stat().st_size}
    return manifest


def _offline_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def replay_historical_scores(root: Path) -> dict:
    """Call offline scoring functions only; never call capture main or Bench."""
    ring_scorer = _offline_module(root / RING_DIRECTORY / "score_ring.py", "cassette_ring_scorer")
    saved_ring = _read_json(root / RING_DIRECTORY / "ring_result.json")
    ring_windows, maximum_tau_error = 0, 0.0
    for entry in run_entries(root, RING_DIRECTORY):
        replay = ring_scorer.score_run(entry)
        saved = saved_ring["runs"][entry["run_id"]]
        for name, window in replay["windows"].items():
            ring_windows += 1
            for direction in ["down", "up"]:
                maximum_tau_error = max(maximum_tau_error,
                                        abs(window[direction]["tau_ms"] - saved["windows"][name][direction]["tau_ms"]))
                np.testing.assert_allclose(window[direction]["tau_ms"], saved["windows"][name][direction]["tau_ms"],
                                           rtol=1e-7, atol=1e-6)
                assert window[direction]["pass"] == saved["windows"][name][direction]["pass"]
    confirmer = _offline_module(root / TERM_DIRECTORY / "score_confirm.py", "cassette_term_scorer")
    entries = run_entries(root, TERM_DIRECTORY)
    prior = confirmer.st.score_run(next(entry for entry in entries if entry["run_id"] == "F2_20261029_215522"))
    confirmation = confirmer.confirm(next(entry for entry in entries if entry["run_id"] == "F2_20261029_221306"), prior)
    saved = _runs(_read_json(root / TERM_DIRECTORY / "confirm_result.json"))[0]
    maximum_ratio_error = 0.0
    maximum_shift_error = 0.0
    for name, window in confirmation["windows"].items():
        expected = saved["windows"][name]
        maximum_ratio_error = max(maximum_ratio_error, abs(window["down"]["paired_ratio"] - expected["down"]["paired_ratio"]))
        maximum_shift_error = max(maximum_shift_error, abs(window["f_shift_hz"] - expected["f_shift_hz"]))
        np.testing.assert_allclose(window["down"]["paired_ratio"], expected["down"]["paired_ratio"], rtol=1e-7, atol=1e-6)
        np.testing.assert_allclose(window["f_shift_hz"], expected["f_shift_hz"], rtol=1e-7, atol=0.001)
        assert window["scored"] == expected["scored"]
    assert confirmation["verdict"] == saved["verdict"]
    return {"ringdown_windows": ring_windows, "ringdown_max_tau_difference_ms": maximum_tau_error,
            "termination_windows_including_exclusions": len(confirmation["windows"]),
            "termination_max_ratio_difference": maximum_ratio_error,
            "termination_max_shift_difference_hz": maximum_shift_error,
            "termination_verdict": confirmation["verdict"], "hardware_opened": False}


def _drift_response_change(chain: OscillatorChain, frequencies: np.ndarray, displacement_hz: float) -> float:
    carrier = [chain.reference_hz]
    original = chain.response(carrier)[0, 2, 0]
    changes = []
    for direction in [-1, 1]:
        for pattern in [np.ones(3), np.array([0, 1, 0])]:
            shifted = frequencies + direction * displacement_hz * pattern
            stiffness = chain.stiffness + np.diag((shifted ** 2 - frequencies ** 2) / chain.reference_hz ** 2)
            drifted = OscillatorChain(stiffness, chain.damping, chain.reference_hz)
            changes.append(abs(drifted.response(carrier)[0, 2, 0] - original))
    return float(max(changes))


def evaluate_case(anchor: dict, coupling: float, link_loss: float, mismatch: float,
                  gate_shift=None, gate_scale=None, extra_damping: float = 0.0,
                  handling_drift_fraction: float = 0.0) -> dict:
    """Fixed carrier/band metrics; frequency-search maxima are diagnostics only."""
    frequency, quality = anchor["frequency_hz"], anchor["quality"]
    bandwidth = frequency / quality
    frequencies = frequency + bandwidth * np.array([-mismatch, 0, mismatch])
    shift = anchor["shift_linewidths"] if gate_shift is None else gate_shift
    scale = 1 / anchor["paired_tau_ratio"] if gate_scale is None else gate_scale
    chain = make_chain(frequencies, [quality] * 3, coupling, link_loss)
    gated = make_chain(frequencies, [quality] * 3, coupling, link_loss,
                       gate_detuning_linewidths=shift, gate_damping_scale=scale,
                       gate_extra_damping=extra_damping)
    offsets = np.linspace(-3, 3, 601)
    response = chain.response(frequency + bandwidth * offsets)
    altered = gated.response(frequency + bandwidth * offsets)
    center = len(offsets) // 2
    band = abs(offsets) <= 0.5
    cross, after = response[:, 2, 0], altered[:, 2, 0]
    if coupling == 0 and link_loss == 0:
        band_db, phase_deg, max_db, max_phase = 0.0, 0.0, 0.0, 0.0
    else:
        band_db = float(10 * np.log10(np.sum(abs(after[band]) ** 2) / np.sum(abs(cross[band]) ** 2)))
        phases = np.degrees(np.angle(after * cross.conj()))
        phase_deg = float(phases[center])
        max_db = float(np.max(abs(20 * np.log10(abs(after) / abs(cross)))))
        max_phase = float(np.max(abs(phases)))
    singular = np.linalg.svd(response[center], compute_uv=False)
    powers = singular ** 2
    effective_rank = float(np.sum(powers) ** 2 / np.sum(powers ** 2))
    signs = np.diag([1, -1, 1])
    signed_singular = np.linalg.svd(signs @ response[center] @ signs, compute_uv=False)
    drop = np.diag([1.0, 0.0, 1.0])
    frozen_decode = np.linalg.solve(response[center], drop @ response[center])
    change = abs(after[center] - cross[center])
    within_mount_drift = _drift_response_change(chain, frequencies, anchor["between_run_frequency_displacement_hz"])
    handling_drift = _drift_response_change(chain, frequencies, handling_drift_fraction * frequency)
    return {
        "anchor": anchor["window"], "coupling_to_linewidth": coupling,
        "link_loss_to_intrinsic": link_loss, "mismatch_linewidths": mismatch,
        "gate_shift_linewidths": shift, "gate_damping_scale": scale, "gate_extra_damping": extra_damping,
        "band_change_db": band_db, "carrier_phase_change_deg": phase_deg,
        "frequency_search_max_abs_db": max_db, "frequency_search_max_abs_phase_deg": max_phase,
        "fixed_band_or_phase_screen": bool(abs(band_db) >= 6 or abs(phase_deg) >= 30),
        "relative_cross_response_at_carrier": float(abs(cross[center]) / quality),
        "relative_cross_response_band_rms": float(np.sqrt(np.mean(abs(cross[band]) ** 2)) / quality),
        "effective_complex_port_rank": effective_rank,
        "normalized_singular_values": (singular / quality).tolist(),
        "observable_dimensions_at_assumed_noise": {
            str(floor): int(np.sum(singular / quality >= np.sqrt(10) * floor))
            for floor in [0.001, 0.01, 0.1]},
        "orientation_sign_only_singular_error": float(np.max(abs(signed_singular - singular)) / np.max(singular)),
        "reciprocity_relative_error": float(np.max(abs(response - response.transpose(0, 2, 1))) / np.max(abs(response))),
        "frozen_three_input_decode_error_after_one_port_loss": float(np.linalg.norm(frozen_decode - np.eye(3)) / np.sqrt(3)),
        "gate_change_over_same_mount_displacement": float(change / within_mount_drift) if within_mount_drift else None,
        "gate_change_over_cross_hardware_handling_stress": float(change / handling_drift) if handling_drift else None,
        "slowest_pole_tau_ms": float(-1000 / (2 * np.pi * frequency * np.max(np.linalg.eigvals(chain.state_matrix).real))),
    }


def sweep_cases(evidence: dict) -> dict:
    handling = float(np.median(evidence["e3"]["historically_selected_stable"]["absolute_drift_fraction"]))
    measured = [evaluate_case(anchor, coupling, loss, mismatch, handling_drift_fraction=handling)
                for anchor in evidence["termination"]["gates"]
                for coupling in [0, 0.03, 0.1, 0.3, 1, 3, 10, 30]
                for loss in [0, 0.3, 1, 3] for mismatch in [0, 1, 3, 10]]
    anchor = evidence["termination"]["gates"][0]
    hypothetical = [evaluate_case(anchor, coupling, loss, mismatch, gate_shift=shift,
                                  gate_scale=1.0, extra_damping=damping, handling_drift_fraction=handling)
                    for coupling in [0.1, 1, 3, 10] for loss in [0, 1] for mismatch in [0, 1, 3]
                    for shift in [0, 0.1, 0.3, 1, 3, 10] for damping in [0, 0.1, 1, 10]]
    feedthrough_cases = []
    for anchor in evidence["termination"]["gates"]:
        frequency, quality = anchor["frequency_hz"], anchor["quality"]
        chain = make_chain([frequency] * 3, [quality] * 3, 3)
        gate = make_chain([frequency] * 3, [quality] * 3, 3,
                          gate_detuning_linewidths=anchor["shift_linewidths"],
                          gate_damping_scale=1 / anchor["paired_tau_ratio"])
        mechanical = chain.response([frequency])[0, 2, 0]
        gated = gate.response([frequency])[0, 2, 0]
        for fraction in [0.001, 0.01, 0.1, 1]:
            for phase in [0, np.pi / 2, np.pi, 3 * np.pi / 2]:
                direct = quality * fraction * np.exp(1j * phase)
                feedthrough_cases.append({"anchor": anchor["window"], "feedthrough_over_isolated_peak": fraction,
                                          "feedthrough_phase_rad": phase,
                                          "observed_gate_db": float(20 * np.log10(abs((gated + direct) / (mechanical + direct)))),
                                          "mechanical_to_null_db": float(20 * np.log10(abs(mechanical / direct))),
                                          "broken_path_residual_over_isolated_peak": fraction})
    return {"measured_effect_transferred_to_unknown_cassette": measured,
            "hypothetical_stronger_gates": hypothetical, "electrical_feedthrough_scenarios": feedthrough_cases}


def electronic_comparison(anchor: dict) -> dict:
    chain = make_chain([anchor["frequency_hz"]] * 3, [anchor["quality"]] * 3, 3, 0.3)
    interval = 0.2 * anchor["tau_s"]
    transition, drive, _, _, _ = chain.discrete(interval)
    generator = 2 * np.pi * chain.reference_hz * chain.state_matrix
    inputs = 2 * np.pi * chain.reference_hz * np.vstack([np.zeros((3, 3)), np.eye(3)])
    random = np.random.default_rng(20261211)
    discrete_state = random.normal(size=6)
    integrated_state = discrete_state.copy()
    errors = []
    for step in range(12):
        force = np.zeros(3)
        force[step % 3] = random.normal()
        discrete_state = transition @ discrete_state + drive @ force
        solution = solve_ivp(lambda time, state: generator @ state + inputs @ force,
                             (0, interval), integrated_state, rtol=1e-10, atol=1e-12)
        integrated_state = solution.y[:, -1]
        errors.append(float(np.linalg.norm(discrete_state - integrated_state) / max(np.linalg.norm(discrete_state), 1e-12)))
    return {"steps": len(errors), "interval_s": interval, "max_relative_state_error": max(errors),
            "interpretation": "Same linear operator by construction, checked with an independent ODE solver; no hardware cost comparison."}


def summarize_study(evidence: dict, cases: dict, replay: dict) -> dict:
    measured = cases["measured_effect_transferred_to_unknown_cassette"]
    hypothetical = cases["hypothetical_stronger_gates"]
    ringdown = [record for record in evidence["ringdown_modes"] if record["passed_historical_cut"]]
    lifetime = np.array([record["tau_ms"] / 1000 for record in ringdown])
    screen = [record for record in measured if record["fixed_band_or_phase_screen"]]
    observable = [record for record in screen if record["relative_cross_response_band_rms"] >= np.sqrt(10) * 0.01]
    hypothetical_screen = [record for record in hypothetical if record["fixed_band_or_phase_screen"]]
    assumed_quality = 2300
    settling_cycles = assumed_quality / np.pi * np.log(32)
    return {"evidence": evidence, "raw_score_replay": replay,
            "electronic_comparison": electronic_comparison(evidence["termination"]["gates"][0]),
            "measured_gate_sweep": {
                "cases": len(measured), "fixed_band_or_phase_screen_count": len(screen),
                "screen_and_assumed_1pct_noise_count": len(observable),
                "max_abs_fixed_band_change_db": max(abs(record["band_change_db"]) for record in measured),
                "max_abs_carrier_phase_change_deg": max(abs(record["carrier_phase_change_deg"]) for record in measured),
                "diagnostic_frequency_search_max_db": max(record["frequency_search_max_abs_db"] for record in measured),
                "diagnostic_frequency_search_max_phase_deg": max(record["frequency_search_max_abs_phase_deg"] for record in measured),
                "max_reciprocity_error": max(record["reciprocity_relative_error"] for record in measured),
                "max_orientation_sign_singular_error": max(record["orientation_sign_only_singular_error"] for record in measured)},
            "hypothetical_gate_sweep": {"cases": len(hypothetical), "fixed_band_or_phase_screen_count": len(hypothetical_screen)},
            "memory": {"historically_passing_windows": len(lifetime),
                       "tau_ms_min_median_max": [float(np.min(lifetime) * 1000), float(np.median(lifetime) * 1000), float(np.max(lifetime) * 1000)],
                       "amplitude_retention_at_100ms_max": float(np.max(np.exp(-0.1 / lifetime))),
                       "amplitude_retention_at_0_5ms_range": [float(np.min(np.exp(-0.0005 / lifetime))), float(np.max(np.exp(-0.0005 / lifetime)))],
                       "times_for_4bit_half_lsb_settling_ms_range": [float(np.min(lifetime) * np.log(32) * 1000), float(np.max(lifetime) * np.log(32) * 1000)],
                       "pulse_interval_over_tau": [0.2, 1, 5], "free_amplitude_retention": np.exp(-np.array([0.2, 1, 5])).tolist()},
            "scaling_sensitivity_only": {"assumed_Q": assumed_quality, "four_bit_half_lsb_settling_cycles": settling_cycles,
                                         "slowdown_from_ten_cycle_independent_settling": settling_cycles / 10,
                                         "raw_weight_capacity_bytes": 256 * 512 ** 2 * 4 / 8,
                                         "seven_billion_weight_capacity_ratio": 7e9 / (256 * 512 ** 2),
                                         "note": "Not a throughput prediction; continuous-state protocols need separate task validation."}}


def plot_study(output: Path, evidence: dict, cases: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(2, 2, figsize=(11, 8), constrained_layout=True)
    for anchor in evidence["termination"]["gates"]:
        selected = [record for record in cases["measured_effect_transferred_to_unknown_cassette"]
                    if record["anchor"] == anchor["window"] and record["link_loss_to_intrinsic"] == 0
                    and record["mismatch_linewidths"] == 0 and record["coupling_to_linewidth"] > 0]
        coupling = [record["coupling_to_linewidth"] for record in selected]
        for axis, key in zip(axes.flat, ["band_change_db", "carrier_phase_change_deg",
                                       "relative_cross_response_band_rms", "effective_complex_port_rank"]):
            axis.plot(coupling, [abs(record[key]) for record in selected], marker=".", label=anchor["window"])
            axis.set_xscale("log")
            axis.set_xlabel("Assumed coupling / linewidth")
            axis.grid(alpha=0.2)
    axes[0, 0].axhline(6, color="black", linestyle="--", label="PR screen")
    axes[0, 1].axhline(30, color="black", linestyle="--")
    for axis, title in zip(axes.flat, ["Fixed-band amplitude change (dB)", "Carrier phase change (degrees)",
                                     "Cross-port response / isolated peak", "Effective complex-port rank"]):
        axis.set_title(title)
    axes[1, 0].set_yscale("log")
    axes[0, 0].legend(fontsize=8)
    figure.suptitle("Transferred measured gate effects; identical hypothetical sites, no link loss")
    figure.savefig(output / "sensitivity.png", dpi=160)
    plt.close(figure)
    figure, axes = plt.subplots(1, 3, figsize=(12, 4), constrained_layout=True)
    modes = [record for record in evidence["ringdown_modes"] if record["passed_historical_cut"]]
    axes[0].barh([record["window"] for record in modes], [record["tau_ms"] for record in modes], color="#237a57")
    axes[0].set_xlabel("Amplitude lifetime (ms)")
    axes[0].set_title("October ringdown, prior passing subset")
    gates = evidence["termination"]["gates"]
    axes[1].bar([record["window"] for record in gates], [record["paired_tau_ratio"] for record in gates], color="#c06432")
    axes[1].axhline(1, color="black", linewidth=1)
    axes[1].set_ylim(0.9, 1.2)
    axes[1].tick_params(axis="x", rotation=45)
    axes[1].set_title("Confirmed open / grounded lifetime")
    stable = evidence["e3"]["historically_selected_stable"]
    axes[2].bar(["A-B", "A-C", "B-C"], np.array(stable["pair_distances_hz"]) / stable["drift_vector_norm_hz"], color="#367e9b")
    axes[2].axhline(1, color="black", linestyle="--")
    axes[2].set_ylabel("Distance / observed drift displacement")
    axes[2].set_title("June E3, selected stable subset")
    figure.savefig(output / "evidence.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, default=Path("data/results/coupled_cassette/exploratory_20261211"))
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output if args.output.is_absolute() else root / args.output
    manifest = input_manifest(root)
    protocol = {"status": "Exploratory retrospective modeling, not preregistered hardware validation",
                "seed": 20261211, "input_manifest": manifest,
                "runtime": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
                "coupling_grid": [0, 0.03, 0.1, 0.3, 1, 3, 10, 30], "link_loss_grid": [0, 0.3, 1, 3],
                "mismatch_linewidths": [0, 1, 3, 10],
                "scoring_band_linewidths": [-0.5, 0.5], "diagnostic_search_linewidths": [-3, 3], "frequency_points": 601,
                "screens": {"amplitude_db": 6, "phase_degrees": 30, "assumed_noise_over_isolated_peak": 0.01},
                "hypothetical_grid": {"coupling": [0.1, 1, 3, 10], "link_loss": [0, 1], "mismatch": [0, 1, 3],
                                      "gate_shift_linewidths": [0, 0.1, 0.3, 1, 3, 10], "extra_intrinsic_damping": [0, 0.1, 1, 10]},
                "boundaries": ["Single-plate effects transferred to a hypothetical three-site chain are NOT cassette measurements.",
                               "All measured gate calibrations include both TX terminations, not an isolated single-PZT gate.",
                               "Response is normalized displacement/force, NOT transmission efficiency or voltage gain.",
                               "No raw electrical noise calibration for a new cassette; assumed floors are sensitivity only.",
                               "Coupling, link dissipation and geometric mismatch are unmeasured scenario inputs.",
                               "No aligned/alternating builds, nonlinear operation, switching energy or manufactured weights modeled.",
                               "Counts across a parameter grid are not probabilities, independent samples or confidence intervals.",
                               "E3 handling stress is from a different plate, not a fitted new-cassette drift distribution."]}
    output.mkdir(parents=True, exist_ok=False)
    (output / "protocol.json").write_text(json.dumps(protocol, indent=2, allow_nan=False) + "\n")
    shutil.copyfile(Path(__file__), output / "model_snapshot.py")
    print("Input hashes verified; protocol frozen. Replaying historical raw scores.", flush=True)
    replay = replay_historical_scores(root)
    evidence = load_evidence(root)
    evidence["raw_null"] = reanalyze_null(root)
    print("Historical replay complete. Running measured-effect and hypothetical sweeps.", flush=True)
    cases = sweep_cases(evidence)
    summary = summarize_study(evidence, cases, replay)
    (output / "cases.json").write_text(json.dumps(cases, indent=2, allow_nan=False) + "\n")
    (output / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot_study(output, evidence, cases)
    print(json.dumps({key: summary[key] for key in ["raw_score_replay", "measured_gate_sweep",
                                                  "hypothetical_gate_sweep", "electronic_comparison", "memory"]}, indent=2))
    print("Saved exploratory study to " + str(output))


if __name__ == "__main__":
    main()