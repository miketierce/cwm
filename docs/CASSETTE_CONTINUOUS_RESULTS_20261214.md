# Running the clock through a four-level addition | R46-R51 | 2026-12-14

**Keep 73.73 kHz, rotating phase and whole periodic pulses as the offline arithmetic reference. Hold fabrication.** In the model the first two pulses are still present when the carry pulse arrives. The useful operation is their signed sum. The new timing result is that the selector can change **during the low parts of those same pulses**, without changing the drive. The tightest arithmetic clearance is only 2.019 mV, and the shared switch has one 126 MHz tick left. Neither is a measured hardware tolerance. A matched electrical filter had more margin, and a direct digital adder needs no waveform at all.

[Execution baseline](CASSETTE_EXECUTION_RESULTS_20261214.md) | [R46-R49 protocol](CASSETTE_CONTINUOUS_PROTOCOL.md) | [R50-R51 protocol](CASSETTE_COMMUTATION_PROTOCOL.md) | [Lab diary](lab_diary_20261214_continuous.md) | [Inventory](../data/results/coupled_cassette/continuous_20261214/inventory.json)

![All-history separation, switching budget, an actual simulated carry error and the cost of waiting](../data/results/coupled_cassette/continuous_20261214/continuous.png)

## What was computed

This is internal computation, not environmental inference. Each frame applies three signs: one bit of A, one of B and the **previous emitted carry** (external carry-in at bit zero). A four-cycle signed projection reads the field. With one calibrated contribution called $T$, ideal levels are $-3T,-T,T,3T$. Three comparisons at $-2T,0,2T$ encode the count of ones: its low bit is sum and its high bit is carry. The latch, control and comparisons are electronic. The matrix program uses fixed routing for both rows of $[[3,5],[7,2]]$, not weights fabricated in glass.

| Frozen setting | Primary | Stress |
| --- | ---: | ---: |
| Frequency, Hz | 73,727.33 | 105,087.57 |
| Ticks per cycle, 126 MHz | 1,709 | 1,199 |
| A / quiet / B / quiet / carry, cycles | 91 / 15 / 43 / 15 / 23 | 106 / 22 / 35 / 22 / 39 |
| Cycles per active frame | 187 | 224 |
| Nominal time to next carry slot, us | 2,224.41 | 1,760.44 |
| Calibrated $T$, mV | 267.465 | 238.036 |
| Later rises / grounded releases | 20 / 8 | 20 / 10 |
| Prior-frame slot differences supported per rise / release | 2 of 3 / 0 | 3 of 3 / 0 |

The [earlier calibration](../data/results/coupled_cassette/execution_20261214/four/timing.csv) is unchanged. Reconstruct pulses by differencing endpoints of archived October long-drive steps. Use each observed first echo where supported. Where unsupported, propagate a fitted pole from the corresponding stop boundary (mean late stop for a rise). Continue older terms geometrically at 1x and 1.5x modeled lifetime. This gives 56 primary and 60 stress response/tail cases, plus two matched single-pole electronic cases per band. These are **reuses of one device's records**, not independent devices, unseen sessions, measured short trains or measured arithmetic. The original plate, timing source and proposed cartridge were not operated. The [closeout](CLOSEOUT_202611.md) and [workload decision](WAVE_LOOKUP_DECISION_20261122.md) stand.

## R46-R47. Restart versus a running carrier

The restarted source weights the exceptional first high separately. Periodic selection uses whole cycles, rounded integer phases and no restart. Polarity selection instead inverts the positive branch in a hypothetical signed driver. Rotating the common phase and compensating the receiver preserves the ideal periodic phasors. Fixed clock phase and quarter-turn-per-frame rotation are separate controls.

**Hard arithmetic test:** all eight triples, all active turns, independent prior signs, +/-10% gain, +/-0.25 us phase-equivalent error, three quiet RMS of projected noise, a bound on the infinite tail after 64 terms, and +/-2% of $T$ comparator offset. Strictly positive distance to every wrong code required. Counts below are separated estimates, irrespective of switching. A failed sufficient bound alone is inconclusive.

