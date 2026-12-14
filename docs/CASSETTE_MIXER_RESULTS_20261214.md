# When cancellation means one | 2026-12-14

**Offline result:** two non-overlapping signed pulses, one resonant path and two clock-referenced thresholds can implement a half-adder in the model. Three uses of the same gate make a full adder. In a simulation based on archived Plate D responses, the rotating clock passed the eight-bit addition screen in 702/702 cases. **446 of 359,424 simulated sums were wrong.** The screen allows errors. The simpler electronic filter also worked well. This is a candidate hybrid operation, not a hardware demonstration or an advantage over ordinary arithmetic.

![One-path arithmetic, correction of a parity failure, word errors and independent first-echo challenge](../data/results/coupled_cassette/mixer_20261214/arithmetic.png)

A is a literal convolution replay of the first 73.73 kHz stop-based trial, slower tail, rotating clock. It shows the first of the three gate calls for each bit. Dashed lines are the two thresholds. B uses fresh parity inputs at the band that failed the original calibration. C counts incorrect **whole words**, not bit errors. D substitutes independently reconstructed first echoes where supported, on new inputs. The 1% line applies to each 512-word case, not to pooled results.

## The operation

The [December 13 handoff](lab_diary_20261213_cassette.md#L84) asked for a physical sum and difference feeding another operation. We started there. When precise complex arithmetic failed under variation, we kept a different, testable property: **which contributions add and which cancel**. No environmental measurement, temperature label or external disturbance is an operand.

Let 0 mean a negative carrier and 1 a positive carrier in the current clock frame. Choose a fixed phase and bounded drive amplitude for each of the two pulse slots so its contribution at the read time is approximately $T$ for a positive input. The first pulse has stopped by the time the second starts. Read one signed component $z$ along the clock axis. The ideal three levels follow from addition, not a fitted classifier:

| Inputs | Ideal $z/T$ | Low, middle or high | XOR (sum) | AND (carry) | OR |
| --- | ---: | --- | ---: | ---: | ---: |
| 0, 0 | -2 | Low | 0 | 0 | 0 |
| 0, 1 or 1, 0 | 0 | Middle | 1 | 0 | 1 |
| 1, 1 | +2 | High | 0 | 1 | 1 |

Low is below $-T$, high is above $+T$. Opposite operands cancel **in the chosen projection**. Their near-zero reading is a valid symbol in the middle window. An intensity measurement alone would merge the two outer levels. An absent drive or dead channel can also produce zero, so a real implementation would need a separate validity check.

The modeled path provides delay, phase evolution and linear superposition. The electrical side supplies the clock, sign encoding, coherent projection, thresholds, latches and next launch. A threshold is a nonlinear electronic operation. This is not a claim of a nonlinear material, permanent storage, or a device that computes without electronics.

### R34: carry is part of the test

The [adder protocol](CASSETTE_ADDER_PROTOCOL.md) was set before scoring the new word streams. Work from the least significant bit upward:

1. Combine A and B. Latch middle as the partial sum and high as carry 1.
2. Combine the incoming carry and partial sum. Emit middle as the result bit and latch high as carry 2.
3. Combine carry 1 and carry 2. Not-low is the outgoing carry. Feed this **computed bit**, including any mistake, to the next position. Emit the last carry as the ninth bit.

The previous frame's immediate decision only drives the **later** slot of the next frame. The controller never needs a decision before it is available. The simulation preserves motion across frames and words. Three frames per bit means 48 pulses and 24 read windows per byte addition. At 73,727.33 Hz each frame has 125 early cycles, 15 quiet cycles and 47 late cycles. The last four cycles are the read aperture. This gives about 1.90 ms before the next dependent launch and 60.87 ms per word, before any unmodeled overhead. These are serial schedule times, not measured throughput.

**Case definition.** Three seeded streams of 512 uniform byte pairs and input carries, reused for paired comparisons. Across four frequencies there were 37 later stop records and 80 separate starts. Cross each response with two older-tail lifetimes and three streams: 702 cases per clock, not 702 independent plates or 359,424 unique input pairs. Require >=99% exact nine-bit sums per case and >=95% correct sum **and** carry in each of the eight true input triples. Reference arithmetic is used only for scoring. The ideal truth table was checked exhaustively over all 131,072 byte-pair/carry combinations; the noisy study was not exhaustive.

| Actual drive | Time per word | Fixed passes | Rotating passes | Wrong words fixed / rotating | Worst rotating case |
| --- | ---: | ---: | ---: | ---: | ---: |
| 73.73 kHz | 60.87 ms | 168/168 | 168/168 | 0 / 0 | 512/512 |
| 90.58 kHz | 67.83 ms | 174/174 | 174/174 | 0 / 0 | 512/512 |
| 105.09 kHz | 51.16 ms | 172/180 | 180/180 | 449 / 42 | 511/512 |
| 116.45 kHz | 67.60 ms | 180/180 | 180/180 | 199 / 404 | 508/512 |

The fixed clock passed 694/702, with 648 errors. All eight failures were one stream at 105.09 kHz with the nominal tail. The rotating clock reduced total errors to 446 but increased errors at 116.45 kHz. A quarter turn is not a universal improvement. No favorable clock was substituted for a failed case.

**Controls.** Removing the first contribution within every gate passed 0/1,404. Disabling inter-bit carry also passed 0/1,404. Clearing only older frames while keeping both pulses in the current frame passed 1,404/1,404. The useful memory in this operation is **within a gate**; indefinite recirculation is unnecessary. A simulated single-exponential electronic filter at matched weaker-tap amplitude passed 47/48 (all 24 fixed-clock cases). It has far fewer response variants, so these counts are not a head-to-head win rate. For already digital inputs the reference is an ordinary adder, not a filter. A 99% word screen is adequate only for this feasibility study, not reliable general-purpose arithmetic.

[Adder source](../simulations/cassette_adder.py) | [Word summary](../data/results/coupled_cassette/mixer_20261214/adder/summary.csv) | [Cases and controls](../data/results/coupled_cassette/mixer_20261214/adder/cases.csv) | [Margins](../data/results/coupled_cassette/mixer_20261214/adder/margins.csv)

### R35: challenge the older waves

**Post hoc, new words.** The earlier [echo check](CASSETTE_SIMILARITY_RESULTS_20261213.md#challenge-the-inferred-physics) found large disagreements when extrapolating older waves. Use the longer turn-on records to replace the first old contribution only when both required endpoints fit. Continue the same exponential from each replaced coefficient. Preserve the other predictions. All 20 later starts per band support the second slot's first echo. Only the 105.09 kHz records support **both** slots. Do not count an unsupported pulse as zero. This is a different reconstruction of a pulse using long drives, not an observed sequence of short pulses.

| Band | Fixed passes with substituted echoes | Rotating passes | Wrong words fixed / rotating | Worst case errors fixed / rotating, of 512 |
| --- | ---: | ---: | ---: | ---: |
| 73.73 kHz | 120/120 | 120/120 | 0 / 0 | 0 / 0 |
| 90.58 kHz | 120/120 | 120/120 | 13 / 0 | 1 / 0 |
| 105.09 kHz | 84/120 | 120/120 | 438 / 31 | 11 / 2 |
| 116.45 kHz | 103/120 | 120/120 | 276 / 146 | 10 / 4 |

The fixed clock passed 427/480 versus 480/480 rotating, with 727 versus 177 wrong sums. At 105.09 kHz the nominal exponential differed from the reconstructed first echo by 63.7% for slot one and 37.8% for slot two (complex vector norm across starts). On the same new inputs, fitting instead of substituting yielded **zero** rotating word errors there instead of 31. The gate can tolerate a poor echo estimate; it does not validate the estimate.

**Sufficient bound, not a confidence interval.** Project each possible contribution onto the current axis. Bound its real extrema over +/-10% gain and a **bounded** +/-0.5 us per launch, including interior extrema of the cosine. The immediate margin is the smaller of the weakest constructive excess over threshold and the clearance of the largest opposite-sign residual. Subtract the sum of the worst absolute old projections over both slots, a geometric bound beyond 64 frames and three quiet RMS of projected noise. Positive slack suffices for every sign history in that bounded linear model. It does not bound timing errors drawn from the Gaussian stress, larger correlated faults, incorrect coefficients or changes to the instrument.

At 105.09 kHz the minimum after echo substitution was 4.98 mV fixed versus 78.96 mV rotating. At 73.73 kHz it was 186.71 versus 289.92 mV. All four bands retained positive bounded slack. The Monte Carlo errors are compatible with this: Gaussian phase and noise draws are not restricted to the bounded intervals.

[Echo substitutions](../data/results/coupled_cassette/mixer_20261214/echo/taps.csv) | [Paired scores](../data/results/coupled_cassette/mixer_20261214/echo/summary.csv) | [Bounds](../data/results/coupled_cassette/mixer_20261214/echo/margins.csv)

## How we got here

### R26: equal powers and a useful transient

Revisit the [original four ports](lab_diary_20261213_cassette.md#L64). Mirror symmetry made the middle powers identical for both input parities. The sign of their complex cross product was correct in all 124 symmetric connected cases (104 visible), **but also on the identity connection**. That comparison by itself was work done by the readout.

A symmetric transfer $H=[[a,b],[b,a]]$ can instead implement the normalized sum and difference up to one overall complex gain when $b=-ia$. A fixed quarter-cycle reference on port two at both ends gives $PHP=[[a,ib],[ib,-a]]$, $P=\mathrm{diag}(1,i)$. No learned matrix is allowed. Compare steady state with finite bursts and free evolution on the [frozen timing grid](CASSETTE_MIXER_PROTOCOL.md). Require 4:1 power routing both ways, weaker gain at least 0.03162 relative to an isolated unit resonant peak, and <=10% relative matrix error.

- Steady grouped AB-to-CD had only one independent mechanical channel. During coast, 24/124 cases had two visible directions. Distinct arrival histories can escape a **single-frequency** rank bound. None met the full matrix test.
- End drives AD, middle outputs BC, fixed quadrature: 52/124 routed during coast and **12/124** also met the matrix target and second-order check. These were three coupling/loss schedules repeated at four frequency scales. Drive duration / coast in amplitude lifetimes: 0.4 / 0.84 at coupling 3 and loss 0.3; 0.2 / 0.2 at 10 and 0; 0.2 / 0.21 at 10 and 0.3. No steady or drive-only step schedule passed.
- [Fresh complex pairs](CASSETTE_MIXER_CHALLENGE.md), real sinusoidal drive and a four-cycle read after cutoff: 12/12 passed nominal, 9/12 at +/-5 us clock jitter, **0/12** at +/-50 us, 1% normalized noise, pickup, build variation or joint stress. With weaker gains around 0.04, 1% additive noise alone gave 32.0-32.6% relative error. All 12 retained the noiseless routing contrast in each non-broken family. The distinction between arithmetic and routing drove the next decision.

[Timing](../data/results/coupled_cassette/mixer_20261214/timing/summary.csv) | [Frozen challenges](../data/results/coupled_cassette/mixer_20261214/challenge/families.csv)

### R27-R28: lose a direction, gain a null

The [geometry test](CASSETTE_GEOMETRY_PROTOCOL.md) assumes two nearly degenerate collective shapes of the whole pack: one even strain and one odd bending strain whose sign also changes between faces. Support pads split the phases; a second candidate adds a rocking rail. These are deliberately favorable overlap hypotheses, **not** mode maps of the bonded slides. A real plate may have no such pair. The numerical positions are fractions of half-length, not CAD coordinates.

| Nominal end-only placement | Matrix passes | Selected patch / pad / spring | Primary error | Worst primary build / joint error |
| --- | ---: | --- | ---: | ---: |
| Fixed support | 52/5,661 | 0.5 / 0.4 / 6.75 | 0.74% | 15.22% / 24.21% |
| Rocking rail | 173/28,305 | 0.5 / 0.2 / 2.5, rail +2 linewidths | 0.46% | 12.51% / 23.35% |

The drive and receiver overlaps were reciprocal and tied to patch placement. The end-only layouts yielded near-equal direct and crossed amplitudes about 90 degrees apart. Removing the split, either modal overlap, the mechanics or the clock convention defeated the target. All eight design/scale combinations missed the 10% build and joint gates. **Do not call this a compiled matrix.**

Turning over the face as well as reversing the end made the two sign changes cancel in this basis. All such layouts and the aligned layout lost rank. That is a failure for a two-output transform, but a natural one-output adder: equal inputs reinforce and opposite inputs cancel. On the [continuous sign-product task](CASSETTE_GATE_PROTOCOL.md) the fixed-support null gate passed 51/51 at about 1.275 ms per pair at the first anchor. Waiting five lifetimes reduced this to 48/51. On the weak build the constructive reading settled toward the cutoff. The two-output gate passed 51/51 at two lifetimes at all four scales. Controls removing coherence or mechanics stayed close to chance. The ideal electrical comparator was competitive. These are simulated decisions, not established properties of physically flipped slides.

[Geometry](../data/results/coupled_cassette/mixer_20261214/geometry/training.csv) | [Frozen geometry performance](../data/results/coupled_cassette/mixer_20261214/geometry/families.csv) | [Clock and transition scores](../data/results/coupled_cassette/mixer_20261214/logic/summary.csv)

### R29: the quiet boundary cannot move its own dark mode

In the [conditional release test](CASSETTE_RELEASE_PROTOCOL.md), two mirrored arms stored opposite motions from a third operand. Both drives were muted. The first gate selected a side, never the payload. In perfect symmetry the middle and downstream motions vanished. Adding ten intrinsic units of center loss left opposite-mode decay unchanged. At coupling 3 and the first anchor, one lifetime later the dark pattern retained 7.49% of initial normalized mechanical energy; the bright pattern changed from 6.77% to 2.51% with that extra loss. The dark pattern still decayed. A local load at a motionless center had no leverage.

Changing a **side** link instead released opposite phases at the same independent downstream port. The read time, gain and phases were frozen. At 1% normalized noise, each column counts binary sign-product passes out of 32 configurations per actuator, not independent prototypes.

| Change | Nominal | Delay | Build | Joint | Same configuration passes all four |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical-scale side load | 0 | 0 | 0 | 0 | 0 |
| Remove 10% of a mechanical link | 8 | 4 | 0 | 0 | 0 |
| Remove 30% | 16 | 14 | 12 | 10 | 10 |
| Remove 100% | 24 | 23 | 24 | 19 | 19 |

The proxy load's best nominal gain was 0.0165, below 0.03162. No arbitrary complex-payload design passed every family, even at lower read noise. Common-load, disconnected, erased, fixed and replay controls stayed within 2.15 points of chance. Restoring a completely interrupted link could require positive mechanical work up to 2.31% of pre-switch stored energy for the sampled basis states. This excludes actuator losses and is not electrical power. No existing measurement demonstrates these variable mechanical links. This second region began each operation at rest, so do not infer streaming throughput. Electronic retention and re-drive remain a simpler control.

[Release](../data/results/coupled_cassette/mixer_20261214/release/summary.csv) | [Motion](../data/results/coupled_cassette/mixer_20261214/release/decay.csv) | [Switch work](../data/results/coupled_cassette/mixer_20261214/release/work.csv) | [Controls](../data/results/coupled_cassette/mixer_20261214/release/controls.csv)

### R30-R31: rotate the clock, not the link

Replace the actuator with a signed clock pulse. In [R30](CASSETTE_TAIL_PROTOCOL.md), keep a fixed second region ringing with operand $p$. The first gate chooses only the polarity of the later pulse using its sign product $ab$. With power readout, none of the three second-region designs passed every family. At the first carrier, joint passes were 0/48 end-only, 31/48 end-plus-face and 43/48 for a plain single mode. The simple pole's quiet-between-triples control passed 48/48. That suggested too much **older** history rather than too little recent history.

R31 crossed rotating the two pulses together by a quarter turn per frame with reading a single signed quadrature instead of total amplitude. Keep the original pulse and threshold settings. For first-band single-mode parity the four pass counts out of 111 were 106 fixed/power, 104 rotating/power, 111 fixed/quadrature, 111 rotating/quadrature. Both quadrature arms cleared three of four bands. Neither full architecture was needed at the second stage. A quarter turn pushes an almost in-phase preceding term toward the unused axis; the two-frame-old term can return with reversed sign. It does not remove the physical field.

[Fixed links](../data/results/coupled_cassette/mixer_20261214/tail/summary.csv) | [Clock comparison](../data/results/coupled_cassette/mixer_20261214/rotation/summary.csv) | [Lag contributions](../data/results/coupled_cassette/mixer_20261214/rotation/taps.csv)

### R32-R33: program the failed band

Use one response twice, not two ideal regions. Frame one combines $a,b$; frame two combines $p$ with the first decision bit. The sign-product task passes at >=99% balanced accuracy, >=95% recall per triple and null controls within five percentage points of chance. The first three carriers passed the R32 screen. The fourth failed even without earlier frames. At that band the earlier estimated taps were 205.08 and 266.43 mV, 37.60 degrees apart. The original 304.72 mV cutoff counted the dark magnitude even though only 64.74 mV lay along the chosen axis. Fixing the threshold alone helped but did not solve it.

| R33: 116.45 kHz, fresh triples, both nonzero tails | Fixed / 180 | Quarter-turn / 180 |
| --- | ---: | ---: |
| Original calibration | 0 | 0 |
| Midpoint on the actual axis | 52 | 32 |
| Align the phases | 180 | 180 |
| Attenuate the stronger slot | 178 | 178 |
| Both | 180 | 180 |

Each modified recipe uses the projected midpoint on its own training axis. The last recipe makes both slots point along the first and reduces the second slot to 0.7697 amplitude, with a -37.60 degree rotation. The resulting cutoff is 205.08 mV. Neither slot is amplified. All 1,404 combined-recipe cases across four bands cleared the parity screen, but individual trials still contained errors. The high-band rotating long-tail test passed all 90 cases at each of four +/-8% gain and +/-5 degree phase corners, and after rotating, reversing or doubling the old field. These are post-hoc stresses. Erasure, independent replay and removal of the final cross-term stayed within 2.26 points of chance. A single-exponential electronic control passed 48/48.

[Original calibration](../data/results/coupled_cassette/mixer_20261214/archive/calibration.csv) | [Parity replay](../data/results/coupled_cassette/mixer_20261214/archive/summary.csv) | [Correction settings](../data/results/coupled_cassette/mixer_20261214/balance/settings.csv) | [Stresses](../data/results/coupled_cassette/mixer_20261214/balance/summary.csv)

## Evidence limits

The first studies transfer frequency and lifetime scales from the [October record](lab_diary_20261029.md#L430) into unmeasured mechanical geometries. The timing model uses displacement per normalized force. The real-carrier checks integrate the second-order equations over complete cycles. The subsequent one-path study uses **actual drive frequencies** rather than fitted free-mode centers; the two sets differ slightly.

For R32 onward, verify both raw and metadata hashes of the 21:55 and 22:13 October 29 runs. Use valid, unclipped TX2-referenced records. Fit sine, cosine and DC over the final four cycles of each interval. Keep the earlier grounded mean for the phase and amplitude program. For frame length $F$, quiet gap $G$, and late pulse length $L$, let $R(t)$ be the post-stop complex envelope and $S$ the preceding sustained response. Current coefficients are $R(G+L)-R(F)$ and $S-R(L)$. Independent starts give $U(F)-U(G+L)$ and $U(L)$. The later means of these two estimates differed by 1.1-3.7% in complex vector norm. Older motion is approximated by a pole fitted on 300-1,500 us of the earlier release. The start-based arm uses the later mean stop for its tail when not replaced. R35 modifies only supported old terms and their continuation.

**What is not measured:** actual pulse trains, phase jumps, gated computation, simultaneous independent cassettes, comparator settling, phase retention, a real carry latch or the energy budget. The replay assumes linear superposition, consistent loading and complex phase rotation of recorded envelopes. A randomly phased short burst or different termination need not reproduce this. Four-cycle quiet RMS estimates were 4.46-5.64 mV; simulated read noise is circular complex Gaussian at those scales. Each launch gets +/-10% amplitude and 0.5 us RMS timing-equivalent phase error. The historical wiring is part of the measured response; a matched disconnected electrical control for these sequences is absent. Clock lengths came from the previous model using historical lifetime estimates, so only the pulse calibration is early-run-only, not the entire research process. New words are independent inputs, not new apparatus data. No blind replication is claimed.

## Decision

**Keep the two-slot, three-level operation. Do not advance the mechanical switch, a model-weight claim or fabrication.** The failure that mattered was asking for an accurate arbitrary analog output when only three separated levels were needed. The clock must keep the two contributions within one gate aligned, while limiting interference from earlier gates. The quiet middle region is an answer, not erasure. The field itself does not remember a byte.

For the next offline decision, use 73.73 kHz as a high-margin control and 105.09 kHz as the faster, more informative stress case. Freeze a real timing and quantization budget, include pulse edges, phase commands, clock skew, comparator dead time and lost-drive rejection, then test long carry chains with no truth feedback. Compare the same clock and input energy against a reference-only signed integrator and digital arithmetic. Stop the present implementation if supported pulse timing or reliable ternary separation fails, or if the physical path adds no useful operation at acceptable system cost. A future physical attribution would need independent measured short pulse sequences, randomized inputs, frozen later-session calibration and broken-path controls. The [workload decision](WAVE_LOOKUP_DECISION_20261122.md) stands.

## Reproduce

From the research root with local raw records and the existing workspace environment. Use fresh destinations. R31-R33 and R35 are explicitly post-hoc. Their choices and seeds are preserved in each runner and manifest. The [inventory](../data/results/coupled_cassette/mixer_20261214/inventory.json) covers 43 tables, 11 run manifests and the figure. The [new regression tests](../tests/test_cassette_mixer.py) include direct real-wave integration, mirrored release and causal convolution. All 152 related tests passed.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=$(mktemp -d)
py=.venv/bin/python
"$py" -m analysis.cassette_mixer_study --output "$base/timing"
"$py" -m analysis.cassette_mixer_challenge --base "$base"
"$py" -m analysis.cassette_mixer_geometry --output "$base/geometry"
"$py" -m analysis.cassette_gate_study --base "$base"
"$py" -m analysis.cassette_release_study --base "$base"
"$py" -m analysis.cassette_tail_study --base "$base"
"$py" -m analysis.cassette_tail_rotation --base "$base"
"$py" -m analysis.cassette_tail_archive --base "$base"
"$py" -m analysis.cassette_tail_balance --base "$base"
"$py" -m analysis.cassette_adder_study --base "$base"
"$py" -m analysis.cassette_adder_echo --base "$base"
"$py" -m analysis.cassette_mixer_report --base "$base"
"$py" -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```