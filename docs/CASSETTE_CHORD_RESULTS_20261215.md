# R164-R175 | Can one mixed signal flag any model exception?

**Yes in the nominal simulation, without a list of the arriving tones.** Feed the same mixture to several groups of plates. Measure how much of each group's motion is in phase with the input. A single pickup with this readout certified 932 of 1,201 nonempty exception masks by public row. With up to four pickups in parallel, every row passed. That is one burst and one output bit, **not** one meter on every row, four answers, or four avoided transformer calls.

**No demonstrated advantage for glass.** At the primary prices the four-group bank costs 23.38 modeled nJ per correct on-time bit. The cheapest plate hybrid costs 15.07; a direct electrical reader costs 12.57 and responds sooner. A small apparent lead at a higher converter price vanished when the electrical resonators also got a slot of rest. A common -1 um error to the plate sides gave explicit misses on 747 rows, 348 even without meter error. Do not build this layout.

[Preceding result](CASSETTE_RUN_GATE_RESULTS_20261215.md) | [Job and source](CASSETTE_CHORD_PROTOCOL.md) | [Figure](../data/results/coupled_cassette/chord_20261215/chord.png) | [Inventory](../data/results/coupled_cassette/chord_20261215/inventory.json)

![One ordinary mixture can move the collector more than one veto tone. In-phase work improves separation; manufacturing shifts and matching the electrical timing change the decision.](../data/results/coupled_cassette/chord_20261215/chord.png)

Top left: compare the two bars **within** each observable, not across units. Top right: sufficient bounds over the full nominal input contract. Bottom left: previously fixed cutoffs, not retuned after each change. Bottom right: cheapest priced analog-input service in each family, including fallback, after matching the rest policy. Prices, timing, transduction and tolerance responses are hypothetical. No recorded input, new training, hardware acquisition or fabrication.

## R164 | One bit worth defining precisely

The frozen R160 model supplies 2,015 public rows. A row fixes final symbol $b$ and run length $r$ from 1 to 31. Each possible earlier symbol $a\ne b$ stands for the complete 32-symbol input $a^{32-r}b^r$; exponents denote repetition. The row default is the most frequent first greedy answer over those 64 alternatives. A veto bit means the default would be wrong for that predecessor. Restore the 64 compressed ranks to the original 65 frequencies by skipping $b$. All 19,884 bits set in the masks agree with the [frozen exhaustive answers](../data/results/coupled_cassette/run_gate_20261215/images.npz).

Suppose an upstream producer already supplies a set $S$ of one to four possible predecessors of **that same row**, as one voltage. The question is whether $S$ intersects the row's veto set. A clear result licenses the default for every alternative. A veto says only that at least one alternative would make the default wrong. It does not resolve which predecessor occurred, or whether the alternatives agree on a different answer. The LLM was used to compile the predicate, not invoked online. This is a conditional ambiguity check, **not** an observed traffic pattern, arbitrary superposed sentences or an acceleration result for the earlier writer task.

There are 814 unanimous rows: return clear without sensing. The other 1,201 rows use 875 distinct nonempty physical frequency masks, widths 1 to 55. For width $m$ and set size $k$ there are $\binom{64}{k}$ possible sets and $\binom{64-m}{k}$ clear ones. Summed over the rows and sizes, **1,368,426,800 row/set pairs**, including 449,701,955 vetoes. These are counts, not billions of trials. [Domain](../data/results/coupled_cassette/chord_20261215/domain.csv)

All receivers get a public row address, frame clock and common unsplit signal, not its cardinality, IDs, phases or gains. Tone $a$ is at $(72+a)$ kHz. Independent arbitrary phases, peak amplitude 0.441-0.561 per tone, 4 ms on in each 4.568 ms slot. Four nominal tones together have the scaled RMS of one former unit tone. No free normalization by occupancy. Require exact grid, known isolated band and **one contribution per ID**. Two uncontrolled contributions at the same veto frequency can cancel identically, leaving the same voltage as a clean input. No receiver can undo that loss of information. An upstream encoder, if needed, would be additional work.

