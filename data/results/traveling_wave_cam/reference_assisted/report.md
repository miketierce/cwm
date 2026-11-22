# Passive traveling-wave CAM: first feasibility study

**EXPLORATORY SIMULATION. No device, nonvolatile storage, radiation tolerance or energy advantage is demonstrated.**

## Question and model

Can a persistent signed-tap filter bank perform lookup without hiding fan-out or readout costs?
A length-D binary query has nominal total input energy E. Each stored key defines a reversed FIR filter.
Its sample D-1 gives a signed correlation. All other output samples also carry energy.
For every frequency the bank satisfies sum_r |H_r|^2 <= transmission; the bound includes gaps between FFT bins.

Two normalizations are compared: equal-power splitting into individually passive branches, and an optimistic
shared passive network with one common scale. The latter satisfies a necessary energy constraint but has no physical layout.
N0 is the variance of one signed detector sample in energy-normalized units. E/N0 is dimensionless.
All energy bounds use ideal transmission; additional power loss by a factor eta multiplies required E by 1/eta.

## Reproduction

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.traveling_wave_cam --seed 20261122 --queries 512 --output data/results/traveling_wave_cam_rerun
```

Model SHA-256: `2759f1f9468e2f1f1b19f564c9442e5cab4e5d98d46b95aec4cabd22d4b0ec1f`. Versions and all seeds are in `summary.json`.
The bundle includes `model_snapshot.py`, a frozen standalone copy of the model matching that hash.
Three fixed codebook seeds are used; all cases are retained. Report tables show medians across banks unless stated otherwise.
The command intentionally names a new output directory: existing result bundles are never overwritten.

## Scaling at 64 bits

Bounds below are sufficient for detector-error probability <= 1e-6 under the assumed Gaussian model, not measured error rates.
Known-key recovery only ranks enrolled queries. Exact lookup also rejects any absent binary word, including one-bit neighbors.

| Keys | Family | Closest keys (bits) | Correct peak, shared (% input energy) | Known-key E/N0 | Exact E/N0 | Split/shared energy bound |
| --- | --- | --- | --- | --- | --- | --- |
| 4 | random | 28 | 10.1950 | 633 | 1.02e+06 | 2.46 |
| 4 | near_pairs | 1 | 7.2198 | 7.01e+05 | 1.43e+06 | 1.77 |
| 16 | random | 22 | 3.8055 | 3.27e+03 | 3.01e+06 | 3.91 |
| 16 | near_pairs | 1 | 3.2892 | 1.73e+06 | 3.48e+06 | 3.77 |
| 64 | random | 20 | 1.1324 | 1.38e+04 | 1.11e+07 | 6.85 |
| 64 | near_pairs | 1 | 1.0501 | 5.97e+06 | 1.19e+07 | 6.72 |
| 256 | random | 16 | 0.3411 | 7.62e+04 | 4e+07 | 9.63 |
| 256 | near_pairs | 1 | 0.3173 | 2.15e+07 | 4.3e+07 | 8.21 |
| 1024 | random | 14 | 0.0898 | 4.22e+05 | 1.64e+08 | 11.40 |
| 1024 | near_pairs | 1 | 0.0871 | 8.47e+07 | 1.69e+08 | 11.14 |

![Scaling](scaling.png)

## Key length at 256 keys

| Bits | Family | Closest keys (bits) | Known-key E/N0 | Exact E/N0 |
| --- | --- | --- | --- | --- |
| 16 | random | 1 | 1.21e+06 | 2.42e+06 |
| 16 | near_pairs | 1 | 1.24e+06 | 2.48e+06 |
| 64 | random | 16 | 7.62e+04 | 4e+07 |
| 64 | near_pairs | 1 | 2.15e+07 | 4.3e+07 |
| 256 | random | 97 | 3.68e+04 | 6.92e+08 |
| 256 | near_pairs | 1 | 3.61e+08 | 7.23e+08 |

## Noise and fixed tap errors

The following 256-key, 64-bit shared-bank results use E/N0 = 1e10, where the ideal detector noise is small.
Ranges are the minimum and maximum observed rates across the three seeds. Each seed also has Wilson intervals in the JSON.
Input-noise standard deviation is relative to a +/-1 symbol. Tap phase is in radians and fixed throughout a bank's queries.
The threshold uses ideal knowledge of the frozen tap coefficients; physical calibration and phase-reference costs remain open.

| Family | Profile | Known-key top-1 (%) | Exact positive success (%) | Hard-negative false accept (%) | Finite exact bound, banks/3 |
| --- | --- | --- | --- | --- | --- |
| random | ideal | 100.0-100.0 | 100.0-100.0 | 0.0-0.0 | 3/3 |
| random | source_10pct | 100.0-100.0 | 87.9-90.4 | 10.0-11.9 | 3/3 |
| random | source_50pct | 100.0-100.0 | 59.4-61.7 | 39.3-42.0 | 3/3 |
| random | tap_phase_0.1rad | 100.0-100.0 | 100.0-100.0 | 0.0-0.0 | 3/3 |
| random | tap_phase_0.3rad | 100.0-100.0 | 96.9-98.0 | 1.0-3.5 | 0/3 |
| near_pairs | ideal | 100.0-100.0 | 100.0-100.0 | 0.0-0.0 | 3/3 |
| near_pairs | source_10pct | 100.0-100.0 | 75.8-79.3 | 9.6-10.5 | 3/3 |
| near_pairs | source_50pct | 96.5-98.6 | 20.1-20.9 | 39.6-41.6 | 3/3 |
| near_pairs | tap_phase_0.1rad | 100.0-100.0 | 100.0-100.0 | 0.0-0.0 | 3/3 |
| near_pairs | tap_phase_0.3rad | 98.8-100.0 | 94.9-96.7 | 1.2-4.1 | 0/3 |

The finite-bound column excludes source noise, even for source-noise profiles. It tests only frozen tap separability.
A missing finite bound means this bank has no global signed threshold separating every binary match/nonmatch
under its frozen coefficients. It is not a proof that per-row calibration or another circuit cannot work.

![Lookup curves](lookup_curves.png)

## Shared query-energy reference

The raw-threshold floor is challenged with a receiver change, not accepted as a universal limit.
For an actual noisy query x and a stored binary key k, ||x-k||^2 = ||x||^2 + D - 2<x,k>.
Correlation comes from the passive bank; ||x||^2 would need one additional physical energy measurement shared by all rows.
This is additional observable information, not offline normalization of already hidden inputs and not a demonstrated receiver.

The follow-up charges a 1% source-energy tap to both paired arms, assumes ideal signed taps and known source variance,
and fixes the distance threshold to D*sigma_source^2+2. Reference RMS error is a fraction of clean packet energy.
The zero-error reference is an ideal control; 0.1% and 1% reference errors are sensitivity assumptions, not measurements.
Rows below use E/N0 = 1e10 before the tap; lower-energy cases at 1e7 are also saved in the JSON.

| Family | Source std | Reference RMS (% packet) | Raw exact success (%) | Referenced exact success (%) | Referenced false accept (%) |
| --- | --- | --- | --- | --- | --- |
| random | 0.1 | 0 | 89.062-90.015 | 100.000-100.000 | 0.000-0.000 |
| random | 0.1 | 0.1 | 89.062-90.015 | 100.000-100.000 | 0.000-0.000 |
| random | 0.1 | 1 | 89.062-90.015 | 99.854-99.878 | 0.415-0.635 |
| random | 0.5 | 0 | 59.326-60.986 | 77.490-77.930 | 28.589-30.176 |
| random | 0.5 | 0.1 | 59.326-60.986 | 77.319-77.930 | 28.345-30.103 |
| random | 0.5 | 1 | 59.326-60.986 | 77.075-77.197 | 28.564-30.298 |
| near_pairs | 0.1 | 0 | 78.735-80.200 | 100.000-100.000 | 0.000-0.000 |
| near_pairs | 0.1 | 0.1 | 78.735-80.200 | 100.000-100.000 | 0.000-0.000 |
| near_pairs | 0.1 | 1 | 78.735-80.200 | 99.438-99.487 | 0.342-0.415 |
| near_pairs | 0.5 | 0 | 18.945-20.288 | 47.681-49.341 | 28.418-29.590 |
| near_pairs | 0.5 | 0.1 | 18.945-20.288 | 47.876-49.341 | 28.491-29.736 |
| near_pairs | 0.5 | 1 | 18.945-20.288 | 47.290-48.071 | 29.419-29.834 |

Each seed has 4096 positive and as many negative queries.
Zero observed errors do not establish a 1e-6 error rate. The shared reference cannot improve top-1 ranking because it adds
the same offset to every row; its purpose is better rejection. Calibration, a practical square-law/integrating reference,
reference noise versus tap power, and the energy of distributing/comparing that reference all remain open.
The detector-noise bounds above are for raw correlation, not new bounds for the referenced receiver.

## Budget ceilings, not predicted energy

As an illustrative design target only, allocate 1 nJ per complete search and assume 10% launch efficiency.
The N0 columns below allocate ALL of that budget to launch. The receiver column instead allocates ALL of it to readout/selection.
These are separate ceilings and cannot be spent simultaneously. They are not estimates of achievable component performance.
The N0 ceiling is sufficient for the conservative detector bound, not a necessary fundamental minimum.

| Random 64-bit keys | Known-key N0 ceiling (J) | Exact N0 ceiling (J) | Readout/selection ceiling per key (pJ) |
| --- | --- | --- | --- |
| 64 | 7.23e-15 | 9.03e-18 | 15.6 |
| 256 | 1.31e-15 | 2.5e-18 | 3.91 |
| 1024 | 2.37e-16 | 6.09e-19 | 0.977 |

A complete budget must satisfy:

```text
E_search = E_wave / launch_efficiency + E_encoder + E_receivers + E_selector
           + E_reference/control + P_idle / query_rate
           + E_program / searches_between_updates + E_calibrate / searches_between_calibrations
