# PR #18: Local-data exploratory modeling

**Design date:** 2026-12-11. **Status:** retrospective, offline exploration; no new cassette measurements. PR [#18](https://github.com/miketierce/cwm/pull/18) was merged into `main` as `44dd5d474b0729c932103ff0f06a0fd5bba5ae38` before this work. The modeling artifacts are a separate, uncommitted follow-up.

## Verdict

**The narrow physical premise holds up; the stronger gateway and model-cartridge claims do not yet have supporting evidence.** Existing measurements establish short acoustic memory and a small, repeatable electrical-boundary effect. A passive coupled network is a plausible controllable linear dynamical element. They do not establish a useful coupled cassette, an alternating-layout advantage, compiled model weights, automatic fault tolerance, or an accelerator advantage.

The strongest new constraint is gate authority. Transferring the measured termination effects into a three-oscillator chain produced **0/512 scenarios meeting the 6 dB amplitude or 30 degree phase screen**. Larger hypothetical effects can meet that screen. This is a reason to measure and improve gate authority, not a proof that every acoustic gateway is impossible.

**Recommendation:** retain the conditional GO for a safe, low-cost three-port characterization experiment. Do not proceed to a model-cartridge or MEMS performance claim on this evidence.

## Evidence and provenance

- Recomputed all 12 October ringdown windows, including the historical failures, using the existing offline scoring functions and saved raw captures. Ringdown and ring-up lifetimes and pass/fail decisions matched the saved results exactly.
- Recomputed the October termination reference and confirmation runs. All six confirmation windows, including exclusions, reproduced their paired ratios and frequency shifts exactly. The confirmatory verdict remains **small**.
- Verified capture-time SHA-256 hashes for the raw captures and metadata used here. The protocol records 28 source/input files; the saved model snapshot matches its recorded source hash.
- Reanalyzed the October null captures with a phase-free envelope statistic, independently of the original coherent-mean scorer.
- Recomputed the June E3 distances and drift from the saved mode-level data. Historical stable-mode selection is retained and explicitly labeled; the all-mode calculation is also saved.
- Retained the three June Q datasets separately. Removed the duplicate Plate I 80.3 kHz observation and excluded the small-plate record marked `too_wide`. These are historical sweep estimates, not new raw-sweep fits or interchangeable hardware calibrations.

Primary historical context: [October 29 diary](../../../../docs/lab_diary_20261029.md), especially O3 and the O5 confirmatory rerun. The October evidence is stronger than assuming a gate from the older June Q values alone.

## 1. Electrical control is real, but small

The first O5 run failed its original termination-confirmation check. Its post-hoc interpretation is not substituted for that outcome. A separately preregistered rerun used a capacitance-aware check, passed that check, and reproduced the small effect.

| Confirmed window | Open / grounded decay time, paired | Frequency shift | Shift / decay-derived full linewidth |
| --- | ---: | ---: | ---: |
| F2:73500 | 1.0618 | 20.895 Hz | 0.0832 |
| F2:90500 | 1.0689 | 39.735 Hz | 0.1759 |
| F2:105000 | 1.1506 | 22.947 Hz | 0.0765 |
| F2:116500 | 0.9903 | 28.963 Hz | 0.1279 |

The median paired lifetime ratio is approximately **1.065**. Opening the terminals did not uncover a long-lived hidden resonator. The terminal capacitance was approximately **4.12 nF**, not the older assumed 1.2 nF.

**Boundary:** these are changes from opening both TX terminations on one existing Plate D assembly. They are not measurements of one PZT on an intermediate microscope slide. Transferring the entire effect to a middle oscillator is an assumption, potentially optimistic, not a verified bound on a new cassette or a circuit model of a reactive shunt.

## 2. What the coupled model predicts

The model is a mass-normalized, reciprocal nearest-neighbor spring/dashpot chain:

$$
\ddot{x}+C\dot{x}+Kx=u,\qquad y=x+Du.
$$

Time is normalized by the reference angular frequency. Positive diagonal stiffness and damping are supplemented by nonnegative link Laplacians. The mechanical energy is

$$
E=\tfrac12(\dot{x}^{T}\dot{x}+x^{T}Kx),\qquad
\dot E=\dot{x}^{T}u-\dot{x}^{T}C\dot{x}.
$$

No active gain or free amplification is inserted. The response is **normalized displacement per force**, not power transmission or a calibrated PZT voltage gain. The optional electrical feedthrough is an observation term, not mechanical energy.

The 512 cases combine four measured termination-effect calibrations with eight assumed spring-coupling values, four link-damping values, and four site-mismatch values. All three hypothetical sites share each selected calibration. No coupling coefficient, glue loss, or aligned/alternating cassette geometry has been measured. A zero spring with nonzero link damping is still a mechanical path; the disconnected control sets both to zero.

Before the sweep, the analysis band was fixed to the reference frequency plus/minus half a full linewidth. Amplitude contrast is the ratio of band RMS responses; phase is evaluated at the fixed carrier. The protocol was saved before execution, but after inspecting historical data: **this is not a preregistered hardware experiment**.

| Metric | Result |
| --- | ---: |
| Cases meeting either fixed-band 6 dB or carrier 30 degree screen | **0 / 512** |
| Largest absolute fixed-band amplitude contrast | **1.141 dB** |
| Largest absolute carrier phase difference | **20.330 degrees** |
| Diagnostic maximum point contrast, searched over +/-3 linewidths | 1.885 dB |
| Diagnostic maximum phase difference over that search | 20.777 degrees |
| Maximum relative mechanical reciprocity residual | 8.75e-16 |

The frequency-search maxima are post-hoc diagnostics over a finite grid, not global bounds or a newly selected success criterion. A complete G4 pass would also require physical-path nulls, drift/noise separation, and replication; meeting the numerical amplitude/phase screen alone would not pass G4.

At the illustrative coupling/linewidth ratio 3, zero link loss, and zero mismatch, cross-port response is about 0.314 of the isolated resonant response. The four measured-effect cases give only **0.050-0.275 dB absolute band contrast** and **3.52-7.09 degrees** of phase change. Their modeled complex changes are 7.0-19.8 times the displacement induced by the observed between-run frequency changes on the same mount. This supports detectability of a small control effect, not the proposed high-contrast gateway.

Using the median fractional E3 baseline displacement as a separate handling stress makes that ratio only **0.058-0.099**. E3 used different hardware and handling: this is a sensitivity scenario, not an estimated new-cassette drift distribution or a statistical noise model.

![Measured-effect sensitivity](sensitivity.png)

### Stronger hypothetical gates

Another 576 cases sweep larger frequency shifts and added damping. **301** meet the amplitude/phase screen; **217** also retain a baseline cross-port response at least 10 dB above an **assumed** noise amplitude of 1% of the isolated peak. These counts are parameter-grid descriptions, not success probabilities or validation samples. The noise level is not measured for a cassette, and this screen is on the baseline signal, not a complete detector-error budget.

Among the tested zero-added-damping cases, a 0.3-linewidth shift never meets both screens; a one-linewidth shift does so in nine cases. Adding one intrinsic damping unit without detuning also fails the combined screen; adding ten units succeeds in sixteen cases. These identify conditional experimental targets, not known capabilities of any proposed switch or shunt.

Optimized reactive shunts, different mode structures, non-nearest-neighbor paths, engineered geometry, and powered control could behave differently. Their coupling, noise, stability and energy costs remain unmeasured.

## 3. Memory exists at the millisecond scale

The nine historically passing O3 ringdown windows have amplitude lifetimes **0.937-1.721 ms**, median **1.357 ms**. The three other windows and their historical failures remain in the saved evidence; the passing subset is not an independent population sample.

- At a 100 ms symbol interval, even the longest passing lifetime retains only **5.79e-26** of an unforced amplitude.
- At 0.5 ms, the range is **0.586-0.748**. Faster-clock temporal experiments are physically reasonable, but this does not demonstrate a useful history-decoding task.
- At intervals of 0.2, 1 and 5 lifetimes, free amplitude retention is **0.819, 0.368 and 0.00674**. Coherent replenishment may reinforce or cancel and requires supplied energy.
- Single-pole settling to half a 4-bit LSB requires about **3.25-5.96 ms** for these modes. A continuous-state protocol need not settle between updates, but must be evaluated as a stateful task with a matched baseline.

**Transient acoustic memory and permanent geometric weights are different claims.** These lifetimes constrain dynamic state; they do not by themselves disprove persistent structure-encoded weights.

## 4. A receiver null is not mechanical erasure

The post-hoc, phase-free reanalysis uses a 0.4 ms Hann demodulation window, raw Ch B stop location, unclipped captures, and a 0.3-1.5 ms post-stop RMS window. Qualification captures are excluded. It uses medians of per-capture envelope RMS, not the original coherent-mean statistic, so its driven-null depth need not equal the original diary's value.

| Target command | S2 / null captures retained | Driven null amplitude / S2 | Driven null | Post-stop amplitude / S2 |
| --- | ---: | ---: | ---: | ---: |
| 58510 Hz | 8 / 8 | 0.006440 | -43.82 dB | **0.4757** |
| 90615 Hz | 9 / 9 | 0.000960 | -60.35 dB | **0.2463** |

The returning signal is consistent with overlapping linear modes. These are receiver-amplitude ratios, not measurements of total stored mechanical energy. The 64 synthetic feedthrough cases also retain an electrical signal after the mechanical path is removed; independent electrical nulls remain essential.

## 5. Rank, layout and computation

At the fixed carrier, stronger coupling in the matched, lossless-link examples raises cross-port response but lowers the singular-value participation rank toward one. At coupling ratio 3 it is **1.225**, although the matrix remains algebraically full rank. This is a frequency-specific conditioning tradeoff, not a claim that the complete time-domain network loses all but one state. Frequency or temporal interrogation can expose other modes at additional measurement cost.

A pure alternating port-sign change produces the same singular spectrum exactly. That control does **not** test a real alternating geometry, which could change stiffness, damping and transduction. There are no replicated aligned/alternating cassette measurements here.

Three independently read ports provide at most three complex instantaneous observables at one frequency. Summing them into one scalar does not preserve all three without extra interrogation assumptions. The saved frozen-decoder dropout exercise is only a three-input linear reconstruction control, not a benchmark of fault-tolerant classification; removing a needed observable does not automatically reconstruct it.

A six-real-state electronic linear model agrees with an independently integrated oscillator ODE over 12 sequential, rotating-input intervals to **4.51e-9 relative state error**. This equality is expected by construction. It establishes the appropriate computational baseline, **not equal hardware energy**, and not a universal impossibility of an analog implementation advantage. No measured end-to-end energy, latency, task accuracy or hardware cost advantage is available.

## 6. Fixed model weights remain unvalidated

In the historical five-coordinate E3 stable subset, the bare-to-bare drift-vector norm is **418.33 Hz**. The three inter-position distances are **864.58, 1046.42 and 396.86 Hz**. Mean separation/drift is **1.839**, but the closest pair is only **0.949** of the observed drift displacement. Four of the five coordinates drift by approximately 1.00, 3.16, 5.65 and 1.25 of their own linewidths; the fifth has zero recorded shift at the measurement resolution.

This is evidence of perturbation-sensitive fingerprints, not repeatable compiled coefficients. There is one loading series, not independent manufacturing replicates or repeated observations of every position. No classification accuracy, weight-bit precision, drift probability or confidence interval is inferred from these distances. A two-drift-radius margin calculation is illustrative geometry, not an empirical bound on future drift.

![Historical evidence](evidence.png)

## 7. Scaling checks

Using the PR's **assumed**, not measured-MEMS, Q = 2300, single-pole 4-bit half-LSB settling takes **2537 carrier cycles**, about **254 times** the ten-cycle update assumption. At 1 GHz this is about 2.54 microseconds. This invalidates interpreting that ten-cycle scenario as independent settled evaluations; it is not a throughput limit on every continuous-state architecture.

The PR's 256 stacks of width 512 imply 67,108,864 arithmetic coefficients, or **33.55 MB** at four bits under the assumed dense mapping. Seven billion weights need about **104 times** that raw capacity. None of these counts establishes independently manufacturable weights, effective precision, bandwidth, routing or an inference rate.

## What would change the decision

1. Use a verified healthy, current-limited signal chain. Preserve existing controls and do not energize the suspect receiver board without inspection and qualification.
2. Measure a three-slide A/B/C complex transfer matrix with independent receivers, electrical references, dummy loads and a broken mechanical-path control. Obtain actual inter-slide coupling, link loss, mode mismatch and drift before assigning a layout advantage.
3. Measure B's boundary-control authority in that cassette. Compare defined terminations at fixed bands with acoustic-origin nulls. If the changes remain near the existing small effects, treat it as a tunable resonator/sensor rather than a demonstrated high-contrast airlock. Stronger-gate simulation successes are targets, not evidence that the hardware reaches them.
4. Only after coupling and control pass: test history at sub-millisecond clocks, frozen-enrollment physical dropout, a predeclared small complex transform across independent builds, and total task cost against a matched electronic dynamical baseline.

**No accelerator or model-cartridge claim follows from this session. The PR's staged falsification plan remains reasonable, and the most immediate missing measurement is the coupled cassette's actual transfer and gate authority.**

## Reproduction and validation

From the research repository, use a fresh output directory; the runner refuses to overwrite existing results:

```sh
OPENBLAS_NUM_THREADS=1 .venv/bin/python -m simulations.coupled_cassette \
  --output data/results/coupled_cassette/replay_20261211
.venv/bin/python -m pytest tests/test_coupled_cassette.py -q
```

**Validation:** 27 focused tests pass; clean editor diagnostics. Tests cover analytic decay, passivity and the energy identity, reciprocity, disconnected and dissipative-link controls, gate parameter validity, independent ODE comparison, historical exclusions, phase-free demodulation, and no-gate/orientation/dropout controls. Historical raw-score replay is exact for the checked metrics. No full repository test run, physical cassette, active feedback, switch-transient energy, calibrated new-cassette noise, or independently manufactured weights were tested.

Artifacts: [protocol.json](protocol.json), [summary.json](summary.json), [cases.json](cases.json), [model_snapshot.py](model_snapshot.py). The protocol contains source hashes, grids, units and exclusions. Raw captures remain in their original locations; all prior data and unrelated working-tree changes were preserved.