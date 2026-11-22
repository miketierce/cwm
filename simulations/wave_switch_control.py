"""Conditional field-controlled wave routing and constrained accumulation.

A control field is represented by the phase of a two-path coupler. This is
an effective passive routing model, not a material implementation: converting
electric/magnetic fields or pump waves into that phase remains unvalidated.
Control-source energy is separate from the routed signal energy.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import scipy
from scipy.optimize import brentq
from scipy.special import ndtr

from simulations import traveling_wave_cam, wave_lookup_dynamics
from simulations.wave_lookup_dynamics import resonant_accumulator


def control_phase_response(targets: np.ndarray, response_steps: float, initial_phase: float = 0.0) -> np.ndarray:
    """First-order field response in units of one signal circulation step."""
    targets = np.asarray(targets, dtype=float)
    if targets.ndim != 1 or not len(targets) or not np.isfinite(targets).all():
        raise ValueError("targets must be a finite nonempty vector")
    if not np.isfinite(response_steps) or response_steps < 0 or not np.isfinite(initial_phase):
        raise ValueError("response_steps must be nonnegative and initial phase finite")
    decay = np.exp(-1 / response_steps) if response_steps else 0.0
    phase = initial_phase
    result = []
    for target in targets:
        phase = target + decay * (phase - target)
        result.append(phase)
    return np.array(result)


def field_routed_accumulator(
    inputs: np.ndarray,
    phase_rad: np.ndarray,
    visibility: float = 1.0,
    internal_loss_fraction: float = 0.001,
    initial_amplitude: complex = 0.0,
) -> dict:
    """Route signal energy with retention power (1 + visibility*cos(phase))/2.

An ideal zero phase closes the output; pi opens it. Both ports of the
coupler are included. Visibility is an effective routing contrast, not a
measured interferometer specification. No energy from the control field is
credited to the signal: frequency conversion or gain needs a different model.
"""
    inputs = np.asarray(inputs, dtype=np.complex128)
    phases = np.asarray(phase_rad, dtype=float)
    if inputs.ndim != 1 or not len(inputs) or phases.shape != inputs.shape:
        raise ValueError("inputs and phase_rad must be equal-length nonempty vectors")
    if not np.isfinite(inputs).all() or not np.isfinite(phases).all() or not np.isfinite(initial_amplitude):
        raise ValueError("all fields must be finite")
    if not np.isfinite(visibility) or not 0 <= visibility <= 1:
        raise ValueError("visibility must be in [0, 1]")
    if not np.isfinite(internal_loss_fraction) or not 0 <= internal_loss_fraction <= 1:
        raise ValueError("internal_loss_fraction must be in [0, 1]")
    retention = np.sqrt(np.clip((1 + visibility * np.cos(phases)) / 2, 0, 1))
    coupling = np.sqrt(1 - retention ** 2)
    state = complex(initial_amplitude)
    states = []
    outputs = []
    losses = []
    for pulse, stored_fraction, output_fraction in zip(inputs, retention, coupling):
        losses.append(internal_loss_fraction * abs(state) ** 2)
        surviving = state * np.sqrt(1 - internal_loss_fraction)
        outputs.append(stored_fraction * pulse - output_fraction * surviving)
        state = stored_fraction * surviving + output_fraction * pulse
        states.append(state)
    supplied = float(np.sum(np.abs(inputs) ** 2) + abs(initial_amplitude) ** 2)
    output_energy = float(np.sum(np.abs(outputs) ** 2))
    internal_loss = float(np.sum(losses))
    stored_energy = float(abs(state) ** 2)
    return {
        "states": np.array(states), "outputs": np.array(outputs),
        "initial_energy": float(abs(initial_amplitude) ** 2),
        "input_energy": float(np.sum(np.abs(inputs) ** 2)),
        "output_energy": output_energy, "internal_loss_energy": internal_loss,
        "final_stored_energy": stored_energy,
        "energy_balance_residual": supplied - output_energy - internal_loss - stored_energy,
    }


def peak_limited_pulses(weights: np.ndarray, total_energy: float, peak_energy_per_step: float) -> np.ndarray:
    """Maximize a known linear-mode amplitude subject to total and peak energy.

