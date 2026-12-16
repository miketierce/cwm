# R253-R273 | What does a receiver throw away?

2026-12-15. After [R246-R252](CASSETTE_RESTORE_RESULTS_20261215.md), local `53802aa`. [Lab diary](lab_diary_20261215_frame.md) | [Numerical archive](../data/results/coupled_cassette/frame_20261215/inventory.json) | [Separate CPU archive](../data/results/coupled_cassette/frame_host_20261215/inventory.json)

**Keep the individual cycles.** In a simulated rectangular plate, one fixed pickup distinguished an empty plate from a mass at any one of four known locations. On 64 new simulated assemblies it got **320/320** decisions right with nine signed cycle measurements, versus **248/320** after averaging the same 144 samples into three longer measurements. The information was in how the response changed while the field was building. The drive, pickup count, observation deadline and samples were identical.

**Do not call this a 4 ms repeated service.** Starting from rest matters. With a causal filter, the single pickup passed 522/522 cases on the first burst but only 396/522 on the ninth at a 5 ms period, even with a separate calibration for each launch. An unchanged load was present throughout. No claim about changing contacts, continuous localization, a production model or persistent storage.

The holographic analogy has one precise use: the same field can distribute information across many partial observations. In a separate ideal ring, any contiguous third of the samples could be missing. Two missing samples in the wrong places could still defeat recovery. The same mathematics has an electrical realization. This is not evidence that the historical glass recorded a hologram.

![Distributed angular recovery, placement choices, one-pickup challenge and failed startup](../data/results/coupled_cassette/frame_20261215/frame.png)

All mechanical results below are **conditional simulations**, not measurements or an instruction to build. The actual [November closeout](CLOSEOUT_202611.md) found a stable, linear, moderately damped filter, not persistent memory. No lab power, acquisition, network, fabrication or training. R269-R270 concern a separate digital model and measured host performance.

## R271-R273 | One place, nine views

**Native task.** A localized load changes the equations of motion. Its position is not supplied digitally. One 3 kHz cosine drives the center of a hypothetical 42 x 90 x 0.1 mm simply supported silica rectangle from rest. The four possible point masses are at (14,30) mm and its x, y and xy reflections. The fifth label is empty. One 1.5 mm square pickup averages signed motion. The 3 mm drive and receivers are ideal spatial averages, not glued transducers. No sensor loading or contact compliance is assumed. The unknown common nonzero complex gain is constant within a record. Calibration uses one empty record at installation; excitation and measurement share a time origin.

Sample at 48 ksample/s over 0-1, 1.25-2.25 and 3-4 ms. A complex reading is twice the mean product with the negative-frequency carrier. Three 48-sample estimates average three cycles apiece. Nine 16-sample estimates keep the within-window history. Their groups of three averaged to the former values within 1.99e-15. The 13 normalized reference vectors span three versus nine complex directions here. A single settled sinusoid would give repeated copies of the same phasor. During buildup the direct drive and the decaying modes interfere differently at different positions and times.

**Selection and scoring.** Choose among 21 first-quadrant grid locations plus the original (8,16) mm site using only the nominal minimum angle between differently labelled reference vectors. The original mass fractions are 0.001, 0.01 and 0.05 of the 207.9 mg modal mass. At nine readings the nominal choice was (12,12) mm (index 9, minimum angle 0.19789 degrees); at three it was (18,24) mm (index 18, 0.04487 degrees). Never choose the site from challenge scores. At the selected location compare the calibrated record to the 13 fixed rays (three masses x four sites plus empty), using absolute normalized complex inner products. See the [location protocol](CASSETTE_FRAME_LOCATION_PROTOCOL.md), [position scan](../data/results/coupled_cassette/frame_20261215/locations.csv) and [implementation](../analysis/cassette_frame_location.py).

The original panel has 522 cases on each of two installations, 29 with a different modal cutoff and 52 with perturbed contact positions and new masses, total 1,125. These are controlled cases, not independent random samples. Seven of 22 ordinary positions passed all of them at nine readings; none did at three. The two-lobe sum/difference control (SDD) also passed. The nine-reading result is not unique to one precisely optimized coordinate.

