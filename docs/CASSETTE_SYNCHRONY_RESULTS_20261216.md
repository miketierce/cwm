# R302-R312 | Can the plate supply a timing reference?

2026-12-16. Offline simulation following [R289-R301](CASSETTE_PRESIGNAL_RESULTS_20261216.md), local `0dd3263`. No powered work, acquisition or measured timing. This is not a demonstration on the [November plate](CLOSEOUT_202611.md).

**Yes for relative timing, with limits.** Both pickups see the same decaying vibration before contact. In the earlier 192 simulated assemblies, with one pickup shifted by up to 1 us, assuming no skew gave 593 ns RMS error. Twelve early readings per pickup reduced it to **30 ns RMS** after installation calibration. On 64 new assemblies with independent offsets and rates and an off-center background mass, predicting relative delay at 9 ms gave **230 ns RMS** from 12 readings per pickup and **81 ns** from 48. The correction uses the common motion as a reference. It neither supplies absolute time nor locks the oscillators.

**A better timing estimate is not necessarily a better sensor.** In the final test the primary 18-reading reader deliberately ignored the part of the mirror difference that looked like a time shift. It stopped all 92 false alarms and all seven missed contacts but still misplaced seven loads. A conventional two-pickup reader using 36 late readings and no early time estimate got all 640 decisions right in every clock condition. If a pulse after contact is allowed, the best simple one-pickup alternatives needed only 9 or 18 readings. There is no complete-module efficiency win here.

![Timing prediction, clock discontinuities, removed signal and complete-window errors](../data/results/coupled_cassette/synchrony_20261216/synchrony.png)

## What counts

The [registered resource](CASSETTE_SYNCHRONY_PROTOCOL.md) is the number of complete scheduled windows served without a shared live receiver clock or an applied drive after preparation. Count a fixture only if all five possible outcomes are correct without overload: no additional mass or one additional mass at one of four mirror sites. The five outcomes share the fixture and clock draw. They are not independent assemblies. No veto, retry or silent discard. A reference schedule with both receivers on the same clock tests what synchronization would buy. It cannot be credited as independent-clock service.

One 3 kHz cycle ends at 0.333 ms. Both receivers can observe the unloaded response from just after release through 4.5 ms, at least 250 us before contact. The unknown input occurs in 4.75-5 ms. Nine observation cycles fall in 5-6, 6.25-7.25 and 8-9 ms. A separate alternative starts from rest and applies its only cycle at 5 ms; this meets the arrival-only restriction, not the stricter source-off requirement. The plate still moves when the source is off.

Keep the simulated 42 x 90 x 0.1 mm, 336-mode plate, mirrored 1.5 mm pickups near (12,12) and (30,12) mm, centered nominal drive, 12 kHz fourth-order causal filter, 48 kHz nominal grid, and signed 12-bit conversion of calibration and live records over [-16,16). A scheduled trigger, known bin indices and an on-time empty calibration are still required. The 64- and 128-assembly draws include the R299 geometry, contact size and velocity uncertainty, receiver gain changes, common drift and independent modal changes of +/-25 ppm and +/-5% Q. The results below are conditional on those models, not error probabilities for an actual system.

## Two uses of the same motion

**Before contact: estimate the clock.** For live early records $L,R$ and installed references $L_0,R_0$, measure $z=(R-R_0)-(L-L_0)$. Let $s$ be the nominal signed empty response, $s'$ its derivative per microsecond, and $x$ the nominal time in ms minus 2.5. Fit

$$z\simeq a s+b s'+c x s'.$$

The first term absorbs relative scale. The remaining two give a relative time estimate $b+cx$ in us. The fixed-offset version omits $c$. A later sample is positive. The estimator sees no late samples or true delay. Correct the differential response by adding half the predicted time-induced change to the left readings and subtracting half from the right, using the actual transient derivative at every retained bin. The drive phase alone cannot represent all the free modes. The computation is an electronic linear fit compiled into fixed weights, not a physical inverse calculated by the plate.

**After contact: reject a direction.** Retain a common signed reference from the sum of the receivers. Project a timing-shaped direction out of the calibrated difference and the nominal differences. For a real unit direction $u$, use $d-u(u^T d)$. Compare the remaining spatial pattern with the common reference's sign intact. This needs no early record. If timing and a contact look similar, it removes both. Keeping both receivers' full late representations instead is the ordinary stacked control.

### Earlier clocks: R302-R304

Both reconstructed empty continuations matched the R299 data within 5.9e-12. Without subtracting the installed traces, the 12-per-pickup estimate had 222 ns RMS error for the second pickup shifted, versus 29.7 ns with subtraction. The 95th percentile absolute error was 53.8 ns. With an actually shared shift the estimator still introduced 29.6 ns RMS of apparent relative error. The first estimate is for a constant offset only.

