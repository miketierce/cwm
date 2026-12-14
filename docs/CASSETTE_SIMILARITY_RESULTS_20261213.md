# Clocked similarity before conversion | 2026-12-13

**Decision: keep the three-way analog flag as the workload. Hold fabrication.** At the same total modeled drive, a two-path sign code suppressed the previous frame enough to remove the earlier 2.5 ms idle gap in most cases. Its useful output is **exact / one sign away / farther**. The same result is possible by alternating separate paths. An ideal signed electronic accumulator was at least as good, with less sensitivity to prior frames. There is no demonstrated cost or accuracy advantage for glass.

![Echo reduction, near-match pass counts, held-out similarity distributions and stale-reference stress](../data/results/coupled_cassette/similarity_20261213/similarity.png)

A and B use the [frozen screens](CASSETTE_SIMILARITY_PROTOCOL.md). C illustrates a new uniform stream, with two modeled paths, 5% symmetric receiver mixing, drift on the first path and the revised analog decision boundaries. D stresses the gain between calibration and decision. **A case passing does not mean it made no mistakes.**

## What was tested

The [last study](CASSETTE_HISTORY_RESULTS_20261213.md) found that every false trigger was one sign away from the template or its inverse. Keep that original exact task, and ask a second question: would the same physical projection be useful if one wrong sign were acceptable? The unknown phase pattern must originate **after** the reference tap. If the controller knows the bits, XOR, count differences and compare directly.

