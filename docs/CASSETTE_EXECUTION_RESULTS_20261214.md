# One clocked read per full adder | 2026-12-14

**Decision: keep the three-input, four-level operation at 73.73 kHz as the primary offline candidate. Hold fabrication.** A third pulse lets the incoming carry enter the same decaying field as the two data bits. One signed read can then supply both the sum bit and the next carry. Byte addition dropped from 24 frames to eight. This is simulated hybrid arithmetic using archived response estimates, not arithmetic measured on glass. There is still no demonstrated advantage over ordinary electronics.

![Simulated full-adder levels, frame counts, first-cycle stress and two-path comparison](../data/results/coupled_cassette/execution_20261214/execution.png)

A: one 512-word R45 replay at the lower band, first later turn-on, slower old tail, 0.5 us RMS jitter. B: serial gate calls, not throughput or energy. C: passes out of 120 after separately weighting the first carrier cycle. D: two answers must both be correct. The separate-path controls have identical **pass counts**, not identical error counts.

## The operation

The [earlier adder](CASSETTE_MIXER_RESULTS_20261214.md) gave cancellation a job: opposite bits landed between the thresholds. With three equally weighted signed inputs, the ideal read cannot land at zero. Instead it gives the number of set bits in one measurement. For A, B and the **predicted** incoming carry, let $n$ be the number of ones. Each zero contributes $-T$, each one $+T$. The signed projection is ideally $z=(2n-3)T$.

| Set bits | Reading / T | Sum | Carry |
| ---: | ---: | ---: | ---: |
| 0 | -3 | 0 | 0 |
| 1 | -1 | 1 | 0 |
| 2 | +1 | 0 | 1 |
| 3 | +3 | 1 | 1 |

The field adds three contributions. **Electronics** supplies timing, signs, calibrated drive amplitudes/phases, the synchronous projection, comparisons at $-2T,0,2T$, parity of those comparator outputs for sum, and the middle comparator for carry. One-bit latches and fixed routing feed the next operation. The loop never reads a correct carry from reference arithmetic. It is a three-input, two-output bit reduction, not a four-state memory cell. A read integrates four carrier cycles; it is not necessarily one ADC conversion.

For the first slot A and second slot B, the bits are already available. The final pulse is the carry from the previous read. A new frame starts without waiting for the carry decision. This is why the third slot also **buys time** for the clock and logic.

| Archive drive | Period ticks at 126 MHz | Pulse widths in cycles | Gaps | Read aperture | Feedback available | Byte time |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| 73,727.33 Hz | 1,709 | 91, 43, 23 | 15 twice | 54.25 us | 2,224.41 us | 20.29 ms |
| 105,087.57 Hz | 1,199 | 106, 35, 39 | 22 twice | 38.06 us | 1,760.44 us | 17.05 ms |

Durations include the two gaps and the read within the last slot. The earlier two-slot byte programs took 60.87 and 51.16 ms respectively. Pulse count per byte fell from 48 to 24 and read windows from 24 to eight. Using the balanced enumerated sign/turn settings, nominal total commanded high time per byte went from about 5.92 to 1.84 ms and 4.65 to 1.48 ms respectively. This is a pulse-counting proxy, **not** a measurement of electrical work, phase alignment, power drawn or transducer losses. The model charges a 200 us decision budget, overlapped with the next independent launches. It does not time USB commands, verify switching hardware or include startup of a physical controller.

## What ran

The previous research snapshot is `ec4be05`. [R36-R39](CASSETTE_EXECUTION_PROTOCOL.md) followed its two-slot adder; [R40-R41](CASSETTE_PACKING_PROTOCOL.md) and [R42](CASSETTE_FOUR_LEVEL_PROTOCOL.md) were follow-up screens frozen before their operand runs. R43-R45 are post-hoc investigations with separate data tables. No new hardware acquisition, firmware edits or construction.