## R165-R167 | Use the drive as the reference

Start with the rounded R119 square drawings, the R121 common spring and one fundamental per plate. An enabled collector sees equal proportional forcing on every attached plate. The pickup is mean velocity with ideal gain equal to the number of distinct selected frequencies before read error. Use three identical parts for a singleton and two copies of each part for a pair to respect the solver's minimum width. All larger sets have one part per selected frequency. No externally supplied per-tone phase reference. The 1 ms read starts 3 ms after the drive opens.

**Why speed failed.** Off-resonance motion can be large. For Q300, row 31, a low-gain exception at ID 14 gave scaled RMS speed 0.425. Four high-gain ordinary IDs 63, 61, 64 and 38 gave 0.712. No high-means-veto speed threshold can accept the former and reject the latter. From-rest, zero-phase witnesses including the +/-0.02 read allowance rule out such a threshold on 456 rows. Another 651 rows are unresolved by the bound, not demonstrated failures. Only 94 pass it.

**What changed.** Let $u$ be the actual driving voltage and $v$ the amplified velocity. Instead of $\sqrt{2\langle v^2\rangle}$, read $2\langle uv\rangle$, with the mean over that last millisecond. This is a normalized proxy for in-phase input power, not measured watts or necessarily dissipated heat. For steady response $H$ and complex tone amplitudes $z$, exact integer cycles give

$$2\langle uv\rangle_{\rm steady}=\sum_{a\in S}|z_a|^2\operatorname{Re}H_a.$$

Different frequencies integrate orthogonally. Large motion in quadrature contributes little to this observable. On the same row and inputs, the readings become **0.186 for the exception and 0.085 for the ordinary chord**. That corrects the ordering from rest; it is not by itself a history guarantee. One Q300 port's bound still overlaps on row 31. Alternating two identical copies by absolute slot parity gives a sufficient clear upper limit 0.137945 and veto lower limit 0.153850, including meter allowance. The threshold is 0.145996. Both copies cost parts; only one is read per burst.

| Q | Speed certified | Speed counterexamples | One in-phase port certified | With extra errors on both taps |
| --- | ---: | ---: | ---: | ---: |
| 150 | 212 | 964 | 199 | 0 |
| 300 | 94 | 456 | 932 | 222 |
| 600 | 0 | 10 | 321 | 47 |

With Q300 and alternating copies the in-phase counts rise to 1,083 and 325. A long lifetime can improve isolated frequency resolution but leaves more motion on the next decision. Neither a failed bound nor an ideal calculation is a hardware measurement. [Speed protocol](CASSETTE_CHORD_PICKUP_PROTOCOL.md) | [Speed summary](../data/results/coupled_cassette/chord_20261215/rms_summary.csv) | [Witness pairs](../data/results/coupled_cassette/chord_20261215/velocity.csv) | [Power protocol](CASSETTE_CHORD_WORK_PROTOCOL.md) | [Rest slot](CASSETTE_CHORD_SPACING_PROTOCOL.md) | [Power bounds](../data/results/coupled_cassette/chord_20261215/power.csv) | [Summary](../data/results/coupled_cassette/chord_20261215/power_summary.csv)

### What the bounds include

For speed, combine the four largest allowed ordinary forced magnitudes in quadrature, and use the weakest single selected forced magnitude on the veto side. Charge the sums of the largest possible turn-on transients for each polarity, geometric older-motion envelope and one final 0.02 read error. Check witnesses using the real superposed waveform, including cross terms.

For power, write the real reading as the real part of $z^T Bz + z^*Az$ plus terms linear in $z$ from prior motion. Integrate both signs of every real harmonic and the damped modes. Symmetrize $B$ and take the Hermitian part of $A$. Around each real diagonal of $A$, allow the magnitude of the corresponding diagonal of $B$ and the sum of the three largest allowed off-diagonal entries of $|A|+|B|$. This follows from $2|z_i z_j|\le |z_i|^2+|z_j|^2$; no more than three partners are present. Use the worse amplitude endpoint for each signed bound. For a veto keep one required selected component plus up to three potentially negative contributions. For clear keep up to four positive ordinary contributions.

