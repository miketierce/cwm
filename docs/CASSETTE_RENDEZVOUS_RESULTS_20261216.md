# R328-R346 | Can a wave subtract its own past?

2026-12-16. Offline simulation following [R313-R327](CASSETTE_FLIGHT_RESULTS_20261216.md), parent `e2d9ef6`. The tensioned filament is hypothetical. This is not a measurement on glass, a clock standard, a new nonlinear interaction or a hardware efficiency result.

**Travel time can arrange a fixed comparison before digitization.** Send the same signed sequence down two different paths with opposite signs. If their travel times differ by 13 slots, the current value and the inverted value from 13 slots ago arrive together. The pickup sees a difference. In the modeled two-source geometry, four late samples and a single calibrated gain met the 0.05 absolute-error requirement on **128 of 128** new assemblies under the base drift model. With three times the additional drift, one assembly had a real failing input.

**The simpler implementation matters.** Balancing two ordinary source amplitudes also passed the base test. By reciprocity, a single ordinary source and a weighted electrical difference between two receivers did exactly as well as the balanced two-source design. A single physical source and one pickup using an inverted reflection came close, but did not fully transfer: 95/96 at the stiffer support, 27/96 at eight times its compliance. The 17-word electronic ring was both faster and more accurate if continuous acquisition is allowed.

![Four programmed arrivals, source shapes, independent guide results and sensitivity to a compliant reflecting end](../data/results/coupled_cassette/rendezvous_20261216/rendezvous.png)

The upper left shows the four intended meetings in the nondispersive limit. Both sources actually emit every slot; only the eight contributions of interest are drawn. The upper right shows the two actual force shapes for a unit input coefficient, including the opposite signs and half shares. The bottom panels show error bounds, not laboratory data or probabilities of field failure.

## The changed job

The last experiment sought eight original amplitudes from two periods of history. Here the [registered task](CASSETTE_RENDEZVOUS_PROTOCOL.md) is narrower. For four consecutive slots report

$$d_j=\frac{x_j-x_{j-13}}2,\qquad j=0,1,2,3.$$

For instance, earlier values $(0.8,-0.2,0.1,0.4)$ and recent values $(0.8,0.4,-0.3,0.4)$ give $(0,0.3,-0.2,0)$. Equal motion is deliberately suppressed. An output near zero does not mean either source was quiet. A detector could use such a residual to ask what changed in a repeated process. This operation does **not** generally let us recover either original value. It is a two-tap difference filter, not a multiplication, an arbitrary memory address or a replacement for a processor.

- All 76 input amplitudes are independently in [-1,1]. The eight relevant slots are 0..3 and -13..-10. The other 68 unknowns remain present. The input grid is external: 83.333 us slots on a nominal 48 kHz timing base. A cue marks the end of slot 3, the receiver and fourth-order 12 kHz filter start from zero 41.667 us later, and the acquisition deadline is 666.667 us after the cue. The guide and attachments are already moving. The ADC is signed 12-bit over [-1.05,1.05), with an additional bounded error of 1e-4 of positive full scale.
- The [resource comparison](CASSETTE_RENDEZVOUS_COST_PROTOCOL.md) is simultaneous receiver chains and late conversions, requiring all four outputs within 0.05, no earlier electronic history capture and a known deadline. There are no skipped queries. The digital reference gets its own efficient schedule and its own continuous acquisition cost.
- A control with preset *linear* scalar measurements cannot guarantee all four answers with three readings. In the four-dimensional subspace where each earlier value is the negative of its recent partner, the four desired differences are independent. Three linear readings leave a null direction. Scaling it to unit maximum produces two opposite histories with the same three measurements. We verified [1,024 explicit omissions](../data/results/coupled_cassette/rendezvous_20261216/missing.csv) on the ordinary and shaped schedules. This lower bound does not cover adaptive measurements, a prior on the inputs or an analog computer doing other operations before readout.

## From delay to subtraction