| Pickup | Readings | Correct / 1,125 | Clear margin / 1,125 |
|---|---:|---:|---:|
| 0 | 3 | 758 | 758 |
| 0 | 9 | 1,089 | 1,089 |
| 9 | 3 | 959 | 959 |
| 9 | 9 | 1,125 | 1,125 |
| 18 | 3 | 1,019 | 1,017 |
| 18 | 9 | 1,117 | 1,117 |
| SDD | 3 | 1,125 | 1,125 |
| SDD | 9 | 1,125 | 1,125 |

**New challenge.** Freeze the sites, templates and decoder. Draw 64 fixtures with center errors up to 20 um/axis, pickup errors up to 50 um, load-position errors up to 100 um, a log-uniform mass fraction in [0.001,0.05], Q in [270,330], common frequency drift up to 50 ppm, installed complex channel errors and a smaller subsequent change. Each fixture contributes one empty and four reflected placements of the same mass. A second pass delays the actual sample instants 1 us without changing the nominal demodulation or calibration. This is a paired stress, not 320 additional independent fixtures. [Protocol](CASSETTE_FRAME_CHALLENGE_PROTOCOL.md) | [Parameters](../data/results/coupled_cassette/frame_20261215/fixtures.csv) | [Individual decisions](../data/results/coupled_cassette/frame_20261215/challenge.csv) | [Synthetic site 9 samples](../data/results/coupled_cassette/frame_20261215/simulated_site9.npz)

| Readings | Delay us | Matching | Correct / 320 | Clear margin / 320 |
|---|---:|---|---:|---:|
| 3 | 0 | signed | 248 | 248 |
| 3 | 1 | signed | 242 | 242 |
| 3 | 0 | magnitude | 185 | 183 |
| 3 | 1 | magnitude | 174 | 173 |
| 9 | 0 | signed | 320 | 320 |
| 9 | 1 | signed | 320 | 320 |
| 9 | 0 | magnitude | 308 | 307 |
| 9 | 1 | magnitude | 302 | 301 |

At nine signed readings the smallest sufficient input-referred margins were 0.009002 and 0.001613, versus the declared 0.0001. An independent real FFT implementation reproduced all 2,560 site 9 labels from the archived samples, including failed decisions. A separate projector calculation reproduced the signed margins. Magnitude here discards phase **after** coherent sampling and calibration; it does not model a cheaper rectifier. A different position (18,24) also scored 320/320 with magnitudes on time but only 289/320 late. Phase mattered for the chosen geometry, not universally. Fixture 49, fraction 0.0010975, made the three-reading SDD control mistake label 1 for 2; the nine-reading SDD control passed.

**What the margin means.** Let $b$ be the ideal empty vector, $c$ the installed empty record, and $h$ the strongest nominal empty coordinate. Use $L=I+(b-c)e_h^T/c_h$. This maps $c$ to $b$ without a division by a dark component. If $u,v$ are unit template rays, their equal-score boundary is $y^H(uu^H-vv^H)y=0$. Its two nonzero eigenvalues are opposite. The signed distance to the boundary is $(|e_+^Hy|-|e_-^Hy|)/\sqrt{2}$. Use the best correct ray and the nearest boundary against every other label. This is sufficient, possibly conservative for a union of same-label rays. Ties are not successes. The sample error L2 budget is $10^{-4}\sqrt{24}$ in the model's normalized units. A real M-sample integer-cycle lock-in has norm $\sqrt{2/M}$; the reported margin pays for $\|L\|_2$ and the extra $\sqrt{3}$ for the shorter windows. This bounds additive noise **for the given modeled record**, not arbitrary changes of the plate, start state or calibration. The matching algorithm does not use the correct label; the audit of the margin does.

