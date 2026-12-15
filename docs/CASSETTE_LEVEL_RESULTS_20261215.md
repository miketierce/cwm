# R183-R193 | When can two inputs share a reading?

**One physical reading can carry three useful answers in this simulation.** On the previous nine-resonator tile, the frozen model gives the same veto mask for `G` and for `A` together with `G`. The smaller `A` mask is already contained in the `G` mask. We can let those signals overlap deliberately. One weighted pickup and two thresholds distinguish neither, `A` without `G`, and `G` with or without `A`. With two other pickups this returns the complete word for the `?` ending. This is a measured quantity in a numerical model, not a hardware measurement.

**It does not follow that three independent bits fit in a single eight-level reading.** The allowed input strengths alone rule that out for the tested class of quadratic measurements. Even with a second, delayed correlation, all 400 tested delays had a legal collision. At 27.5 us an actual decoder recovered seven of the eight patterns *if the eighth is excluded*.

**The new encoding reduced readout cost but did not beat the direct receiver.** The optimistic 260x plate design with 8-bit conversion cost 51.19 nJ per correct 31-bit word, versus 69.01 for its original split binary design, 55.61 for the previous four-group plate option and **17.96** for one shared electronic capture. The best plate design still failed on more than half the singleton probes under a -1 um side shift with the allowed offsets. No build.

[Previous study](CASSETTE_SPATIAL_RESULTS_20261215.md) | [Question and contract](CASSETTE_LEVEL_PROTOCOL.md) | [Figure](../data/results/coupled_cassette/level_20261215/level.png) | [Inventory](../data/results/coupled_cassette/level_20261215/inventory.json)

![Different model answers collide in one work reading; overlapping G and A+G readings need the same answer; two lag coordinates and full service prices](../data/results/coupled_cassette/level_20261215/level.png)

Top left: black dots are nominal readings. Each interval varies one common gain from rest plus the final meter error. Top right: the stronger, independent-gain guarantee including unknown phases, other tones and older motion. The dashed lines are fixed decision boundaries. Bottom left: a finite set of legal gains at zero phase, not a distribution; the ring marks a common reading allowed for patterns 6 and 7. Bottom right: complete simulated service at 1 pJ per converter sample and 1 uW drive, not the restricted seven-state example.

## R183 | Same answer or lost answer?

Keep the frozen R160 first greedy model. A public ending and 1-4 possible predecessors specify a set of alternatives. For each of 31 possible lengths of the final run, one bit says whether **any** alternative invalidates the corresponding default. The word is the bitwise OR of the predecessors' stored exception masks. A clear bit licenses that default. A veto does not identify a replacement or prove a model call is necessary. No new training or calls saved are credited. This is the hypothetical [R176 set job](CASSETTE_SPATIAL_PROTOCOL.md), not a claim about observed text or a natural language sensor.

One pre-existing burst contains distinct 72-136 kHz integer-grid tones. Each amplitude is 0.5 times an independent gain from 0.882 to 1.122. Unknown phase, fixed 4 ms drive every 4.568 ms. The Q300 tile has a single total force and local velocity taps. Weight the velocities **before** integrating twice their mean product with the common voltage over [3,4] ms. Assume an ideal linear plant, proportional force, exact timing, no loading and +/-0.02 final scalar error after amplification. There is no free signal normalization, digital support vector or knowledge of the arriving IDs.

For the `?` illustration hold `A` (85 kHz) present. Independently add `Q` (101 kHz, weight 1), `G` (91 kHz, weight 2), and newline (72 kHz, weight 4). A weighted mean with 63x gain accounts for the nine-way force division and normalization by seven. The eight full answers differ. At unity gain and zero phase the smallest separation was 0.209898. Yet eight of the 28 pairs have intersecting allowed reading intervals even with just a **common** gain change; seven pairs need no meter error at all.

For instance, `A+G` at gain 1.103639 and `A+G+Q` at gain 0.897179 both give 0.568056 before rounding. Their words are 536870904 and 536870905. More ADC bits cannot distinguish identical analog values. With independent gains, phases, earlier writes and the final allowance, the conservative scalar intervals certify a four-pattern subset, codes 0, 1, 3, 6. That is not a guarantee of decoding arbitrary inputs into four desired labels. [Centers](../data/results/coupled_cassette/level_20261215/scalar.csv) | [Pairs and gains](../data/results/coupled_cassette/level_20261215/collisions.csv) | [Conservative ranges](../data/results/coupled_cassette/level_20261215/anchors.csv)

## R184-R185 | A gain limit before digitization

This argument applies to one fixed, continuous real quadratic reading of a linear system from rest, including energy or a correlation of two linear signals. It also applies to a nonnegative magnitude whose square is such a reading. It does **not** establish a limit on an arbitrary nonlinear measurement, ratio, phase angle or vector of measurements.