**R328-R331.** On the [ideal path](CASSETTE_RENDEZVOUS_READ_PROTOCOL.md) the previous 72 and 216 mm taps were 12.5 slots apart in travel time. Moving the near pickup to 66.24 mm made it exactly 13. The maximum residual for a common unit input column fell from 0.41175 to below 3e-15. A sum retains common values and erases opposite ones. For the aligned difference, even all 29 readings cannot guarantee the common values. That loss is the intended operation. Eight selected single-stream readings gave a change bound of 0.000420, essentially the same as eight per stream separately. A four-peak schedule missed at 0.06524. See [geometry](../data/results/coupled_cassette/rendezvous_20261216/geometry.csv) and [nominal bounds](../data/results/coupled_cassette/rendezvous_20261216/nominal.csv).

To start the cold receiver on a lobe boundary we moved both sites back one tick to 63.36 and 213.12 mm (22 and 74 ticks). A [compensated pulse](CASSETTE_RENDEZVOUS_SHAPE_PROTOCOL.md) was designed to produce a compact sin-to-the-sixth response and leave the receiver filter at rest. It worked on the ideal path. Giving the unshaped pulse the [same phase search](CASSETTE_RENDEZVOUS_PHASE_PROTOCOL.md) was important: the ordinary sin-squared pulse's four-reading one-gain bound fell from 0.07263 to 0.00528, versus 0.00235 for the compensated pulse. The latter needed substantially higher readout gain and up to 36 kHz within-slot harmonics instead of 12 kHz. A finite-duration pulse is not band-limited.

**R332-R335.** Replace the ideal guide with a linear, tensioned, bending filament with distributed damping and all passive point loads present before wake. [Model and Green function](CASSETTE_RENDEZVOUS_FILAMENT_PROTOCOL.md) and [cold filter](CASSETTE_RENDEZVOUS_CAUSAL_PROTOCOL.md). In the nominal 10 um diameter example, the long-wave speed is 138.24 m/s, corresponding to 42.04 MPa modeled stress; the normalized mass time of 1 us corresponds to about 47.77 ng per port. The group travel advantage of 36 kHz over the long-wave timing across the gap is 43.01 us, versus 5.13 us at 12 kHz. Such little loads and this much dispersion cannot be assumed negligible. They are not specifications for purchased parts.

With one source and two loaded pickup sites on the same side, an installed four-weight fit at the ideal timings gave a bound of 0.04665 for ordinary but 0.12506 for the filter-reset pulse. The ideal reset no longer reset the whole system. We then placed two signed sources on opposite sides of one velocity pickup. At the same nominal 10 um, 1 us mass times, normalized drags 0.02 and distributed damping 30/s, fixed ordinary timings and a four-weight fit missed at 0.05208. We solved the three coupled forces, not two independent unloaded motions. Maximum reciprocal mismatch was 4.58e-16 in the [port study](../data/results/coupled_cassette/rendezvous_20261216/ports.csv). Reversing the two force signs merely reverses the output; summing them or driving only the near port loses information for this task. [Sign controls](../data/results/coupled_cassette/rendezvous_20261216/polarity.csv).

## Design for the whole path

**R336-R339.** A [linear program](CASSETTE_RENDEZVOUS_DESIGN_PROTOCOL.md) chose source coefficients and a single receive scale for each sampling phase on the nominal loaded guide. Each port uses at most half the ordinary envelope pointwise. It can change sign. Harmonic shaping is an additional source requirement, not free preprocessing of an arbitrary mechanical event. Fixed balance alone reduced the near drive to about 95.65% of its ordinary half share. The `two36` choice gave the largest nominal margin among the opposed alternatives; it also relied on a larger gain. The tables report normalized force and digital bounds, not acoustic energy or transducer power.

| Opposed program | Sample phase (ticks) | Gain before ADC span factor | Nominal bound |
|---|---:|---:|---:|
| Ordinary | 4.1250 | 1.24568 | 0.051461 |
| Balanced | 4.1250 | 1.30234 | 0.030777 |
| Same shaped pulse | 2.0000 | 17.43510 | 0.046273 |
| Independent 24 kHz | 3.4375 | 6.64773 | 0.023534 |
| Independent 36 kHz | 3.5625 | 6.61001 | 0.019921 |