- **Measured inputs:** October 29 Plate D long drives, earlier grounded releases for programming and all 20 later clean starts per carrier for testing. The historical raw and metadata hashes are checked by the [archive reader](../analysis/cassette_word_carriers.py). These are different response estimates from one apparatus. They are not 20 independent builds, and the two bands were not captured as simultaneous arithmetic channels.
- **Inferred operation:** subtract turn-on phasors at the two endpoints of each intended slot. Reconstruct the first earlier frame where supported, then continue geometrically with a pole fitted on earlier releases. The lower carrier supports two of three four-level first-echo terms; the higher supports all three. The missing term uses the later mean stop and an exponential. Test 1x and 1.5x older decay lifetimes. Keep 64 warmup frames and uninterrupted state across operations. Clock conventions and timing inherited from prior studies are not independent blind selections.
- **Case count:** 20 responses x 2 tails x 3 seeds = 120 per plate-derived condition. Electrical comparisons use one idealized exponential per tail and seed, six cases, not 120. Most byte streams use 512 words, and products and matrix operations use all 256 input combinations in three different orders. The same operands and disturbance streams recur across paths. These are sensitivity counts, not statistical reliability estimates.
- **Error screen:** >=99% exact complete answers within each stream; >=95% correct sum and carry for each populated bit triple on byte addition and subtraction where scored; >=95% exact within the designated carry-depth strata of at least 16 examples. The directed carry challenge uses all bytes with their complements, with and without initial carry. Product and matrix strata use the original reference reduction's longest carry propagation for comparable input groups. Score both matrix elements jointly. Branch outputs include the ninth bit. A passing case may have wrong answers.
- **Perturbations:** uniform +/-10% per launch, Gaussian timing-equivalent phase error (0.5 us RMS primary), and complex read noise at 4.46 or 5.18 mV RMS from the archived four-cycle quiet windows. Different programs use the same input words for a paired rerun but consume different numbers of noise draws. A fixed gain, timing and phase program is chosen before the later results. No samples are discarded for a poor read.

## R36. Clock limits