**Bandwidth and repetition.** An independent fourth-order 12 kHz analog Butterworth simulation includes the filter's free motion from rest, not just its steady carrier gain. Its initial evolution was checked against an augmented ODE. On the original offset drift grid, cold nine-cycle readings passed 522/522 both unfiltered and filtered; filtered three-window readings got 446 right and 444 over the noise margin. A signed 14-bit ideal conversion bound sufficed for the cold nine-cycle grid at the stated range and reserve. This is not a receiver specification. The filtered nine-cycle minimum margin was 0.005562. At a 5 ms onset interval only 520/522 cleared on burst two, 396 on burst nine and 424 in the periodic limit, despite matched calibration. The unfiltered ninth result was 414. This filter test is on the existing grid, not a second evaluation of the random fixtures. The filter is not a brick wall. [Protocol](CASSETTE_FRAME_BAND_PROTOCOL.md) | [Band and history](../data/results/coupled_cassette/frame_20261215/bandwidth.csv)

## R253-R255 | What is distributed?

The [R250 inverse](CASSETTE_RESTORE_RESULTS_20261215.md) had a missing direction: the 97 x 64 centered, gain-weighted token and position inputs $X$ annihilate a vector $v$ proportional to the elementwise reciprocal of the normalization gain. Define $s$ as +1 for tokens and -1 for positions. Instead of adding a 98th reference row, distribute one across the bank:

$$F=\alpha(X+a s v^T),\qquad M s=0,\qquad MF/\alpha=MX.$$

Here $M$ reads a token plus a position, $a$ is the RMS of the entries of $X$, and $\alpha=0.992278$ preserves total squared excitation. Each separate row carries a reference; a normal pair addition cancels it. The 97-row rank increased from 63 to 64. Condition number 6.51 versus 15.04 with the original 98th unit probe. All 2,080 pair errors stayed below 7.11e-15 for the primary reference, and maximum least-squares weight error was 1.78e-15. This is an FP64 geometry identity, not a free physical register or exact FP32 codec. The pair-only rank remained 63: changing the projection by $qv^T$ moved individual responses by up to 0.863 while pair sums changed by only 5.11e-15. If the receiver only ever sees the sum, the reference is inaccessible. [Protocol](CASSETTE_FRAME_PROTOCOL.md) | [Geometry](../data/results/coupled_cassette/frame_20261215/geometry.csv) | [Counterexample](../data/results/coupled_cassette/frame_20261215/ambiguity.csv)

Remove known arcs from the separately readable bank. With sampling matrix $F$, the coefficient-noise amplification is $\|F\|_F/(8\sigma_{min}(F_{kept}))$ for 64 coordinates. Require at most 10, meaning 0.1% normalized disturbance gives at most 1% reconstruction error. The opposite reference passed every tested 12-row arc (gain 7.515); 96 of 97 passed at 16, with worst gain 10.422. Losing a single concentrated reference destroys rank even at matching reference energy. A separate field-only task gave 4 sites for contiguous harmonics, 20 for dispersed harmonics and 20 for an orthogonal random mixer, at the tested lengths. These last encoders do not preserve the token-position service. [Protocol](CASSETTE_FRAME_APERTURE_PROTOCOL.md) | [20,608 masks](../data/results/coupled_cassette/frame_20261215/aperture.csv)

**Use a forbidden symmetry as a local equation.** In a separate ideal ring sample 96 angles and keep the 32 angular orders from 1 through 47 not divisible by three. For arbitrary signed sine and cosine coefficients at an instant,

$$f(\theta)+f(\theta+2\pi/3)+f(\theta+4\pi/3)=0.$$

One missing value is minus the other two. All 96 placements of a 32-site gap recovered; peak error 1.36e-14. Worst noise gain $\sqrt{3}$. A 33-site gap cannot determine 64 coordinates. Of 4,560 two-site erasures, **96 fail** because both losses land in the same triplet. At loss count $k\leq32$ exactly $\binom{32}{k}3^k$ masks work. Unknown corruption is different: a residual $r$ is consistent with adding $r$ to any one of three members of a zero-sum triplet. The residual detects but cannot locate it. Common rotation is harmless; displacing one pickup by 0.001 rad, introducing order three or squaring the field breaks the rule. The row Gram matrix agreed with ordinary three-way balanced wiring to 6.80e-15. The possible advantage is when the field **already** obeys this symmetry, not in encoding bits into it for free. [Protocol](CASSETTE_FRAME_RING_PROTOCOL.md) | [Ring](../data/results/coupled_cassette/frame_20261215/ring.csv) | [Violations](../data/results/coupled_cassette/frame_20261215/violations.csv)

