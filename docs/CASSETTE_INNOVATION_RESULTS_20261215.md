# R274-R288 | Can the excitation come before the input?

2026-12-15. After [R253-R273](CASSETTE_FRAME_RESULTS_20261215.md), local `342b4c6`. [Diary](lab_diary_20261215_innovation.md) | [Numerical inventory](../data/results/coupled_cassette/innovation_20261215/inventory.json) | [Runner](../analysis/cassette_innovation_study.py)

**Yes in a scheduled simulation.** Drive an empty plate for one 3 kHz cycle (0.333 ms). Turn the source off. Let an unknown mass attach roughly 4.4-4.7 ms later, or let nothing happen. One pickup, sampled from 5 to 9 ms, distinguished no change from four possible locations in **480/480 decisions on 96 new simulated assemblies**. No previous query trace was needed by this reader. The plate was still moving: no new drive does not mean no mechanical excitation at the contact.

**The reason to consider this is source-off sensing, not a demonstrated energy saving.** The same single cycle applied after attachment also scored 480/480. With stronger independent changes to the modes, the earlier pulse produced two false alarms in 48 unchanged trials; the later pulse produced none. Prefer the later pulse when allowed. Explore pre-excitation where the source has to be quiet during the observation and there is time to prepare the field.

![Timing of the pulse, errors during startup, simulated site differences and equal-sample comparisons](../data/results/coupled_cassette/innovation_20261215/innovation.png)

All results are **conditional simulations**, not a laboratory demonstration, an energy measurement, a general contact sensor, persistent storage or an LLM inference result. The [historical plate](CLOSEOUT_202611.md) was a moderately damped linear filter. No powered hardware, acquisition, training or network work here.

## R274-R275 | Change the equations while the plate is moving

[Attachment protocol](CASSETTE_INNOVATION_PROTOCOL.md) | [History protocol](CASSETTE_INNOVATION_HISTORY_PROTOCOL.md) | [Dynamics](../simulations/cassette_innovation.py) | [Momentum](../data/results/coupled_cassette/innovation_20261215/impact.csv) | [Continuity](../data/results/coupled_cassette/innovation_20261215/consistency.csv)

The earlier burst-train experiment assumed the same load had always been present. Here the entire prior history is **empty**. Each trial has at most one addition, not a sequence of replacements. The disturbance is not supplied to the receiver. The primary resource is post-event source-on time for a five-label answer at a fixed observation deadline. Prior drive, calibration, observation and computation remain separate costs.

Keep the R273 simply supported 42 x 90 x 0.1 mm silica model. A 3 mm square central drive, one nominal 1.5 mm square pickup at (12,12) mm and four candidate sites, (14,30) mm and its x, y and xy reflections. Labels in that order are 0,1,2,3; unchanged is 4. Nominal 12 x 28 modes. Modal mass 207.9 mg. Time in the equations is carrier phase. With unloaded modal inertia I, contact shape vector $p$, incoming velocity $u$ and attached mass fraction $\mu$, displacement is continuous but the velocities generally are not:

$$(I+\mu pp^T)v^+=v^-+\mu p u,\qquad v^+=v^- -\frac{\mu p(p^Tv^- -u)}{1+\mu p^Tp}.$$

The lost normalized kinetic energy is $\mu(p^Tv^- -u)^2/[2(1+\mu p^Tp)]$. The primary arrival is stationary in the normal direction, not a pre-existing mass. The comoving control has $u=p^Tv^-$ and zero jump. Both see the new inertia afterwards. No additional impact pulse, gravity, compliance, release or feedback from the pickup. A finite square contact uses the square of its **average** velocity, a single lumped coordinate, not a bonded film.

Propagate the empty history to the event. Reflect each site's state into the common loaded basis, impose the velocity jump and propagate the free and driven responses separately. Continue the fourth-order 12 kHz Butterworth receiver's free state as well. At 336 modes the maximum unchanged-record discrepancy against R273 was 2.50e-11; resetting just the receiver created a spurious signal as large as 8.45 normalized units. At the ninth launch the reset error was 4.714 versus 0.0733 for the difference between impact laws at the reference mass. Independent loaded inertia solves and a separate piecewise plate-plus-filter ODE check the transition, a delayed probe and an early attachment at the smaller cutoff.