The [PIO source](../tools/pico_nco/main.py#L96) uses whole ticks, with a normal high of `high + 3` but a first high of `high + delay + 2`. The [offline waveform calculation](../simulations/cassette_clock.py) chooses duty and tick offsets for each slot, sign and quarter turn. It integrates high intervals only within the nominal slot, including the shortened first period at zero delay and any truncated final pulse. The reference is the steady 100-permille fundamental, not a fitted gain on the test word. The result was checked against a literal tick train. The slot-average approximation does **not** mean the mechanical impulse response weights every cycle equally; see R44-R45.

| Two-slot adder at 0.5 us RMS | 73.73 kHz random / carry errors | 105.09 kHz random / carry errors |
| --- | ---: | ---: |
| Ideal command | 0 / 0 | 14 / 47 |
| Integer duty and phase | 0 / 0 | 15 / 47 |
| Include startup | 0 / 0 | 41 / 85 |

Each entry counts errors out of 61,440 simulated words. All 120 startup cases per task and band passed. The largest normalized steady command error was 0.00184 / 0.00423, rising to 0.06924 / 0.06294 including startup. At 105.09 kHz, an **additional** -0.5 or +0.5 us late-slot skew left 25 or 46 of 120 random cases passing; +/-1 us left none. At the lower carrier all tested skew and threshold-offset families passed, but -1 us still caused nine random errors. At the higher carrier -10% threshold offset gave 119/120 random passes. Threshold stability and jitter cannot be inferred from clock frequency alone.

The two-slot deadlines are 1,898.89 and 1,598.67 us after the preceding read. Delays through 1,500 us fit; 2,000 us does not. The current [phase handler](../tools/pico_nco/main.py#L725) can [stop and restart active oscillators](../tools/pico_nco/main.py#L260). It has no demonstrated local comparator-to-burst loop with an exact carrier epoch, drive widths and silent gaps. The timing tables are requirements on a hypothetical sequencer, not proof that issuing serial commands can implement it. The historical stop offsets are not measurements of this new feedback delay.

[Clock scores](../data/results/coupled_cassette/execution_20261214/clock/summary.csv) | [Pulse table](../data/results/coupled_cassette/execution_20261214/clock/pulses.csv) | [Deadline table](../data/results/coupled_cassette/execution_20261214/clock/timing.csv)

## R37-R40. Arithmetic and control flow

The [direct program](../simulations/cassette_program.py) uses the previous two-slot gate. The controller supplies **routes**, not precomputed results. Subtract by complementing the second byte through the gate and adding one; bit nine means no borrow. For four-bit multiplication compute 16 ANDs, then add the shifted rows. For the fixed integer matrix, test

$$
\begin{bmatrix}3 & 5\\7 & 2\end{bmatrix}\begin{bmatrix}x\\y\end{bmatrix},\qquad 0\le x,y\le 15.
$$

The maximum answers are 120 and 135. Both outputs are required. This workload exercises a sequence of operations; it is **not** a dense transfer matrix programmed into one piece of glass. The coefficients are electronic routing constants.

**Control flow:** add X and Y. Its computed ninth bit selects U+V or U-V with no-borrow. Both branches share a fixed sequence: select whether to invert V and set the initial carry. The controller is not given the correct branch. Exclude V=128 because the two raw nine-bit encodings then coincide. The two-slot selector was correct on all tested streams, including at the high band where the final arithmetic made 130 mistakes. Forcing one instruction at the low band gave exactly 50% on the balanced test; an unrelated computed selection made 30,960 mistakes out of 61,440. This is a computed conditional instruction, not a variable-latency general processor.

| Direct program | Frames | Lower band passes / 120 | Higher band passes / 120 |
| --- | ---: | ---: | ---: |
| Byte difference | 32 | 120 | 120 |
| Four-bit product | 88 | 120 | 100 |
| Fixed two-output matrix | 400 | 120 | 2 |
| Conditional byte operation | 56 | 120 | 120 |

**R40 follow-up:** route sum and carry into columns, remove known zeros and wire the fixed shifts instead of computing constant partial products. Keep all 16 input-dependent product ANDs. With fresh permutations at the high band, the matrix fell from 400 to 58 frames, 584 to 82 wrong vectors, and **27/120 to 117/120** passes. These are paired R40 scores, not a comparison against the earlier two-pass result using other seeds. Product went from 88 to 44 frames and 71 to 31 mistakes, but from 117 to 92 passing cases: the worst short-program carry stratum reached only 94.74%. An average error reduction is not enough. Neither broken-carry nor erased-input control passed. The low band had no wrong results in either of the paired schedules.

[Direct scores](../data/results/coupled_cassette/execution_20261214/programs/summary.csv) | [Reduced columns](../data/results/coupled_cassette/execution_20261214/columns/summary.csv) | [Fan-out and timing](../data/results/coupled_cassette/execution_20261214/columns/timing.csv)

## R39 and R41. Two answers at once

**Two virtual paths.** Each drives a different addition. Pair neighboring later estimates, not the same estimate twice. Add symmetric complex voltage leakage before read noise. Require >=99% of **pairs** to have both sums correct for every tested phase. At fixed total squared command, reduce each path's amplitude by $1/\sqrt{2}$ and lower its threshold accordingly.

| Voltage mixing | 0 | 1% | 5% | 10% | 20% | 50% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 73.73 kHz, fixed total, all phases / 120 | 120 | 120 | 120 | 120 | 120 | 0 |
| 105.09 kHz, fixed total, all phases / 120 | 120 | 120 | 120 | 96 | 0 | 0 |

At full per-path drive only the higher-band 10% count changed (97). At 50% mixing in the low band, all 120 cases failed at 0 or 180 degrees, while all passed at 90 or 270. Interference depended on its direction in the clock frame. This is an additive leakage stress, not a passive scattering law or a measured pair of devices. Two paths cost two sets of launches and two observations; a pair takes the same 24-frame time as one original byte sum if both paths are available simultaneously.

**One shared field.** Try both bit streams together in the four possible phases of $(s_1+i s_2)/\sqrt{2}$. A single physical pulse has one gain error and one phase error. Project the one response onto both I and Q, with each channel's own thresholds and carry chain. At most two real projections are being used. Removing Q lost every second sum in the held test. This takes one phase selector, two projections and four decision thresholds, not two arbitrary complex outputs from one scalar.

| Timing error RMS | 0 | 0.05 us | 0.1 us | 0.125 us | 0.25 us | 0.5 us |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Packed, low band / 120 | 120 | 120 | 120 | 120 | 120 | 0 |
| Packed, high band / 120 | 120 | 120 | 114 | 92 | 0 | 0 |
| Separate, no mixing, either band / 120 | 120 | 120 | 120 | 120 | 120 | 120 |

At the low band 0.25 us still caused 106 bad pairs; 0.5 us caused 22,876. At 0.1 us RMS, a +5 degree reference error retained all low-band cases but only 51/120 high-band cases. The single-pole filter reproduces the low-band packed pass/fail pattern. **Reject shared-carrier packing at the original 0.5 us budget.** The experiment does not validate a simultaneous array, energy reduction, or a unique acoustic effect.

[Phase and mixing](../data/results/coupled_cassette/execution_20261214/parallel/cases.csv) | [All-phase summary](../data/results/coupled_cassette/execution_20261214/parallel/summary.csv) | [Packed versus separate](../data/results/coupled_cassette/execution_20261214/packing/summary.csv)

## R42-R43. One bit position per frame

For each band keep the original frame and gaps. Search integer slot widths of at least 0.30 ms on the earlier grounded stop mean. Maximize the smallest slot contribution before attenuation. Of 4,005 / 3,655 schedules, the selected weaker levels were 267.46 / 238.04 mV. Rotate and attenuate to match without boosting any command. Use the later turn-ons for the full four-level program. The [protocol](CASSETTE_FOUR_LEVEL_PROTOCOL.md) specifies the eligibility tests. The carry challenge seeds are 20266014, 20266015 and 20266016.

| At 0.5 us RMS, rotating | Frames, direct to four-level | Lower band time | Lower passes / 120 | Lower wrong / evaluations | Higher passes / 120 |
| --- | --- | ---: | ---: | ---: | ---: |
| Byte sum | 24 to 8 | 20.29 ms | 120 | 0 / 61,440 | 88 |
| Long carry challenge | 24 to 8 | 20.29 ms | 120 | 0 / 61,440 | 61 |
| Subtraction | 32 to 16 | 40.58 ms | 120 | 0 / 61,440 | 8 |
| Four-bit product | 88 to 28 | 71.02 ms | 120 | 0 / 30,720 | 2 |
| Matrix, both outputs | 400 to 24 | 60.87 ms | 120 | 2 / 30,720 | 0 |
| Computed branch | 56 to 24 | 60.87 ms | 120 | 1 / 61,440 | 11 |

The 400-to-24 frame change combines fixed wiring (400 to 58) and three-input reduction (58 to 24). It is **not a 16.7x physical speedup over a processor**. At 73.73 kHz the equally scored two-slot column program took 147.11 ms and made zero matrix errors on the R43 inputs. The three-slot control selector itself made zero errors there; one final arithmetic answer was wrong. At the higher band it made 40 selection errors. Pinned and unrelated selectors failed. The electronic single-pole comparison made no mistakes at the lower band on these programs, and at the higher band it passed more conditions. Direct digital gates given the bits can solve the tasks without analog timing, conversion or waveform generation.

At 105.09 kHz, changing from rotating to fixed reduced the number of carry-test errors but worsened random additions. Clearing prior frames rescued both byte tasks at both scales (480/480), while retaining all **three** current contributions. Removing carry or the first launch passed 0/480 each. The most useful memory is still within the instruction, not between independent instructions. Lowering jitter to 0.25 us gave 120/120 in each R42-R43 workload in the slot-average approximation. R45 checks this assumption below.

**An invalid symbol is not an error-correcting code.** With one early launch missing on every sixteenth random addition, the lower-band three-slot warning caught 3,825/3,840 invalid words but flagged 7,101 correct unaffected words and missed 15 wrong results. Even with no missing launch it warned on 7,476 correct words. The warning means at least one bit read more than $0.5T$ from the nearest ideal level. It cannot replace a separate launch-valid signal. An ideal launch-valid input identifies the missing words by construction, at the cost of dropping 6.25% before retries. No primary score was improved by rejecting uncertain operations.

[Three-pulse settings](../data/results/coupled_cassette/execution_20261214/four/timing.csv) | [Adder failures and controls](../data/results/coupled_cassette/execution_20261214/four/summary.csv) | [Programs and control arms](../data/results/coupled_cassette/execution_20261214/compressed/summary.csv)

## R44-R45. How fragile is the result?

Two of the 24 low-band slot/phase/sign settings had a first high longer than one carrier cycle. Averaging its effect over the entire pulse may be misleading. Split each finite train into its later periodic waveform and a first-cycle correction. The sum with equal cycle weights reproduces the R42 approximation exactly. Compare weighting the first cycle by the fitted decay, by an observed one-cycle difference of the turn-on envelope, and a hypothetical periodic source already running before gating. Where the older endpoint is absent the localized variant uses the fitted fraction. None model arbitrary out-of-band harmonics, electrode dynamics, or the actual response to the unusual first pulse.

**Bounded challenge:** enumerate every sign triple and clock turn. Bound signed projections of older terms independently over +/-10% amplitude, a hard phase-equivalent timing interval and three quiet RMS of projected additive error; include an exponential remainder beyond the warmup. At the lower band and a **hard** +/-0.25 us timing bound, the rotating slot-average version guaranteed positive separation for 40/40 response/tail estimates, the fitted version 40/40 and the localized version **14/40**. The localized higher-band bound was 0/40. A failed sufficient bound is not an observed incorrect word. The separate Gaussian RMS challenge can also exceed the hard bounds. The earlier and later single-cycle differences themselves are noisy: on lower-band slot two the later mean had magnitude 3.63 mV with 14.61 mV RMS spread. Treat localization as an adverse sensitivity model, not superior ground truth.

**Independent replay:** new inputs, no new calibration. Absolute-phase execution reproduced every original slot-average word and carry before changing the first-cycle weight. The localized stress gave:

| Carrier and RMS timing | Random addition passes / 120 | Long carry passes / 120 | Matrix passes / 120 | Matrix mistakes / 30,720 |
| --- | ---: | ---: | ---: | ---: |
| 73.73 kHz, 0.5 us | 120 | 120 | 120 | 12 |
| 73.73 kHz, 0.25 us | 120 | 120 | 120 | 0 |
| 105.09 kHz, 0.5 us | 27 | 20 | 0 | 3,717 |
| 105.09 kHz, 0.25 us | 115 | 120 | 86 | 319 |

Under the lower-band 0.5 us localized model, five random sums were wrong, none on the dedicated carry test. The worst matrix case still had 254/256 correct. The original slot-average arm made one matrix error on these new inputs; fitted and pre-running alternatives made none. At the high band even the hypothetical periodic source passed only seven matrix cases at 0.5 us. **Do not infer zero-error computation from a clean stream, nor a timing specification from the passing sampled corners.**

[All-history bounds](../data/results/coupled_cassette/execution_20261214/bounds/summary.csv) | [Four startup models](../data/results/coupled_cassette/execution_20261214/startup/summary.csv) | [Individual cases](../data/results/coupled_cassette/execution_20261214/startup/cases.csv)

## Decision and continuation

Keep the 73.73 kHz, 91/43/23-cycle gate and its two-slot fallback. Keep the high band as the stricter falsifier because its first earlier pulse contributions all fit the recording. The evidence favors **less electronic sequencing for a defined computation**, not a memory cell, dense compiled material weights or an architecture that needs external events. A designed electrical filter and comparators can do the same operation in this model. The digital reference starts with the same operand bits and is the stronger practical alternative.

The next useful offline question is whether a fixed phase/duty and timing table can preserve positive worst-case separation across independently reconstructed edge sets **without** an ideal restart. Compare clock-synchronous periodic gating, stable source plus polarity selection and the present restart. Charge the extra driver, latches, projections, conversion, error recovery and any idle frames. Stop on negative margins across plausible edge models, invalid launches or an electrical alternative that performs the same useful work more cheaply. Before attributing any result to glass, a future separately authorized experiment would need frozen short three-pulse sequences with signed drive traces, actual decision latency, a held-out session and matched electrical-only and interrupted-path controls. No hardware was touched. The [workload decision](WAVE_LOOKUP_DECISION_20261122.md) stands.

## Reproduction

From the research root, use a fresh destination, the R26-R35 snapshot, and the original local raw archive. The [inventory](../data/results/coupled_cassette/execution_20261214/inventory.json) covers 24 CSVs, nine manifests and the figure. The [tests](../tests/test_cassette_execution.py) include literal clock trains, comparison with the prior adder, ideal exhaustive byte addition/subtraction, simultaneous paths, carry faults, sign timing and the all-history bound. The 165 related tests passed.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=$(mktemp -d)
py=.venv/bin/python
"$py" -m analysis.cassette_execution_study --output "$base/clock"
"$py" -m analysis.cassette_composition --output "$base/programs"
"$py" -m analysis.cassette_parallel --output "$base/parallel"
"$py" -m analysis.cassette_columns --output "$base/columns"
"$py" -m analysis.cassette_packing --output "$base/packing"
"$py" -m analysis.cassette_four_study --output "$base/four"
"$py" -m analysis.cassette_four_programs --output "$base/compressed"
"$py" -m analysis.cassette_clock_bounds --output "$base/bounds"
"$py" -m analysis.cassette_startup --output "$base/startup"
"$py" -m analysis.cassette_execution_report --base "$base"
"$py" -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```