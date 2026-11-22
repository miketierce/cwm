# Energy-coupled traveling-wave lookup

**EXPLORATORY SIMULATION. No device, radiation tolerance, physical retention or energy advantage is demonstrated.**

## What changed

The previous reference study assigned reference precision independently of tap power. Here the reference is a noisy
I/Q energy integrator followed by a finite-resolution scalar ADC. The detector statistics are noncentral chi-square,
including signal/noise cross terms and integrated noise energy. Known mean noise energy is subtracted; bias calibration is assumed.
For a clean D-symbol packet, relative reference variance is 4*r/E_ref + 4*D*(r/E_ref)^2, with E_ref in units of row-detector N0.
Reference ADC quantization and clipping are simulated. Noise factor r, frontend efficiency and row noise remain assumptions.

A second change is a binary threshold plus exact hash lookup on the same noisy input. Its index is built only from stored keys.
It also has its own signed receiver noise: variance N0 per input-symbol measurement before thresholding. It receives the unsplit
input packet, so symbol-referred variance is D/(E/N0). Neither a perfect source read nor arbitrary noiseless ADCs are assumed.
The energy of that receiver is still an unmeasured cost assumption, and digital-native inputs do not require this analog path.
This tests exact binary lookup, not general analog similarity search or noisy nearest-neighbor recovery.

## Protocol and reproducibility