At the deliberately difficult offset 2 of the four interleaved sampling phases, the right-shifted uncorrected bridge gave 886/960, a 3 kHz carrier-only correction 948, the filtered waveform correction 960, and the ordinary stack 960. Offset 0 had already passed uncorrected. At offset 3 even the supplied true delay left six errors. Do not generalize one sampling phase to the others.

The [clock switch](CASSETTE_SYNCHRONY_SCALAR_PROTOCOL.md) changed only the acquisition schedule between the early and late observations. These are paired diagnostics on the old 192 assemblies. Entries are correct out of 960, fixed offset 2. In the last row the delayed channel switched from left to right.

| Change | Uncorrected | Early correction | Stacked | True delay diagnostic |
|---|---:|---:|---:|---:|
| Stable | 886 | 960 | 960 | 960 |
| Delay begins | 886 | 887 | 960 | 960 |
| Delay ends | 960 | 889 | 960 | 960 |
| Sides swap | 886 | 767 | 960 | 960 |

The same prefix can precede different future clocks. Subtracting a stale correction can amplify an error. See [timing](../data/results/coupled_cassette/synchrony_20261216/timing.csv), [original reader replay](../data/results/coupled_cassette/synchrony_20261216/replay_summary.csv) and [clock switches](../data/results/coupled_cassette/synchrony_20261216/switch_summary.csv).

### Break the mirror: R305-R307

An [off-center installed inertia](CASSETTE_SYNCHRONY_SHAPE_PROTOCOL.md) changed the mode shapes themselves. For footprint vector $p$ solve the symmetric generalized eigenproblem with mass $I+\eta pp^T$. Apply the same normalized basis to the drive, both receivers and all contact footprints. Each new contact is solved separately: reflection no longer generates its waveform. Displacement, the inelastic velocity jump and both receiver filter histories are carried through the event. At zero background mass, full-order agreement with the old receiver paths was within 5.4e-12. The [matrix checks](../data/results/coupled_cassette/synchrony_20261216/shapes.csv) also check the direct response without the modal transform.

The [64 new assemblies](CASSETTE_SYNCHRONY_CHALLENGE_PROTOCOL.md) each saw 0, 20.79 and 207.9 micrograms of background mass (0, 0.0001 and 0.001 of nominal modal mass). It stays through installation and use. Each receiver had a fresh offset up to 1 us and rate error up to 100 ppm in either direction. At the largest dose, offset 0, independent smooth drift, 72 late conversions:

| Reader | Early per pickup | RMS at 2.5 ms (ns) | RMS at 9 ms (ns) | Correct / 320 | Complete / 64 |
|---|---:|---:|---:|---:|---:|
| No estimate | 0 | 881.6 | 1117.0 | 300 | 46 |
| Fixed offset | 12 | 81.4 | 587.5 | 320 | 64 |
| Offset and rate | 12 | 43.8 | 230.4 | 320 | 64 |
| Offset and rate | 48 | 15.0 | 81.2 | 320 | 64 |

The time at 9 ms is an extrapolation endpoint, not a new measurement. Both late nulls also passed all 320 with zero early readings; the stack got 319. At offset 2 the 12-point affine fit got 319, the 48-point version 320, and the stack 320. Clock jumps defeated the forecast again: swapping early clock assignments gave 274/320 with the primary affine fit at offset 0. [All conditions](../data/results/coupled_cassette/synchrony_20261216/windows.csv) and [one-channel controls](../data/results/coupled_cassette/synchrony_20261216/control_windows.csv).

## The sampling reversal

[R308](CASSETTE_SYNCHRONY_TURN_PROTOCOL.md) retained two readings a quarter-cycle apart in each of the nine cycles. [R309](CASSETTE_SYNCHRONY_SIGN_PROTOCOL.md) then kept **one signed real sample per cycle**. The four schedules were the first bin, smallest nominal absolute slope, largest absolute slope, or largest absolute amplitude. Choose bins on the empty model before observing any query. Nominal trajectories and calibration use the same chosen bins. A real sample is not an inferred complex phasor.

Under the largest background mass the real steep bridge was worst without correction (253/320), yet deleting the single timing direction gave 320/320, versus 315 at quiet times. That reversal motivated the [R310 primary test](CASSETTE_SYNCHRONY_VALIDATION_PROTOCOL.md). It **did not fully transfer**. All 128 unseen assemblies used the largest installed mass. The independent drift case has no extra jitter. The two jitter columns add independent, bounded uniform per-sample timing errors at each pickup, using the same normalized draws at both levels. The shared-clock column uses the first pickup's offset and rate for both sites. Counts are correct out of 640, `Complete` is out of 128 in the independent drift case. A dash means no second receiver to synchronize. All rows use 12 bits; no clipping.

