# Wire clock, packet delivery and interference | 2026-12-13

**Decision: retain the passive comparison as a sensing hypothesis. Do not design a motherboard around a mechanical revolving door yet.** Opening both links could improve a reading at a fixed deadline, but the improvement was sensitive to switch timing. No tested schedule reliably concentrated a pulse at just the requested tick. A simpler, permanently coupled model sometimes let a receiver tell whether two successive packets agreed from one intensity estimate. Recording and comparing the two sign estimates remained a strong control.

![Fixed-deadline delivery, jitter, an example intensity decision and finite-burst noise sensitivity](../data/results/coupled_cassette/deadline_20261213/deadline.png)

A and B are the [original experiment](CASSETTE_DEADLINE_PROTOCOL.md). C and D are **post-selection** checks. C is one 73.74 kHz example with reduced noise, not a measured histogram. In A the dashed line represents an electrical record available at the deadline, not a wave still present in glass. In B the gate-jitter and locked counts necessarily coincide for the static path.

## What the clock knows

The wire supplies a timing and carrier reference. Each launch has an unknown phase sign, +1 or -1, applied **after** the reference tap. The question is whether the current sign matches the last one. If the signs are simply two known commands, compare those commands directly. Such a task does not need the glass.

The [previous two-chamber model](CASSETTE_EXCHANGE_RESULTS_20261212.md) provides three passive complex envelopes: left, boundary, right. The [October observations](lab_diary_20261029.md#L430) supply four separate frequency, lifetime, drift and termination scales, not a measured coupled cassette. Opening or isolating mechanical links remains hypothetical. No hardware was operated. All new results are **simulated**. Activity is squared envelope magnitude, not energy measured in joules, and a complex-envelope intensity estimate need not be one ADC conversion.

## R12. A delivery deadline

At launch, put unit activity at one end and mute both drives. Choose the gate timing on the nominal model only. Test the frozen schedule at the specified physical time in both directions. Require at least 10% of initial activity at the other end across all five edge conditions: nominal, both edges early or late by 50 us, and widened or narrowed by 50 us on each side. The clock stays fixed. Guards are 150 us before and after the tick.

| Reading at or before deadline | 500 us | 750 us | 1,000 us | 1,500 us | Total out of 1,728 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Always open at tick | 177 | 105 | 39 | 0 | 321 |
| Historical termination at tick | 177 | 114 | 39 | 0 | 330 |
| Open both links together, then shut | 63 | 89 | 32 | 0 | 184 |
| Admit to boundary, then release | 0 | 0 | 1 | 0 | 1 |
| Always open, sample early and retain | 231 | 276 | 276 | 276 | 1,059 |

Each deadline has 432 settings. These counts span coupling, frequency mismatch, link gains, residual coupling and historical anchors. Static controls repeat where the closed fraction cannot affect them. Counts describe a grid, not independent builds, probabilities or speedups. Early retention selects the strongest nominal single-packet reading up to the deadline on a 50 us grid and stores it without additional loss or cost. This is a control for a task that needs a **reading**, not a way to deliver physical excitation downstream.

- Without switch jitter, simultaneous opening passed 511 settings and staged opening 273. With jitter, simultaneous opening exceeded the always-open **same-tick** reading by five percentage points while delivering in 42 settings, 33 at 750 us. All 42 used the strongest assumed coupling. Only nine designs retained that margin across all three gain pairs. Neither switching method exceeded the retained reading by five points while meeting delivery.
- **No robust pulse selection.** No primary design delivered at least 10% at the tick and twice the larger neighboring guard, even with a separate calibration optimizing that margin. Requiring closure by the tick can leave a long tail. A post-hoc search therefore allowed closure up to the late guard. Of 576 designs per method, 47 simultaneous and 2 staged designs cleared the nominal margin; 10 and 0 survived all held-out gains without jitter; **0 and 0** survived all gains and edge corners. This rejects these schedules, not every possible boundary law.

## R13-R14. A comparison made by overlap

Launch from alternating ends every deadline plus 200 us, without clearing the field. These packets can return through the chain; it is not a one-way storage ring. At the tick, the receiver sees a sum of the newest, previous and older packets. With complex responses $h_0,h_1$ and signs $s_n,s_{n-1}$, the two most recent contributions give

$$
|h_0s_n+h_1s_{n-1}|^2=|h_0|^2+|h_1|^2+2\operatorname{Re}(h_0 h_1^*)s_n s_{n-1}.
$$

The last term can separate **same** from **opposite**. Weakening the old wave too far removes the comparison; older packets can also obscure it. The control that removes all coherent cross terms retains individual packet powers and the same receiver noise. Simply observing the wire clock gives a constant answer and 50% balanced accuracy on this task.

For each direction, train a midpoint intensity threshold and its polarity on a separate nominal sequence. Use 64 warmup slots and 2,048 scored signs per sequence (1,024 per direction). No test-time threshold or phase fit. For the sign readout, require 95% balanced accuracy and no more than five points lost vs an isolated kick. For the relationship, require 95% in **each direction** and the incoherent control within five points of chance. The electrical control stores and compares the current and preceding coherent sign estimates. Compare with both same-arm and earlier retained estimates, not just a weak control.

| Cases out of 1,728 per arm | Relationship, locked | Gate jitter only | Phase error only | Both | Current sign, both | Relationship + R12 delivery, both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Always open | 410 | 410 | 217 | 217 | 897 | 69 |
| Open together | 563 | 207 | 210 | 55 | 1,044 | 14 |
| Open in sequence | 484 | 55 | 224 | 9 | 369 | 0 |
| Earlier retained reading | 614 | 614 | 287 | 287 | 1,212 | 227 |

Gate jitter in streams draws an edge condition independently each slot; R12 separately requires all corners. The phase stress is a Gaussian differential launch offset of 0.5 us RMS (13-21 degrees per packet across anchors), not a 50 us carrier slip. With both stresses, the two-newest-only diagnostic reached 95% both ways in 417 always-open settings; including all history and enforcing the null check left 217. A perfectly disconnected link had zero relationship passes. Six apparent closed-path passes required 5% residual coupling.

**No stream case combined reliable R12 delivery with a five-point relationship advantage over both stored comparisons.** That is not a rejection of using a wire alongside glass. It limits the claim to a possible lower-information readout, with detector costs and acquisition time entirely unmeasured. The current comparison is not a proof of benefit over an electronic filter implementing the same operation.

## Follow-up. Does the simpler path survive?

**Post hoc.** Collapse the irrelevant closure fraction on the always-open paths. Independently recalculate the response using 64 impulse taps (omitted envelope tail bounded below $10^{-10}$ in normalized amplitude). Cross-check the original nominal-link held-out accuracy, freeze its original thresholds, and test three fresh sequences across three link-gain pairs. Also require a newest-only detector near chance. Each stress below is scored against every repeat and both directions; no pooling a good direction with a bad one.

| Stress | Open: relationship / 192 | Also 10% transfer | Early reading: relationship / 192 | Also 10% at early tap |
| --- | ---: | ---: | ---: | ---: |
| Fresh sequences | 7 | 3 | 6 | 6 |
| Independent packet amplitudes +/-10% | 5 | 1 | 0 | 0 |
| Both links 10% stronger | 8 | 3 | 13 | 13 |
| Both links 10% weaker | 9 | 3 | 0 | 0 |
| Additional 0.1 linewidth end detuning | 6 | 2 | 2 | 2 |
| Amplitude variation, weaker links and detuning | 6 | 2 | 0 | 0 |

**No single design passed both requirements across the six stresses.** Four always-open choices passed the relationship test alone: matched sites, coupling/linewidth ratio 3, 1,500 us at the 73.74, 90.59 and 116.40 kHz anchors, and 1,000 us at 105.09 kHz. Their worst directional current-packet activity was about 3.7-6.0% across the challenges. The lowest relationship accuracy across these 216 selected trials was 95.68%, versus 99.69% for stored signs. The newest-only and incoherent controls were both near chance. They are selected candidates, not a population estimate.

### Finite drive and noise

Keep those four choices. Replace instantaneous kicks with rectangular carrier envelopes starting at the same launch time. Recalibrate once for each duration and amplitude model on a new nominal training sequence. The unit-area control increases drive amplitude as duration shrinks, which may be impossible. The bounded case commands 0.9 in normalized model units (up to 0.99 under the amplitude stress), not a voltage specification. The clock and threshold remain fixed within each test. These are relationship tests only, not renewed claims of 10% delivery.

| Burst | Unit-area passes / 216 | Bounded passes / 216 | Bounded median accuracy | Stored signs median |
| --- | ---: | ---: | ---: | ---: |
| 50 us | 214 | 0 | 56.0% | 71.3% |
| 100 us | 213 | 0 | 66.5% | 92.1% |
| 200 us | 211 | 0 | 81.4% | 99.7% |
| 400 us | 198 | 59 | 93.7% | 100% |

Each median uses the weaker direction per trial. No bounded design passed all its 54 combinations at the original noise level. Changing **only** the receiver noise on the same 400 us cases, without retraining, gave:

| Normalized complex RMS | Passes / 216 | Designs passing all 54 | Median accuracy |
| --- | ---: | ---: | ---: |
| 0.0100 | 59 | 0 | 93.7% |
| 0.0050 | 189 | 1 | 97.8% |
| 0.0025 | 197 | 2 | 98.9% |
| 0 | 198 | 3 | 99.2% |

At 0.005 the **73.74 kHz, 1.5 ms** case cleared 54/54 with worst-direction accuracy at least 96.19%. It uses a 400 us burst and a 1.7 ms slot, not 73,740 decisions per second. At zero receiver noise all 18 failures were at the 105.09 kHz anchor. Timing, amplitude and calibration errors were still present. Halving the receiver noise is a sensitivity result, not an achievable board specification.

## What to test next

The more defensible next workload is a clocked comparison of two unknown phase perturbations that occur **after** the reference tap, with the observed output reduced to one intensity estimate. First bound the actual contribution of the previous packet relative to receiver noise and residual pickup. Require that a frozen threshold work on independent sessions and reject the effect if it persists after breaking mechanical coupling while preserving electrical loading. Compare actual detector, timing and conversion cost with storing two signs. No fabrication decision follows from these simulations.

Limitations: three modes, linear reciprocal propagation, no nonlinear saturation, switching work, slew, dead time beyond the assumed waits, instrument recovery or explicit TX-to-RX electrical pickup. A unit kick is an additive envelope displacement, not constant injected mechanical work when a previous field is present. Packet slots and phase errors are assumptions, not replayed clock waveforms. The four prior modes are not independent builds. The 10% cutoff, synthetic noise and grid fractions are engineering screens, not measured probabilities or guarantees.

## Reproduce

Run at the repository root using new destinations. The final two commands write derived outputs to those run directories. No device connection is required.

```sh
.venv/bin/python -m pytest tests/test_cassette_deadline.py tests/test_cassette_exchange.py tests/test_cassette_relational.py tests/test_cassette_preflight.py tests/test_coupled_cassette.py -q
.venv/bin/python -m analysis.cassette_deadline_study --output /tmp/cwm-deadline
.venv/bin/python -m analysis.cassette_deadline_challenge --study /tmp/cwm-deadline --output /tmp/cwm-deadline-checks
.venv/bin/python -m analysis.cassette_deadline_bursts --study /tmp/cwm-deadline --challenge /tmp/cwm-deadline-checks
.venv/bin/python -m analysis.cassette_deadline_plot --study /tmp/cwm-deadline --challenge /tmp/cwm-deadline-checks
```

Records: [inputs and frozen thresholds](../data/results/coupled_cassette/deadline_20261213/manifest.json), [main summary](../data/results/coupled_cassette/deadline_20261213/summary.json), [deadline trials](../data/results/coupled_cassette/deadline_20261213/timing.csv.gz), [held-out class counts](../data/results/coupled_cassette/deadline_20261213/packets.csv.gz), [follow-up summary](../data/results/coupled_cassette/deadline_challenge_20261213/summary.json), [late closure](../data/results/coupled_cassette/deadline_challenge_20261213/guards.csv.gz), [fresh trials](../data/results/coupled_cassette/deadline_challenge_20261213/checks.csv.gz), [joint robustness](../data/results/coupled_cassette/deadline_challenge_20261213/robustness.csv.gz), [burst summary](../data/results/coupled_cassette/deadline_challenge_20261213/bursts.json), [burst trials](../data/results/coupled_cassette/deadline_challenge_20261213/bursts.csv.gz), [noise trials](../data/results/coupled_cassette/deadline_challenge_20261213/noise.csv.gz).