## R256-R257 | The silent center

Use the repository's [signed rectangular modes](../simulations/chladni_plates.py), not the circular basis. Reflection of $\sin(n\pi x/a)$ has sign $(-1)^{n+1}$. Of the 84 modes on a 6 x 14 interior grid, excluding 21 odd-odd modes leaves 63. They all vanish at the center and sum to zero on each four-point reflection orbit. The other three quadrants therefore predict the fourth without identifying frequencies. The 192 model vectors were only example coefficients, not written into a plate.

At 63 modes the worst gain was 2 after losing any quadrant. Add one symmetric (1,1) component and the silent center now measures its amplitude. One center reading plus three surviving quadrants (64 signed values) recovers rank 64; lose the center too and only 63 remain. Over 1,024 synthetic time samples, unequal damping and a common +0.5% frequency shift preserved the relation to about 3.1e-15 relative error. A 1 us skew on one quadrant gave 3.27% error, another symmetric component 6.33%, and squaring 302%. The law depends on signed synchronized samples and the allowed modes, not high Q. [Protocol](CASSETTE_FRAME_PLATE_PROTOCOL.md) | [Quadrants](../data/results/coupled_cassette/frame_20261215/quadrants.csv) | [Transient errors](../data/results/coupled_cassette/frame_20261215/traces.csv)

The 64th point reading amplified noise by **10.397**, missing the specified 10 limit. Redistribute the same 191.25 square mm of pickup area: a 3 mm center square, other squares 1.47297 mm. Under spatially white noise, the error bound fell from 1.026% to 0.528%. Offset the center by 10 um without refitting and it rises to 3.254%; recalibrate at that offset and it falls to 0.531%. Under equal post-average electronic noise even the centered enlarged pickup misses (1.029%). The noise model decides whether area is a resource. [Protocol](CASSETTE_FRAME_FOOTPRINT_PROTOCOL.md) | [1,312 footprint cases](../data/results/coupled_cassette/frame_20261215/area.csv)

## R258-R265 | What broke the null?

Change the job from storing an answer to locating a physical change. These are ideal, reciprocal linear equations with a rank-one mass perturbation, not verified material behavior. The modal mass is $\rho h A/4$. With carrier angular frequency $\omega$, unloaded diagonal $D_{nn}=(\omega_n/\omega)^2-1+i\omega_n/(Q\omega)$, point shape vector $p$, and mass fraction $\mu$, the loaded operator is $D-\mu pp^T$. Its inverse adds a rank-one scattered field with scalar factor $\mu/(1-\mu p^TD^{-1}p)$. Motion at the central receiver can be zero for the original odd drive while the plate is moving elsewhere. The added mass couples that field to the receiver. Model amplitudes are modal mass times $\omega^2$ times displacement per unit force. No translation to volts or energy.

