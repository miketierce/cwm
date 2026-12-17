# R366-R384 | One pickup, two views of the past

**The latest event was not always the loudest one.** In the model, a reading at 531.25 us was most sensitive to the latest pulse. Just 187.5 us later, the same pickup was most sensitive to a pulse **eight turns earlier**, about 24.67 ms of history. The shape of a returning pulse changed with each trip. We could use those changes to ask whether weak, same-sign activity persisted, even when one large pulse would give exactly the same ordinary running average.

Two late readings and four integer comparisons distinguished a prescribed 32-turn train from a single event, silence or alternating signs on all 96 new stiffer guides at the base clock variation, and again on a second 96. There is an important limit: on every guide in that second group, **three** specially chosen pulses could match both readings of the 32-turn train. No classifier of those two numbers can prove that all 32 events happened.

**For a simple average, use a simpler accumulator.** The continuously driven, single-state voltage control passed all 96 with one late reading; the three-read beam passed 45. For the 32-turn decision, a buffered two-stage voltage filter also passed all 96 with one reading. The acoustic result demonstrates age-dependent weighting in a model, not superior speed, accuracy, total energy or hardware. [Diary and reproduction](lab_diary_20261217_cyclefold.md).

![Age profiles, a two-reading decision, an exact three-event lookalike and independent guide results](../data/results/coupled_cassette/cyclefold_20261217/cyclefold.png)

## What returns

[R365](CASSETTE_STENCIL_RESULTS_20261217.md) needed one local change of slope. A second reflecting end spoiled it. In a lossless string with the pickup and source each 26 travel ticks from opposite pins, 22 ticks apart, four paths have signs +,-,-,+ and times 22,74,74,126. All four repeat after 148 ticks. At 48000 ticks/s and four ticks per slot this is **37 slots or 3.08333 ms**. Call this a turn. The first two complete packets at the ideal sampling phase give the sum of two normalized second differences. We compare their average to the local request:

$$
q_j=\frac{x_j-2x_{j-13}+x_{j-26}}{4},\qquad p_j=\frac{q_j+q_{j-37}}2,\quad j=0,1,2,3.
$$

R366 retained the previous 76 unknown signed amplitudes (slots -64 through 11, quiet earlier), including unrelated neighbors and later inputs. Same observation, different question. These are nominal worst errors on the stated grid. Passing means at most 0.05 per output, sampled headroom and last reading by tick 48.

| Model | Readings | Local change | Equal average |
|---|---:|---:|---:|
| Ideal string, instantaneous centers | 4 | 1.000000 | 0.000379 |
| Ideal string, cold filter | 29 | 1.000000 | 0.000448 |
| Loaded beam, cold filter | 29 | 0.841604 | 0.090485 |

An ideal average cannot distinguish successive strengths $(0.5,0.5)$ from $(1,0)$, or $(0.5,-0.5)$ from silence. On the beam those examples differ by up to 0.05743 in normalized voltage. The deformation that hurts averaging carries some age information. With just two known three-lobe patterns and other slots bounded by 1%, two nominal readings recovered the ordered strengths within 0.021904. With arbitrary other slots that error rose to 1. **Neither the quiet two-lap result nor the ideal string is the ongoing service.** [Finite cases](../data/results/coupled_cassette/cyclefold_20261217/finite.csv), [ordered ages](../data/results/coupled_cassette/cyclefold_20261217/age.csv).

Instead of asking for equal contributions, give the older packet weight $r$ relative to the new one. Distributed decay alone suggests 0.911649. Multiplying that by four drag-only through factors gives

$$
r=\exp(-30T)/(1+0.02)^4=0.84222295\ldots,\qquad T=37/12000\ \mathrm{s}.
$$

This is a reference weighting, not an exact law of the loaded beam. On two laps it gave 0.043139 at 29 readings, close to the [grid minimum](../data/results/coupled_cassette/cyclefold_20261217/fading.csv) 0.043012 at 0.825. We fixed the reference, not the minimum, for subsequent tests.

## No quiet start

