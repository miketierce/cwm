# R289-R301 | Can the plate establish its own reference?

2026-12-16. Offline simulation, following [R274-R288](CASSETTE_INNOVATION_RESULTS_20261215.md) at `2c840f7`. No laboratory data were taken. The simulated plate is not the [November apparatus](CLOSEOUT_202611.md).

**Yes, conditionally.** Observing the empty plate *during this shot* helped predict what a receiver would have seen had no contact occurred. With one pickup and no drive after preparation, 36 late readings alone got 942 of 960 decisions right. Adding 48 earlier readings, without changing the late measurements, gave 960. With two pickups, the difference between mirror sites supplied a second kind of reference. Its sign was useful only while we kept track of the phase of the motion shared by both pickups.

**The requirement matters.** If driving just after the arrival interval is allowed, use the one-pickup after-drive control: 36 readings, one cycle, 960/960. Neither passive schedule beats it on samples or preparation. If the drive must remain off **through readout**, the comparison changes. A prior cycle can supply a moving field and a usable reference without another applied pulse. The plate is still vibrating; source-off does not mean mechanically undisturbed.

![Timing, reflection, held-out assembly errors and sampling phase](../data/results/coupled_cassette/presignal_20261216/presignal.png)

The first panel shows one held-out trajectory, on time, with the underlying simulated trace in gray. The second shows the ideal smallest load with its mirror. In the third panel the 72-sample late-only row is the registered timing joint reader, not the better static split control given below. The fourth reuses the same assemblies to probe clock sensitivity.

## The comparison

The [service question](CASSETTE_PRESIGNAL_PROTOCOL.md) is how many scheduled windows get an accurate answer with the source off during the required interval. A complete window here means a fixture for which all five alternatives (empty and each of four mirror sites) are correct without overload. It is not five independently sampled installations or an online promise to know whether the answer was right. Failed windows remain in the denominator. No selective acceptance in the main comparison.

One normalized 3 kHz cycle starts at 0 ms, ending at 0.333 ms. Contact can occur at 4.75-5 ms, once, on a previously empty plate. The alternative starts from rest with one cycle at 5 ms. All schedules observe within 5-6, 6.25-7.25 and 8-9 ms. The temporal design uses the same receiver at (12,12) mm for both records. The spatial design adds a simultaneous pickup at (30,12) mm. The earlier record ends by 4.5 ms. The first forecast tried the last 48 samples only; the final distributed designs span the coast from the first sample after release to the end of that record.

The [held-out protocol](CASSETTE_PRESIGNAL_VALIDATION_PROTOCOL.md) froze the alternatives before drawing 192 new assemblies. The table uses signed 12-bit conversion of calibration and live inputs over [-16,16), a common unknown sample offset uniform in [-1,1] us after installation, and the strongest registered modal stress. No clipping. `Correct` is out of 960; `Complete` and `Off through read` are out of 192. All correct entries in these selected rows also cleared the fixed-calibration additive-error margin. The latter column requires *both* correctness and the stricter source schedule. Array bytes exclude the optional cache.

| Reader | Pickups | Early | Late total | Correct | False | Missed | Wrong site | Complete | Off through read | Array bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Passive timing joint | 1 | 0 | 72 | 945 | 3 | 0 | 12 | 177 | 177 | 3264 |
| Passive static split | 1 | 0 | 72 | 956 | 3 | 0 | 1 | 188 | 188 | 3616 |
| Passive static split | 1 | 0 | 36 | 942 | 12 | 0 | 6 | 175 | 175 | 3040 |
| Forecast | 1 | 12 | 72 | 959 | 1 | 0 | 0 | 191 | 191 | 5440 |
| Forecast | 1 | 48 | 36 | 960 | 0 | 0 | 0 | 192 | 192 | 10336 |
| Forecast | 1 | 48 | 72 | 960 | 0 | 0 | 0 | 192 | 192 | 10912 |
| Stacked pair | 2 | 0 | 72 | 960 | 0 | 0 | 0 | 192 | 192 | 7520 |
| Signed mirror | 2 | 0 | 72 | 960 | 0 | 0 | 0 | 192 | 192 | 5536 |
| After timing joint | 1 | 0 | 36 | 960 | 0 | 0 | 0 | 192 | 0 | 2688 |
| After timing split | 1 | 0 | 36 | 960 | 0 | 0 | 0 | 192 | 0 | 2688 |