* [R258](CASSETTE_FRAME_NULL_PROTOCOL.md): four mirrored sources from (8,16) mm, one center receiver. Two pure difference patterns leave a sign ambiguity under unknown phase; adding a quadrature combination of two parities resolves it. The second/first ratio is approximately $0.20154(\pm1\pm i)$ at nominal calibration. Across the gain/phase grid, 192/192 labels from the signs of the complex cross product, no unique labels from the two powers. Perfect ordinary subtraction also worked. Direct loaded solves matched within 9e-15 at 84 and 336 modes. Increasing to 21,504 modes shifted the nominal response by 0.83%. [Patterns](../data/results/coupled_cassette/frame_20261215/patterns.csv) | [Cutoffs](../data/results/coupled_cassette/frame_20261215/truncation.csv)
* [R259](CASSETTE_FRAME_BALANCE_PROTOCOL.md) and [R260](CASSETTE_FRAME_MARGIN_PROTOCOL.md): at a center offset of (10,-10) um and 0.005 complex port imbalance, uncorrected quadrature missed 108/216 drift cases. Project each complex drive off its measured empty response. A fitted three-port contrast passed all 216 using two phasors at one receiver, plus three empty calibration readings. The conservative half-angle bound cleared only 180; exact boundary distances cleared all 216, minimum 0.000417. The calibrated four-port version gave 0.000595. Ordinary stale subtraction got 125 correct and 123 clear. An ideal contemporary empty twin also passed but cost four readings. Two ordinary uncorrected ports with all nominal mass rays got 54/216 on this offset grid. [Balance](../data/results/coupled_cassette/frame_20261215/balance.csv) | [Direct control](../data/results/coupled_cassette/frame_20261215/ordinary.csv)
* [R261](CASSETTE_FRAME_TRANSIENT_PROTOCOL.md): reciprocity trades sequential source patterns for simultaneous pickups. Center drive, three outer pickups. At 4 ms the steady rule got 90/216 loaded offset cases, the time-specific rule 216. But two ordinary calibrated sites also got 216. Absolute empty and loaded norm ranges overlap for the latter. Do not confuse norm failure with unobservable presence. The continuous lock-in includes the full damped buildup and was checked against direct time stepping. [Deadlines](../data/results/coupled_cassette/frame_20261215/transient.csv) | [Truncation](../data/results/coupled_cassette/frame_20261215/cutoffs.csv)
* [R262](CASSETTE_FRAME_ECHO_PROTOCOL.md): include empty as another ray. The original single site at 1 and 4 ms cleared 186/234 known offset cases and 182/288 intermediate. Two calibrated sites at the same times passed all 522. A single 4 ms observation at both sites passed all 234 known but cleared only 157 intermediate. The intermediate fractions are 0.002, 0.005, 0.02 and 0.035. [Echo](../data/results/coupled_cassette/frame_20261215/echo.csv)
* [R263](CASSETTE_FRAME_LEAK_PROTOCOL.md): subtracting the two sites makes reflected traces identical up to sign; the unknown gain removes the sign. The empty reference also vanishes. Leaving 1/32 of the second lobe uncancelled helped, but cleared only 220/234 and 198/288 offset cases. [Null symmetry](../data/results/coupled_cassette/frame_20261215/nulls.csv) | [Leak sweep](../data/results/coupled_cassette/frame_20261215/leak.csv)
* [R264](CASSETTE_FRAME_SWITCH_PROTOCOL.md) and [R265](CASSETTE_FRAME_POLARITY_PROTOCOL.md): listening first at A then B cleared 391/522; switching from sum to difference (SD) cleared 393. Keep an extra difference window: SDD passed 522/522 even under the tested final phase shifts up to one degree. Its original adjacent windows had no switch guard. [Site switches](../data/results/coupled_cassette/frame_20261215/switch.csv) | [Polarity](../data/results/coupled_cassette/frame_20261215/polarity.csv)

## R266-R268 | The cost of listening

[R266 sampling](CASSETTE_FRAME_SAMPLING_PROTOCOL.md) introduced the 250 us switch gap, real midpoint sampling and a separate load-location panel. The first grid varies Q (270/300/330), drift (-50/0/50 ppm), and additional gain error (0/0.0001) at each fixture. The 29-case cutoff panel uses 756 rather than 336 modes. The 52 location cases displace the candidate origin by the four (+/-50,+/-50) um corners with new mass fractions 0.003, 0.015 and 0.04 plus empty. [Sampling](../data/results/coupled_cassette/frame_20261215/sampling.csv) | [Integral comparison](../data/results/coupled_cassette/frame_20261215/sampling_error.csv)