Project prior releases onto each possible current tone. Sum the four largest previous-tone contributions at the nearest allowed slot and a per-mode geometric envelope for all earlier slots. Earlier inputs may use all 65 frequencies. With two copies, spacing for each is at least two full slots; no reset. Add +/-0.02 final scalar error, round the midpoint on a 1/2048 grid, and require a strictly positive margin on both sides. The separate noisy-tap test also charges 0.02 scaled RMS on *each* multiplier input via Cauchy-Schwarz including the error product. Nominal proportional forcing, exact cutoff comparisons, sufficient headroom and negligible switching transients are assumptions.

## R168 | Partition the resonators, not the signal

Assign exception plates to groups by original tone ID modulo 2, 4 or 8. Each nonempty group receives **all** the tones. The controller chooses the groups from the public row, before hearing the input. One multiplier and integrator per live group, then digital OR. Share identical groups across rows. The group bounds allow all 65 tones, including the row's otherwise excluded final ID. A single uncertified group disqualifies the row from analog service. Unqualified rows use the paid electrical path from the start.

| Q300 groups | Rows certified / 1,201 | With noisy taps | Installed pickups | Plates | Reads per pass over active rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 990 | 257 | 976 | 8,938 | 1,717 |
| 4 | 1,201 | 295 | 1,840 | 13,294 | 3,815 |
| 8 | 1,201 | 354 | 1,247 | 5,482 | 6,586 |

Spacing neighboring resonances apart reduces ordinary-tone leakage within a collector. The four-group minimum nominal margin was 0.017386 after final meter error. Of its 3,815 reads, 663 were singleton groups, so some internal channels do test one particular frequency. On 710 rows no active group was a singleton. The output never requires a list of arrived IDs. Eight groups need fewer installed parts through sharing but many more active readings. [Group protocol](CASSETTE_CHORD_LANES_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/chord_20261215/lanes.csv) | [Wiring](../data/results/coupled_cassette/chord_20261215/routes.csv) | [Pickup guards](../data/results/coupled_cassette/chord_20261215/pickups.csv)

**The nominal pass is fragile.** Keep the original four-group thresholds and change every side by the same amount. At +1 um, 516 rows retained a sufficient bound and 528 had explicit missed-veto witnesses. At -1 um, 306 retained a bound and 747 had missed-veto witnesses. Of the latter, 348 already failed at zero meter error. Each witness applies the same legal selected tone to all active groups and takes the highest response relative to its own cutoff. Ordinary probes produced no false OR in these tests, not a general guarantee. Separately, 0.1% added mass retained all 1,201 four-group bounds. On the alternating single-pickup version it caused 103 explicit failures. These are discrete stresses, not tolerances or yield estimates. [Stress summary](../data/results/coupled_cassette/chord_20261215/stress_summary.csv) | [Group witnesses](../data/results/coupled_cassette/chord_20261215/lane_stress.csv) | [Single and paired port trials](../data/results/coupled_cassette/chord_20261215/stress.csv)

## R169-R170 | Direct controls and waveform replay

Two shortcuts fail. An ordinary singleton and a veto singleton have identical broadband energy. A complex mixer using the sum of the selected references can cancel two **different** selected frequencies with opposing phases after projection. On row 31, ordinary ID 4 alone and IDs 4, 0 and 1 with the selected pair opposed both gave essentially zero coherent reading. They require opposite decisions. This is different from two sources canceling at the same physical frequency: the distinct tones remain recoverable. [Examples](../data/results/coupled_cassette/chord_20261215/cancellation.csv)