[All 156 settings](../data/results/coupled_cassette/presignal_20261216/windows.csv) | [36 cost records](../data/results/coupled_cassette/presignal_20261216/cost.csv) | [held-out draws](../data/results/coupled_cassette/presignal_20261216/unseen.csv) | [per-assembly outcomes](../data/results/coupled_cassette/presignal_20261216/validation.csv) | [direct alternatives](../data/results/coupled_cassette/presignal_20261216/controls.csv).

The primary 12+72 plan did **not** transfer perfectly. Fixture 39 reported site 2 on an empty plate, including in floating point on time. Redistributing the same 84 readings as 48+36 passed; these were separately specified alternatives, not a repaired primary. At stride four the nominal last sample bin ends 3.9375 ms after the gate, at most 4.1875 ms from contact before clock and compute delays. The passive design has already spent 5 ms preparing. No latency advantage demonstrated.

## Reference in time

1. **Do not discard the waveform.** [R289](CASSETTE_PRESIGNAL_PROTOCOL.md) reconstructed 144 empty continuations with peak errors below 5.7e-12 against R288. [R290](CASSETTE_PRESIGNAL_VETO_PROTOCOL.md) tried to veto abnormal shots. Under strong stress a scalar mismatch admitted 27 of 48, including both false reports (12 and 47), while refusing 21 good fixtures. The physical residual gate refused all 48. Even hindsight thresholds excluding every error retained just 13 and 27 respectively. A rejection is not a correct classification.
2. **Predict a signed deviation.** [R291](CASSETTE_PRESIGNAL_FORECAST_PROTOCOL.md) differentiated each empty oscillator through the filter. Let $X$ be the early real response sensitivities and $Y$ the corresponding late complex sensitivities, scaled by the declared drift ranges. For current early values $x$, installed values $x_0$, and actual late phasors $y$, use

   $$K=YX^T(XX^T+\lambda I)^{-1},\qquad y_{\rm corrected}=y-K(x-x_0).$$

   Apply the original one-anchor calibration and delete the two common late frequency and damping directions. The final reader separates detection from location. Only the *predicted change* in the empty response is subtracted. Neither the later true empty signal nor the future label enters the estimate. This is a digital linear estimator built from nominal physics; the plate does not compute an inverse.
3. **Distinguish clock from drift.** The original predictor repaired both known false alarms (238 to 240 correct) and the projected empty RMS fell from 0.04041 to 0.01691. A common-only estimate left both. On the [next 96 assemblies](CASSETTE_PRESIGNAL_CHALLENGE_PROTOCOL.md), the original forecast fixed three location errors (477 to 480 on time, floating) but fell to 474 with both records 1 us late, 451 with 12-bit conversion too. A late final record alone still gave 480 floating. [R293](CASSETTE_PRESIGNAL_CLOCK_PROTOCOL.md) added the time derivative of the actual filtered coast as a common column and used the stronger registered regularization, $\lambda=100B^2$ for $B=10^{-4}\sqrt{24}$. A velocity-like receiver gain term is not a general time shift. Twelve distributed early readings passed all six diagnostic clock/converter combinations before failing once on R299.

The main witness for a useful early record is the comparison with the **same late samples**. At 36 late reads, 48 early ones removed 12 false reports and six swaps in the held-out shared-clock 12-bit run. It does not follow that 48 readings identify 672 independent modal perturbations. The forecast needs the predictable part of the later observation, and assumes the change is already present during the prefix.

## Reference in space

[R294](CASSETTE_PRESIGNAL_MIRROR_PROTOCOL.md) combined the two calibrated channels. The empty centered field is even under reflection and the mirror difference is odd. The old location rule projected out the common empty direction, then took absolute inner products. That made opposite sites indistinguishable: **all 384 loaded trials tied** on the original 96-fixture, nine-cycle bridge. The joint reader retaining the whole bridge gave 462/480. The ordinary 288-sample two-site stack already gave 480/480.

[R295](CASSETTE_PRESIGNAL_SIGN_PROTOCOL.md) kept one complex coordinate $c$ of the sum along the ideal empty direction, plus the nine complex differences $d$. Score the odd direction $v$ of a loaded template relative to its own common phase by $\operatorname{Re}(\overline c\,v^H d)$. A shared complex gain scales scores by a positive factor, whereas reflecting the contact reverses the difference. The sign restores the distinction without estimating a new phase for every site. A vanishing reference leaves a tie. This raised the nine-cycle bridge to 480/480; keeping only three or four cycles gave 471 and 407 on time, floating.

[R296](CASSETTE_PRESIGNAL_APERTURE_PROTOCOL.md) kept all nine cycles but took four readings per cycle on each channel. In R299 the 72-sample bridge and stack both passed the shared clock; the bridge had a larger minimum normalized margin (0.005975 vs 0.000417). With one channel shifted alone the stack failed once in each direction; the registered bridge passed both, with minima only 0.000296 and 0.000264. The full 288-sample bridge missed two locations on fixture 149 in the shared 12-bit test. A larger input cannot remove information, but the decoder can.