The optimum is proportional to the conjugated response weights until a pulse
reaches the peak cap. Only useful nonzero-weight slots consume the budget.
The identical optimization is available to a conventional weighted integrator.
"""
    weights = np.asarray(weights, dtype=np.complex128)
    if weights.ndim != 1 or not len(weights) or not np.isfinite(weights).all():
        raise ValueError("weights must be a finite nonempty vector")
    if not np.isfinite(total_energy) or total_energy < 0:
        raise ValueError("total_energy must be finite and nonnegative")
    if not np.isfinite(peak_energy_per_step) or peak_energy_per_step <= 0:
        raise ValueError("peak_energy_per_step must be finite and positive")
    magnitudes = np.abs(weights)
    useful = magnitudes > 0
    if not np.any(useful) or total_energy == 0:
        return np.zeros_like(weights)
    normalized = magnitudes[useful] / magnitudes.max()
    available = min(total_energy, np.count_nonzero(useful) * peak_energy_per_step)
    target = available / peak_energy_per_step
    if target >= len(normalized):
        relative_amplitudes = np.ones_like(normalized)
    else:
        objective = lambda scale: np.sum(np.minimum(1, scale * normalized) ** 2) - target
        upper = max(1.0, np.sqrt(target) / np.linalg.norm(normalized))
        while objective(upper) < 0:
            upper *= 2
        root = brentq(objective, 0, upper, xtol=1e-13)
        relative_amplitudes = np.minimum(1, root * normalized)
    pulses = np.zeros_like(weights)
    pulses[useful] = np.sqrt(peak_energy_per_step) * relative_amplitudes * np.conjugate(weights[useful]) / magnitudes[useful]
    return pulses


def leaky_integrator(inputs: np.ndarray, retention: float, injection_gain: float) -> complex:
    """Conventional linear weighted accumulator, one final read, no per-step ADC.

Noise and power must be added explicitly by the caller. This recurrence is
an operator model, not a particular capacitor/op-amp implementation.
"""
    values = np.asarray(inputs, dtype=np.complex128)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("inputs must be a finite nonempty vector")
    if not np.isfinite(retention) or not 0 <= retention <= 1:
        raise ValueError("retention must be in [0, 1]")
    if not np.isfinite(injection_gain) or injection_gain < 0:
        raise ValueError("injection_gain must be finite and nonnegative")
    return complex(injection_gain * np.dot(retention ** np.arange(len(values) - 1, -1, -1), values))


@dataclass(frozen=True)
class FieldControlBudget:
    """Unmeasured conditional costs for one control element, not device specs.

Voltage, current and pump power are assumed to produce the required phase.
No material coefficient, device geometry or attainable energy-speed product
is established by choosing these parameters independently.
"""

    capacitance_f: float = 1e-12
    phase_voltage_v: float = 3.0
    leakage_power_w: float = 0.0
    inductance_h: float = 100e-9
    phase_current_a: float = 0.01
    resistance_ohm: float = 10.0
    pump_power_in_medium_w: float = 0.001
    pump_source_efficiency: float = 0.1
    latch_transition_j: float = 1e-12
    recoverable_fraction: float = 0.0
    driver_cycle_j: float = 0.0


def control_energy(kind: str, on_time_s: float, budget: FieldControlBudget) -> dict:
    """Energy for off -> on -> off, with field/control-source losses explicit.