* **Selected coefficients:** 140 real samples in 1 ms, signed 8-bit full scale 4. The isolated grid folds to bins 68 through 4, one per ID. Check the selected coefficients against 0.22. A scaled RMS aperture error of 0.02 and nearest quantization give at most 0.04210 absent, at least 0.39890 present. The worst allowed sample stays below the rail even with four aligned tones.
* **Pooled energy:** project onto the selected orthogonal Fourier subspace and threshold its norm. This charges perturbation once, not once per bin. With 5 bits, step 0.25 and another 0.005 arithmetic allowance, the limits are 0.20178 and 0.23922. Four bits lack this sufficient bound. The digital hardware may choose the cheaper of selected coefficients or FFT by public width. No comparison with a naive serial decoder is needed.
* **Continuous sign switches:** multiply by sign of cosine and sine separately at each selected frequency, integrate, scale each mean by $\pi/2$ and use quadrature magnitude. All higher odd harmonics lie outside the isolated band. Explicit transition integration over the 4,225 frequency pairs had maximum residual below $10^{-10}$. Including input, quadrature and final errors gives 0.07050 vs 0.37050. This option needs many simultaneous mixers, not an ADC.

Each schedule uses 2,015 rows, four chord sizes, and three constructed probes per size: closest ordinary IDs, one exception among ordinary IDs, and as many exceptions as fit. Some probes repeat. Run nominal and stressed, 24,180 decisions each, including 9,768 free-of-sensing row bypasses per schedule. Stressed inputs have strong ordinary tones, weak selected tones and arbitrary seeded phases or opposed selected pairs. Sampled receivers also get a concentrated 0.02 error. For the resonant readers the waveform-to-state map is computed from the full raw voltage span on this exact periodic grid. That is a solver shortcut, **not** an unpriced ADC inside a proposed analog reader. Propagate every port through idle slots. Compare both ends of meter error against the true OR from the dense frozen answers.

All 11 replayed configurations returned the correct bit on all **48,360 on-grid probes each**. This checks the implementation, not a field error rate. Common +100 Hz produced ten false alarms for the 5-bit pooled reader, none for the 8-bit reader. At +600 Hz, the pooled reader missed 404 and falsely flagged 4,200; the 8-bit reader missed 1,004 and falsely flagged 4,180. No off-grid result is claimed for the modal shortcut. [Replay protocol](CASSETTE_CHORD_REPLAY_PROTOCOL.md) | [Switch protocol](CASSETTE_CHORD_SWITCH_PROTOCOL.md) | [Decisions](../data/results/coupled_cassette/chord_20261215/replay.csv) | [Folded](../data/results/coupled_cassette/chord_20261215/folded.csv) | [Pooled](../data/results/coupled_cassette/chord_20261215/projection.csv) | [Switch](../data/results/coupled_cassette/chord_20261215/commutator.csv)

## R171-R175 | Charge the strongest direct alternative

The resource selected at R164 was supply nJ per correct on-time **bit** at a 4.568 ms deadline. Full 24,180-slot schedule, 1,000 nJ startup, 1 uW idle plus 1 pW per stored bit, 1 nJ per control operation, 1 pJ per local event. Both sides pay for band isolation, routing, active readout, support, and all fallback work. A resonant port is charged 1 uW for 4 ms, a shared terminal tap and each meter 1 uW for 1 ms. Allow 1 us after acquisition; active direct decisions finish by 1.001 ms and resonant decisions by 4.001 ms. The upstream signal is given equally to both. The prices do not include manufacture, and ideal passive inactive parts have no standby loss. [Full ledger](CASSETTE_CHORD_LEDGER_PROTOCOL.md) | [Bills](../data/results/coupled_cassette/chord_20261215/costs.csv)

At the base 1 pJ/sample, digital selection costs 12.57 nJ/bit, pooled-only 12.72, four-group plates 23.38 and eight-group plates 32.28. The cheapest plate hybrid uses one collector per certified mask (610 installed, 8,617 plates), sensing 932 active rows and routing 269 to the pooled reader for 15.07 nJ. If the source were **already a digital 64-bit occupancy word**, AND with the rank mask and test nonzero: 8.34 nJ on that different boundary. No credit for turning such a word into vibrations.