[R300](CASSETTE_PRESIGNAL_INTERLEAVE_PROTOCOL.md) verified that averaging all four sparse phasors before calibration returns the full-rate phasor within 2e-15. They agree for a pure carrier but not for these broadband transients. On the same 192 fixtures with 12-bit conversion, using the correct template for each interleave:

| Offset in cycle | Common shift | First only | Second only |
|---:|---:|---:|---:|
| 0 | 960 | 960 | 960 |
| 1 | 960 | 921 | 921 |
| 2 | 960 | 888 | 886 |
| 3 | 954 | 916 | 911 |

Each number is correct out of 960, not a new independent cohort. The first selected timestamp matters. At offset 2 with only the second clock shifted there were 49 false reports and 25 swaps. **Do not interpret this as a lower-rate ADC always working better.** This comparison selects samples after a 12 kHz fourth-order analog filter, with no new anti-alias filter. See the [reconstruction audit](../data/results/coupled_cassette/presignal_20261216/identity.csv) and [interleave outcomes](../data/results/coupled_cassette/presignal_20261216/interleave.csv).

## Fair controls and limits

- [R297](CASSETTE_PRESIGNAL_RETRY_PROTOCOL.md) charged an extra burst on the moving, now loaded plate. The correct late record is passive motion plus the loaded step pulse before conversion, not a reset. At 1 us late both vetoes fired on all 96 diagnostic assemblies, giving 476/480 (two misses, two swaps), only 475 above the margin at 12 bits. The switched service also needs both banks and three installation cycles, 336 conversions. See [retry ledger](../data/results/coupled_cassette/presignal_20261216/retry.csv).
- [R298](CASSETTE_PRESIGNAL_DIRECT_PROTOCOL.md) gave the one-pickup control its own unloaded time direction and tested joint and split decisions. It starts at the scheduled gate, not on the unknown impact. The most economical passing control in the stated comparison needs no early record, but drives from 5 to 5.333 ms. Both schedules have no applied force strictly inside the arrival interval. Only the pre-drive stays off through observation.
- [R301](CASSETTE_PRESIGNAL_COST_PROTOCOL.md) charges one installation acquisition with the same sample count and one cycle for each fixed schedule. Squared normalized force integrates to 1/6 ms per cycle, **not** electrical or mechanical energy. The example arrays include a shared demodulation kernel, calibrated map, template rays, prefix and prediction matrix where applicable. The 48+36 plan needs 432 real-by-complex forecast products. The mirror pair needs two simultaneous calibrated receivers and filters. Neither electronics nor atomic switching, gain stability, firmware delay, model fitting, scratch, throughput or real ADC performance are measured. No complete-module cost win was established.
- Query margins condition on the installed calibration. Each selected real record has its own $B$ ball. Late demodulation at stride $s$ costs $10^{-4}\sqrt{3s}$ times the map norm, with a further $\sqrt{2}$ on the joint two-channel map. Early prediction pays $B$ times the real-to-complex gain after calibration in addition. Tested rounding is not a distribution of ADC noise; margins do not cover arbitrary calibration drift, timing errors or model mismatch.
- This is a simply supported 42 x 90 x 0.1 mm model, 336 modes, fixed shapes. Center and pickup offsets, contact position, width, arrival velocity fraction, mass (0.001-0.05 modal), shared and independent gain changes, Q 270-330, common frequency +/-50 ppm, independent frequency +/-25 ppm and relative Q +/-5% are simulated stresses, not measured priors. Incoming velocity interpolates between stationary and locally comoving. No arbitrary arrival, repeated contact, communication or persistent memory result. It is a native sensing study, not an LLM benchmark.

## Next test

Can the plate supply a **timing reference shared by the receivers**? The quiet interval is available at both pickups. Estimate relative delay from their common empty motion before the earliest contact, then freeze that correction and keep the signed difference for the arrival. Compare against a shared hardware clock, independent channels, a later-only nuisance projection and the 36-sample post-drive control. Include a delay change after the last early sample and actual symmetry-breaking mode shapes: a pre-event reference cannot know a new disturbance that starts later. Charge the extra early readings and use fresh plates. No powered work is implied.

[Reproduction and decision log](lab_diary_20261216_presignal.md) | [runner](../analysis/cassette_presignal_study.py) | [inventory](../data/results/coupled_cassette/presignal_20261216/inventory.json).