Capacitive cycling uses C*V^2 before specified recovery; the inductive case
counts stored magnetic energy and steady copper loss, not a real driver/ramp.
Pump-wave control consumes pump energy while on unless it switches a latched
material state. Latch transition energy is an assumption, not a retention test.
"""
    values = asdict(budget)
    if any(not np.isfinite(value) or value < 0 for value in values.values()):
        raise ValueError("control parameters must be finite and nonnegative")
    if not np.isfinite(on_time_s) or on_time_s < 0:
        raise ValueError("on_time_s must be finite and nonnegative")
    if not 0 < budget.pump_source_efficiency <= 1 or not 0 <= budget.recoverable_fraction <= 1:
        raise ValueError("efficiency must be in (0, 1] and recovery in [0, 1]")
    switching = 0.0
    maintained = 0.0
    if kind == "capacitive_field":
        switching = (1 - budget.recoverable_fraction) * budget.capacitance_f * budget.phase_voltage_v ** 2
        maintained = budget.leakage_power_w * on_time_s
    elif kind == "coil_field":
        switching = (1 - budget.recoverable_fraction) * 0.5 * budget.inductance_h * budget.phase_current_a ** 2
        maintained = budget.phase_current_a ** 2 * budget.resistance_ohm * on_time_s
    elif kind == "pump_wave":
        maintained = budget.pump_power_in_medium_w * on_time_s / budget.pump_source_efficiency
    elif kind == "latched_field":
        switching = 2 * budget.latch_transition_j
    else:
        raise ValueError("unknown control kind")
    return {
        "kind": kind, "on_time_s": on_time_s,
        "switching_j": float(switching), "maintained_field_j": float(maintained),
        "driver_cycle_j": budget.driver_cycle_j,
        "total_j": float(switching + maintained + budget.driver_cycle_j),
        "assumed_parameters": values,
    }


def hold_release_case(
    hold_steps: int,
    release_steps: int,
    visibility: float,
    loss_per_step: float,
    response_steps: float,
    phase_offset_rad: float,
) -> dict:
    """One preloaded energy unit, controlled hold, then a finite read window.

Initial energy is counted. Startup loading is separate, and repeated operation
also needs the control to return to the hold condition. Control energy is not
assigned until a material/circuit scenario is supplied.
"""
    if any(not isinstance(count, int) or count < 1 for count in (hold_steps, release_steps)):
        raise ValueError("hold_steps and release_steps must be positive integers")
    targets = np.r_[np.zeros(hold_steps), np.full(release_steps, np.pi)]
    phases = control_phase_response(targets, response_steps) + phase_offset_rad
    trajectory = field_routed_accumulator(np.zeros(len(phases)), phases, visibility, loss_per_step, 1)
    remaining = float(abs(trajectory["states"][hold_steps - 1]) ** 2)
    retrieved = float(np.sum(np.abs(trajectory["outputs"][hold_steps:]) ** 2))
    return {
        "hold_steps": hold_steps, "release_steps": release_steps, "visibility": visibility,
        "loss_per_step": loss_per_step, "response_steps": response_steps, "phase_offset_rad": phase_offset_rad,
        "energy_after_hold": remaining, "retrieved_energy": retrieved,
        "fraction_of_remaining_retrieved": retrieved / remaining if remaining > 0 else None,
        "residual_energy": trajectory["final_stored_energy"],
        "hold_output_leakage": float(np.sum(np.abs(trajectory["outputs"][:hold_steps]) ** 2)),
        "internal_loss_energy": trajectory["internal_loss_energy"],
        "energy_balance_residual": trajectory["energy_balance_residual"],
        "control_return_steps_to_one_percent_phase": int(np.ceil(response_steps * np.log(100))),
    }


def constrained_accumulation_case(
    rounds: int,
    retention_amplitude: float,
    internal_loss_fraction: float,
    peak_energy_per_step: float,
    total_energy: float = 1.0,
    detector_variance: float = 0.1,
    seed: int = 0,
) -> dict:
    """Compare a wave accumulator and a matched electronic integrator fairly.

