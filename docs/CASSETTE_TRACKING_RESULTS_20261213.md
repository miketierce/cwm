# What the reference contributes | 2026-12-13

**Keep the signed comparison as an offline research candidate. Hold fabrication.** A known pilot lets the receiver distinguish a waveform from its inverse. With a 30 degree simulated phase error the sign was still reliable away from ties, but the distance estimate was not. A single live electronic gain monitor matched the two-path acoustic bridge on the original task. Neither result establishes a reason to build the second lane.

The strongest result from **measurements** is simpler. At 73.73 kHz, holding the last complex reading reduced the median next-sweep response error from 3.89% to 0.53%. None of the 160 window-cycle pairs called for moving to a different frequency on the available grid. This was an overnight record at 20 minute intervals, not a test of burst-by-burst control.

![Common gain, conditional verification, overnight prediction and SIFT shortlists](../data/results/coupled_cassette/tracking_20261213/tracking.png)

A and B: simulated random words, 5 ms slots, unequal companion path. B shows the fraction sent to the verifier per stream, not instantaneous capacity. C: predictions against archived fits; vertical lines mark cycles 11 and 20. D: validation-selected budgets on a digital proxy. The signed bars are a follow-up using the same query split. **A passing case can still contain errors.**

## Evidence and decisions

The [clock and evolving glass](lab_diary_20261211_coupled_cassette.md#L9) have different jobs. The clock supplies timing, the target and a known launch. Unknown signs enter **after** the reference tap. The modeled glass sums the present signs with a decaying history. A detector compares the result with the pilot. If the signs already exist in the controller, a bit comparison is the natural starting point.

| [Frozen question](CASSETTE_TRACKING_PROTOCOL.md) | Result | Decision |
| --- | --- | --- |
| R22: Can a live reference reject common gain changes? | Yes, including both 8% steps. An electronic monitor does it too. | Keep common-mode measurement; no case for an extra acoustic lane. |
| R23: Can the first reading spare a verifier work? | About 6.8% forwarded in guarded random traffic. An independent copy of each incoming word is still needed. | Keep selective verification conditional on full cost. Reject the tested late echo as a replacement. |
| R24: Can we predict resonance drift? | Yes on the fitted frequencies, but no frequency-bin changes. A single preceding center reading best predicted the complex response. | Prefer the simple hold on this record. No fast tracking claim. |
| R25: Does the detector help lookup? | The three-way folded score passed at 32 blocks, not at 8. Ordinary Hamming was stronger for the same candidate budget. | No hardware case on this workload. |

The [prior similarity experiment](CASSETTE_SIMILARITY_RESULTS_20261213.md) and [November closeout](CLOSEOUT_202611.md) still apply. The acoustic field here is a linear filter with decay. The template is supplied by the controller. No trial demonstrates persistent storage, physical switching, a new nonlinearity in glass or a measured energy saving.

### What was actually observed

- **October 29:** [Plate D long-drive responses](lab_diary_20261029.md#L430), six earlier grounded releases for the selected weights and eight later response estimates on the same setup. Carrier 73,727.33 Hz, quiet receiver RMS 1.96 mV. Short coherent bursts are *inferred* by differencing releases. The older field is extrapolated beyond the measured window. The earlier [tail check](CASSETTE_SIMILARITY_RESULTS_20261213.md#challenge-the-inferred-physics) found about 91% relative complex discrepancy on just nine supported first-echo differences. Do not treat the extrapolation as validated.
- **October 26-27:** 45 consecutive archived frequency sweeps and their original fits. These are independent of the later release templates but are not a second apparatus. Only the chronological frequency and complex-response replays below score observations from that night directly.
- **Synthetic traffic:** target `++-+---+`, 200 us bursts at 250 us spacing, one 400 us Hann aperture centered 350 us after the last burst. The 2.5 ms base slot includes the aperture. The main test adds 2.5 ms idle. Include 16 prior frames, +/-10% symbol amplitude, 0.5 us RMS equivalent phase error and receiver noise. The drift corner combines 141 ppm detuning, 8.1% lifetime increase and 7.4% amplitude loss. Those scales come from the diary, not one observed joint event.
- **Denominators:** eight later estimates x two drift settings x two old-tail lifetimes (1x and 1.5x) x three seeds = 96 paired cases per setting. R22/R23 use shuffled exhaustive dictionaries of 8,704 unknowns or independent uniform draws of 34,816 unknowns per seed. The latter contained 2,462, 2,515 and 2,445 near matches. Reusing the streams across arms isolates changes. These are not 96 independent devices or field probabilities.

## R22. Which disturbance cancels?

For this task the word and its complement both count. For eight signs $x$ and reference word $w$, the folded distance is $d_f=(8-|w^T x|)/2$. Exact means $d_f=0$ and near includes both 0 and 1. Compare relative intensity to $1.25(4.5/7)$ and $1.25(2.5/7)$ for exact and near, respectively. Each flag needs at least 95% recall in **each** positive distance and at most 1% false accepts in **each** other distance. Near precision must also reach 95%.

For signal intensity $S$, simultaneous reference intensity $R$, and preceding pilot index $p$, the bridge uses

$$
r_i=\frac{S_i/R_i}{S_p/R_p}.
$$

Multiplying both fields by the same voltage gain cancels in the noiseless ratio. Changing just the reference by +8% instead scales the reading by $1/1.08^2$. This says nothing about additive pickup or changes only in the signal path. The two acoustic lanes each receive $1/\sqrt{2}$ amplitude, with a known word on the companion every frame. The unequal companion uses the next response estimate, opposite lifetime choice, +5% amplitude and +5 degrees. Neither is a measured second path. The electronic monitor assumes a simultaneous voltage estimate with 1% RMS relative error.

| Random traffic, guarded, joint passes / 96 | Stable | -8% | +8% | Ramp to +8% | Reference only +8% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Acoustic, held pilot | 96 | 0 | 1 | 84 | 96 |
| Acoustic, four times as many pilots | 96 | 6 | 79 | 94 | 96 |
| Acoustic + live electronic monitor | 96 | 96 | 96 | 96 | 0 |
| Matched acoustic companion | 96 | 96 | 96 | 96 | 0 |
| Unequal acoustic companion | 96 | 96 | 96 | 96 | 0 |
| Electronic accumulator, held pilot | 96 | 0 | 64 | 96 | 96 |
| Electronic accumulator + live monitor | 96 | 96 | 96 | 96 | 0 |

The voltage step follows calibration at each 68-word block. The regular pilot costs one real launch per 68 unknowns (197.1 unknowns/s); refreshing every 17 costs four (188.9/s). Extra pilots see the disturbance and leave their own tails. The companion needs continuous excitation and a second readout. Equal squared drive budgets do not imply equal board power.

Both acoustic bridges cleared the required 20 percentage point improvement on the common steps with at most five points lost at stable gain. The exhaustive dictionary was less forgiving: held pilot **94/0/27/77/94**, matched **94/92/94/94/0**, unequal and live electronic monitor **93/93/93/93/0** in the same column order. Without the extra idle, every direct acoustic arm scored **0/96** on random traffic, including the bridges. They correct gain, not old waves. This is not the earlier two-signal-path alternating echo code.

## R23. What can the door leave out?

Reject below 0.34 pilot intensity. Either verify every survivor or accept an exact match at or above 0.92 and verify only the middle. An ideal verifier cannot recover a rejected positive. The actual simulated verifier is the live-monitored signed accumulator with the same uncertain analog inputs and independent receiver noise. Require R22 quality, at least 99.5% survival separately for exact and one-away words, and at most 20% forwarded.

| Stable, guarded, random traffic | Pass / 96 | Minimum survival | Median / maximum verified | Worst block p95 / peak, of 68 |
| --- | ---: | ---: | ---: | ---: |
| Held, all survivors | 96 | 99.909% | 7.44% / 9.60% | 11.45 / 17 |
| Held, middle only | 96 | 99.909% | 6.78% / 9.03% | 11 / 16 |
| Unequal companion, all survivors | 96 | 99.864% | 7.49% / 9.64% | 12 / 17 |
| Unequal companion, middle only | 96 | 99.864% | 6.84% / 9.06% | 11 / 16 |

The block percentile interpolates between counts. Stable middle-only verification produced at most nine near misses per stream and no false near matches, versus up to 103 misses and 44 false near matches for the unequal bridge alone. Always verifying electronically also gave at most nine misses and zero false near matches. Exact labels can still be wrong inside the near set.

- **Irreversible losses:** with the unequal reference, stable and common stresses all passed 96/96. No exact target was rejected early and at most three one-away words were lost per stream. Even a perfect survivor verifier is capped at 99.864% recall in the worst positive class and case. The held middle policy fell to 89/96 on the negative step. Without idle, the unequal middle policy passed just 25/96 at stable gain.
- **Shared fault:** the reference-only stress also corrupts the verifier's monitor. All cascades failed. In the unequal middle policy at most 14 positives were rejected early, but up to 418 were missed in the final output. Even the held filter, whose first decision was unaffected, had up to 417 final misses. This is not evidence that early rejection alone caused the failure. All 19,200 cascade records count early losses in final misses.
- **Cost:** the decision arrives after the last symbol. Buffer every input or pay for a real replay. If full verification costs $V$ per word, extra filtering, capture, calibration and reference cost $H$, and fraction $f$ is verified, break-even requires $H/V < 1-f$. At 6.84% that ceiling is 93.16% of $V$, not a measured saving. It omits any extra peak-service or queue cost. Some blocks needed 16 verifications, not the roughly five implied by the median. If the input is already digitized, include the cheaper digital alternatives too.

**Post-hoc second reading.** Could the residual field substitute for the buffer? Extend the archived support to 2,750 us and take a second non-overlapping 400 us reading 450 us later, including a second pilot measurement. A training-only fit gave weights 1.00136 and -0.00126. At 2.95 ms and 5 ms periods, first-only and trained decisions passed 31/96 and 96/96 respectively. Substituting the later reading or averaging in the ambiguous region passed 0/96 at either period. The extra median read load was 9.64% or 8.23%. Reject this offset and estimator, not every possible second observation.

[Bridge summary](../data/results/coupled_cassette/tracking_20261213/bridge.csv) | [32,640 cases](../data/results/coupled_cassette/tracking_20261213/bridge_cases.csv.gz) | [Conditional echo](../data/results/coupled_cassette/tracking_echo_20261213/summary.csv)

## R24. Predict the next sweep

Calibrate on cycles 1-5; for cycles 6-45 use nothing later than the preceding cycle. Compare the frozen median, preceding full fit, two fixed probes bracketing the peak, and the median relative shift of the other three F2 windows. The probe estimator uses the difference of log amplitudes divided by the calibrated difference in slopes. It cancels common amplitude gain, not a changing lineshape. The target is the archived fitted resonance, not independent frequency truth.

| F2 carrier | Frozen | Last fit | Two probes | Other windows | Probe p95 / linewidth | Grid step |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 73.73 kHz | 4.67 / 9.45 | 0.48 / 2.19 | 2.30 / 4.47 | 3.93 / 8.20 | 2.07% | 42.86 Hz |
| 90.59 kHz | 17.22 / 22.46 | 0.80 / 2.87 | 1.32 / 3.63 | 7.58 / 9.91 | 1.93% | 65.03 Hz |
| 105.09 kHz | 10.28 / 18.60 | 0.95 / 2.10 | 1.06 / 2.61 | 1.31 / 7.08 | 1.06% | 87.50 Hz |
| 116.40 kHz | 12.47 / 20.48 | 0.89 / 3.88 | 2.90 / 6.71 | 1.83 / 6.24 | 3.28% | 107.73 Hz |

Cells are median / p95 absolute errors in Hz. Both preceding fits and two probes cleared the 25% median improvement and no-worse-p95 rule at all four carriers. The other-window estimate failed at 73.73 kHz. During quiet cycles 21-45, two-probe median errors were 2.11, 1.28, 1.22 and 2.25 Hz, also passing all four. At 73.73 kHz the probes were 73,598 and 73,814 Hz. The [diary](lab_diary_20261027.md#L29) reports 1-16 Hz absolute fit uncertainty across usable modes; reproducible changes are sharper. No predictor selected a new bin and none was needed. Tracking smaller shifts would require a different control resolution to affect this decision.

**Post-hoc fixed-tone replay.** Predict the actual complex receiver/transmitter ratio at the original center bin, measuring error as $|H_{actual}/H_{predicted}-1|$. At 73.73 kHz:

| Predictor | Median complex error | p95 absolute gain error | p95 absolute phase error |
| --- | ---: | ---: | ---: |
| Frozen | 3.89% | 7.71% | 4.75 degrees |
| Previous center alone | 0.53% | 0.82% | 1.12 degrees |
| Translate the calibrated curve | 2.30% | 8.20% | 2.01 degrees |
| Translation plus complex flank gain | 1.70% | 3.36% | 2.01 degrees |

Previous center won on median complex error at all four carriers. Its only gain errors over 3% at 73.73 kHz were +9.22% at cycle 11 and -4.05% at cycle 20. Both coincide with the [two lasting bench disturbances](lab_diary_20261027.md#L10). The diary favors a change in mechanical contact. The replay does not identify the physical cause.

**Post-hoc transfer, not measured detections.** Impose that night's response, fitted frequency and decay changes on the separate October 29 detector. In 640 paired cases (40 cycles x 8 estimates x 2 tails, one shuffled stream), direct passes were 349 frozen, 347 phase correction alone, 548 previous gain, 547 previous gain plus phase, 557 with current scalar gain, and 640 with a full-path word pilot with or without phase correction. All guarded survivor verifiers passed final quality. Mean verification load was 7.49% for the word pilot, 8.14% for previous gain plus phase and 12.49% for a 3% change alarm that forwarded everything on suspect cycles. That alarm peaked at 100% and recovered no additional matches. The full-path pilot sees the complete weighted response; frequency alone does not.

[Chronological fits](../data/results/coupled_cassette/tracking_zoom_20261213/cycles.csv) | [Quiet and step subsets](../data/results/coupled_cassette/tracking_zoom_20261213/summary.csv) | [Complex replay](../data/results/coupled_cassette/tracking_zoom_20261213/phase_summary.csv) | [Modeled transfer](../data/results/coupled_cassette/tracking_watch_20261213/summary.csv)

## R25. Candidate filtering on SIFT-small

Use the [November benchmark](VECTOR_LOOKUP_WORKLOAD_20261123.md): 10,000 digital vectors of 128 components, 50 validation and 50 test queries, top ten by raw squared L2. Subtract only the base mean to form seeded Gaussian sign projections. Use the same bits across arms. Ties follow a seeded permutation independent of exact distances. Only survivors are reranked. Select the smallest frozen candidate count reaching 95% mean validation recall@10 **for every seed**, then score that budget on test. Passing also requires at least 90% rejected. All methods needed all 10,000 candidates with one eight-bit block.

| Score per eight signs | 8 blocks: kept, test recall | 32 blocks: kept, test recall |
| --- | ---: | ---: |
| Ordinary Hamming | 1,000; 96.4-97.8% | 250; 98.6-99.2% |
| Folded Hamming | 5,000; 98.4-99.2% | 250; 95.6-96.8% |
| Folded exact / one / farther | 5,000; 96.0-97.6% | 1,000; 97.4-98.0% |
| Near vote only | 10,000; 100% | 1,000; 97.2-98.6% |
| Folded three levels with R21 confusion | 5,000; 95.8-97.4% | 1,000; 97.4-98.0% |

Ranges are across three projection seeds, not confidence intervals. Median cutoff tie counts at 32 blocks were 33.5-37 for Hamming and 379.5-404.5 for folded three levels. The lowest query-bootstrap 95% lower bound for 32-block folded Hamming was 93.2%, despite passing the point criterion. Only 50 test queries were available. Independent draws from a pooled simulated confusion matrix are a sensitivity check, not a physical error model for simultaneous keys.

For $B$ blocks the nominal query projection needs $8B$ length-128 dot products, followed by $10{,}000B$ block scores, selection, and $128K$ component comparisons for $K$ survivors. At 32 blocks and $K=250$ this is 256 projections, 320,000 scores and 32,000 exact components. The keys, calibration and projection planes must also be stored or generated.

**Post-hoc progressive search.** Actually stop after eight blocks for dropped keys. Score 24 more blocks only on the first survivors when that pool exceeds the final 1,000. Timings are local one-thread CPU searches, five repeats of the same 50 queries, not extra accuracy evidence.

| Method | After 8 blocks | Total block scores | Test recall | CPU p95 |
| --- | ---: | ---: | ---: | ---: |
| Hamming, no second stage | 1,000 | 80,000 | 96.4-97.8% | 621-684 us |
| Folded | 5,000 | 200,000 | 98.0-98.6% | 1,117-1,155 us |
| Folded three levels | 6,500 | 236,000 | 96.2-97.4% | 1,225-1,299 us |
| Near vote | 8,000 | 272,000 | 96.8-98.6% | 1,269-1,349 us |

The [recorded digital index](../data/results/vector_lookup/sift_small_20261123/report.md) already gave 97.2% recall at 35.1-39.7 us p95 with HNSW ef=20. Cached exact search took 187 us p95. Different implementations are not energy comparisons. The acoustic decision aperture ends 2.5 ms after the first launch, already beyond the provisional 1 ms target, before the extra guard, projection, 10,000-key access, selection and reranking. No such parallel store or array has been demonstrated.

[Lookup scores](../data/results/coupled_cassette/tracking_lookup_20261213/summary.csv) | [Per-query results](../data/results/coupled_cassette/tracking_lookup_20261213/queries.csv) | [Validation](../data/results/coupled_cassette/tracking_lookup_20261213/validation.csv) | [Progressive timing samples](../data/results/coupled_cassette/tracking_progressive_20261213/results.json)

## Follow-up. Keep the sign

The [signed hypothesis](CASSETTE_SIGNED_FOLLOWUP.md) changes the task. A word and its inverse should now give opposite answers. This is a coherent measurement, not R22's ratio of two separate intensities. With field $z$ and preceding complex pilot $p$, ideal complementary power readings give

$$
u=\frac{|z+p|^2-|z-p|^2}{4|p|^2}=\operatorname{Re}(z/p)\approx\frac{w^T x}{8}=1-\frac{d}{4}.
$$

Here $d$ is ordinary Hamming distance, 0 through 8. The first equality is exact; the approximation depends on the calibrated taps, prior field, noise and drift. A stored pilot **intensity** alone cannot supply this reference. Charge a phase-coherent reference, split, complementary readouts and subtraction, or an equivalent synchronous detector. Both modeled detectors share pre-split noise. No independent detector noise or phase-storage hardware was measured.

On fresh exhaustive streams, all 96 cases passed both 99% correct sign excluding ties and 95% macro-recall across nine distances. Worst nine-distance macro-recall was 98.11% nominal, 96.74% with 5 degrees and 2% imbalance, and 99.95% for the matched electronic accumulator. Worst tie error was 2.48%, 4.75% and 0.042% respectively. The three-level output uses cutoffs at +/-0.125; a correct raw sign can still land inside its tie interval.

**Block phase stress, post-hoc.** Fresh uniform traffic, 256 blocks per seed. Rotate the reference by the listed magnitude with a random sign held across each 68-word block. Include 2% detector imbalance throughout. The extra coarse screen requires at least 95% correct three-level decisions **at each true distance**. These are challenge angles, not measured oscillator errors.

| Slip | Sign passes / 96 | Nine-distance passes | Coarse passes | Median nine-distance macro-recall | Median coarse macro-recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 degrees | 96 | 96 | 96 | 99.89% | 99.99% |
| 5 degrees | 96 | 96 | 96 | 99.89% | 99.99% |
| 15 degrees | 96 | 90 | 91 | 97.84% | 99.90% |
| 30 degrees | 96 | 0 | 0 | 75.71% | 98.70% |
| 60 degrees | 0 | 0 | 0 | 22.53% | 86.05% |
| 90 degrees | 0 | 0 | 0 | 11.23% | 20.08% |

At 30 degrees the worst non-tie sign accuracy was 99.71%. The worst tie error was 11.89%, but **distance five, not the tie, was the weakest group in all 96 cases**. For relative detector gains $1+b$ and $1-b$, phase slip $\delta$ and $q=z/p$, the measured value becomes

$$
u_b=\operatorname{Re}(q e^{-i\delta})+\frac{b}{2}(1+|q|^2).
$$

Positive imbalance shifts the nearest negative class toward the tie. Reversing only the imbalance on identical 30 degree trials moved the weakest group from distance five (minimum recall 83.82%) to distance three (84.10%) in every case. With zero imbalance the coarse gate recovered to 55/96 for glass and 96/96 for electronics. Neither recovered nine-distance precision. Balancing corrects bias, not the lost in-phase component.

**Signed lookup sensitivity.** Reuse the SIFT split, so this is not an independent confirmation. At the *same* 32-block, 500-candidate validation budget, weakest-seed recall was 94.2% folded three-level, 95.8% signed three-level, and 99.4% ordinary Hamming. With independent errors drawn from the nominal signed confusion matrices, validation selected 500 candidates for signed three levels (test 98.0-99.2%) and 250 for nine levels (98.6-99.2%). At eight blocks the corresponding counts were 2,000 and 1,000. The 5 degree / 2% model selected the same counts. Preserving orientation recovers useful information, not an advantage over Hamming. A shared reference error could corrupt many keys together; these independent draws do not test that.

[Signed trials](../data/results/coupled_cassette/tracking_signed_20261213/scores.csv) | [Phase summary](../data/results/coupled_cassette/tracking_signed_20261213/rotation_summary.csv) | [Paired imbalance reversal](../data/results/coupled_cassette/tracking_signed_20261213/imbalance.csv) | [Signed lookup](../data/results/coupled_cassette/tracking_signed_20261213/lookup.csv)

## Next decision

The narrow candidate is a **clock-referenced sign or proximity decision on a native analog input**, before expensive conversion. The full pilot sets a reference level, not saturation. The useful door here admits uncertain words to a verifier; it does not regulate the acoustic energy. The data support neither a self-stabilizing boundary nor a general vector processor.

Before any build, identify a real input whose sign is unknown to the clock, a useful deadline and the cost of always verifying. Next test shared phase and gain errors across an entire candidate set, including reference loss, against an electronic synchronous detector at equal input access. Reject the cascade if it cannot pay for capture or replay, if it misses the survival gate, or if the simpler detector delivers the same useful result at lower total cost. A physical attribution would still need independent short-burst sequences, old-tail measurements and a matched disconnected electrical control. The [workload decision](WAVE_LOOKUP_DECISION_20261122.md) stands. No hardware was operated, ordered or changed.

## Reproduce

From the repository root with the local archives, November split, R21 case table and project environment. Use fresh sibling directories. The [inventory](../data/results/coupled_cassette/tracking_20261213/inventory.json) covers 28 generated outputs and 11 tracking source/test files. Input digests are in the run manifests and [drift source list](../data/results/coupled_cassette/tracking_watch_20261213/sources.csv). Timing samples, image metadata and gzip headers need not be byte-identical on another run.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=$(mktemp -d)
py=.venv/bin/python
"$py" -m analysis.cassette_tracking_study --output "$base/tracking_20261213"
"$py" -m analysis.cassette_tracking_zoom --output "$base/tracking_zoom_20261213"
"$py" -m analysis.cassette_tracking_phase --output "$base/tracking_zoom_20261213"
"$py" -m analysis.cassette_tracking_lookup --output "$base/tracking_lookup_20261213"
"$py" -m analysis.cassette_tracking_progressive --output "$base/tracking_progressive_20261213"
"$py" -m analysis.cassette_tracking_echo --output "$base/tracking_echo_20261213"
"$py" -m analysis.cassette_tracking_watch --output "$base/tracking_watch_20261213"
"$py" -m analysis.cassette_tracking_signed --output "$base/tracking_signed_20261213"
"$py" -m analysis.cassette_tracking_report --base "$base"
"$py" -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```