| Clock model | Primary rise / 40 | Release / 16 | Worst mV | Stress rise / 40 | Release / 20 | Worst mV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Restart | 11 | 13 | -56.797 | 0 | 0 | -155.646 |
| Periodic | 40 | 16 | +2.019 | 10 | 20 | -59.296 |
| Ideal inversion | 40 | 16 | +1.956 | 10 | 20 | -59.480 |
| Inversion, also +/-1% and +/-2 degrees on negative branch | 40 | 15 | -7.887 | 4 | 19 | -70.676 |

Without the comparator offset, primary restart separated 14/40 rises and 14/16 releases. The rotating periodic version separated all, at +40.952 and +7.369 mV worst respectively; fixed periodic separated only 9/40 and 14/16. Rotation changes how older echoes project. The tightest full-offset primary case is release 0, 1.5x tail, turn 0, triple 110. At the higher frequency even **zero** phase uncertainty left three rises unseparated on nominal periodic drive. Do not substitute a more complex signed driver for an unearned benefit.

The unshifted clock tables have zero common guard. Moving all carrier delays and the detector together by 128 ticks (primary) or 23 ticks (stress) gives 34 or 23 ticks of clearance. R47's `gated` column charges gate motion alone; restart has no running-source test. **Use R50 for combined source motion, gate motion and dead time.**

[All bounds](../data/results/coupled_cassette/continuous_20261214/margins/summary.csv) | [Carrier commands](../data/results/coupled_cassette/continuous_20261214/margins/carriers.csv)

## R48. Execute complete programs

The stochastic test uses uniform +/-10% gain, Gaussian phase-equivalent jitter and the archived quiet RMS, not a hard interval or a fixed adversarial comparator offset. Three new seeds per task, paired across arms, after 64 warmup frames. Each seed runs 512 random additions, 512 complement carry challenges or every one of 256 four-bit input pairs for the matrix. Require >=99% exact complete results, >=95% joint sum/carry in each populated byte triple and >=95% exact by carry-depth group with >=16 examples. Both matrix outputs must match. No software answer goes into the gate.

| 0.5 us RMS, plate-derived | Random add | Long carry | Matrix |
| --- | ---: | ---: | ---: |
| Primary restart | 168/168; 1 | 168/168; 3 | 168/168; 12 |
| Primary periodic | 168/168; 2 | 168/168; 0 | 168/168; 0 |
| Stress restart | 70/180; 1,649 | 56/180; 2,279 | 1/180; 4,194 |
| Stress periodic | 172/180; 351 | 167/180; 420 | 69/180; 764 |

Cells are passing cases; **wrong complete results**. Denominators are 86,016 bytes per byte task and 43,008 vectors at primary, 92,160 and 46,080 at stress. At 0.25 us RMS the centered periodic and ideal polarity arms made zero mistakes across all three tasks at both frequencies. This does **not** guarantee correctness: R51 finds legal failures on the stress band. Removing the early pulse, breaking the path except for a small direct copy, or disabling carry each passed 0/2,160 cases across both bands, paths, jitter scales and tasks. The primary electronic periodic control made no errors in 3,072 additions, 3,072 carry challenges and 1,536 vectors at 0.5 us RMS. The stress control made 4, 4 and 7 errors respectively. Counts across paths differ; do not compare error totals without denominators.

[Program comparisons](../data/results/coupled_cassette/continuous_20261214/programs/summary.csv) | [Per-case scores](../data/results/coupled_cassette/continuous_20261214/programs/cases.csv)

## R49. Invalid inputs and one retry

Inject a fault every sixteenth byte: one missing launch, a 90-degree reference error, or a 2,500 us decision that misses a dependent carry slot (bits 1-7; nominal local budget 200 us). No state reset. Retry the entire input once on a separate invalid tag, **not** on knowledge that the answer is wrong. The flag comes from the injection schedule; its detection in hardware is unproved. One fault-free reissue is assumed. The original drives and noise are paired by word across policies; inserted time can change field history and turn.

| Primary periodic, 0.5 us RMS | Blind wrong | One tagged retry, delivered wrong | Miss every fourth tag, delivered wrong |
| --- | ---: | ---: | ---: |
| Missing launch | 3,151 | 0 | 870 |
| Bad reference | 3,296 | 0 | 1,089 |
| Late carry | 3,486 | 0 | 713 |