R369-R371 kept the 213.12 mm hypothetical 10 um tensioned beam, speed 138.24 m/s, bending, loss 30/s, both contacts at normalized inertia 1 us and drag 0.02, two moment-free supports, and all their returns. An existing source launches ordinary signed sine-squared pulses lasting 83.333 us. The last marked event starts at zero. Cue tick 16, cold fourth-order 12 kHz receiver starts at 18, last sample by 48. Pre-cue **mechanical or electrical state** is essential; no earlier receiver observations for the gated devices. All 29 guard times are tested even when fewer values are converted. This is not a continuous-time saturation proof.

The [extended solver](../simulations/cassette_cyclefold.py) computes the response to each pulse over 384 turns (1.184 s). Earlier amplitudes are arbitrary, not set equal to those in the retained window. A dissipative energy inequality bounds the sum of all earlier responses. For the nominal dense record it is below $2\times10^{-10}$ in unscaled output, and the contour-image bound below $10^{-13}$. Separately charge $10^{-5}$ per unscaled sample for numerical accuracy. This is a tested allowance, not an interval proof of the numerical integrator. See the [derivation](CASSETTE_CYCLEFOLD_TAIL_PROTOCOL.md) and [density checks](../data/results/coupled_cassette/cyclefold_20261217/tail.csv). A lossless resonator cannot be assigned an absolutely convergent all-input sum this way.

For the ongoing moving average, every turn is independent:

$$
m=(1-r)\sum_{n=0}^{\infty}r^n a_n.
$$

We tested two distinct jobs. With **every slot** arbitrary and $a_n=q_{j-37n}$, four running curvatures from 29 late readings missed badly: 0.504635 with an opposing-history lower bound 0.504632 on the computed matrix. No tested decay fixed it. With **one ordinary pulse per turn** at a known phase, $a_n$ is just that pulse's signed strength. No artificial triple encoding or other inputs. The 29-read nominal bound became 0.002936. A quiet channel between turns is a real restriction: a three-read guarantee at nominal timing tolerated only about 0.248% independently signed unrelated motion per other slot. [Running comparison](../data/results/coupled_cassette/cyclefold_20261217/running.csv), [background](../data/results/coupled_cassette/cyclefold_20261217/background.csv).

The nominal three-read solution used zero-based indices 8,16,19 on the half-tick grid after wake. Its error was 0.013207. Of 3654 triples, 32 passed. None of 406 pairs passed on this grid (best 0.060433). Fixed three-read weights passed through +/-200 ppm on the registered period grid and failed at +/-500 ppm. When the marker period was longer by 2000 ppm, even the available converter range was inadequate. [Reader results](../data/results/coupled_cassette/cyclefold_20261217/readers.csv), [clock sweep](../data/results/coupled_cassette/cyclefold_20261217/clock.csv).

## Running level

R375: 96 independent simulated installations. Use the prior manufacturing, impedance, filter, position, wake and additional drift distributions. Stiffer nominal support times $Z/k$ uniform 0..0.25 us at each end; softer paired copies multiply those values by eight. Independently change each end's compliance and drag by up to 20% after calibration. Base period error uniform +/-100 ppm, stress multiplies just this draw by five. Accumulate independent +/-0.25 us interval wander; individual launches have another +/-0.25 us offset. Each record has constant material parameters, not a moving boundary within the unknown history. The claims cover all allowed strengths for each sampled timing and assembly, not all possible installations.

For a decoder $w$, response matrix $H$ already scaled to the ADC and retained target weights $p$, bound

$$
\|wH-p\|_1 + (10^{-4}+2^{-12}+\epsilon)\|w\|_1+r^{384},
$$

where $\epsilon$ includes the normalized earlier motion, inversion aliases and numerical allowance. Use signed 12-bit nearest-even rounding. A pilot consists of 64 known +1 events over 197.33 ms of input allocation, not 64 extra ADC reads. Earlier unknown strengths remain in its bound. Evaluate both endpoints of the possible reciprocal calibration gain. No live gain labels. A missed sufficient bound alone is not called a failure.