The [wire and evolving field](lab_diary_20261211_coupled_cassette.md#L9) play different roles. The wire schedules launches and a known calibration word. The glass model adds changing complex contributions from the present and preceding words. A square-law detector and thresholds make the decision. The controller holds the template; the plate is not storing an eight-bit word or implementing a new material nonlinearity. The [November closeout](CLOSEOUT_202611.md) stands.

- **Archived:** first and later [October 29](lab_diary_20261029.md#L430) long-drive responses on Plate D, same mount. The first grounded run ranks 73,727 Hz highest by weakest weighted slot / noise. Six early responses set the weights. Eight later responses are separate filter estimates; held receiver quiet RMS 1.96 mV. Early decay fit: 1.279 ms, 17.7% relative complex error on the later tail. No measured short coded bursts, dual-path devices or physical detector are claimed.
- **Simulated:** `++-+---+` or its inverse, 200 us bursts at 250 us spacing, one 400 us Hann envelope centered 350 us after the last burst. The 2.5 ms base frame already includes the read aperture. Each symbol has +/-10% amplitude and 0.5 us RMS equivalent phase error. Unknown signs, additive noise and drift are synthetic. Keep 16 earlier frames, measured-window differences plus a modeled extension beyond 2.5 ms. Include the original and 1.5x tail lifetimes, and a separate combined shift of 141 ppm, 8.1% lifetime and -7.4% amplitude, based on [diary scales](lab_diary_20261027.md#L53), not a measured joint perturbation.
- **Denominators:** 8 estimates x 2 drift settings x 2 tails x 3 input seeds = 96 paired cases per primary arm and gap. Each seed shuffles 68 copies of the 256-word dictionary (17,408 unknowns), not a favorable mix of positives. One known pilot precedes each block of 68. No test refit. Repeated seeds, gains, tails and bands are stresses on one archived setup, not independent devices, probabilities or field error rates.

## R19. Reject the old field

Let $u_{n,k}$ be the projected field left at tick $n$ by frame $n-k$. Split each launch across two lanes with amplitude factors $1/\sqrt{2}$. Give the second lane sign $(-1)^n$ and undo that sign at reception before combining with the same normalization. With identical paths the result is

$$
y_n=\sum_{k\ge0}\frac{1+(-1)^k}{2}u_{n,k}=u_{n,0}+u_{n,2}+u_{n,4}+\cdots .
$$

The newest word survives. **Odd-age echoes cancel; even-age echoes do not.** This does not empty the glass. The length-eight Golay pair has zero *summed aperiodic autocorrelation* at nonzero lag, but this workload has different unknown words each frame and cannot wait for a complete repeated-code correlation. It does not guarantee cancellation at each tick. The test is specific to this streaming use, not a rejection of Golay coding in general.

| No extra idle, original thresholds | Median old-field reduction | Exact | Near | Three labels | Five distances |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single path | Reference | 0 | 0 | 0 | 0 |
| Plain matched split | 0 dB | 0 | 0 | 0 | 0 |
| Golay pair | 1.31 dB | 0 | 0 | 0 | 0 |
| Alternating, matched | 14.34 dB | 94 | 90 | 96 | 56 |
| Alternating, unequal | 12.85 dB | 94 | 90 | 96 | 56 |
| Alternating, sum powers only | Not a field sum | 93 | 90 | 96 | 8 |
| Signed accumulator | No old state | 96 | 96 | 96 | 96 |

Each count is out of 96. Reduction is RMS amplitude vs a plain split at the same cadence. The matched case went from 15.15-17.76 to 2.18-4.55 mV modeled residual. All 96 alternating cases at either mismatch cleared 6 dB and stayed within 1 dB on the present signal. **Only 90/96 also cleared the original near-match gate.** A single path with 2.5 ms extra idle reached 90/96. The unequal primary arm uses the same capture with the other tail lifetime and a relative +5% gain, +5 degree phase. Two actual separable paths have not been demonstrated. Adding the two powers retains odd-echo energy while removing its interference with even echoes; it is a useful control, not the same operation.

## R20. Which distinctions survive?

For signs $x$ and template $w$, define $d=(8-|w^Tx|)/2$. Ideal normalized intensities for 0 through 4 sign differences are 1, 0.5625, 0.25, 0.0625 and 0. The classes contain 2, 16, 56, 112 and 70 words. The near flag includes the first **two** classes, 18/256 for uniform data. Their thresholds were fixed at adjacent squared-level midpoints. Inversion is deliberately indistinguishable.

- **Exact and near:** require >=95% recall in each positive class and <=1% false accepts in each other class, plus >=95% precision for near. The six near misses above were all one drifted response estimate: 1.31-1.63% of two-error words triggered. The three-label screen requires >=95% recall per class; it is less stringent than the binary false-accept tests. Predicting all five distances did not survive the grid. The matched, alternating arm's median five-class macro-recall of 98.91% masks the weakest class.
- **Extra projections:** read the same field at 350, 440 and 530 us after the last burst. All current-frame taps remain inside the archive. Fit a linear mixture of pilot-normalized intensities to all 256 ideal training words, with no test labels. The training weights were 0.9961, 0.0024, 0.0012. Neighboring noise correlation was 0.714 for the overlapping Hann windows under a white-noise approximation. Against the first reading alone at the same slower cadence, the median paired macro-recall change was **+0.0003 percentage points** without a gap. Reject the extra 180 us and two extra readings for this estimator, not all multiple projections.
- **Controls:** absent field, newest symbol only and incoherent sum of individual symbol powers stayed within five points of 50% balanced accuracy on the original binary tasks. In contrast, knowing just the count of positive signs can reach 86.6% exact and 74.3% near balanced accuracy because this template is balanced. A high headline score alone would be misleading. The field controls are synthetic, not a replacement for disconnected pickup data.

## R21. What crosses the boundary?

The primary 3-bit intensity quantizer (range 0 to 1.25 times the preceding pilot intensity) improved both binary screens to 96/96 for alternating lanes, while failing the five-level screen. The improvement was a **threshold shift**, not information created by quantization. On fresh streams the first two decisions were reproduced exactly by two comparisons of a single pilot-relative intensity $r$:

| Value | Decision |
| --- | --- |
| $r\ge0.80357$ | Exact or inverted match |
| $0.44643\le r<0.80357$ | One sign away |
| $r<0.44643$ | Farther |

Use the unrounded boundaries $1.25(4.5/7)$ and $1.25(2.5/7)$, not rounded constants. The original thresholds were 0.78125 and 0.40625. Each comparison can equivalently scale the stored pilot instead of dividing. These revised boundaries are **post hoc** and do not erase failed primary cases.

| Resource, excluding common front end | Extra idle | Unknown frames/s | Information needed before deciding |
| --- | ---: | ---: | --- |
| Single path, guarded | 2.5 ms | 197.1 | One intensity and held pilot |
| Three time apertures | 0 | 367.7 | Three intensities, three reference values and weighted sum |
| Alternating code | 0 | 394.2 | Two coherent paths and a signed combiner, then one intensity |
| Alternate routing | 0 | 394.2 | Two isolated paths, one active per frame, switched readout |
| One-step echo prediction | 0 | 394.2 | One complex reading retained and subtracted from the next |
| Ideal electronic control | 0 | 394.2 | Eight uncertain phase inputs, signed accumulation, intensity and pilot |

The split uses the same sum of squared command magnitudes (3.353 normalized units per word), not the same electrical consumption. Alternating routes give each path a 5 ms revisit time without coherent summation. For identical noiseless paths this is mathematically the same even-age filter. It buys throughput by adding a path. A near-only flag exports one bit per decision (about 394 bit/s at base timing); three labels require two fixed bits (about 788 bit/s). These are **output payloads only**. Two thresholds, a stable reference store, timing, analog multipliers, detector bandwidth and routing are not free. If the envelope is formed from digitized samples in software, no pre-ADC savings have been shown. The electronic control can export the same bits.

## Fresh challenges

**Independent random traffic.** Three new streams of 34,816 unknowns each, with 2,496, 2,436 and 2,384 near targets. Two pilots precede 136 unknowns, one per parity, with both pilots' wakes retained. Each path pairs a different capture estimate with the other tail scale, a +5%/+5 degree relative offset, and optionally 5% or 20% symmetric output mixing. Stress one path with the diary shift. Scores use the preceding pilot of the same parity. These are not two independently measured devices.

| No extra gap, revised thresholds | Exact and near both pass / 96 | Worst positive-class near recall | Minimum near precision | False positives / stream | Misses / stream |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single | 0 | 62.40% | 92.71% | 24-136 | 605-838 |
| Predict previous complex field | 92 | 93.84% | 97.88% | 0-50 | 12-132 |
| Coded split, 5% mixing | 96 | 98.44% | 99.92% | 0-2 | 7-33 |
| Routed, 5% mixing | 96 | 97.15% | 99.13% | 0-21 | 7-61 |
| Electronic accumulator | 96 | 99.62% | 100% | 0 | 6-8 |

The powers-only result and alternate routing mean the coded detector is not a unique physical operation. With the original thresholds the coded split on this challenge already passed 96/96; changing them reduced the maximum false alarms from 14 to 2 but increased maximum misses from 4 to 33. This challenge changes both lane profiles and pilot calendar, not just seeds. A single sign-alternating path alone passed neither screen. The electronic predictor subtracts the preceding complex observation times a training-only coefficient (0.1320 + 0.0262i), including its noise. It is a serious one-path alternative.

**Calibration limits.** A +0.02 intensity threshold offset left coded 5% mixing at 96/96, but reduced routed 5% to 89/96 and routed 20% to 60/96. A separate hypothetical voltage step after both pilots, held across their entire block, left coded, routed and electronic controls at 96/96 for +/-1%. At -3% they scored 94, 72 and 96; at -8% all scored zero. At +8% the results were 9, 7 and 96. The step is not a measured subsecond gain jump. A pilot that misses a change can move the class boundaries in the wrong direction.

### Challenge the inferred physics

1. **Older echoes are uncertain.** Only three of eight later captures supported even three complete first-echo pulse differences beyond the old 2.5 ms scoring grid. Across those nine points, complex prediction error relative to the raw-derived vector norm was 91% for the nominal tail and 80% for the slower tail. Some differences approach the noise scale. Replacing those taps still gave 18/18 for the 5% coded and routed near tests, but does not validate the unobserved rest of the tail. Suppression in dB and projected throughput are conditional.
2. **Independent edges.** A short burst inferred from a rising response is the difference of two starts; a falling response uses the opposite difference. From 20 eligible later starts per carrier, the mean shape errors vs the archived stop profiles after removing a diagnostic scalar gain were 5.2%, 6.5%, 6.6% and 16.6% in increasing frequency order. The highest band missed the exploratory 10% agreement check. The diagnostic fit was not used to set detector weights. Substituting each 73.73 kHz start separately for current-frame taps gave 240/240 joint passes for coded and routed 5% mixing, 236/240 guarded, 0/240 unguarded and 240/240 electronic. These use three more random streams and the **same extrapolated older fields**. With +0.02 threshold displacement, routed fell to 220/240. Starts and stops are different observations of the same apparatus, not a physical burst test.
3. **Two frequencies on one plate?** Re-demodulating the held single-tone records at the other carrier gave median off-band RMS 1.94 and 2.48 times quiet, not proof of independent bands. Model alternating 73.73 and 90.58 kHz words, using both calibrated response sets, the continuous carrier phase at each burst edge and an extrapolated off-band tail. Both directions must pass. Without an added gap, near-match counts were 855/864 with cross-band terms removed, 824/864 with the modeled terms and 368/864 at three times that amplitude. With 1 ms extra idle these were 864, 864 and 763, at about 282 unknown frames/s. The 864 settings combine all 8 x 9 response pairs, two drift and two tail conditions and three seeds. Neither a jointly excited stream nor the extrapolated off-band pickup has been measured.

## Next decision

The promising primitive is **a polarity-invariant proximity flag for a known analog waveform**, not an eight-symbol memory. It only makes sense where the application wants that flag and the signs are not already known electronically. The one-reading ternary result is stronger than the evidence for any specific hardware arrangement. Do not order an extra channel on this evidence. The ideal signed accumulator is the current accuracy reference and would itself need a costed analog input path.

Before extending the design, require measured, clocked short-burst **sequences** with a guard sweep and independent nearer/farther decoys. Measure the residual at least one full revisit later, both frequency orders, analog pilot droop, switching transients, and a matched disconnected electrical-only path. Reject acoustic attribution if the dummy retains the relationship. Compare a single-path held-complex subtraction, switched paths and a signed electrical integrator with the same converter, calibration and output costs. The critical question is whether the acoustic sum saves enough work *before* conversion to pay for a second path or channel. No apparatus has been operated or ordered.

## Reproduce

Use the local hash-matched raw archives and the workspace environment. Choose fresh output folders for each run. The final command regenerates the gain comparison and chart in those folders.

```sh
.venv/bin/python -m analysis.cassette_similarity_study --output /tmp/cwm-similarity/main
.venv/bin/python -m analysis.cassette_similarity_challenge --output /tmp/cwm-similarity/fresh
.venv/bin/python -m analysis.cassette_similarity_bands --output /tmp/cwm-similarity/bands
.venv/bin/python -m analysis.cassette_similarity_rise --output /tmp/cwm-similarity/rise
.venv/bin/python -m analysis.cassette_similarity_report --study /tmp/cwm-similarity/main --challenge /tmp/cwm-similarity/fresh
.venv/bin/python -m pytest tests/test_cassette_similarity.py tests/test_cassette_history.py tests/test_cassette_deadline.py tests/test_cassette_exchange.py tests/test_cassette_relational.py tests/test_cassette_preflight.py tests/test_coupled_cassette.py -q
```

Records: [criteria](CASSETTE_SIMILARITY_PROTOCOL.md), [input hashes and settings](../data/results/coupled_cassette/similarity_20261213/manifest.json), [primary scores](../data/results/coupled_cassette/similarity_20261213/summary.csv), [full confusion tables](../data/results/coupled_cassette/similarity_20261213/cases.csv.gz), [fresh challenge](../data/results/coupled_cassette/similarity_challenge_20261213/summary.csv), [late samples](../data/results/coupled_cassette/similarity_challenge_20261213/late.csv), [stale reference](../data/results/coupled_cassette/similarity_challenge_20261213/gain.csv), [startup comparison](../data/results/coupled_cassette/similarity_rise_20261213/agreement.csv), [startup scores](../data/results/coupled_cassette/similarity_rise_20261213/summary.csv), [carrier stress](../data/results/coupled_cassette/similarity_bands_20261213/summary.csv).