In the [first 96 draws](CASSETTE_RENDEZVOUS_CHALLENGE_PROTOCOL.md), `two36` met 94/96 all-input bounds before calibration. Settings 30 and 61 actually failed at 0.050566 and 0.051102 on signed examples even though one random history per setting passed throughout. Removing any one of the four modeled error groups repaired each case. A [single installation pilot](CASSETTE_RENDEZVOUS_PILOT_PROTOCOL.md) also worked on those known cases. The pilot sends known opposite values on the two groups and measures four signed readings to determine **one gain**. No live pilot, live fit or true parameter access. These 96 are diagnostic for calibration; they are not the principal validation.

## Independent validation

**R340-R341.** On [128 further installations](CASSETTE_RENDEZVOUS_VALIDATION_PROTOCOL.md), use the same frozen programs. Perturb speed, length, diameter, loss, masses, drag, timing, filter and drive/readout gains. Include independent +/-0.25 us input displacements and +/-50 ns sampling jitter. Install first, then introduce additional drift. The 3x stress triples the additional changes, not the original assembly deviations. These are paired trials, not a second independent population. `Pass` counts settings where all four outputs meet the bound for the entire signed input cube, all allowed live and pilot ADC errors, without overload or a late sample. `Reads` for the ring are values accessed from ongoing capture. `Worst` is the largest error bound at base drift with one pilot.

| Reader | Reads | Pass, no pilot | Pass, one pilot | Worst | Pass, pilot and 3x drift |
|---|---:|---:|---:|---:|---:|
| Ordinary | 4 | 11 | 16 | 0.061290 | 23 |
| Balanced | 4 | 104 | 128 | 0.040726 | 127 |
| Independent 24 kHz | 4 | 119 | 128 | 0.038508 | 125 |
| Independent 36 kHz | 4 | 123 | 128 | 0.032829 | 127 |
| Electrical weighted difference | 4 | 104 | 128 | 0.040726 | 127 |
| Separate, eight per pickup | 16 | 0 | 3 | 0.062874 | 2 |
| Separate, all | 58 | 127 | 128 | 0.036373 | 123 |
| Digital ring | 8 | 128 | 128 | 0.010681 | 128 |

The electrical and balanced rows are a reciprocity check, **not two independent wins**. A center source and two weighted velocity pickups have the same response as two weighted forces and one pickup when loads, timing and transduction match. A fixed QR subset is not an optimum over all 16-read schedules. The full pair's ability to retain both responses is not free; it also makes it useful for jobs other than this one subtraction.

At triple drift the primary one-pilot bound on fixture 59 was 0.050832. Explicit [ADC-bin analysis](CASSETTE_RENDEZVOUS_BIN_PROTOCOL.md) found permitted pilot and query perturbations with output index 3, code 310 and error 0.050787. This is a real counterexample in the model; it is not an inference from a loose bound. [All service settings](../data/results/coupled_cassette/rendezvous_20261216/services.csv), [individual rows](../data/results/coupled_cassette/rendezvous_20261216/validation.csv) and [bin certificates](../data/results/coupled_cassette/rendezvous_20261216/bins.csv).

## One input and its reflection

**R342-R345.** Could the wave supply its own second copy? On a semi-infinite guide a perfect [pinned end](CASSETTE_RENDEZVOUS_IMAGE_PROTOCOL.md) inverts the reflected wave. An odd image satisfies zero displacement and zero bending moment; both the source and pickup loads also have images. There is no force generator at the image. A [spring and damper](CASSETTE_RENDEZVOUS_END_PROTOCOL.md) at a freely rotating end change that phase. We did not assume a clamped end or an extra echo-free short plate.

None of the 154 nominal ordinary-pulse, one-gain configurations reached 0.05. With the pickup shifted 0.36 mm to 75.24 mm from the pin and the source fixed at 138.24 mm, the best ordinary case reached 0.053234. Shaping that single source for the whole path brought it to **0.038411**. The nominal end was a perfect pin. A separate matched extension beyond the source is an assumption, not included in the 138.24 mm occupied interval.