| Plan | Sites | Streams | Switches | Samples | Phasors | Clear margin / 1,125 |
|---|---:|---:|---:|---:|---:|---:|
| AAA | 1 | 1 | 0 | 144 | 3 | 763 |
| split | 2 | 1 | 1 | 128 | 4 | 1,042 |
| SDD | 2 | 1 | 1 | 144 | 3 | 1,125 |
| mux2 | 2 | 1 | 95 | 96 | 4 | 1,125 |
| mux3 | 2 | 1 | 143 | 144 | 6 | 1,125 |
| parallel | 2 | 2 | 0 | 192 | 4 | 1,125 |

SDD has fewer switches, not fewer samples than `mux2`. At equal sample price $C$, switch cost $S$, signed-combiner cost $B$, and remaining channel, calibration, matching and phasor costs $D_j$ per decision, SDD beats mux2 only if $B+48C+D_{SDD}-D_{mux2}<94S$. Against parallel the condition is $B+S+D_{SDD}-D_{parallel}<48C$. Different converter precisions require separate sample prices. No prices were measured. SDD required at most 14 ideal quantization bits in this bound versus 16 for mux2/parallel. R271's fixed single site trades a second physical region and switching for nine complex estimates, 117 complex template products and 1,872 complex128 template bytes plus a 144-byte calibration vector (a rank-one map; full matrix scratch 1,296 bytes). Three readings use 39 products, 624 template bytes and a 48-byte vector. All need a drive, sensor, front end, clock, calibration and decoding. A simple direct contact sensor remains unpriced. There is no complete physical cost win.

R261-R266 use ideal phasor gains; the first real-sample stress used the positive carrier quadrature plus real free displacement. From [R267](CASSETTE_FRAME_CARRY_PROTOCOL.md) onward the complex gain is implemented as real gain times displacement plus imaginary gain times velocity divided by carrier angular frequency, including free motion. Preserve the different controls, not a pooled count. For burst onset interval $T$ and duration $d=4$ ms in common units, a pole $p$ gets periodic free-response multiplier $(1-e^{p(T-d)})/(1-e^{pT})$. A continuous tone at $T=d$ removes this diversity. At the primary 8 ms spacing, even matched SDD achieved only 444/522 on shot two and 414 in the periodic limit. At 5 ms both reached 522; the cold dictionary alone cleared 36 and 178. [Carry](../data/results/coupled_cassette/frame_20261215/carry.csv)

[R268](CASSETTE_FRAME_TRAIN_PROTOCOL.md) checked the missing launches. Even matched SDD dropped to **407/522 on launch three**. The single periodic fit cleared only 102 on launch one. Matched multiplexed three-window and digitally signed half-rate controls reached minima of 408 and 394. The ideal two-stream full-rate electrical sum/difference reproduces the signed observation to roundoff. Matched SDD charges one empty calibration and 672 bytes of templates and reference per state (12,768 bytes over 19 checkpoints, before code and scratch). These are known-history tests, not a 200 Hz service. [Startup](../data/results/coupled_cassette/frame_20261215/train.csv)

## R269-R270 | Separate digital control

[Precision protocol](CASSETTE_FRAME_PRECISION_PROTOCOL.md) | [Images and costs](../data/results/coupled_cassette/frame_20261215/prices.csv) | [All jobs](../data/results/coupled_cassette/frame_20261215/precision.csv) | [Timing protocol](CASSETTE_FRAME_HOST_PROTOCOL.md) | [Measured summaries](../data/results/coupled_cassette/frame_host_20261215/summary.csv)

One weight image can serve two precisions. Split the FP32 192 x 64 first projection into a compressed high part and optional raw low bytes. Fill omitted mantissa bits at the cell midpoint. Use R252 direct flash/last-query and inclusive candidate gap limits 0.5, $2^{-9}$ and $2^{-13}$ below. Reconstruct exact original bits and use the original-order calculation only for selected rows. The gap thresholds are empirical. The 11 known disputed keys at five batch sizes all passed after correction. Exclude their 4,444 repeated windows below. Replay 893,409 prior questions plus 65,536 disjoint uniform words (958,945 decisions, 958,215 distinct). Every restored score matched bit for bit. All three had zero final greedy errors. There is no universal guarantee. The 32-bit control has selected batches but no low bytes to fetch.

