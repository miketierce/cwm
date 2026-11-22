# Partial-query lookup and energy-accounted echoes

**EXPLORATORY SIMULATION. No physical nonvolatile memory, magnetic switching, radiation tolerance or energy advantage is demonstrated.**

## Questions

Can partial or similarity queries favor a passive wave bank over competent digital lookup? Can timed pushes, echoes or active
feedback improve discrimination at fixed supplied energy? Can a boundary switch retain and then release stored wave energy?

The protocols and all seeds are saved before execution with local timestamps only. No cases are selected for a headline result.
The partial-query workload is explicitly different from exact full-key lookup. It returns all keys within a Hamming radius on
visible bits; ambiguous inputs do not magically recover a unique hidden parent. Half the queries come from stored keys with
radius visible substitutions, half from random words. Both sets may have zero, one or many compatible keys.

## Reproduce

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.wave_lookup_dynamics --seed 20261122 --queries 2048 --output data/results/traveling_wave_cam/dynamics_rerun
```

Frozen modules are under `snapshot/simulations/`; run from `snapshot/` to use them. Hashes, versions and all per-bank results
are in summary.json. Prior result bundles are not overwritten.

## Physically partial queries

Erased input symbols are zero before the bank and before source noise. No normalization restores full packet energy.
At fixed symbol amplitude, a query with V of D visible bits supplies V/D as much nominal wave energy. Mask side information
is shared by both paths. Receiver noise remains present. The analog reference uses a 1% tap and an 8-bit ADC.
Masked squared distance is reference_energy + V - 2*correlation; the fixed threshold is V*sigma_source^2 + 4*radius + 2.
The hard digital baseline intersects bit-sliced key postings with dynamic mismatch layers; it does not enumerate missing-bit completions.
A soft digital distance control evaluates the same statistic from an independently noisy source receiver.

Tables use 256 random stored 64-bit keys at full-query E/N0=1e8 and 10% source-noise standard deviation.
Ranges span three fresh codebooks. Correct means the entire candidate set is correct, not merely that the parent is present.

| Visible bits | Radius | Analog exact sets (%) | Hard digital exact sets (%) | Soft digital exact sets (%) | Mean candidates | Mean digital 64-bit operations |
| --- | --- | --- | --- | --- | --- | --- |
| 4 | 0 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 16.43 | 36.0 |
| 4 | 1 | 98.24-98.54 | 100.00-100.00 | 99.90-99.98 | 80.33 | 88.0 |
| 4 | 2 | 94.48-95.14 | 100.00-100.00 | 99.24-99.49 | 176.18 | 140.0 |
| 8 | 0 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 1.47 | 67.4 |
| 8 | 1 | 98.73-99.00 | 100.00-100.00 | 99.76-99.90 | 9.52 | 168.0 |
| 8 | 2 | 90.84-91.60 | 100.00-100.00 | 96.26-96.41 | 37.46 | 268.0 |
| 16 | 0 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 0.50 | 105.3 |
| 16 | 1 | 99.98-100.00 | 100.00-100.00 | 100.00-100.00 | 0.57 | 297.2 |
| 16 | 2 | 99.12-99.41 | 100.00-100.00 | 99.63-99.76 | 1.04 | 513.4 |
| 32 | 0 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 0.50 | 169.4 |
| 32 | 1 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 0.50 | 458.3 |
| 32 | 2 | 99.98-99.98 | 100.00-100.00 | 100.00-100.00 | 0.50 | 785.1 |
| 64 | 0 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 0.50 | 297.4 |
| 64 | 1 | 100.00-100.00 | 100.00-100.00 | 100.00-100.00 | 0.50 | 778.8 |
| 64 | 2 | 99.88-100.00 | 100.00-100.00 | 99.98-100.00 | 0.50 | 1298.1 |

Near-pair banks, 0.5% residual row-gain error, and 50% source-noise stress cases are all retained in the JSON.
This study counts digital logical work but does not measure energy or claim the bitset is globally optimal. Hashing may be
cheaper for unmasked radius-zero queries. The analog path now requires all N candidate flags; the previous winner-selector
energy budget cannot be reused without modification. Both implementations must pay to report large candidate sets.

![Partial lookup](partial_lookup.png)

## Timed pushes and passive accumulation

The coupler is unitary: existing mode energy plus injected pulse energy equals new mode energy plus reflected output energy.
Internal loss is separately removed. Repeated small inputs may create a large internal amplitude, but total supplied energy
is counted. The table supplies exactly one unit of total wave energy, irrespective of the number of pushes.
Matched pulses are the exactly known time-reversed decay, an optimistic upper-bound control. Internal loss is 0.1% per step.

| Amplitude retention | Pushes | Uniform pulses: final energy | Matched pulses: final energy | Steps to 1% remaining energy | Maintenance input / stored energy per step |
| --- | --- | --- | --- | --- | --- |
| 0.9 | 10 | 0.8031 | 0.8759 | 22 | 0.0531064 |
| 0.9 | 100 | 0.1883 | 0.9958 | 22 | 0.0531064 |
| 0.9 | 1000 | 0.0188 | 0.9958 | 22 | 0.0531064 |
| 0.99 | 10 | 0.1811 | 0.1813 | 219 | 0.00553506 |
| 0.99 | 100 | 0.7676 | 0.8375 | 219 | 0.00553506 |
| 0.99 | 1000 | 0.1807 | 0.9531 | 219 | 0.00553506 |
| 0.999 | 10 | 0.0197 | 0.0197 | 1535 | 0.001125 |
| 0.999 | 100 | 0.1726 | 0.1729 | 1535 | 0.001125 |
| 0.999 | 1000 | 0.5367 | 0.6338 | 1535 | 0.001125 |

A lower maintenance input is useful only after charging the startup and idle-maintenance energy. Long retention slows
reset and mixing of new queries. Stored vibration is volatile; it is not the persistent key state.

## Equal-energy discrimination

This is an optimistic scalar pairwise-score model downstream of an unchanged bank, not a built resonant CAM. It compares one
full-energy read, many smaller direct reads combined digitally, and coherent physical accumulation before one final read.
All three use the same total launch energy. No extra bath noise or electronics cost is charged to the cavity, favoring it.
The analytic error uses the known score margin and Gaussian row-detector noise. Monte Carlo outcomes are also saved.

| Retention | Pushes | Phase error/step (rad) | Energy recovered | Direct analytic error (%) | Accumulated analytic error (%) |
| --- | --- | --- | --- | --- | --- |
| 0.9 | 100 | 0.0 | 0.9958 | 1.267 | 1.283 |
| 0.9 | 100 | 0.01 | 0.9935 | 1.267 | 1.291 |
| 0.9 | 100 | 0.1 | 0.8148 | 1.267 | 2.177 |
| 0.99 | 100 | 0.0 | 0.8375 | 1.267 | 2.036 |
| 0.99 | 100 | 0.01 | 0.7826 | 1.267 | 2.395 |
| 0.99 | 100 | 0.1 | 0.0564 | 1.267 | 29.776 |
| 0.999 | 100 | 0.0 | 0.1729 | 1.267 | 17.621 |
| 0.999 | 100 | 0.01 | 0.1591 | 1.267 | 18.624 |
| 0.999 | 100 | 0.1 | 0.0065 | 1.267 | 42.864 |

Accumulation can reduce how often a receiver is used when peak input power is constrained, but does not create an
equal-energy signal-to-noise benefit over the ideal one-shot comparison here. These are different system constraints.
Phase detuning reduces coherent buildup; feedback must stabilize phase as well as amplitude, at an unmeasured cost.

## Powered feedback

The amplifier multiplies the surviving field. Its increase in field energy is charged as minimum pump energy.
The table includes no amplifier-added noise, electrical inefficiency or saturation: this is a best-case accounting bound.

| Amplifier amplitude gain | Effective loop gain | Stable linear loop? | Input energy | Minimum pump energy | Final stored energy |
| --- | --- | --- | --- | --- | --- |
| 1.0 | 0.98950 | True | 1.000 | 0.000 | 0.768 |
| 1.005 | 0.99445 | True | 1.000 | 0.443 | 1.177 |
| 1.02 | 1.00929 | False | 1.000 | 5.536 | 5.338 |
| 1.05 | 1.03898 | False | 1.000 | 324.066 | 262.684 |

![Echo accounting](echo_accounting.png)

## Reflect, absorb, release

An ideal variable coupler holds one initial energy unit for 100 steps at amplitude retention 0.999,
leaving 0.7407. Switching retention to 0.2 releases 0.7399
to the output over 10 steps; residual energy is 7.69e-15.
Switch energy is unknown, not zero. This models a variable boundary, not a magnet acting on glass or a demonstrated latch.
An absorbing termination dissipates energy; a controlled output coupler routes some of it to a receiver. Those are not equivalent.

## How the observations map

- Conference-call echo: active positive feedback; large sound is powered by the amplifier. Relevant to regenerative readout, with pump/noise/stability costs.
- Swing: coherent resonant energy accumulation and loss compensation. Relevant to pulse shaping, maintenance and reset timing; not free energy or nonvolatile storage.
- Wall versus shoreline: reflection, dissipation and controllable coupling. Potentially relevant to routing, readout and reset; magnetic switching needs a specified coupling material.
- Opposing currents: flow-biased/nonreciprocal wave propagation. A separate possible mechanism requiring an energy source or bias; not simulated here.
- Bubble colors: wavelength-dependent thin-film interference, not transparency alone. Relevant to phase/path encoding; bandwidth, fabrication and stability still count.
- Car recharge: generator power comes from the engine; energy recovery can reduce losses but cannot repay computation without a source.
- Evaporative bobbing toy: a heat engine driven by evaporation and the environment. Relevant only with an explicit heat/humidity gradient and power budget; deferred.

## Interpretation boundary

These experiments test mechanisms, not novelty, radiation hardness or commercial value. A failed scalar echo or binary partial
query case is not a no-go theorem for active nonlinear networks, analog similarity search, or all physical compute architectures.
The next justified choice must follow the functional comparison and complete energy/latency constraints, not internal amplitude alone.