| R375 base timing | Stiffer /96 | Witnessed failures | Worst bound | Softer /96 |
|---|---:|---:|---:|---:|
| Beam, 2 late values + pilot | 0 | 96 | 0.200674 | 0 |
| Beam, 3 late values + pilot | 45 | 49 | 0.141102 | 2 |
| Beam, 5 late values + pilot | 56 | 36 | 0.120751 | 2 |
| Beam, 29 late values + pilot | 82 | 13 | 0.089714 | 4 |
| One leaky state, 1 late value, no pilot | 96 | 0 | 0.010781 | n/a |
| Direct Q1.15, one update per turn | 96 | 0 | 0.009015 | n/a |

Worst and witnessed entries are for the stiffer base group or the shared direct control. All 96 random examples passed even with the two-read beam; admissible corner histories broke all 96. The primary three-read case had two unresolved cases in addition to the 49 witnesses. Level calibration improved counts from 39 to 45 but increased the worst error. [Service evidence](../data/results/coupled_cassette/cyclefold_20261217/services.csv) and [direct control](../data/results/coupled_cassette/cyclefold_20261217/digital.csv).

The digital alternative needs one peak observation **per turn**, about 324.32/s, not 12000/s. Its Q1.15 state uses coefficient 27598/32768, with each update rounded. Already digital strengths need no ADC. The modeled analog alternative integrates the same pulse voltage with a 17.957 ms time constant, reads after a cold filter and needs a nominal gain of 56.96. Both are stronger choices for a level. Real gain noise, leakage stability and transduction cost remain unknown.

## A different question

Could one distinguish a persistent series of weak pulses from one large disturbance? R376-R379 specified **promised alternatives**, not arbitrary interruption patterns or a count. With $K=16$ or $32$:

- Train: all K signs agree, each magnitude independently within 10% of $a_K=0.9/\sum_{n=0}^{K-1}r^n$. For 32 this is 0.128327..0.156844. The center has the same desired level as one 0.9 pulse now, given identical earlier histories.
- Rivals: quiet, any one pulse of either sign and magnitude up to 1 in any of the K positions, or alternating signs of either orientation with the same magnitude intervals as the train.
- Before that window: independent arbitrary signed strengths up to 1 for both classes. No reset or known baseline. Nominal K=32 window spans 98.67 ms of turn allocation. The reader does not know the true amplitudes or post-installation drift.

One positive exponential state cannot separate these complete sets even at infinite precision. For normalized decay $s$ and weakest train amplitude $a$, the smallest train state is $a(1-s^K)-s^K$; the largest isolated state is $(1-s)+s^K$. Their difference is $a-1+s-(2+a)s^K$, maximized at $[K(2+a)]^{-1/(K-1)}$. Its maximum is -0.12262 for 16 and -0.02625 for 32. The reachable intervals overlap. This proof does **not** cover multiple poles or nonlinear memories. [Analytic limits](../data/results/coupled_cassette/cyclefold_20261217/poles.csv).

The beam's age profile can rise before it decays. The best single nominal reading at index 15 peaked five turns back. The weakest train reached code magnitude 80; the strongest rival reached 69. Testing magnitude above 74 certified only 43/96 new stiffer base guides. Two readings at **indices 7 and 16**, 197.917 and 385.417 us after cue, worked much better. Their strongest contributions were from turns 0 and 8 respectively. Removing bending alone left a delayed peak at 5. Reducing both point loads to 1% with bending retained reduced the second window's peak coefficient from 0.0189995 to about 0.000459 and also lost range at other samples. These are interacting contact, propagation and loading effects, not evidence that bending alone performs classification. [Mechanism controls](../data/results/coupled_cassette/cyclefold_20261217/mechanisms.csv).

For each competing box a nominal projection separates the most adverse pair of voltages when separation is possible. A positive train must clear all fixed thresholds, or all in reversed orientation. For service credit, bound every projection over each class, older history and converter error, not just a nominal pulse. Verify actual counterexamples with rounded codes. These counts are certificates out of 96 per condition. No pilot.