The [third cohort](CASSETTE_RENDEZVOUS_RETURN_PROTOCOL.md) used 96 new installations. The stiffer support had nominal $Z/k$ uniform from 0 to 0.25 us; the paired softer support multiplied that value by eight. These are one-pilot results out of 96 at each setting. No support-specific retuning. Only the shaped row requires the shaped single input. Every random example in the table passed; the all-input test is much stricter.

| Reflected design | Reads | Stiffer pass | Stiffer worst | Softer pass | Softer worst |
|---|---:|---:|---:|---:|---:|
| Ordinary, single gain | 4 | 0 | 0.066651 | 0 | 0.084457 |
| Shaped, single gain | 4 | 95 | 0.050462 | 27 | 0.070064 |
| Ordinary, full decoder | 29 | 93 | 0.057444 | 19 | 0.103188 |

At the stiffer end, fixture 83 produced a signed input with error **0.050450** on output index 2 (ADC code 351). The extra compliance was not a detail: the failure count increased dramatically. The two-source, weighted electrical and ring controls each passed 96/96 with one pilot on the same new draws. [Response records](../data/results/coupled_cassette/rendezvous_20261216/reflected.csv), [summary](../data/results/coupled_cassette/rendezvous_20261216/return_services.csv) and [verified failing inputs](../data/results/coupled_cassette/rendezvous_20261216/return_bins.csv).

## What the numbers mean

For a normalized measurement matrix $H$, signed change selector $P$, and fixed decoder $W$, the sufficient error on component $j$ is

$$\|(WH-P)_{j,:}\|_1+(10^{-4}+1/4096)\|W_{j,:}\|_1.$$

Check clipping separately. The pilot reciprocal has two reachable endpoints; taking the larger bound is sufficient by convexity. The nominal lower bound uses opposite histories that produce the same ADC record. A failed upper bound by itself is not proof of failure. The scalar bin audit tests the attainable range at each quantized word and reconstructs actual pilot and query histories at the worst one. The bounds apply to the tested matrices, not every material or clock parameter. [Numerical resolution checks](../data/results/coupled_cassette/rendezvous_20261216/fine.csv) did not change the primary decisions.

**Resource decision.** The shaped opposed design uses two continuously available synchronized launches, one velocity pickup, one cold filter, a four-value calibration, four late reads (six packed bytes), a stored phase and gain, and four real rescalings. Nominal last sample is cue +449.219 us before processing; if continuous digitization while awake is required, charge 20 bins, not four. The 276.48 mm occupied span excludes the matched extensions. Balancing ordinary pulses, or its one-source electrical reciprocal, takes cue +460.938 us with less waveform burden. The [resource ledger](../data/results/coupled_cassette/rendezvous_20261216/cost.csv) counts 68 alternatives. Coefficient arrays exclude drivers, model fitting, precision of generated pulse shapes, clocks, hardware, sample storage and settling. No actual build, throughput, energy or cost crossover was measured.

For digital inputs, **use the direct subtraction**: a 13-slot circulating delay and four outputs, or the earlier 17-word ring (26 packed bytes at 12 bits) and four subtractions at the cue. For a native physical signal where earlier digitization is expensive, compare a continuously updated analog hold bank as well. An analog bridge on two delayed taps can perform exactly the weighted operation studied here. The physical proposition is to arrange ages before recording; it does not make ordinary arithmetic impossible electronically.

**Next question:** can the single-source reflection use the support as a measured part of the filter? Test a second, timing-sensitive calibration quantity alongside gain. Keep the direct control and the physical loads. Freeze the waveform before testing whether one adjustable sampling phase can compensate independent end changes on new guides. A gain pilot cannot undo a phase change. An uncontrolled native input still needs an ordinary-waveform control, and a new pilot must earn its charge.

[Simulation runner](../analysis/cassette_rendezvous_study.py) | [Numerical inventory](../data/results/coupled_cassette/rendezvous_20261216/inventory.json) | [Lab diary and reproduction](lab_diary_20261216_rendezvous.md).