## R276-R280 | First detect, then locate

[Service](CASSETTE_INNOVATION_SERVICE_PROTOCOL.md) | [Temporal nulls](CASSETTE_INNOVATION_NULL_PROTOCOL.md) | [Cone](CASSETTE_INNOVATION_CONE_PROTOCOL.md) | [Split decision](CASSETTE_INNOVATION_SPLIT_PROTOCOL.md) | [Noise test](CASSETTE_INNOVATION_MARGIN_PROTOCOL.md)

Initial experiment: 4 ms empty bursts every 5 ms. A mass may arrive just before the next scheduled burst. Compare not sending that burst with sending it normally. The primary event is launch nine after eight paid empty bursts. The 16 histories below are launches 2 through 16 and the periodic limit, each evaluated independently. No claim that an unchanged-load train has been continuously tracked.

At each history use 18 drift conditions: -50/0/50 ppm uniform frequency change, Q 270/300/330, and zero or 0.0001 imaginary fractional receive change, with installed gain 1.005 and drive center shifted by (10,-10) um. Each has an unchanged case plus four sites at seven mass fractions of one modal mass. Only 0.001, 0.01 and 0.05 go in the nominal templates; also score 0.002, 0.005, 0.02 and 0.035. Thus 522 decisions per onset, 8,352 over all histories, including 288 unchanged. No masses or labels are provided to the decision path.

* **Current** uses only the present nine complex readings. **Difference** subtracts the preceding nine and appends a weak previous reference (1/32 scale) so that a quiet difference is still observable. Directly predicting the next empty waveform from the previous amplitude scored 398/522 at launch nine versus 430/522 by subtraction. Neither by itself rejected drift.
* **Drift null:** model how the empty response moves when Q changes by +/-3 or the frequencies shift by +/-5 ppm. Project away those two complex derivative directions. `dark2` operates on the current record. `difference2` applies the null after differencing, using the actual previous record, not a simultaneous empty twin. A third direction from the velocity term and a previous-record least-squares predictor are controls. The projections and reference templates are schedule-specific. The null is calculated electronically; it is not performed for free in glass.
* **Presence:** determine whether the record is closer to the empty template than to every loaded one, using normalized complex inner products. **Location:** project the record and the loaded templates perpendicular to the empty direction and compare the residual directions. No assumption that the template that detected a change is the best location estimate. The labels are used for auditing margins, never for choosing a prediction.

| Silent reader | Correct / 8,352 | Clear margin | False alarms | Missed loads | Wrong sites |
|---|---:|---:|---:|---:|---:|
| Current | 6,806 | 6,801 | 152 | 258 | 1,136 |
| Difference | 6,979 | 6,965 | 150 | 182 | 1,041 |
| Difference + drift null | 7,938 | 7,938 | 0 | 0 | 414 |
| Cone + residual direction | 8,330 | 8,324 | 22 | 0 | 0 |
| Split, five templates | 8,352 | 8,350 | 0 | 0 | 0 |

[Raw decisions](../data/results/coupled_cassette/innovation_20261215/service.csv) | [Null comparisons](../data/results/coupled_cassette/innovation_20261215/null.csv) | [Cone results](../data/results/coupled_cassette/innovation_20261215/cone.csv) | [Split results](../data/results/coupled_cassette/innovation_20261215/split.csv)

The recurring 36 mistakes at many launches were swaps between sites at one intermediate mass, not missed changes. Of the 414 errors, 408 were at fraction 0.005 and six at 0.002. A half-angle cone with the residual location rule removed the swaps but falsely reported 22 empty cases. Keeping the original binary comparison while using residual direction for location fixed all clean decisions in this **retrospective** grid. The five-template version needs only the empty and four lightest nominal responses. At launch nine all 522 passed the margin and the minimum was 0.001079. The full difference map uses 2,304 bytes and five projected templates use 640, plus 144 bytes of previous complex readings, at complex128. Precomputing the four residual templates would add 512 bytes. The empty calibration and its nominal derivatives also have to be obtained.

