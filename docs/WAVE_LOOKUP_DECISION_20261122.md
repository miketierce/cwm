# Wave lookup: review and direction

**Decision date: 2026-11-22. Status: simulation-only feasibility review.**

The objective remains low-energy computation in nonvolatile memory with
content-addressable lookup, potentially for an orbital data center. Neither
glass, resonance, magnetic switching nor a particular analogy is a requirement.
The archived CWM hardware claims remain withdrawn. This work does not reverse
[the closeout](CLOSEOUT_202611.md).

## Decision

Freeze mechanism expansion. Do not build a new apparatus, choose a material,
or claim a processor advantage from the current simulations.

The next deliverable is **one workload-and-device feasibility contract**, not
another isolated component simulation. Select the workload and define a real
persistent state before optimizing how waves interrogate it. Field control,
resonance and energy recovery remain optional tools with explicit costs.

## What the studies establish

| Study | Supported conclusion | Not established |
| --- | --- | --- |
| [Passive/reference model](../data/results/traveling_wave_cam/reference_assisted/report.md) | Signed passive filters can implement correlation; a query-energy reference can improve nonmatch rejection. | A fabricated filter bank, nonvolatile programming or measured energy efficiency. |
| [Energy-coupled comparison](../data/results/traveling_wave_cam/energy_coupled/receiver_checked/report.md) | Nominal analog settings pass a preliminary 1% gate, but a noisy receiver plus digital exact index solves the tested binary task more accurately. | A technology-calibrated energy comparison, space-grade error rates or universal digital superiority. |
| [Partial queries and echoes](../data/results/traveling_wave_cam/dynamics/report.md) | Physically omitted inputs can be handled as candidate sets. Bit-sliced digital lookup solves the nominal binary cases. Passive buildup conserves energy; active amplification draws supply energy. | An advantage for general vector similarity search, or persistent storage in an oscillation. |
| [Field control](../data/results/traveling_wave_cam/field_control/report.md) | A field-dependent phase coupler can route energy in an effective model; matched electronic and wave accumulators implement the same linear operator. | A magnetic material stack, its switching cost or its field-to-phase response. |

The decisive energy-coupled comparison used 256 keys of 64 bits, three held-out
codebooks for each of two key families, and 8,192 queries of each class per bank.
At nominal 10% source noise, analog exact lookup returned 49,132/49,152 correct
positive answers and 63/49,152 false accepts. The digital threshold/hash control,
including its own receiver noise, returned 49,152/49,152 and 0/49,152 respectively.
All six analog banks failed the preliminary gate with either 0.5% residual row
gain error or 10 dB bank loss at the unchanged operating point.

The roughly 1.36 nJ analog search cost and the digital cost envelopes are
conditional estimates from declared assumptions, not measurements. Changing
those assumptions creates overlap; the estimates do not prove a universal
winner. A reference is not the dominant modeled cost: launch, per-row sensing
and selection are more important.

## Review findings and boundaries

1. **No persistent-memory demonstration.** Fixed numerical key arrays are not
   evidence of physical writing, retention, endurance or successful rewrite.
   A latched control state in a budget is also only an assumption.
2. **No jointly feasible device.** Noise, phase control, loss, speed and circuit
   energy are independent sensitivity parameters. A real device must satisfy
   them together. Do not assemble a performance claim from unrelated best cases.
3. **No application-matched advantage.** The tested exact and low-radius binary
   tasks have strong digital baselines. They are not a representative orbital
   data-center workload, and the current results do not justify that market.
4. **Output costs remain central.** Returning every compatible key is a different
   interface from returning one address. Do not reuse a winner-selector budget
   for a full candidate-set experiment. Physically native and digital-native
   input costs must also be compared on matching boundaries.
5. **The field-switch result is not the main gate.** The 105 ppm/pass loss budget
   applies to a chosen 1,000-pass, 90%-energy-retention scenario. Neither that
   number nor 1,000 recirculations is a universal requirement for wave CAM.
6. **Operator checks are not experimental replications.** Matching wave and
   electronic recurrences under equal noise is an expected mathematical control.
   It cannot rank their physical implementations. Monte Carlo intervals do not
   cover fabrication uncertainty or provide familywise confidence across sweeps.
7. **No radiation qualification.** Non-charge storage does not establish device
   or system radiation hardness. Orbit, lifetime, shielding, dose, transient
   response, peripherals and recovery policies remain unspecified.

