# Wire, glass and the revolving door | 2026-12-12

**Decision: keep the wire as a reference, keep the glass as the system being observed, and hold fabrication.** In the three-site model, a calibrated reference can distinguish a physical shift from a change in the drive. The historically sized load change at B is too small to regulate the wave level on its own in these tests. Reducing the drive works for a stable source. Using the wire to correct the next command helps only when the disturbance persists long enough.

![Filling to a reference level and backing off, sensing a hidden shift, and the cost of stale corrections](../data/results/coupled_cassette/relational_20261212/wire_and_glass.png)

The [racetrack and lava lamp](lab_diary_20261211_coupled_cassette.md#L9) describe two simultaneous paths, not competing implementations. The [revolving door](lab_diary_20261211_coupled_cassette.md#L15) is an independent actuator at B. The [previous electronic tie](CASSETTE_PREFLIGHT_RESULTS_20261212.md) checked whether the same linear equations reproduce the same known input history. This study instead asks what the pair reveals when the physical condition is **not in the commands**, and whether the boundary can change it.

## Revolving door: fill and back off (R8)

**Simulated, no physical saturation assumed.** A is the drive, B switches between two loads, C is the local receiver. The wave analogue of humidity is squared envelope magnitude, not the instantaneous oscillating voltage. The 100% reference is the higher steady C response of the two B settings at unit drive, not a hard ceiling. The distributed proxy is the sum of squared envelopes at A, B and C relative to its value at that same operating point. It is available to the scorer, not to the controller, and is not calibrated energy. Levels can exceed 100%.

Fill for eight amplitude lifetimes, then request 75%, 50% or 25% for ten lifetimes. Require the level to stay within five percentage points of target for at least 90% of the final five lifetimes. Check C and the distributed proxy separately. All 864 historical-scale fill cases reached the initial band. Each policy has the same 48 anchor/geometry combinations, three targets, two disturbance conditions and three noise seeds. The seeds repeat some deterministic trajectories. Counts are grid coverage, not estimated success probabilities.

| After the fill | C held / 864 | Distributed held / 864 | Both / 864 |
| --- | ---: | ---: | ---: |
| Turn drive off | 0 | 0 | 0 |
| Leave drive full, switch only B | 0 | 0 | 0 |
| Set drive amplitude to square root of target | 528 | 492 | 492 |
| Drive backoff plus C feedback | 313 | 328 | 312 |
| Drive feedback plus B switching | 228 | 310 | 226 |
| Start empty with drive feedback, no fill | 263 | 282 | 263 |

**Example, not a measured trace:** At the 90.6 kHz anchor with coupling 3, matched sites and a stable source, the 50% request ended at 97.4% at C and 104.3% across the field with B alone. Backing off A to about 70.7% amplitude instead ended at 49.8% and 50.0%. Turning A off merely crossed the target on the way to zero. A quieter C need not mean less activity throughout the cassette.

- **B had little range.** The median lower-load steady C intensity was still 95.0% of full. Even a hypothetical one-linewidth actuator (median low 48.9%) held C in just 17/864 cases with this switching law and held both measures in none. Larger contrast by itself is not regulation.
- **No credit for adding B to drive feedback.** Paired local error worsened by a median 0.4% instead of falling by 20%. Median command effort increased from 12.66 to 12.74 normalized units. The controller switches B below/above a two-point deadband; the drive controller starts at the square-root command and integrates amplitude error with gain 0.10 per tick, capped at unit amplitude. Only the previous noisy C observation corrected for calibrated pickup is available. These results apply to these controllers, not all possible feedback laws.
- **Filling is a calibration option, not a demonstrated shortcut.** In the 539 drive-feedback cases where both starts settled, median paired settling-time difference after the request was zero. The full start cost eight additional lifetimes. Settling requires no later misses and at least a lifetime of remaining observations. The two starts did not succeed on identical subsets. Effort is the time integral of squared command amplitude, not system power.

### Post-hoc challenge: is it the door or the controller?

The follow-up did not change the primary thresholds. With a steady source, search 21 open-time fractions from 0 to 100% in steps of five points, at switching periods of one and four lifetimes and in an ideal fast-switching limit (average generator at equilibrium). Count a setting only once if **any** fraction holds the target. This deliberately favors the door. No historical-scale setting succeeded even locally: 0/144 geometry-target combinations at each period. The lowest historical fast-limit value was 83.7%. Even the hypothetical one-linewidth actuator held both levels for only 4/144 in the fast limit and none at the two finite periods. This does not rule out changing the actual mechanical links, another mode or an active actuator.

**What the wire can do:** with B fixed, use the preceding upstream measurement divided by its command to estimate source error, then compensate the next command. Compare identical initial fills and unit amplitude limits. The source steps through gains 0.85, 1.15, 0.90, 1.10, 1.00 and phases +12, -12, +6, -6, 0 degrees. The slow version changes every ten ticks; the fast version cycles every tick. The uncorrected slow baseline matched all 432 original disturbed cases. A tick here is 0.2 lifetimes.

| Both levels held after filling | No correction | Correct amplitude | Correct amplitude and phase |
| --- | ---: | ---: | ---: |
| Stable source, original backoff | 432/432 | Not tested | Not tested |
| Changes every 10 ticks | 60/432 | 180/432 | 200/432 |
| Changes every tick | 180/432 | 156/432 | 96/432 |

The one-tick estimate helps when still current and can hurt when stale. The different rates also change how much the mechanical system averages, so compare policies **within** rows. Slow complex correction used median effort 13.20 vs 13.00 without correction. Starting empty instead gave 204/432 with slow complex correction and 5.20 median effort. This is a candidate for slow disturbance rejection, not evidence for a necessary fill stage or lower total energy.

## What the archive says (R0)

**Retrospective measurement, not a cassette.** The two October 29 Plate D termination runs were about 18 minutes apart on one mount. Use the 21:55 run for calibration and 22:13 for testing, with complete open/grounded pairs per cycle. Each has 15 separate timing checks. Of 120 experimental down captures in each, 11/10 were outside the timing window and 7/10 lost their partner, leaving 51 training and 50 test pairs. All six windows retained at least six training and seven test pairs. The four windows accepted in the original analysis are a descriptive subset, not chosen for this test.

| Frozen nearest-centroid readout | Correct grounded / 50 | Correct open / 50 | Balanced accuracy |
| --- | ---: | ---: | ---: |
| Pre-stop wire | 22 | 16 | 38% |
| Two complex RX samples | 22 | 16 | 38% |
| Two RX magnitudes | 43 | 50 | 93% |
| RX relative to pre-stop wire | 50 | 50 | 100% |
| Late RX relative to early RX | 50 | 50 | 100% |
| Post-stop terminal, deliberately leaky | 50 | 50 | 100% |

The paired feature recovered a **known electrical switch command**. So did RX self-referencing, and magnitude alone was perfect in the four previously accepted windows. The wire-only result is below the 45-55% null band, not proof of independence. The post-stop terminal directly sees the load. It never enters the usable reference. All features share the stop marker; no classifier was given capture time, cycle or run ID. The pre-stop filter uses only pre-stop data. This archive lacks a matched disconnected control and independently perturbed cassette, so it cannot establish acoustic attribution, unique wire value or generalization to new mounts.

## Hidden-state simulations (R1-R7)

**R1/R4.** Inject a hidden frequency shift on the middle site, absent or present with the same commanded and delivered drive within each pair. It is not the known B switch command. Transfer the historical shift magnitude as a sensitivity scale only. Use independent train/test sequences and a later common frequency shift. Each setting has 256 training and 256 held-out pairs. The primary grid has 288 settings: four windows, four couplings, three mismatches, three intervals and two receiver noise levels. The disturbance varies between pairs but is common across a train.

| Primary question | Outcome |
| --- | --- |
| Is physical state detectable? | 131/288 met the 75% accuracy threshold, +10 points over wire and both null checks. |
| Does the wire add value? | 90/288 additionally beat the strongest receiver-only and shuffled controls by at least 5 points. Stable source: 0/288. |
| Could a missing perturbation pass? | 0/1,152 zero-shift controls passed. This is not a measured false-positive rate. |
| Can a matched model reproduce the response? | With the state supplied, independent scalar modal filters matched the fixed-role response to within 4e-15 normalized amplitude. The state-blind model was at 50% median accuracy. |

Primary medians: paired 72.7%, wire 50.6%, raw RX 54.7%, shuffled 54.4%, disconnected 50.0%. Median within-setting improvement over the best of three RX-only controls was **5.4 percentage points**. The historical shift is not guaranteed for a single-PZT slide. A half-sized shift passed the state test in 103/288; a full-linewidth positive control passed 197/288. These are not manufacturing odds.

**R2/R3.** The time sequence mattered more than repeatedly injecting energy. Nine kicks and a single kick used identical sums of squared commands. The last column compares paired outcomes per setting; it is not the difference of column medians.

| Probe interval | First reading | Single kick, nine readings | Repeated, nine readings | Median paired gain from repetition |
| --- | ---: | ---: | ---: | ---: |
| 0.2 lifetime | 52.2% | 97.1% | 99.3% | +0.6 pp |
| 1 lifetime | 59.1% | 81.4% | 82.8% | 0 pp |
| 5 lifetimes | 51.3% | 51.7% | 51.9% | 0 pp |

The fastest interval is about 212-282 microseconds across the four anchors. The [archived release delay](lab_diary_20261029.md#L364) was about 140-330 microseconds, comparable to that interval. This simulation assumes ideal role changes and does not establish that the old controller or a proposed board can execute them.

**R5/R6.** Rotating drive/load/sense through A/B/C raised the count clearing the state screen from 131 to 177, but the median paired gain was just 0.2 pp, below the 5 pp threshold. A causal rule rotated after a residual below three noise units and otherwise stayed. It gained 0 pp median over the best of fixed, rotating and another trial's replay. Actions alone reached 75% accuracy in 114/288 settings: the controller can encode prior evidence in its choices. Do not count this twice.

**R7.** Two initial states differing by one normalized unit at B had identical C readings at time zero. Later samples resolved them above three times the two-reading noise in 184/288 settings under either schedule. Rotation exposed three usable complex directions in 173/288 vs 116/288 fixed. At five lifetimes neither retained all three. These are finite observation maps with ideal phase access, not independent memory capacity.

## Model and limits

Let $s=t/\tau$ and $z$ be the three complex carrier envelopes. Starting from the existing normalized stiffness $K$ and damping $D$, the first-order narrowband generator is $M=Q[-D+i(K-I)]$. Between actions, $dz/ds=Mz+e_A u$. An extra frequency shift of $d$ linewidths adds $2id$ to a site's diagonal. The historical B load adds $1-1/r+2id$ where $r$ is the open/grounded lifetime ratio. The weak-shift approximation uses the October 73.74, 90.59, 105.09 and 116.40 kHz modes separately. All tested free maps contract. Switching retains the field, with no modeled switch work or transient. Saturation, nonlinear mixing, leakage drift, actual energy efficiency and security are **not** established.

Coupling / linewidth spans 0.3, 1, 3 and 10; mismatch spans +/-0, 1 and 3 linewidths. Link loss is 0.3 of intrinsic damping. The wire sees the delivered source plus complex RMS noise 0.002. RX includes a fixed calibrated electrical pickup of 0.02 at 0.7 rad and complex RMS noise 0.001 or 0.01 (0.001 for regulation). R1-R7 source disturbances use gain 0.8-1.2 and phase +/-30 degrees. The disconnected control retains pickup. The reference estimate uses commanded pulses and measured wire samples through the current tick only. The paired feature is normalized RX minus calibrated pickup and nominal trajectory. RX controls include raw, nominal-command residual and phase relative to a training-selected RX sample. A regularized linear discriminant uses real, imaginary and magnitude features; calibration is frozen in the second simulated session. The strongest RX control per case is a conservative comparison, not a deployed classifier. The results do not exhaust receiver designs.

**Next decision:** keep the prior fabrication hold. The most informative next data would be repeated simultaneous upstream reference and independent receiver captures with independently varied source and mechanical load, measured switching latency, and matched electrical-only controls. Test whether the paired advantage survives a genuinely later mount and a less ideal reference. A controller that only changes a receiver null does not demonstrate control over the distributed field.

## Reproduction

See the [frozen protocol](CASSETTE_RELATIONAL_PROTOCOL.md), [input hashes](../data/results/coupled_cassette/relational_20261212/manifest.json), [main summary](../data/results/coupled_cassette/relational_20261212/summary.json) and [post-hoc summary](../data/results/coupled_cassette/door_20261212/summary.json). The historical replay requires the original local raw archives. Use fresh destinations; the run commands refuse to overwrite an existing directory.

```sh
.venv/bin/python -m pytest tests/test_cassette_relational.py tests/test_cassette_preflight.py tests/test_coupled_cassette.py -q
.venv/bin/python -m analysis.cassette_relational_study --output /tmp/cwm-relational
.venv/bin/python -m analysis.cassette_door --output /tmp/cwm-door
.venv/bin/python -m analysis.cassette_relational_plot --study /tmp/cwm-relational --challenge /tmp/cwm-door
```

Case tables: [archive predictions](../data/results/coupled_cassette/relational_20261212/archive.csv), [sensing](../data/results/coupled_cassette/relational_20261212/probes.csv), [schedules](../data/results/coupled_cassette/relational_20261212/schedules.csv), [evolution](../data/results/coupled_cassette/relational_20261212/evolution.csv), [observability](../data/results/coupled_cassette/relational_20261212/visibility.csv), [regulation](../data/results/coupled_cassette/relational_20261212/regulation.csv), [illustrated traces](../data/results/coupled_cassette/relational_20261212/traces.csv), [duty scan](../data/results/coupled_cassette/door_20261212/duty.csv), [wire correction](../data/results/coupled_cassette/door_20261212/source.csv).