**An apparent crossover was not a material win.** The primary four-group device ties pooled-only at 128.74 pJ per sample. But a bank of 65 ideal series RLC branches can switch from the public mask and sum currents before reading the same in-phase quantity. With Q300 the four-lane circuit also certifies every active row, including independently bounded prior branch histories. Only 460 and 459 retain their bounds after common -0.1% and +0.1% frequency shifts respectively; neither technology's implementation is established. [Electrical protocol](CASSETTE_CHORD_CIRCUIT_PROTOCOL.md) | [Branch results](../data/results/coupled_cassette/chord_20261215/circuits.csv)

Both four-lane designs can use the common threshold 225/2048 nominally. For rows where the sum itself has a sufficient bound, one meter can replace several without reducing the number of excited ports. Counting rows already using one, this works on 691 plate rows and 659 electrical rows. Smallest additional plate margin 0.0000322. At equal loads the combined plate price 22.69 beats the combined circuit's 22.84 by just 0.15 nJ, erased by about 0.020 uW of extra unpriced load per driven plate port. Allowing one shared electrical source on combined rows puts that option at 20.39. Do not confuse reduced readout with reduced loading. [Common cutoff](CASSETTE_CHORD_SUM_PROTOCOL.md) | [Selections](../data/results/coupled_cassette/chord_20261215/combined.csv) | [Interim crossovers](../data/results/coupled_cassette/chord_20261215/crossings.csv)

**The decisive control was rest.** At 100 pJ/sample, a plate hybrid alternating between two copies appeared to win, 16.831 vs 17.364 for the original single electrical aggregate hybrid. Allowing cheaper electrical fallback on refused rows did not change this. But only the plates had been given a slot to decay. With the same legal current alphabet and rest policy, the electrical alternative certifies **1,139** rows vs **1,083** for the plates. That leaves 62 vs 118 rows needing digital acquisition, 104,160 vs 198,240 conversions per pass. The circuit costs **16.579**. It uses 130 switched branches; the plate hybrid needs 1,516 pickups and 28,108 plates. These are not interchangeable units of area or cost. The earlier favorable comparison remains archived. [Fallback check](CASSETTE_CHORD_FALLBACK_PROTOCOL.md) | [Alternate bills](../data/results/coupled_cassette/chord_20261215/fallbacks.csv) | [Before timing match](../data/results/coupled_cassette/chord_20261215/comparison.csv) | [Matched protocol](CASSETTE_CHORD_PARITY_PROTOCOL.md) | [Guards](../data/results/coupled_cassette/chord_20261215/parity.csv) | [Bills](../data/results/coupled_cassette/chord_20261215/parity_costs.csv)

| ADC pJ/sample | Best plate-based nJ/bit | Best direct nJ/bit | Direct choice |
| ---: | ---: | ---: | --- |
| 1 | 15.067 | 12.566 | Selected coefficients or pooled |
| 10 | 15.235 | 13.317 | Selected coefficients or pooled |
| 100 | 16.831 | 16.579 | Alternating circuit and pooled fallback |
| 1,000 | 21.999 | 19.433 | Alternating circuit and row-selected fallback |

Least costly tested implementation per family, nominal dimensions, 1 uW per driven load. With free incremental drive on **both** resonant families, the direct alternative also wins at all four sampled prices. The result is confined to the priced designs and these points, not a proof about all filters or every intermediate price. [Final matched comparisons](../data/results/coupled_cassette/chord_20261215/matched.csv)

**Keep the observable, not this layout.** Superposition can answer a set question directly when the desired quantity is nonnegative frequency-selective work. The decisive requirement for a physical application is a useful set-valued source and a lower complete cost than electrical current summation. A digital prompt alone supplies neither. No hardware recommendation.

## Reproduction

[Modal solver](../simulations/cassette_chord.py) | [Masks and guards](../analysis/cassette_chord.py) | [Replay](../analysis/cassette_chord_replay.py) | [Ledger](../analysis/cassette_chord_cost.py) | [Runner](../analysis/cassette_chord_study.py) | [Tests](../tests/test_cassette_chord.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_chord_study --output "$out/chord"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

Seed 20261216. Existing folders refused; the R163 dependency chain is verified. Two final runs matched byte for byte, 25 input hashes and 26 output hashes. Independent accounting covered 192 bills and 9,259 threshold checks. 631 offline tests passed.