Per fault, 5,376 injections in 86,016 operations. Every incomplete-tag policy fails validity, even where an invalid word happened to be correct. Full tags and retry passed 168/168 primary cases for each fault. At stress, 0.5 us RMS, the same policy passed only 156/180, with 530 errors per fault including 47 retried words, out of 92,160. An extra idle before retry gave 157/180 but 544 errors. At 0.25 us RMS full tags and retry had zero errors at both bands. An idle before a retry advances the running clock; R51 instead explicitly holds the phase index on idle.

[Recovery](../data/results/coupled_cassette/continuous_20261214/recovery/summary.csv) | [Charged operations](../data/results/coupled_cassette/continuous_20261214/recovery/costs.csv)

## R50. Use the low intervals

Leave every intended HIGH tick alone. Within a cycle, intersect LOW intervals across four turns and both signs. Share one envelope switching epoch between the carry and the following first slot because there is no gap at the frame boundary. The middle slot can use its own epoch inside the two gaps. Round each interval midpoint down. This changes when a multiplexer selects the train, not its phase, duration, or arithmetic calibration.

| Plate-derived clock | Outer interval and offset, ticks | Middle interval and offset, ticks | Min radius | Spare with 32 dead ticks | Largest even shared dead time |
| --- | --- | --- | ---: | ---: | ---: |
| Primary | [-34, 128] at +47 | [-220, 34] at -93 | 81 | **1** | 32 |
| Stress | [-144, 23] at -61 | [-23, 156] at +66 | 83 | **3** | 36 |

Round +/-0.25 us gate and source displacement **separately** out to 32 ticks each. A common break-before-make interval of 32 ticks consumes another 16 ticks on each side. The remaining 1 and 3 ticks are 7.94 and 23.81 ns. Both split schedules preserve every HIGH tick at all 192 per-train corners per setting. With the common epoch, worst losses were 46 and 57 ticks. At one tick beyond the controlling interval the negative control changes the train. Independent incoming/outgoing error requires more than 64 dead ticks for strictly positive interlock: **neither plate schedule can supply it**. With source motion increased to +/-0.5 us, the shared split version also fails, losing up to 30 and 28 ticks. No analog switch, harmonic response, or glitch-free physical handoff has been verified.

[Switch corners and controls](../data/results/coupled_cassette/continuous_20261214/switch/corners.csv)

## R51. Can a real carry sequence reach a bad level?

For each target bit after eight complete bytes from rest, maximize each direction of threshold error over legal byte histories, using carry as the two-state constraint. The initial carry is free only at a byte boundary. Choose allowed phase and gain extrema for each pulse. Replay chronologically with the actual decoded carry, even after the first wrong answer. The independent [trace check](../analysis/cassette_continuous_report.py) recomputed all 1,582 saved decisions by summing earlier pulses directly. This establishes reachable **model** errors, not measured ones. A search miss is not a certificate.

R51 pays one full silent frame after each active call in steady operation. The phase index advances per active call. If $d$ is the frozen complex decay over a frame, a first echo $h$ becomes $hd$, and the older-frame ratio becomes $d^2$. This is extrapolated decay, not erasure. Active stimuli and disturbances are paired between schedules.

| Hard phase and source bound | Band | Idle | Positive bounds | Cases with a replayed error | Worst mV | Combined with shared switch |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 0.25 us | Primary | 0 | 56/56 | 0 | +2.019 | 56/56 |
| 0.25 us | Primary | 1 | 56/56 | 0 | +56.710 | 56/56 |
| 0.25 us | Stress | 0 | 30/60 | 30 | -59.296 | 30/60, family fails |
| 0.25 us | Stress | 1 | 60/60 | 0 | +71.834 | 60/60 |
| 0.50 us | Primary | 0 | 54/56 | 2 | -20.252 | 0/56 |
| 0.50 us | Primary | 1 | 56/56 | 0 | +43.519 | 0/56 |
| 0.50 us | Stress | 0 | 4/60 | 42 | -107.930 | 0/60 |
| 0.50 us | Stress | 1 | 60/60 | 0 | +42.134 | 0/60 |

At stress, rise 4 with 1.5x tail, no idle, hard 0.25 us: at frame 36 the input 001 read $+0.121T$ instead of a negative level. It emitted code 2 rather than 1. At frame 37 the wrong carry entered the next operation; the expected 000 became 001 and emitted 1. At 0.50 us, 14 unseparated stress cases without a demonstrated wrong sequence remain inconclusive. None gets switch credit.