For any fixed support and amplitudes, average the scalar over independent phases. Cross terms between tones and double-frequency phase terms average to zero. The result is a sum of per-tone coefficients times squared amplitudes. This average is itself an attainable value: a continuous real function on the connected phase torus takes every value between its minimum and maximum. Distinct inputs need not use identical phases. A common background with fixed amplitudes adds the same constant to these attainable values. This is an existence argument, not an instruction to average repeated bursts.

Suppose two optional tones require four different answers for neither, either alone, and both. Subtract the background constant and normalize the minimum squared amplitude to one. Let the absolute coefficients be $0<x\le y$ and let $r$ be the ratio of maximum to minimum power. A zero coefficient already loses a distinction.

* Same sign: avoiding intersection between the singleton ranges requires $y>rx$. Keeping the larger singleton separate from the pair requires $x+y>ry$.
* Opposite signs: with contributions $x$ and $-y$, both together span $[x-ry,rx-y]$. To miss zero requires $y>rx$; to miss the negative singleton range $[-ry,-y]$ also requires $x-ry>-y$.

Both cases require $r<y/x<1/(r-1)$, hence $r^2-r-1<0$. The actual range gives

$$r=(1.122/0.882)^2=34969/21609=1.61826091 > (1+\sqrt{5})/2=1.61803399.$$

The positive numerator of $r^2-r-1$ is 236,959 over $21609^2$. This golden-ratio boundary comes from two inequalities, not a material resonance, a universal constant of the model, or a guarantee of success below the boundary. It is close to the chosen gain limit, so do not extrapolate to a regulated source.

**61 of 65 endings** have an explicit anchored pair requiring these four distinct answers. An anchor with two tones is unnecessary for this search: removing one of its tones can only expose more differences between optional masks. A separate same-sign argument with three pairwise incomparable masks already rules out a signed scalar on 52 endings. The four not excluded by these tests are `.`, `:`, `i`, `v`; lack of a witness is not certification. For the three independently controllable R182 flags, any two already create the forbidden square with the fixed 85 kHz anchor.

[Bound protocol](CASSETTE_LEVEL_BOUND_PROTOCOL.md) | [Signs](CASSETTE_LEVEL_SIGN_PROTOCOL.md) | [Exact ratio](../data/results/coupled_cassette/level_20261215/ratio.csv) | [Incomparable columns](../data/results/coupled_cassette/level_20261215/signs.csv) | [Four-answer witnesses](../data/results/coupled_cassette/level_20261215/squares.csv)

## R186 | Deliberately keep a collision

On the same `?` tile, `A` vetoes lengths 14-29 and `G` vetoes 4-29. Their 31-bit contributions are 536862720 and 536870904. The latter already contains the former. Combine just those two velocities at 1:3, with 36x gain and one product/integration. The guaranteed ranges include up to four total tones and other valid predecessors, not merely the eight anchored cases.

| Input membership | Minimum | Maximum | Contribution to the word |
| --- | ---: | ---: | ---: |
| Neither | -0.02242 | 0.09476 | 0 |
| A without G | 0.15240 | 0.39948 | 536862720 |
| G without A | 0.48661 | 1.00767 | 536870904 |
| A and G | 0.66155 | 1.31112 | 536870904 |

Use cutoffs 0.123535 and 0.442871; minimum margin 0.028771. A 1:-3 orientation also passes, with margin 0.026809. Both first pass at eight bits on the tested signed [-4,4) nearest-step converter grid. The overlap of the last two ranges is harmless. Neither orientation retains a sufficient guarantee with additional 0.02 scaled RMS error at **both** multiplier inputs.

To get the entire word, retain the original `Q` and newline pickups and thresholds, routing each positive decision to its **full** column. Just reusing the old output straps lost two singleton contributions because two group readers are no longer present. Both signs now deliver all 546 nominal and stressed words for this ending, including all eleven reachable words. Under -1 um side error the negative orientation fails one of four endpoint pairs with both tones present; the positive orientation fails one singleton. These are numerical counterexamples, not production statistics.

[Protocol](CASSETTE_LEVEL_TERNARY_PROTOCOL.md) | [Intervals](../data/results/coupled_cassette/level_20261215/ternary.csv) | [ADC sweep](../data/results/coupled_cassette/level_20261215/depths.csv) | [Complete tile](../data/results/coupled_cassette/level_20261215/example.csv)

## R187-R188 | What a second reading buys

Keep the original 1:2:4 weighted velocity $v$. Each simultaneous observation uses a real, available copy of the terminal $u$:

$$X=2\langle u(t)v(t)\rangle,\qquad Y=2\langle u(t-\tau)v(t)\rangle.$$