```

No term above has been measured here. Insertion loss belongs in E_wave; launch efficiency is a separate transduction cost.
Exact lookup must be compared with a competent hash/index implementation, not just a full digital scan.
A filter/candidate-retrieval task needs its own approximate-search baseline and realistic query distribution.

## Timing and delay footprint

A D-symbol query and a D-tap FIR produce 2D-1 output symbols. Independent queries in this model require that full
window or an explicit inter-packet interference solution. Peak latency is not complete-system throughput.
For an illustrative 10 ns symbol period and D=64, the input lasts 640 ns and the isolated output window 1.27 us.
The longest relative delay is 630 ns: 1.89 mm at an assumed acoustic speed of 3000 m/s, or 126 m at an assumed
optical group speed of 2e8 m/s. These are path lengths, not device footprints. Spatial optical encoding is a different model.

## What this can and cannot decide

- A passive FIR can compute signed correlation; magnitude-only readout cannot distinguish complementary keys.
- Fan-out, codebook geometry and exact-rejection precision must be counted, even with perfect material transmission.
- Source noise and frozen tap errors are distinct from detector noise; more launch energy need not remove their error floors.
- Raw-correlation lookup favors well-separated codebooks; shared-reference distance scoring is a concrete competing hypothesis for exact rejection.
- Next compare both receivers with real source/reference noise and full readout cost before choosing exact CAM versus candidate filtering.
- No power-off test occurred: nonvolatile keys are an assumption. No radiation, fabrication or commercial benefit is inferred.
- These are three synthetic banks per condition, not a representative workload or a search over all wave architectures.

Unmeasured requirements: fabrication and persistent programming; retention and write endurance; radiation response; actual detector N0 and source/tap errors; insertion loss and launch efficiency; encoder, receiver, phase reference and selector energy; idle and control power; programming and calibration energy and amortization; dispersion and timing jitter; packaging, thermal stabilization, shielding, footprint and radiation recovery; optimized digital exact index and approximate-search baselines.