**Noise accounting.** At 48 ksample/s the real input record contains 144 samples in three 1 ms windows, demodulated one cycle at a time. Each 16-sample map has norm $\sqrt{2/16}$. Allow real L2 error $10^{-4}\sqrt{24}$ per record in normalized displacement units. Charge $\sqrt{3}$ for demodulation, another $\sqrt{2}$ for two independent records and the full calibration/projection norm. For two normalized complex template rays, use the signed distance to their equal-score boundary as in [R260](CASSETTE_FRAME_MARGIN_PROTOCOL.md). For a union use the best correct ray against all wrong alternatives as a sufficient witness. Both stages must clear the bound, not just the winning label. This is conditional on a given model and calibration, not a statistical interval.

**Two clean successes were genuinely fragile.** At launch 14, Q 270, -50 ppm, mass 0.001, site 1, the smallest signed bound was 2.924e-5. Real disturbances along the rival-score gradient switched 1 to 2 at about 54.9% and 29.5% of the input allowance for the two gain cases. At 75% both flips reproduced independently. These are explicit examples, not minimum possible perturbations or typical noise. [Boundary records](../data/results/coupled_cassette/innovation_20261215/margin.csv) | [Real perturbations and maps](../data/results/coupled_cassette/innovation_20261215/counterexamples.npz)

## R281-R282 | Transfer and contact mechanics

Freeze the reader before 64 new simulated installations with continuously varied masses, locations, gains, Q and drift. Each retained the true empty prior, using a separate nominal-condition installation calibration. The stationary passive five-template reader passed all 320 ninth-onset decisions. Across the 16 histories it got **5,119/5,120**: fixture 32 at onset seven, fraction 0.0482833, site 0 mistaken for 3. The comoving counterpart got 5,112/5,120. Neither missed a load or invented a change. The equivalent joint `difference2` had 232 wrong locations under stationary arrival. With another full burst, current-only `dark2` plus all templates passed all 5,120 for each law. These are repeated tests of the same assemblies. [Protocol](CASSETTE_INNOVATION_CHALLENGE_PROTOCOL.md) | [Fixtures](../data/results/coupled_cassette/innovation_20261215/fixtures.csv) | [Decisions](../data/results/coupled_cassette/innovation_20261215/challenge.csv) | [Ninth-launch samples](../data/results/coupled_cassette/innovation_20261215/ninth.npz)

Varying the mathematical cutoff matters. With point inertia 0.01, the ratio of local velocity just after versus before attachment is 0.816 at 84 modes, 0.539 at 336 and 0.346 at 756. A 3 mm averaged footprint changes these to 0.833, 0.641 and 0.558. The original point templates still passed 4,176/4,176 stationary decisions over the nine nominal combinations and 4,172/4,176 comoving ones. This is **not** convergence of the impact law. The retained modes run to orders (6,14), (12,28), (18,42); real contacts and supports need not implement these constraints. [Protocol](CASSETTE_INNOVATION_CONTACT_PROTOCOL.md) | [Sensitivity](../data/results/coupled_cassette/innovation_20261215/contact.csv)

## R283-R285 | Spend a cycle earlier

[Probe protocol](CASSETTE_INNOVATION_PULSE_PROTOCOL.md) | [Budget protocol](CASSETTE_INNOVATION_BUDGET_PROTOCOL.md) | [Arrival protocol](CASSETTE_INNOVATION_TIMING_PROTOCOL.md) | [Pulses](../data/results/coupled_cassette/innovation_20261215/pulse.csv) | [Cycle ledger](../data/results/coupled_cassette/innovation_20261215/budget.csv)

The primary delayed single cycle in the unused gap at 2.5 ms **hurt** the passive five-template result, clearing 8,259 instead of 8,350 stationary decisions. A secondary probe right at the event, with `dark2` and all 13 templates, cleared all 8,352 for both laws. It used the same 0.333 ms drive time as the late probe. A pulse at the right time is a different question to the plate.

Then shorten the **earlier** bursts instead. Here the reader uses only the current nine values with the two-direction null and split decision. No new drive after attachment.