This is **two** real integrators and one delay, not a single phase reading or a universal quadrature angle for a mixture. Sweep all 400 delays from 2.5 us through 1 ms in 2.5 us steps. Use the same actual gains on both coordinates. Simple rectangles initially certified at most four patterns by signed $X$, four by radius, three by angle and five by using both rectangle coordinates. The angle test declines boxes containing the origin. The prescribed rectangle selection gave 232.5 us, not the best delay for the tighter test.

Project the paired quadratic forms along 64 directions **before** bounding uncertainty. For delay phase $p_i$ on input tone $i$, the two real sidebands contribute conjugate factors. A normal $(a,b)$ scales the prior projection bound on that tone by $|a+b p_i|$ and charges $0.02(|a|+|b|)$ in final errors. Diagonal contributions use the worst power endpoint, instantaneous off-diagonal terms use $2|z_i z_j|\le |z_i|^2+|z_j|^2$, and the previous-release envelope covers all earlier slots. Different pairs may use different separating lines. A mutually separated subset is a **lower** bound on how many patterns a reader can tell apart if others are excluded.

Independently, at each delay try 512 actual from-rest inputs: anchor gain one, zero phases, and seven allowed gains per optional tone plus absence. A pair at distance at most 0.04 in each coordinate admits the same observation within the two independent 0.02 errors. Excluding such pairs gives an **upper** bound. The nearest witnesses were re-integrated from real waveforms: 1,600 scalar values, maximum discrepancy below $1.2\times10^{-13}$.

* Every tested delay has an explicit collision. Even the largest required common midpoint correction among the nearest pairs is only 0.015077 per coordinate. No downstream precision can recover all eight on this grid and pickup.
* At 17 delays both tests give exactly seven. At the shortest, **27.5 us**, codes 0-6 are separable if code 7 is prohibited. A legal code 6 and code 7 can both give (1.436470, 0.265689), with offsets at most 0.002876 per axis. This is not a way to detect and reject code 7.

[Delay protocol](CASSETTE_LEVEL_PHASE_PROTOCOL.md) | [Joint bounds](CASSETTE_LEVEL_JOINT_PROTOCOL.md) | [Polar and rectangle counts](../data/results/coupled_cassette/level_20261215/delays.csv) | [All 400 collision records](../data/results/coupled_cassette/level_20261215/joint.csv)

## R189-R191 | Scale to all endings

There are 10,376 distinct nested mask pairs counted within endings, with at least one in 64 endings. This is a logical opportunity count, not the number of disjoint physical pairs. Retain the R178 split geometry, force, branches and unpaired gates. Only disjoint groups with strictly nested nonzero output masks may share a meter. For each candidate check both polarities of a 1:3 weighted sum before integration. Normalize by the number of taps and cap gain at 65x or 260x. For the circuit bound the previous motion of independently switched branches separately. One final read error on a combined meter, not one per simulated internal signal.

Group all legal sets into neither, at least one smaller member without a larger member, or at least one larger member. Bound the required member plus the worst remaining contributions up to four distinct IDs. Keep a pair only if both rounded thresholds have strictly positive margins. Choose a maximum-cardinality disjoint matching, then maximize summed integer margin. This is optimal for the offered certified pairs, not all analog encodings. For the 8-bit variant, keep that pairing only if its calibrated code intervals are disjoint for different outputs. Otherwise reinstate the two original binary readers before arrival. No rematching or free late fallback.

| Design | Readout | Paired | Meters across endings | Mean per burst | nJ/word |
| --- | --- | ---: | ---: | ---: | ---: |
| Glass 65x | Two cutoffs | 89 | 2,887 | 44.42 | 67.80 |
| Glass 65x | 8-bit | 22 | 2,954 | 45.45 | 68.68 |
| Glass 260x | Two cutoffs | 1,241 | 1,735 | 26.69 | 52.11 |
| Glass 260x | 8-bit | 1,186 | 1,790 | 27.54 | 51.19 |
| Electrical current sum | Two cutoffs | 679 | 1,289 | 19.83 | 43.51 |
| Electrical current sum | 8-bit | 613 | 1,355 | 20.85 | 43.55 |

The original glass bank has 2,976 split binary readers. Pairing at 260x and two cutoffs removes 41.70% of them. The circuit starts with 1,968 settings, not that many independent electrical branches. At 65x, 65 of the 89 analog pairings have margin no greater than 0.005; treating a second comparator as exact is a meaningful assumption. The higher gain has no added power penalty in this favorable model.

