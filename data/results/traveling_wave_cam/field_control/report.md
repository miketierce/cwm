# Field-controlled wave routing and constrained integration

**EXPLORATORY EFFECTIVE MODEL. No magnetic switch, persistent memory, radiation tolerance or whole-system energy advantage is demonstrated.**

## Does switching require motion?

No macroscopic actuator is necessary in principle. A field-responsive medium can change wave phase, propagation or loss.
A field-controlled phase difference in two paths can route power between storage and readout ports by interference.
Magnetoelastic media, electro-optic/piezoelectric structures and nonlinear pump-wave interactions are possible mechanism classes,
not interchangeable implementations. Ordinary glass does not acquire a strong magnetic switch merely because a magnet is nearby.

A control wave can modulate a signal wave only through a nonlinear, time-varying or state-changing interaction. Superposing two
waves in an unchanged linear medium does not program its transfer function. A sustained pump is a powered control, not a latch.
A pulse could instead write remanent magnetization or another metastable material state, but that requires a separate retention test.
The bibliographic precedent 'Elastically Driven Ferromagnetic Resonance in Nickel Thin Films' (2011), DOI
https://doi.org/10.1103/PhysRevLett.106.117601, was checked as a mechanism reference only; no device numbers are transferred here.

## Reproduction and scope