| High bits | Whole image B | Wrong before | Selected | Retry batches / 3,797 | Body bytes fetched |
|---|---:|---:|---:|---:|---:|
| 16 | 304,238 | 763 | 346,246 | 3,792 | 164,279,626 |
| 24 | 304,079 | 4 | 1,509 | 1,168 | 131,493,631 |
| 32 | 303,821 | 1 | 74 | 74 | 162,819,157 |

The primary 24-bit case reads the low planes in 30.76% of batches even though only 0.157% of decisions trigger. It fetches 19.24% fewer body bytes than decompressing the full matrix every batch. The 72-byte header and checksums are counted in the image, not re-read per batch. Each split path expands a temporary 49,152-byte FP32 tensor plus decoder workspace. This is calculated payload traffic, not measured bus activity. The conventional 303,789-byte R250 image can instead be expanded **once** to the 310,020-byte direct model.

| Plan | Setup ms | Edits ms | Revisions ms | Update p95 ms |
|---|---:|---:|---:|---:|
| original | 0.036 | 1087.934 | 9157.457 | 749.484 |
| direct_restart | 0.009 | 483.574 | 3588.718 | 292.709 |
| ordered_native | 1.267 | 462.712 | 3413.290 | 299.910 |
| expand | 2.618 | 484.369 | 3602.002 | 339.535 |
| bits16 | 1.699 | 1095.877 | 7882.495 | 691.594 |
| bits24 | 1.939 | 560.772 | 3663.405 | 306.569 |
| bits32 | 2.094 | 551.543 | 3623.882 | 300.302 |

Single-thread arm64 Mac CPU, 496 independent edit requests (7,936 windows) and 39 saved updates (65,027 misses). Three rotated rounds, sum median times per site or revision plus median setup once. Includes compilation, decode, decision, retries and assembly; excludes shared model and disk loading, prior invalidation and reference preparation. No timed errors. Revision ranges excluding setup were 3.553-3.656 s direct and 3.642-3.775 s for 24 bits, with overlap. No speed win shown. Keep the improved direct baseline when memory permits, or compress once for loading. No part of these CPU times measures glass.

## Reproduction and next question

The next physical question is whether a **change in the same ringing trace**, rather than the absolute trace at each launch, can identify a newly arriving perturbation. First compare a matched empty-history trajectory, a two-burst difference and the one-shot baseline. Require correct rejection of unchanged states as well as detection and location of changes; charge the retained state and calibration. The present constant-load solves do not answer this.

[Runner](../analysis/cassette_frame_study.py) | [Tests](../tests/test_cassette_frame.py) | [Spatial plate](../simulations/cassette_frame_plate.py) | [Loaded plate](../simulations/cassette_frame_null.py) | [Dynamics](../simulations/cassette_frame_transient.py). From the repository root, use fresh paths for both runs. Requires frozen inputs and local Git history through `b23dcff1ce065bb7ba873d2d5438a0c77448697a`. Python 3.9.6, NumPy 2.0.2, SciPy 1.13.1, matplotlib 3.9.4, Torch CPU 2.8.0 and zlib 1.2.12. Seeds: 20261219 plus block, 20261227 prior challenge, 20261230 random mixer, 20261231 plus site count for masks, 20261232 free motion, 20261233 extra words, 20261234 fixtures. Run timing alone.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
.venv/bin/python -m analysis.cassette_frame_study --output /tmp/cwm-frame-study
.venv/bin/python -m analysis.cassette_frame_study --host-from /tmp/cwm-frame-study --output /tmp/cwm-frame-host
```

861 offline tests passed. Two deterministic builds matched across all 35 files: 141 inputs, 34 outputs and 5,177 table rows. Separate linked CPU run: 141 inputs, 3 outputs, 1,022 rows. Independent checks included loaded equations, time stepping, aperture counts, raw sample re-decoding, noise radii, all weight bytes, 987 timing trials and 14 summaries. These are simulation and local CPU results only.