**Correctness and cost.** Seven paths including the adaptive reference returned all **58,956** on-grid full words each under the R179 nominal and stressed replay. This is verification with bounded final errors and known probes, not measured reliability. Prices use only the original 16,640 balanced queries: startup, 4.568 ms cadence, standby, configuration, shared source and tap, 1 nJ per live meter, both masks and thresholds, an extra mix byte and steering, and either a 0.10 nJ extra comparator or an actual conversion and local bit work. At the 1 pJ/sample reference price, 8-bit conversion is cheap enough to offset some restored binary channels at 260x. The direct reader spends 17.96 nJ in 1.001 ms. Resonant readers finish in 4.001 ms. Every glass option loses against the least costly tested electrical alternative at all four conversion prices with paid or free drive. At 1,000 pJ/sample electrical current summation beats a sampled FFT path, so do not charge a converter to every alternative.

**Physical sensitivity.** On a common -1 um change, the nominal 260x 8-bit option produces an incorrect final word for 2,131 of 4,160 legal singleton probes at some tested amplitude and meter offset, including 1,263 with zero offset. A separate 0.1% added mass gives 156 failures. The 65x analog option gives 942 and 63 respectively. The electrical resonance-shift tests are different perturbations and are not a comparative tolerance estimate. No build recommendation follows from nominal success.

[Bank protocol](CASSETTE_LEVEL_BANK_PROTOCOL.md) | [Service ledger](CASSETTE_LEVEL_SERVICE_PROTOCOL.md) | [Pair graph counts](../data/results/coupled_cassette/level_20261215/tiles.csv) | [Thresholds and masks](../data/results/coupled_cassette/level_20261215/channels.csv) | [Actual installations](../data/results/coupled_cassette/level_20261215/installed.csv) | [Replay](../data/results/coupled_cassette/level_20261215/replay.csv) | [Failures](../data/results/coupled_cassette/level_20261215/stress_summary.csv) | [48 bills](../data/results/coupled_cassette/level_20261215/costs.csv)

## R192-R193 | Precision is not free

**Restricted decoder:** at 27.5 us, the seven-pattern subset first retains a sufficient projected gap at ten bits on each axis, on the specified signed [-4,4) grid. Snap the 21 separating lines to fixed coefficients and thresholds at 1/32768 resolution. A candidate must win all six of its pairwise comparisons. The smallest nominal certified margin is 0.001864. All 112 probes passed at nominal dimensions, including both-axis error corners. With unchanged decoding, +1 um, -1 um and +0.1% mass broke 21, 17 and 15 respectively; 16 of the -1 um failures occur without meter error. These are probes, not probabilities. The restricted full answer is a 7-entry lookup. Two integrators, delay, conversion, decision logic and storage cost 23.90 nJ per restricted word versus 14.30 for three selected electrical coefficients. Neither figure is a bill for arbitrary endings.

**Lower bound:** even if each fixed meter could deliver a perfectly reliable ternary digit, the R176 word counts require a mean of four such readings, versus 6.03 binary. With common charges and those ideal meters only, 16.675 nJ looks promising. Keeping just the required reference and one configuration command raises it to **18.675 nJ**, already above the 17.957 nJ direct path, even with free drive, extra thresholds, storage and all further local logic waived. Four-level meters lower that hypothetical floor to 17.952 nJ, leaving under 0.005 nJ for everything waived. This is conditional on the fixed-read interface and illustrative prices; it is not an information-theoretic prohibition on other hardware, variable-depth decisions or a different job.

[Audit protocol](CASSETTE_LEVEL_AUDIT_PROTOCOL.md) | [Seven-state test](CASSETTE_LEVEL_DECODER_PROTOCOL.md) | [Finite resolution](../data/results/coupled_cassette/level_20261215/precision.csv) | [Fixed lines](../data/results/coupled_cassette/level_20261215/boundaries.csv) | [Decoder stresses](../data/results/coupled_cassette/level_20261215/decoder.csv) | [Restricted costs](../data/results/coupled_cassette/level_20261215/restricted.csv) | [Floors](../data/results/coupled_cassette/level_20261215/floors.csv)

**Rule to keep:** permit physical ambiguity only within a class of inputs that require exactly the same output. For a next test, ask whether the consumer needs the entire word before paying for it. If a single veto is enough to stop work, compare the price of a staged decision with early exit on both paths, including the cost of a second read when the first is inconclusive.

## Reproduction

[Measurement bounds](../simulations/cassette_level.py) | [Witnesses](../analysis/cassette_level.py) | [Compiler](../analysis/cassette_level_bank.py) | [Readers](../analysis/cassette_level_service.py) | [Decoder](../analysis/cassette_level_decoder.py) | [Ledger](../analysis/cassette_level_cost.py) | [Runner](../analysis/cassette_level_study.py) | [Tests](../tests/test_cassette_level.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_level_study --output "$out/level"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

Seeds 20261217 for the shared input schedule and 20261218 for the restricted decoder. The runner verifies the R182 chain and refuses existing folders. Independent checks of all three full mask maps, both axes of every nearest collision and all 48 bills. Two final runs byte-identical, 25 input and 24 output hashes. 672 offline tests passed.