## The next contract

Prepare the following together, with no new apparatus purchases required:

### 1. Choose one useful workload

The provisional candidate is **read-mostly vector similarity search with a
small top-k output**, not a claim that it will favor waves. It is worth screening
because the exact-binary tasks already studied have not justified this design.
Do not silently redefine the original application to make a benchmark pass.

Specify key count, vector length and precision, query distribution, top-k,
acceptable recall/error, update frequency, query rate, latency and native input
domain. Identify why that task actually belongs on the proposed orbital system.
If no concrete workload can be supplied, stop at the current simulation archive.

### 2. Establish the digital reference first

Measure correctness and performance of appropriate digital alternatives on the
declared data. Include exact indexing where applicable, vectorized exact search,
and an approximate index at matching recall. Do not require a full scan when an
index can solve the task. Keep index storage, construction, updates, warm/cold
operation and output traffic in the accounting.

Use measured power where available or clearly bounded hardware energy estimates.
Python runtimes alone are not chip energy. This stage sets a target for the
physical design; it is not a demand that a new device already exist.

### 3. Specify the persistent physical state

For at most two candidate implementations, state exactly what holds a weight or
key after all control power is removed, how it is written and independently
addressed, and how it changes the useful transfer function. Tie usable states,
write variation, retention, read disturbance and endurance to the same geometry
and material stack. Fabrication-programmed ROM is allowed only if the workload
explicitly permits its update limitations.

Do not require a magnetic switch or a resonator unless it solves a declared
problem in that architecture. A transient wave is the query carrier, not the
nonvolatile state.

### 4. Make one integrated comparison

Use device-consistent coupling, loss, noise, control and readout parameters.
Include source/encoder, propagation, references, converters, sensing, selection,
reset, updates, calibration and idle overhead. Propagate uncertainty rather than
reporting one favorable number. Keep a realistic operating point and an explicitly
optimistic lower-cost envelope separate.

Choose the required improvement and uncertainty margin before evaluating the
held-out comparison. Proceed toward hardware only if the same configuration
meets task accuracy, latency, retention and cost requirements with meaningful
margin. If even the optimistic envelope loses, close that configuration. If the
envelopes overlap, name the single measurement that would decide between them.

## Parked work

- Further standalone echo, recirculation, phase-routing and magnetic-switch sweeps.
- Additional natural analogies without a workload-linked falsifiable mechanism.
- Radiation-hardness, MEMS density or commercial claims based on material names.
- Revival of the withdrawn paper, patent-performance narrative or book claims.

These are not forbidden ideas. They return only when the contract identifies a
specific unresolved requirement they could satisfy.

## Reproducibility and code

The four current modules are [traveling_wave_cam.py](../simulations/traveling_wave_cam.py),
[traveling_wave_energy.py](../simulations/traveling_wave_energy.py),
[wave_lookup_dynamics.py](../simulations/wave_lookup_dynamics.py) and
[wave_switch_control.py](../simulations/wave_switch_control.py).
Focused checks live in [test_traveling_wave_cam.py](../tests/test_traveling_wave_cam.py).

The linked result bundles retain protocols, seeds, environment versions, JSON
outcomes, figures and frozen source copies. Hash agreement checks source identity,
not physical validity or a third-party preregistration time. The earliest parent
[exploratory run](../data/results/traveling_wave_cam/report.md) lacks a frozen model
copy; use the later linked snapshots for reproducible conclusions. Its 84 bounds
and 270 baseline records were reproduced unchanged in the reference-assisted run.

Repository tests validate numerical implementation and declared models, not
hardware, radiation performance, novelty or commercial feasibility.

### Code-review corrections

The review found and corrected two invalid-input paths in the current dynamics
module: negative/nonfinite signal energy could produce misleading zero Monte
Carlo errors, and binary partial-query helpers discarded imaginary components.
Both now raise ValueError, with regression coverage. Zero signal energy remains
a valid chance-level control. Stored studies used real inputs and finite positive
energy; their frozen source and result files are preserved as run records.

## Workload follow-up, 2026-11-23

The [provisional vector workload and first results](VECTOR_LOOKUP_WORKLOAD_20261123.md)
establish a measured digital baseline on public SIFT-small data. Indexed search
meets that small proxy's preliminary recall and latency screen. This is progress
on baseline definition, not validation of orbital demand, nonvolatile physical
programming or an energy advantage. Mechanism expansion remains paused.