| Earlier cycles per burst | Clear stationary / 8,352 | Clear comoving / 8,352 | Worst stationary radius | Worst comoving radius |
|---:|---:|---:|---:|---:|
| 12 | 8,284 | 8,304 | -0.005214 | -0.004179 |
| 3 | 8,352 | 8,352 | 0.001641 | 0.001063 |
| 1 | 8,352 | 8,352 | 0.000237 | 0.000139 |

One cycle at nominal launch two means one previous excitation, no earlier receiver record used for classification. At launch nine even short conditioning costs eight earlier cycles. The 12-cycle version used 96 cycles before that event. For a unit cosine the squared-force integral per cycle is 1/6 ms. This is not electrical energy or delivered work. One cold cycle after contact also passed all 522 fixed cases, including the ordinary current reader. A plate starting at rest without any excitation or impact gives no such signal.

For the single earlier cycle start at 0 ms and stop at 0.333 ms. Contact arrives at or shortly before 5 ms. Keep the sample clock and the zero-lead templates fixed. Sample 5-6, 6.25-7.25 and 8-9 ms, without querying or observing the earlier drive. In the [timing sweep](../data/results/coupled_cassette/innovation_20261215/timing.csv), `dark2` passed all 522 cases for each impact law at leads 0, 1, 10, 25, 50, 100 and 250 us. At 500 us the stationary case lost 36 locations; at 1,000 us 18 loads were missed and 144 sites were wrong. These are discrete stresses, not a proven timing interval. The arrival time was never supplied to the decoder.

## R286-R287 | Same source cost, different duty

[Independent window protocol](CASSETTE_INNOVATION_WINDOW_PROTOCOL.md) | [Prefix protocol](CASSETTE_INNOVATION_PREFIX_PROTOCOL.md) | [Arrivals](../data/results/coupled_cassette/innovation_20261215/arrivals.csv) | [Window scores](../data/results/coupled_cassette/innovation_20261215/window.csv) | [Synthetic samples](../data/results/coupled_cassette/innovation_20261215/one_cycle.npz) | [Prefixes](../data/results/coupled_cassette/innovation_20261215/prefix.csv)

96 new assemblies, five labels per assembly, point origin errors up to 100 um per axis, pickup errors up to 50 um, drive errors up to 20 um. Independent draws for fraction in [0.001,0.05] (log scale), Q in [270,330], common frequency drift up to 50 ppm, gain errors, square contact side 0-3 mm, lead 0-250 us and incoming velocity fraction 0-1. Actual leads 1.17-248.29 us. Use the same fixture, load and noise budget for the pulse **after** attachment on an otherwise resting plate. At rest the corresponding velocity fraction has no effect. The one-microsecond delayed receiver leaves both the templates and the calibration unchanged. This is paired sensitivity, not a second independent sample.

| Drive timing | Clock delay us | Ordinary correct / 480 | Null + split correct / 480 | Clear / 480 | Minimum radius |
|---|---:|---:|---:|---:|---:|
| before | 0 | 475 | 480 | 480 | 0.009352 |
| before | 1 | 472 | 480 | 480 | 0.007011 |
| after | 0 | 480 | 480 | 480 | 0.008596 |
| after | 1 | 479 | 480 | 480 | 0.001116 |

For each timing, the empty record on that installation maps to the nominal one using the strongest nominal coordinate as anchor. One calibration recording per design, not a new empty measurement at runtime. Use 13 nominal rays (one empty plus three mass values per site). Rejecting two sensitivity directions leaves seven complex coordinates. Store 1,456 bytes of template values plus 1,008 for the combined linear map, optionally 1,344 for 12 precomputed residual rays, in complex128. This is 2,464 bytes without the optional cache, 3,808 with it. Also count 144 real samples, demodulation, a 7 x 9 map and both decision stages. No live previous record or access to the actual mass or site. This is a digital receiver using a physically evolving input, not an assertion of passive digital arithmetic.