Independent fresh streams at 0.25 us RMS had zero periodic errors on either schedule. At **0.5 us RMS**, primary no-idle had two wrong vectors and no byte errors; idle had none. Stress errors for random addition, long carry and matrix changed from **518 / 451 / 777** to **135 / 26 / 163** at the same denominators as R48. Stress matrix pass counts rose from 61/180 to 157/180, still a failure. Hard intervals and Gaussian draws answer different questions. The RMS tests assume whole pulses; they cannot pass a failing switch.

[Bounds](../data/results/coupled_cassette/continuous_20261214/gap/bounds.csv) | [Adverse histories](../data/results/coupled_cassette/continuous_20261214/gap/witnesses.csv) | [Paired programs](../data/results/coupled_cassette/continuous_20261214/gap/summary.csv)

## Costs and decision

- A primary byte costs 8 frames, 24 launches, 8 phase-referenced four-cycle projections, 24 threshold decisions, 8 sum and carry latches, and 20.291 ms. Reissuing one byte in 16 requires retaining 17 input bits and costs 21.559 ms on average (+6.25%); one extra frame before each retry costs 21.718 ms. Invalid signals and the retry controller must exist separately. A regular idle after every call costs 40.582 ms per byte or 121.746 ms per matrix vector instead of 60.873 ms. An isolated run of $N$ active calls with no final idle takes $2N-1$ frames. No overlap or parallel speedup is assumed.
- A bank of 12 continuously running periodic trains has 23.556 ms of summed HIGH time per primary byte versus 1.687 ms on the selected output. With regular idle these become 47.112 and 1.687 ms. Summed generator activity can exceed wall-clock time. A stopped restart train is not charged during silence. These are **not** energy measurements.
- [Counter check](../data/results/coupled_cassette/continuous_20261214/counter.csv): the opposite sign selects the same slot two turns later. All 24 selections at each band and path match tick for tick with 12 eleven-bit delays and three eight-bit widths, **156 bits per table** in a common format. An 11-bit modulo counter plus preloaded edge comparisons would clock 2,556,664 ticks per primary byte and select 24 trains, yielding 2,512 output transitions versus 35,904 across the bank. It still needs period, phase, slot length, gap and enable control, a timely carry latch, clock distribution and a driver. This is a digital alternative, not demonstrated firmware or a measured power saving.
- Charge calibration of three complex contributions, the receive phase and scale, and threshold references. A phase-locked analog projection still needs integration, reset and three decisions per gate. Digitizing that projection instead needs at least eight scalar conversions per byte plus classification; digitizing the raw carrier needs a sampling budget not supplied here. Switch behavior, settling, driver current, jitter, calibration retention, fault indication and total energy remain unmeasured.
- The periodic filter's no-idle hard 0.25 us minima were **+87.994 and +84.933 mV**, with 12 and 9 split-switch ticks to spare respectively. It is a normalized theoretical control, not an implemented circuit. Direct digital addition starts with the same bits and needs eight binary full-adder steps and no analog conversion. Nothing here justifies a material-specific advantage, nonvolatile storage, a MEMS design freeze or a board order.

The useful failure was the overlap: retain the earlier **operand** within a gate, steer the selector through known low intervals, and explicitly charge anything done to suppress older operations. Keep the two-slot fallback and the stress-band failure traces. A stronger claim would require a workload whose inputs or persistent state actually benefit from the physical sum, independent timing and validity evidence, and a complete comparison against the simpler electrical options. No hardware is authorized by these results.

## Reproduction

From the research root with the prior snapshots and the original hash-checked local captures. Destinations must be fresh. The inventory covers 14 CSVs, five stage manifests and the chart. The [new synthetic tests](../tests/test_cassette_continuous.py) do not need the private recordings. All 179 related tests passed.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=$(mktemp -d)
py=.venv/bin/python
"$py" -m analysis.cassette_continuous_study --output "$base/margins"
"$py" -m analysis.cassette_running_programs --output "$base/programs"
"$py" -m analysis.cassette_running_recovery --output "$base/recovery"
"$py" -m analysis.cassette_commutation --output "$base/switch"
"$py" -m analysis.cassette_running_gap --output "$base/gap"
"$py" -m analysis.cassette_continuous_report --base "$base"
"$py" -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```