Both receive the same peak-limited waveform, have identical response weights
and one equal-noise final measurement. The phase readout is assumed stable.
This establishes operator equivalence, not identical physical hardware costs.
No per-step ADC is charged to the electronic integrator.
"""
    if not isinstance(rounds, int) or rounds < 1:
        raise ValueError("rounds must be a positive integer")
    if not np.isfinite(detector_variance) or detector_variance <= 0:
        raise ValueError("detector_variance must be finite and positive")
    if not np.isfinite(retention_amplitude) or not 0 <= retention_amplitude < 1:
        raise ValueError("retention_amplitude must be in [0, 1)")
    if not np.isfinite(internal_loss_fraction) or not 0 <= internal_loss_fraction <= 1:
        raise ValueError("internal_loss_fraction must be in [0, 1]")
    loop = retention_amplitude * np.sqrt(1 - internal_loss_fraction)
    coupling = np.sqrt(1 - retention_amplitude ** 2)
    weights = coupling * loop ** np.arange(rounds - 1, -1, -1)
    pulses = peak_limited_pulses(weights, total_energy, peak_energy_per_step)
    wave = resonant_accumulator(pulses, retention_amplitude, internal_loss_fraction)
    electrical_amplitude = leaky_integrator(pulses, loop, coupling)
    uniform = np.full(rounds, np.sqrt(min(total_energy / rounds, peak_energy_per_step)))
    uniform_wave = resonant_accumulator(uniform, retention_amplitude, internal_loss_fraction)
    wave_amplitude = wave["states"][-1]
    pair_error = float(ndtr(-abs(wave_amplitude) / np.sqrt(2 * detector_variance)))
    random = np.random.default_rng(seed)
    row_noise = np.sqrt(2 * detector_variance) * random.normal(size=20000)
    wave_errors = int(np.count_nonzero(wave_amplitude.real + row_noise < 0))
    electronic_errors = int(np.count_nonzero(electrical_amplitude.real + row_noise < 0))
    return {
        "rounds": rounds, "retention_amplitude": retention_amplitude, "internal_loss_fraction": internal_loss_fraction,
        "peak_energy_per_step": peak_energy_per_step, "total_energy_budget": total_energy,
        "actual_input_energy": wave["input_energy"], "actual_peak_energy": float(np.max(np.abs(pulses) ** 2)),
        "wave_stored_energy": wave["final_stored_energy"],
        "uniform_wave_stored_energy": uniform_wave["final_stored_energy"],
        "electronic_energy_normalized_score_squared": float(abs(electrical_amplitude) ** 2),
        "operator_difference": float(abs(electrical_amplitude - wave_amplitude)),
        "analytic_pair_error": pair_error, "detector_variance": detector_variance,
        "wave_errors": wave_errors, "electronic_errors": electronic_errors, "trials": 20000,
        "energy_balance_residual": wave["energy_balance_residual"],
    }


def switch_protocol() -> dict:
    return {
        "status": "EXPLORATORY_EFFECTIVE_MODEL_NOT_A_FIELD_SWITCH_DEVICE",
        "hold_steps": [10, 100, 1000], "release_steps": 10,
        "visibilities": [1.0, 0.9999, 0.999, 0.99],
        "loss_fractions": [0.0, 1e-5, 0.001],
        "response_steps": [0.0, 1.0, 10.0], "phase_offsets_rad": [0.0, 0.01, 0.1],
        "retentions": [0.9, 0.99, 0.999], "accumulation_rounds": [10, 100, 1000],
        "peak_energy_caps": [0.001, 0.01, 0.1], "accumulation_losses": [0.0, 0.001],
        "total_signal_energy_budget": 1.0, "detector_variance": 0.1,
        "step_time_s_illustrative": 1e-8,
        "required_hold_fraction": 0.9,
        "control_budget": asdict(FieldControlBudget()),
        "control_kinds": ["capacitive_field", "coil_field", "pump_wave", "latched_field"],
        "electronic_integration_powers_w": [1e-6, 1e-5, 1e-4, 1e-3],
        "common_source_and_final_read_energy": "Excluded equally from incremental-control comparisons; unmeasured.",
        "assumptions": [
            "Visibility and response time define an effective phase coupler; no field-to-phase coefficient has been measured.",
            "The signal-only coupler is passive for every instantaneous phase; modulation sidebands and pump depletion are excluded.",
            "Ideal passive wave and electronic accumulators share response weights, peak/total signal limits and final detector variance.",
            "The electronic baseline has one final read, not an ADC conversion on every circulation.",
            "Independent budget knobs are sensitivity scenarios, not simultaneously achievable component specifications.",
            "Both field-on-during-hold and field-on-during-release are charged; driver losses are unmeasured.",
            "Latched control cost stipulates persistence of a material setting, not retention of wave energy or demonstrated NVM.",
            "No radiation, fabrication, packaging or system-level search advantage is inferred.",
        ],
    }


def run_switch_study(protocol: dict) -> dict:
    routing = []
    for steps in protocol["hold_steps"]:
        for visibility in protocol["visibilities"]:
            for loss in protocol["loss_fractions"]:
                for response in protocol["response_steps"]:
                    for phase in protocol["phase_offsets_rad"]:
                        routing.append(hold_release_case(steps, protocol["release_steps"], visibility, loss, response, phase))
        print(f"Field routing: hold {steps} steps", flush=True)
    accumulation = []
    for rounds in protocol["accumulation_rounds"]:
        for retention in protocol["retentions"]:
            for loss in protocol["accumulation_losses"]:
                for peak in protocol["peak_energy_caps"]:
                    accumulation.append(constrained_accumulation_case(
                        rounds, retention, loss, peak, protocol["total_signal_energy_budget"],
                        protocol["detector_variance"], seed=20261122,
                    ))
        print(f"Peak-limited comparison: {rounds} steps", flush=True)
    costs = []
    base = FieldControlBudget(**protocol["control_budget"])
    for steps in protocol["hold_steps"]:
        duration = steps * protocol["step_time_s_illustrative"]
        for assignment in ("hold", "release"):
            on_time = duration if assignment == "hold" else protocol["release_steps"] * protocol["step_time_s_illustrative"]
            for kind in protocol["control_kinds"]:
                result = control_energy(kind, on_time, base)
                result.update({"hold_steps": steps, "control_on_during": assignment,
                               "integration_time_s": duration,
                               "electronic_power_break_even_w": result["total_j"] / duration})
                result["electronic_overhead_comparisons"] = [
                    {"integration_power_w": power, "integration_energy_j": power * duration,
                     "control_minus_electronic_j": result["total_j"] - power * duration}
                    for power in protocol["electronic_integration_powers_w"]
                ]
                costs.append(result)
    sensitivity = []
    for capacitance in (1e-14, 1e-12, 1e-10):
        for voltage in (1.0, 3.0, 10.0):
            sensitivity.append(control_energy("capacitive_field", 100e-9,
                                               replace(base, capacitance_f=capacitance, phase_voltage_v=voltage)))
    for current in (0.001, 0.01, 0.1):
        for resistance in (1.0, 10.0, 100.0):
            sensitivity.append(control_energy("coil_field", 100e-9,
                                               replace(base, phase_current_a=current, resistance_ohm=resistance)))
    for power in (1e-6, 0.001, 0.1):
        for efficiency in (0.01, 0.1, 0.5):
            sensitivity.append(control_energy("pump_wave", 100e-9,
                                               replace(base, pump_power_in_medium_w=power, pump_source_efficiency=efficiency)))
    for energy in (1e-15, 1e-12, 1e-9):
        sensitivity.append(control_energy("latched_field", 100e-9, replace(base, latch_transition_j=energy)))
    sources = [Path(__file__), Path(traveling_wave_cam.__file__), Path(wave_lookup_dynamics.__file__)]
    return {
        "status": protocol["status"], "schema_version": 1, "protocol": protocol,
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
        "source_hashes": {source.name: hashlib.sha256(source.read_bytes()).hexdigest() for source in sources},
        "routing": routing, "constrained_accumulation": accumulation,
        "control_costs": costs, "control_sensitivity": sensitivity,
    }


def render_switch_report(study: dict) -> str:
    protocol = study["protocol"]
    lines = [
        "# Field-controlled wave routing and constrained integration", "",
        "**EXPLORATORY EFFECTIVE MODEL. No magnetic switch, persistent memory, radiation tolerance or whole-system energy advantage is demonstrated.**", "",
        "## Does switching require motion?", "",
        "No macroscopic actuator is necessary in principle. A field-responsive medium can change wave phase, propagation or loss.",
        "A field-controlled phase difference in two paths can route power between storage and readout ports by interference.",
        "Magnetoelastic media, electro-optic/piezoelectric structures and nonlinear pump-wave interactions are possible mechanism classes,",
        "not interchangeable implementations. Ordinary glass does not acquire a strong magnetic switch merely because a magnet is nearby.",
        "",
        "A control wave can modulate a signal wave only through a nonlinear, time-varying or state-changing interaction. Superposing two",
        "waves in an unchanged linear medium does not program its transfer function. A sustained pump is a powered control, not a latch.",
        "A pulse could instead write remanent magnetization or another metastable material state, but that requires a separate retention test.",
        "The bibliographic precedent 'Elastically Driven Ferromagnetic Resonance in Nickel Thin Films' (2011), DOI",
        "https://doi.org/10.1103/PhysRevLett.106.117601, was checked as a mechanism reference only; no device numbers are transferred here.", "",
        "## Reproduction and scope", "",
        "Protocol JSON is written before execution with local timestamps only. All settings are retained and no optimum is selected from tests.",
        "Frozen modules are in `snapshot/simulations/`, with source hashes and package versions in summary.json.", "",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.wave_switch_control --output data/results/traveling_wave_cam/field_control_rerun",
        "```", "",
        "The effective coupler retains power fraction (1 + visibility*cos(phase))/2 each pass. Its second output and material losses",
        "are counted, so time-varying routing does not create signal energy. Required control fields, modulation sidebands, pump",
        "depletion, switching noise and field-to-phase efficiency are not modeled. These omissions prevent a device feasibility claim.", "",
        "## Hold leakage", "",
        "Start with one explicitly counted stored energy unit. Hold at zero commanded phase, then command pi for ten circulation steps.",
        "The table uses instantaneous control and zero phase offset, separating finite contrast from material loss.", "",
        "| Hold steps | Visibility | Material loss/pass | Energy after hold | Energy routed during read |",
        "| --- | --- | --- | --- | --- |",
    ]
    for steps in protocol["hold_steps"]:
        for visibility in (1.0, 0.999, 0.99):
            for loss in (0.0, 0.001):
                row = next(row for row in study["routing"] if row["hold_steps"] == steps and row["visibility"] == visibility
                           and row["loss_per_step"] == loss and row["response_steps"] == 0 and row["phase_offset_rad"] == 0)
                lines.append(f"| {steps} | {visibility} | {loss} | {row['energy_after_hold']:.5f} | {row['retrieved_energy']:.5f} |")
    required = protocol["required_hold_fraction"]
    lines += ["", "To retain 90% of stored energy, the entire per-pass loss allowance is:", "",
              "| Hold steps | Total loss allowance/pass | Required visibility if material loss and phase offset are zero | Max phase offset if visibility=1 and material loss=0 (degrees) |",
              "| --- | --- | --- | --- |"]
    for steps in protocol["hold_steps"]:
        survival = required ** (1 / steps)
        visibility = 2 * survival - 1
        phase = np.degrees(np.arccos(visibility))
        lines.append(f"| {steps} | {100 * (1 - survival):.5f}% | {visibility:.7f} | {phase:.4f} |")
    lines += [
        "", "These allowances cannot be spent independently on contrast, phase error and material loss; they share the same budget.",
        "At the illustrative 10 ns step, 1,000 steps is only 10 us. Holding an oscillation is not nonvolatile memory.",
        "", "## Control response", "",
        "The following cases hold for 100 steps at visibility=0.9999 and material loss=1e-5/pass. A first-order control response",
        "limits the phase slew. The return delay is extra time to restore the hold phase to within 1% after readout.", "",
        "| Response time (steps) | Fixed phase offset (rad) | Hold energy | Read-window energy | Control return delay (steps) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for response in protocol["response_steps"]:
        for phase in protocol["phase_offsets_rad"]:
            row = next(row for row in study["routing"] if row["hold_steps"] == 100 and row["visibility"] == 0.9999
                       and row["loss_per_step"] == 1e-5 and row["response_steps"] == response and row["phase_offset_rad"] == phase)
            lines.append(f"| {response} | {phase} | {row['energy_after_hold']:.5f} | {row['retrieved_energy']:.5f} | "
                         f"{row['control_return_steps_to_one_percent_phase']} |")
    lines += ["", "![Routing](field_routing.png)", "", "## Peak-limited integration", "",
              "Both wave and electronic alternatives get identical pulse energy, peak limits, integration window, response weights",
              "and one equal-noise final read. The electronic control is a conventional leaky weighted integrator, not repeated digitization.",
              "Pulse amplitudes are optimized under both constraints using a clipped matched waveform. The same waveform is available to both.",
              "The table uses amplitude retention=0.99 and material loss=0.001/pass; one input energy unit is the total budget, not per pulse.", "",
              "| Steps | Peak energy/step | Actual input energy | Wave score squared | Electronic score squared | Pair error, both (%) |",
              "| --- | --- | --- | --- | --- | --- |"]
    for rounds in protocol["accumulation_rounds"]:
        for peak in protocol["peak_energy_caps"]:
            row = next(row for row in study["constrained_accumulation"] if row["rounds"] == rounds
                       and row["retention_amplitude"] == 0.99 and row["internal_loss_fraction"] == 0.001
                       and row["peak_energy_per_step"] == peak)
            lines.append(f"| {rounds} | {peak} | {row['actual_input_energy']:.4f} | {row['wave_stored_energy']:.5f} | "
                         f"{row['electronic_energy_normalized_score_squared']:.5f} | {100 * row['analytic_pair_error']:.3f} |")
    difference = max(row["operator_difference"] for row in study["constrained_accumulation"])
    lines += ["", f"Largest wave/electronic operator discrepancy: {difference:.3g}, numerical roundoff.",
              "The equality is expected for the matched linear model; it rules out a free mathematical advantage, not a device-cost advantage.",
              "An electronic score squared is an energy-normalized signal quantity, not a measurement of capacitor or supply energy.",
              "Bath noise, electronic bias and conversion efficiency need a real implementation to distinguish the platforms.", "",
              "## Control-energy scenarios", "",
              "All component values below are unvalidated assumptions for one control element. Voltage/current/pump power is assumed to",
              "produce the required phase, without proving that the chosen capacitance, inductance, volume, bandwidth or contrast can do so.",
              "These cost scenarios are NOT coupled to particular routing-table performance. They cannot be combined into a proven device.", "",
              "| Assumption | Value |", "| --- | --- |"]
    for name, value in protocol["control_budget"].items():
        lines.append(f"| {name} | {value:g} |")
    lines += [
        "", "Capacitive full-cycle cost is C*V^2 before specified recovery. Coil cost counts 0.5*L*I^2 plus I^2*R*time; driver ramp losses",
        "remain unmeasured. Pump-wave cost is power_in_medium*time/source_efficiency. A latched setting is charged twice its assumed",
        "transition energy, not continuous hold power. Latching is hypothetical here. Recovery reduces reactive cycling costs, not copper or pump loss.",
        "", "At 10 ns per step, a 100-step integration is 1 us and a ten-step read window is 100 ns:", "",
        "| Control | On during | Control energy/cycle (pJ) | Electronic integration power with equal incremental energy (uW) |",
        "| --- | --- | --- | --- |",
    ]
    for row in study["control_costs"]:
        if row["hold_steps"] == 100:
            lines.append(f"| {row['kind']} | {row['control_on_during']} | {1e12 * row['total_j']:.3f} | "
                         f"{1e6 * row['electronic_power_break_even_w']:.3f} |")
    lines += [
        "", "This is only incremental control overhead versus electronic integration bias. The same signal source and final read are",
        "excluded equally. Transduction, phase tracking, reset, wiring, driver losses, switch fan-out, calibration and complete lookup costs",
        "are not canceled by assertion. A bank with many separately controlled elements scales these costs accordingly.",
        "Fields maintained during storage can cost much more than a short release pulse. A permanent magnet can supply a static bias",
        "without coil power, but changing the routing still needs a mechanism. A remanent magnetic state may latch without a macroscopic actuator.",
        "", "## Data-led next gate", "",
        "Field-only routing is a legitimate control mechanism; a nonlinear control wave is also possible in principle. Neither is a source of free signal energy.",
        "The next useful work is a jointly constrained device model: measured field-to-phase coupling, response time, closed-state loss,",
        "driver energy and noise for one candidate material stack. Compare it with a switched electronic integrator at matched accuracy and latency.",
        "Do not choose a material from its best switching-energy number while borrowing contrast, retention and speed from another device.",
        "Persistent key storage and radiation qualification remain separate unresolved requirements.", "",
    ]
    return "\n".join(lines)


def plot_switch_study(study: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
    for visibility, color in ((1.0, "#167d9a"), (0.999, "#ba3854"), (0.99, "#397b44")):
        for loss, style in ((0.0, "-"), (0.001, "--")):
            rows = [row for row in study["routing"] if row["visibility"] == visibility and row["loss_per_step"] == loss
                    and row["response_steps"] == 0 and row["phase_offset_rad"] == 0]
            axes[0].semilogx([row["hold_steps"] for row in rows], [row["energy_after_hold"] for row in rows],
                             style, marker="o", color=color, label=f"visibility {visibility}, loss {loss}")
    axes[0].axhline(0.9, color="#333333", linestyle=":", label="90% retained")
    axes[0].set_xlabel("Hold circulation steps")
    axes[0].set_ylabel("Stored energy / initial energy")
    axes[0].set_ylim(0, 1.03)
    axes[0].legend(fontsize=7)
    kinds = study["protocol"]["control_kinds"]
    for assignment, offset, color in (("hold", -0.18, "#167d9a"), ("release", 0.18, "#ba3854")):
        rows = [next(row for row in study["control_costs"] if row["kind"] == kind and row["control_on_during"] == assignment
                     and row["hold_steps"] == 100) for kind in kinds]
        axes[1].bar(np.arange(len(kinds)) + offset, [1e12 * row["total_j"] for row in rows], width=0.36,
                    color=color, label=f"field on during {assignment}")
    axes[1].set_yscale("log")
    axes[1].set_xticks(np.arange(len(kinds)))
    axes[1].set_xticklabels(kinds, rotation=20, ha="right", fontsize=8)
    axes[1].set_ylabel("Conditional control energy / cycle (pJ)")
    axes[1].legend(fontsize=8)
    for axis in axes:
        axis.grid(axis="y", alpha=0.2)
    figure.suptitle("Field-routing constraints and illustrative control costs, not device measurements")
    figure.savefig(output / "field_routing.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/results/traveling_wave_cam/field_control"))
    arguments = parser.parse_args()
    protocol = switch_protocol()
    output = arguments.output
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Preserving {output}; choose a new output directory")
    output.mkdir(parents=True, exist_ok=True)
    snapshot = output / "snapshot" / "simulations"
    snapshot.mkdir(parents=True)
    (snapshot / "__init__.py").write_text("", encoding="utf-8")
    for source in (Path(__file__), Path(traveling_wave_cam.__file__), Path(wave_lookup_dynamics.__file__)):
        (snapshot / source.name).write_bytes(source.read_bytes())
    (output / "protocol.json").write_text(json.dumps(protocol, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    study = run_switch_study(protocol)
    (output / "summary.json").write_text(json.dumps(study, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    plot_switch_study(study, output)
    (output / "report.md").write_text(render_switch_report(study), encoding="utf-8")
    print(f"Saved {len(study['routing'])} routing cases, {len(study['constrained_accumulation'])} integration comparisons "
          f"and {len(study['control_costs'])} control-energy cases to {output}")


if __name__ == "__main__":
    main()