The retrospective eight-cycle cutoff was 3.667 ms after the gate (128 samples). At 1 us late, 480 predrive cases cleared versus 459 after-drive (461 correct). At nine both passed. On time a simpler direct after-drive classifier already cleared the grid at four readings, 1.583 ms after the gate. The before-drive split **without** the drift null also passed at nine on the R286 panel, but its late worst radius was 0.001426 versus 0.007011. Without the installation correction only 450 predrive cases cleared on time, 444 late. Do not treat the favorable eight-cycle result as a general latency win. The absolute completion time from predrive is 9 ms, and the input-to-answer delay can exceed 4 ms by the lead time. Waiting and scheduling must be useful to the application.

## R288 | Failure under differential drift

[Protocol](CASSETTE_INNOVATION_DRIFT_PROTOCOL.md) | [Independent fixtures](../data/results/coupled_cassette/innovation_20261215/installations.csv) | [Drift scores](../data/results/coupled_cassette/innovation_20261215/drift.csv) | [Synthetic calibration and trials](../data/results/coupled_cassette/innovation_20261215/modal_drift.npz)

48 further simulated fixtures, now moving the frequencies and decay rates of the 336 modes independently after the common drift. The empty calibration was made **before** those changes. Nine readings; each cell counts certified decisions out of 240, including 48 unchanged. The finite-conversion test rounded both the installation trace and the query over [-16,16) model units. There was no clipping. These are not independent draws at each converter setting or a real ADC specification.

| Relative frequency ppm | Relative Q change | Drive timing | Float | 12 bit | 14 bit | 16 bit |
|---:|---:|---|---:|---:|---:|---:|
| 0 | 0% | before | 240 | 240 | 240 | 240 |
| 0 | 0% | after | 240 | 240 | 240 | 240 |
| 5 | 1% | before | 240 | 240 | 240 | 240 |
| 5 | 1% | after | 240 | 240 | 240 | 240 |
| 25 | 5% | before | 238 | 238 | 238 | 238 |
| 25 | 5% | after | 240 | 240 | 240 | 240 |

The two strong-drift failures were false reports on empty fixtures 12 and 47 (sites 0 and 1 respectively in floating point). That is **2 of 48 unchanged trials**, not 2 of 240 empty trials. All 192 actual contacts were localized correctly there. The extra quantization levels did not fix the false reports. The shared-drift null cannot be assumed to reject independent modal changes. Real plates may additionally change mode shapes, material couplings or filter responses; the simulation kept those fixed.

**Next question:** can a short observation *before* possible arrival detect a stale empty calibration without another drive? Compare a pre-event veto, a direct after-contact cycle and a matched two-site spatial null. Charge receiver time, skipped events, reference updates and every post-event pulse. Freeze the rule before new fixture draws. A practical case needs a reason not to drive during the read window, and comparison with ordinary contact sensing. There is no measured module advantage yet.

## Reproduction

[Tests](../tests/test_cassette_innovation.py) | [Receiver](../analysis/cassette_innovation_null.py) | [Split decision](../analysis/cassette_innovation_cone.py) | [One-cycle simulation](../analysis/cassette_innovation_window.py). Run from the repository root with frozen earlier inputs and a fresh output directory. Python 3.9.6, NumPy 2.0.2, SciPy 1.13.1, matplotlib 3.9.4 and zlib 1.2.12. Seeds 20261236, 20261237 and 20261238. No hardware collection or model inference benchmark is required.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
.venv/bin/python -m analysis.cassette_innovation_study --output /tmp/cwm-innovation-study
```

883 offline tests passed. Two builds reproduced all 24 files byte for byte: 173 input hashes, 23 output hashes and 18,678 CSV rows. Independent checks included an explicit inertia solve, piecewise ODE, shifted releases, FFT re-decoding of 7,680 window and 11,520 conversion/stress labels, both interior noise flips, eight- and nine-cycle perturbation margins and 774 source bills. For `one_cycle.npz` the first axis is fixture, second is clock delay, third is stationary/comoving/after, fourth is empty then four sites, final axis is 144 signed samples. Mix the two before-contact endpoints with the archived fraction. `modal_drift.npz` stores fixture, drift level, before/after, state, sample; use the archived tick indices and zero-lead templates from the one-cycle archive. All four sample archives are synthetic.