| R379 design | Turns | Stiffer base | Stiffer stress | Softer base | Softer stress |
|---|---:|---:|---:|---:|---:|
| Beam, 29 reads | 16 | 41 | 29 | 2 | 1 |
| Beam, 1 read | 32 | 43 | 49 | 2 | 3 |
| Beam, 2 reads | 32 | 96 | 80 | 9 | 11 |
| Beam, 3 reads | 32 | 96 | 84 | 11 | 11 |
| Beam, 29 reads | 32 | 96 | 80 | 9 | 11 |
| Two parallel leaks, 2 reads | 16 | 96 | 96 | n/a | n/a |
| Two parallel leaks, 2 reads | 32 | 96 | 96 | n/a | n/a |
| Two-stage cascade, 1 read | 32 | 96 | 96 | n/a | n/a |

[All R379 outcomes](../data/results/coupled_cassette/cyclefold_20261217/decisions.csv). The shorter 16-turn primary did **not** pass consistently. The 32-turn two-read result on soft, base-timing guides comprised nine certified, 85 witnessed failures and two unresolved. The voltage controls have no mechanical support condition. Two buffered stages with per-turn ratios 0.8 and 0.8 give a rising-and-falling impulse response, not just one decaying state. Its threshold is magnitude above 195 at index 3, nominal gain 60.82. A direct sign detector can simply remember the previous sign or absence and compare to the current marker; it passed every promised comparison. It does not need to retain 32 amplitudes.

## The limit

R380-R383 tested independent decisions on another 96 devices. Requiring matching signs and absolute codes above 98 and 33 alone gave 66/96 on stiffer base, even though all 96 ordinary examples looked right. The full two-reading rule again gave **96/96**, dropping to 76/96 at fivefold period variation, and 11/96 on both softer settings. Two isolated axis thresholds discard useful relationships between the observations.

The full rule need not be expensive. For signed 12-bit codes $u,v$ test these four inequalities together, or repeat with both signs reversed:

$$
v>33,\quad u>78,\quad 1048576v-10993u>28005310,\quad 131072u+54445v>15166029.
$$

This integer rule agrees with all 34 positive comparisons taken together over the entire 4097 by 4097 sign-extended square. Two non-shift multiplications and up to 33 signed accumulator bits suffice for the projections. This is equivalence to the stated classifier, not optimality over circuits. [Integer tests and deletion witnesses](../data/results/coupled_cassette/cyclefold_20261217/inequalities.csv).

**What cannot be inferred:** two full events at ages 2 and 8 fooled the simple axis rule and the cascade on all 96 stiffer base devices, although the readings were not identical to the center train. No nonadjacent two-pulse exact match was found there. Three pulses at ages 0,6,9, with the last two equal and amplitudes selected for the device, matched the two beam readings on all 96. Fixture 0: strengths 0.34762428, 0.85724959, 0.85724959 versus 32 events of 0.14258513. Both produced ADC codes **144, 60**; the pre-ADC discrepancy was under $2\times10^{-17}$ using unrounded coefficients. These are outside the agreed classes. The exact match fools **any** deterministic decision on those two words, including the compact bank. It does not say how often such a history occurs. [Fresh cohort](../data/results/coupled_cassette/cyclefold_20261217/window_summary.csv), [copy inputs](../data/results/coupled_cassette/cyclefold_20261217/copies.csv).

## Decision

The transferable result is the ability to choose a sample time for **which part of the past it emphasizes**. A stable voltage source favors the simpler electrical alternatives here. The beam requires a driven or already mechanical input, a phase marker, two supports, two contacts, controlled alignment, a cold receiver, and a 213.12 mm guide. Two gated readings at ten cues/s would be 20 conversions/s versus 324.32/s for direct tracking, but the cascade needs 10/s and earlier analog state, and a comparator could track signs without a multibit ADC. The wave still has to be launched on every turn. No complete-module advantage has been demonstrated. [84 accounting rows](../data/results/coupled_cassette/cyclefold_20261217/cost.csv).

**Next experiment:** use the exact three-pulse match as a test input. Can a third time at the same pickup invalidate sparse explanations over **all** allowed three-event amplitudes and positions, with unknown older history, rather than just recognizing the constructed example? Give the comparison circuit the same one extra observation. If the separation is impossible, identify which independent physical observation is missing. This is a proposed test, not another automatic success for more samples.