Protocol JSON is written before execution with local timestamps only. All settings are retained and no optimum is selected from tests.
Frozen modules are in `snapshot/simulations/`, with source hashes and package versions in summary.json.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.wave_switch_control --output data/results/traveling_wave_cam/field_control_rerun
```

The effective coupler retains power fraction (1 + visibility*cos(phase))/2 each pass. Its second output and material losses
are counted, so time-varying routing does not create signal energy. Required control fields, modulation sidebands, pump
depletion, switching noise and field-to-phase efficiency are not modeled. These omissions prevent a device feasibility claim.

## Hold leakage

Start with one explicitly counted stored energy unit. Hold at zero commanded phase, then command pi for ten circulation steps.
The table uses instantaneous control and zero phase offset, separating finite contrast from material loss.

| Hold steps | Visibility | Material loss/pass | Energy after hold | Energy routed during read |
| --- | --- | --- | --- | --- |
| 10 | 1.0 | 0.0 | 1.00000 | 1.00000 |
| 10 | 1.0 | 0.001 | 0.99004 | 0.98905 |
| 10 | 0.999 | 0.0 | 0.99501 | 0.99501 |
| 10 | 0.999 | 0.001 | 0.98511 | 0.98412 |
| 10 | 0.99 | 0.0 | 0.95111 | 0.95111 |
| 10 | 0.99 | 0.001 | 0.94164 | 0.94070 |
| 100 | 1.0 | 0.0 | 1.00000 | 1.00000 |
| 100 | 1.0 | 0.001 | 0.90479 | 0.90389 |
| 100 | 0.999 | 0.0 | 0.95122 | 0.95122 |
| 100 | 0.999 | 0.001 | 0.86065 | 0.85979 |
| 100 | 0.99 | 0.0 | 0.60577 | 0.60577 |
| 100 | 0.99 | 0.001 | 0.54810 | 0.54755 |
| 1000 | 1.0 | 0.0 | 1.00000 | 1.00000 |
| 1000 | 1.0 | 0.001 | 0.36770 | 0.36733 |
| 1000 | 0.999 | 0.0 | 0.60645 | 0.60645 |
| 1000 | 0.999 | 0.001 | 0.22299 | 0.22277 |
| 1000 | 0.99 | 0.0 | 0.00665 | 0.00665 |
| 1000 | 0.99 | 0.001 | 0.00245 | 0.00244 |

To retain 90% of stored energy, the entire per-pass loss allowance is:

| Hold steps | Total loss allowance/pass | Required visibility if material loss and phase offset are zero | Max phase offset if visibility=1 and material loss=0 (degrees) |
| --- | --- | --- | --- |
| 10 | 1.04807% | 0.9790385 | 11.7520 |
| 100 | 0.10531% | 0.9978939 | 3.7192 |
| 1000 | 0.01054% | 0.9997893 | 1.1762 |

These allowances cannot be spent independently on contrast, phase error and material loss; they share the same budget.
At the illustrative 10 ns step, 1,000 steps is only 10 us. Holding an oscillation is not nonvolatile memory.

## Control response

The following cases hold for 100 steps at visibility=0.9999 and material loss=1e-5/pass. A first-order control response
limits the phase slew. The return delay is extra time to restore the hold phase to within 1% after readout.

| Response time (steps) | Fixed phase offset (rad) | Hold energy | Read-window energy | Control return delay (steps) |
| --- | --- | --- | --- | --- |
| 0.0 | 0.0 | 0.99402 | 0.99401 | 0 |
| 0.0 | 0.01 | 0.99154 | 0.99153 | 0 |
| 0.0 | 0.1 | 0.77407 | 0.77406 | 0 |
| 1.0 | 0.0 | 0.99402 | 0.99400 | 5 |
| 1.0 | 0.01 | 0.99154 | 0.99152 | 5 |
| 1.0 | 0.1 | 0.77407 | 0.77406 | 5 |
| 10.0 | 0.0 | 0.99402 | 0.98915 | 47 |
| 10.0 | 0.01 | 0.99154 | 0.98706 | 47 |
| 10.0 | 0.1 | 0.77407 | 0.77244 | 47 |

![Routing](field_routing.png)

## Peak-limited integration

Both wave and electronic alternatives get identical pulse energy, peak limits, integration window, response weights
and one equal-noise final read. The electronic control is a conventional leaky weighted integrator, not repeated digitization.
Pulse amplitudes are optimized under both constraints using a clipped matched waveform. The same waveform is available to both.
The table uses amplitude retention=0.99 and material loss=0.001/pass; one input energy unit is the total budget, not per pulse.

| Steps | Peak energy/step | Actual input energy | Wave score squared | Electronic score squared | Pair error, both (%) |
| --- | --- | --- | --- | --- | --- |
| 10 | 0.001 | 0.0100 | 0.00181 | 0.00181 | 46.209 |
| 10 | 0.01 | 0.1000 | 0.01811 | 0.01811 | 38.173 |
| 10 | 0.1 | 1.0000 | 0.18114 | 0.18114 | 17.063 |
| 100 | 0.001 | 0.1000 | 0.07676 | 0.07676 | 26.779 |
| 100 | 0.01 | 1.0000 | 0.76762 | 0.76762 | 2.505 |
| 100 | 0.1 | 1.0000 | 0.83753 | 0.83753 | 2.036 |
| 1000 | 0.001 | 1.0000 | 0.18066 | 0.18066 | 17.095 |
| 1000 | 0.01 | 1.0000 | 0.91840 | 0.91840 | 1.606 |
| 1000 | 0.1 | 1.0000 | 0.95306 | 0.95306 | 1.452 |

Largest wave/electronic operator discrepancy: 1.15e-14, numerical roundoff.
The equality is expected for the matched linear model; it rules out a free mathematical advantage, not a device-cost advantage.
An electronic score squared is an energy-normalized signal quantity, not a measurement of capacitor or supply energy.
Bath noise, electronic bias and conversion efficiency need a real implementation to distinguish the platforms.

## Control-energy scenarios

All component values below are unvalidated assumptions for one control element. Voltage/current/pump power is assumed to
produce the required phase, without proving that the chosen capacitance, inductance, volume, bandwidth or contrast can do so.
These cost scenarios are NOT coupled to particular routing-table performance. They cannot be combined into a proven device.

| Assumption | Value |
| --- | --- |
| capacitance_f | 1e-12 |
| phase_voltage_v | 3 |
| leakage_power_w | 0 |
| inductance_h | 1e-07 |
| phase_current_a | 0.01 |
| resistance_ohm | 10 |
| pump_power_in_medium_w | 0.001 |
| pump_source_efficiency | 0.1 |
| latch_transition_j | 1e-12 |
| recoverable_fraction | 0 |
| driver_cycle_j | 0 |

Capacitive full-cycle cost is C*V^2 before specified recovery. Coil cost counts 0.5*L*I^2 plus I^2*R*time; driver ramp losses
remain unmeasured. Pump-wave cost is power_in_medium*time/source_efficiency. A latched setting is charged twice its assumed
transition energy, not continuous hold power. Latching is hypothetical here. Recovery reduces reactive cycling costs, not copper or pump loss.

At 10 ns per step, a 100-step integration is 1 us and a ten-step read window is 100 ns:

| Control | On during | Control energy/cycle (pJ) | Electronic integration power with equal incremental energy (uW) |
| --- | --- | --- | --- |
| capacitive_field | hold | 9.000 | 9.000 |
| coil_field | hold | 1005.000 | 1005.000 |
| pump_wave | hold | 10000.000 | 10000.000 |
| latched_field | hold | 2.000 | 2.000 |
| capacitive_field | release | 9.000 | 9.000 |
| coil_field | release | 105.000 | 105.000 |
| pump_wave | release | 1000.000 | 1000.000 |
| latched_field | release | 2.000 | 2.000 |

This is only incremental control overhead versus electronic integration bias. The same signal source and final read are
excluded equally. Transduction, phase tracking, reset, wiring, driver losses, switch fan-out, calibration and complete lookup costs
are not canceled by assertion. A bank with many separately controlled elements scales these costs accordingly.
Fields maintained during storage can cost much more than a short release pulse. A permanent magnet can supply a static bias
without coil power, but changing the routing still needs a mechanism. A remanent magnetic state may latch without a macroscopic actuator.

## Data-led next gate

Field-only routing is a legitimate control mechanism; a nonlinear control wave is also possible in principle. Neither is a source of free signal energy.
The next useful work is a jointly constrained device model: measured field-to-phase coupling, response time, closed-state loss,
driver energy and noise for one candidate material stack. Compare it with a switched electronic integrator at matched accuracy and latency.
Do not choose a material from its best switching-energy number while borrowing contrast, retention and speed from another device.
Persistent key storage and radiation qualification remain separate unresolved requirements.