| Reader | Total reads | Shared | Drift | 50 ns | 250 ns | Complete | Arrays (B) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Steep bridge | 18 | 640 | 509 | 510 | 507 | 36 | 2489 |
| Steep timing null | 18 | 635 | 633 | 635 | 624 | 122 | 2241 |
| Peak timing null | 18 | 639 | 640 | 640 | 640 | 128 | 2241 |
| Fixed signed with rate fit | 42 | 640 | 640 | 640 | 620 | 128 | 3045 |
| Fixed quadrature stack | 36 | 640 | 640 | 640 | 640 | 128 | 7097 |
| After, peak signed split | 9 | - | 640 | 640 | 639 | 128 | 1065 |
| After, quiet quadrature split | 18 | - | 640 | 640 | 640 | 128 | 2265 |

`Peak timing null` was a comparison, not the frozen primary. Its shared-clock miss and its earlier 316/320 on the largest R309 background rule out claiming a universal pass. The 36-read fixed stack is a useful conservative control on the final cohort. The fixed signed rate fit used 24 early and 18 late conversions. It failed 20 decisions with 250 ns jitter, leaving 110 complete fixtures and 104 clearing every margin. An affine model of two smooth clocks is not a model of 18 unrelated sample errors. See [all validation settings](../data/results/coupled_cassette/synchrony_20261216/services.csv) and [per-fixture decisions](../data/results/coupled_cassette/synchrony_20261216/validation.csv).

## What the null costs

At the steep times, the uncorrected 131 errors in the primary clock condition were 92 false reports, seven missed loads and 32 location errors. Removing one timing direction eliminated the first two categories. The **seven remaining wrong sites** were all diagonal reversals across six assemblies. Four identical errors persisted even with the shared clock. Perfect synchronization would not undo a projection that threw away contact information.

[R311](CASSETTE_SYNCHRONY_LOSS_PROTOCOL.md) measured the fraction of squared *odd receiver signal* in that direction, summing squared lengths before taking the ratio. These are not fractions of force, mechanical energy or mutual information. For audit only, compare the same empty plate at independent versus common clocks, the same empty plate with versus without 250 ns extra jitter, and the four loaded observations versus empty at the same clocks. The live reader never gets those counterfactuals.

| Signed slots | Clock mismatch (%) | Jitter (%) | Contact (%) |
|---|---:|---:|---:|
| Fixed | 97.99 | 13.66 | 12.41 |
| Quiet | 42.21 | 16.16 | 10.16 |
| Steep | 98.61 | 15.89 | 10.53 |
| Peak | 94.51 | 34.94 | 4.77 |

Keeping the null only for detection and restoring the intact difference for location gave 601/640 steep; adding the 24-read affine correction for location gave 639/640. This diagnostic intervention is not an independent validation. Timing and load contrast overlap differently in different sampling geometries. [Signal fractions](../data/results/coupled_cassette/synchrony_20261216/fractions.csv) and [split intervention](../data/results/coupled_cassette/synchrony_20261216/hybrid_windows.csv).

## Decision

- Keep the common vibration as a **relative timing witness**, not a replacement for all clocks. The schedule still needs known bins, calibrated receivers and a trigger. Earlier and later roles can be different: rapid motion reveals timing, while a peak sample can preserve load contrast with less timing sensitivity. This is a design lead, not a general law.
- For source-off sensing, keep the 36-read stack as the paired reference. The 18-read peak timing null deserves another independent test, not a promotion based on one table. If probing at 5 ms is allowed, keep the one-receiver nine-read peak split and 18-read quiet split as direct controls. They do not have to estimate a second clock. No performance claim about continuous operation, LLMs, storage or an actual instrument.
- [R312](CASSETTE_SYNCHRONY_COST_PROTOCOL.md) charges one matching installation acquisition and one cycle per use for each design. The real peak null ends its final nominal bin at gate +3.75 ms, or at most 4.0 ms from arrival, before clock and compute delays. The fixed stack ends at +3.771 ms. Early estimates must use data available by 4.5 ms. The table lists deployed coefficients and slot schedules without optional caches, not host memory. The pair pays for two simultaneous receiver and filter chains. There is no converter power, phase stability, shared clock cost, firmware, latency, continuous reset or complete hardware price measurement. See [91 deployment bills](../data/results/coupled_cassette/synchrony_20261216/cost.csv).
- The additive margin is conditional on fixed installed calibration and the actual model mismatch and conversion in each trial. Each real record has radius $10^{-4}\sqrt{24}$, with two independent early and two late records when used. Include the induced gain of the complete estimator and late map. A passing margin does not cover arbitrary timing jumps, future mode changes, quantizer transitions or real ADC noise.

**Next physical question:** can we change the excitation so that a delay and a contact point in different directions *before* we discard anything? Compare a single shaped, center-symmetric burst with the present cosine at matched duration, peak and integrated squared force. Choose using only the nominal plate, test diagonal distinctions on fresh asymmetric plates and price any new drive conditioning. Give the same opportunity to the ordinary one-pickup control. This tests whether geometry and the drive can separate the two effects, rather than relying on a correction after they overlap.

[Numerical inventory](../data/results/coupled_cassette/synchrony_20261216/inventory.json) | [Offline runner](../analysis/cassette_synchrony_study.py) | [Lab diary and reproduction](lab_diary_20261216_synchrony.md).