`protocol.json` was written before the campaign, with local timestamps only. It contains all candidate settings, seeds and gates.
The validation stage uses three codebook seeds. Candidates must have a Wilson 95% lower bound >=99% on positive exact success,
a Wilson 95% upper bound <=1% on absent-query false accepts, and no reference ADC clipping on every validation seed.
The least-energy passing candidate under the explicitly assumed selection budget is frozen before three different test seeds.
This 1% gate is preliminary and not space-grade reliability. Wilson intervals are per condition, not familywise intervals.
Only two families of synthetic 256-key, 64-bit banks are studied: random keys and keys with one-bit-away stored neighbors.
Conditions share random seeds for paired comparisons; do not pool conditions as independent observations.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_traveling_wave_cam.py -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m simulations.traveling_wave_energy --seed 20261122 --queries 1024 --output data/results/traveling_wave_cam/energy_coupled_rerun
```

The result bundle also includes the exact two modules under `snapshot/simulations/`; run from `snapshot/` to use them.
The JSON records their SHA-256 hashes and environment versions. Existing output bundles are never overwritten.

## Frozen operating points

Selection uses N0=1e-18 J, launch efficiency 10%, and the circuit assumptions below. Those are illustrative, not measured.
Different circuit costs can choose a different optimum. Test data never select or retune this operating point.

| Family | Passing validation settings | E/N0 | Tap (%) | Reference ADC bits | Conditional validation energy (nJ) |
| --- | --- | --- | --- | --- | --- |
| random | 31 | 1e+08 | 1 | 6 | 1.3641 |
| near_pairs | 28 | 1e+08 | 0.1 | 8 | 1.3678 |

## Held-out results

Ranges span the three independent held-out codebooks; each has 8192 positive and as many one-bit-away absent queries.
Source-noise standard deviation is 0.1 relative to +/-1 symbols except in the 0.5 stress case.
Receiver gain errors are fixed per row with the specified Gaussian standard deviation. Ideal signed taps are still assumed.
The loss stress charges 10 dB in the bank without increasing launch energy. The decoder knows that uniform attenuation.
The source-50% stress assumes its variance is known for the fixed analytic distance threshold; it is not blind drift testing.

| Family | Condition | Analog exact success (%) | Analog false accept (%) | Hash exact success (%) | Hash false accept (%) | Analog gates passed |
| --- | --- | --- | --- | --- | --- | --- |
| random | nominal | 99.988-100.000 | 0.134-0.232 | 100.000-100.000 | 0.000-0.000 | 3/3 |
| random | gain_0.1pct | 99.976-100.000 | 0.110-0.244 | 100.000-100.000 | 0.000-0.000 | 3/3 |
| random | gain_0.5pct | 97.791-99.487 | 1.392-2.063 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| random | gain_1pct | 87.939-93.457 | 6.201-8.667 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| random | reference_noise_x10 | 99.768-99.866 | 0.696-0.952 | 100.000-100.000 | 0.000-0.000 | 1/3 |
| random | loss_10dB | 98.450-98.657 | 2.234-2.393 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| random | source_50pct | 75.623-77.209 | 29.614-30.493 | 22.485-23.010 | 0.403-0.574 | 0/3 |
| near_pairs | nominal | 99.902-99.939 | 0.049-0.073 | 100.000-100.000 | 0.000-0.000 | 3/3 |
| near_pairs | gain_0.1pct | 99.878-99.927 | 0.073-0.098 | 100.000-100.000 | 0.000-0.000 | 3/3 |
| near_pairs | gain_0.5pct | 97.534-99.072 | 0.635-1.245 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| near_pairs | gain_1pct | 81.592-90.002 | 4.993-7.556 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| near_pairs | reference_noise_x10 | 85.767-86.377 | 7.300-7.605 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| near_pairs | loss_10dB | 97.351-98.010 | 1.501-1.868 | 100.000-100.000 | 0.000-0.000 | 0/3 |
| near_pairs | source_50pct | 46.558-46.899 | 29.248-30.298 | 22.522-23.755 | 0.488-0.659 | 0/3 |

![Held-out errors](energy_lookup.png)

## Conditional circuit budget

Every number in this section is a model input or consequence, not measured chip energy.

| Component | Assumed cost |
| --- | --- |
| row_noise_j | 1e-18 |
| launch_efficiency | 0.1 |
| reference_fom_j_per_conversion_step | 2e-14 |
| reference_frontend_j | 1e-11 |
| row_readout_j | 1e-12 |
| reference_distribution_j_per_row | 5e-14 |
| selector_j_per_node | 2e-13 |
| encoder_j_per_bit | 2e-13 |
| control_j | 1e-11 |
| idle_power_w | 0 |
| query_rate_hz | 500000 |
| program_energy_j | 0 |
| searches_per_program | 1e+06 |
| calibration_energy_j | 0 |
| searches_per_calibration | 1e+06 |

Reference conversion costs F*2^bits joules for one scalar conversion. This is a Walden-form cost model,
not a claim that an ADC with that resolution, noise, speed and energy exists. The I/Q integration frontend is charged separately.
Per-row readout includes signed sensing/comparison. Reference distribution and an N-1-node address selector are additional.
Program, calibration and idle terms are zero in the optimistic active-search table; they are unmeasured, not physically absent.
At 500,000 queries/s, 1 mW idle adds 2 nJ/search. A 1 uJ rewrite every 1,000 searches adds 1 nJ/search.
The assumed query rate is below the 64-symbol FIR's 787,000 isolated packets/s at 10 ns/symbol, but peripheral timing is unverified.

| Family, nominal held out | Launch (nJ) | Reference ADC + frontend (pJ) | All row readout (pJ) | Distribution + selector (pJ) | Total (nJ) |
| --- | --- | --- | --- | --- | --- |
| random | 1.0099 | 11.28 | 256.00 | 63.80 | 1.3638 |
| near_pairs | 1.0100 | 15.12 | 256.00 | 63.80 | 1.3677 |

## Digital comparison and break-even

The executed functional baseline adds its own physical receiver noise, thresholds the observed input, packs bits and uses a Python dictionary for exact lookup.
Its results are not attributed to a physical CAM or to nonvolatile Python memory. A real digital implementation needs persistent
storage or a restored/cached index; cold-start, radiation protection and update costs are not measured for either architecture.
The separate energy envelope assumes 16 word operations per 64-bit word for hashing, two full-entry probes and key verification.
It is an operation-count model, not a timing or power measurement of Python's dictionary implementation.
A 50%-occupied 256-key, 64-bit index takes 37,376 modeled bits including key, 8-bit address and validity flag; ECC is extra.
Word-operation cost spans 0.1-10 pJ; entry-read cost spans 10-1000 fJ/bit; ingress decisions cost either zero for digital input
or an assumed 0.2 pJ/bit for a physical input. These ranges are sensitivity assumptions, not confidence intervals.

Input boundaries must match: analog total_j assumes digital-native queries and charges encoding and wave launch. For an
already-physical input, physical_input_readout_j excludes those two external-source terms from the analog budget too.
Only that readout subtotal should be compared with the physical-ingress digital column, at the same incoming signal energy.

| Word operation (pJ) | Read bit (fJ) | Digital-input index (pJ/search) | With physical ingress (pJ/search) |
| --- | --- | --- | --- |
| 0.1 | 10 | 3.26 | 16.06 |
| 0.1 | 100 | 16.40 | 29.20 |
| 0.1 | 1000 | 147.80 | 160.60 |
| 1 | 10 | 19.46 | 32.26 |
| 1 | 100 | 32.60 | 45.40 |
| 1 | 1000 | 164.00 | 176.80 |
| 10 | 10 | 181.46 | 194.26 |
| 10 | 100 | 194.60 | 207.40 |
| 10 | 1000 | 326.00 | 338.80 |

The analog cost sweep varies N0 from 1e-20 to 1e-16 J, readout from 0.1 to 10 pJ/row, and launch efficiency from 10% to 50%.
Costs are recomputed at the frozen operating point, not reoptimized for each scenario. Noise and sensing energy are not yet
tied to a real technology, so combinations may be physically unattainable. Full per-component results are in the JSON.

| Family | Minimum conditional analog cost (pJ) | Maximum (nJ) | Minimum with zero launch cost, fixed other overheads (pJ) |
| --- | --- | --- | --- |
| random | 125.50 | 103.66 | 123.48 |
| near_pairs | 129.34 | 103.70 | 127.32 |

A conditional analog value below a conditional digital value is a candidate design constraint, not a demonstrated win.
The stronger functional question is whether binary thresholding already solves the declared workload without analog correlation.
That comparison should steer the next workload choice; no more complex workload is claimed to have been solved by this study.

## Open requirements

- Calibrate the noise/energy tradeoff and gain stability of a real signed receiver and reference integrator.
- Design or replace the per-row readout and selector; their O(number of keys) cost does not disappear with a shared reference.
- Test actual persistent programming and retention separately from the fixed-key simulation.
- Use an orbital workload and matched input domain before choosing exact indexing versus analog candidate retrieval.
- Do not infer radiation hardness or commercial value from these signal and circuit-budget models.

Unmeasured: physical nonvolatile key writing and retention; passive shared-network realization and insertion loss; row noise versus sensing energy; actual launch efficiency; actual reference integrator and ADC efficiency; calibration bias and drift; clock and phase-reference cost; physical-input conversion cost; programming, idle and calibration amortization; digital hardware operation and memory-read energy; radiation qualification, shielding, thermal control and packaging.
