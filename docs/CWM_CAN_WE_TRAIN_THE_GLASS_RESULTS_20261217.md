# Can We Train the Glass? Investigating Physically Embodied Machine Learning in Coupled Acoustic Structures

**17 December 2026 | R417-R443 | Offline computational branch**
[Evidence ledger](CWM_PHYSICAL_LEARNING_EVIDENCE.md) | [Equations](CWM_PHYSICAL_LEARNING_ARCHITECTURE.md) | [Reproduce and audit](lab_diary_20261217_physical_learning.md) | [Numerical inventory](../data/results/coupled_cassette/learning_report_20261217/inventory.json) | [Bench specification, on hold](CWM_PHYSICAL_LEARNING_BENCH_PROTOCOL.md)

## Abstract

**Yes for a design in a model. Not established for manufactured glass.** We optimized where positive mechanical links contact bending regions. We then changed only those positions. The same three numerical input pins, phase, time and zero comparator implemented two different decisions. In a distributed loaded-plate calculation the intended decisions averaged 98.85% correct, and the other rule about 50%, on unseen inputs and tightly controlled simulated builds. **No loose pair passed** after the same training. A separate 15-input calculation classified handwritten 3s versus 8s with 93.84% mean balanced accuracy, against 49.93% median random geometry and 86.88% for one prescribed-weight fit. A digitally copied row worked too.

We also trained a single four-region model to retain two supplied amplitudes, add an independent later input, make a late-selected nonlinear decision and use its actual output in the next operation. On uninterrupted streams it gave 93.99% correct under the primary assumptions, **31,500 wrong bits and no error-free stream**. A matched electrical realization reproduced every decision. An ordinary eight-bit implementation exceeded 99% against continuous requests. These are conditional results about where a rule and an operand can reside, not a demonstration of a new material effect, autonomous learning, hardware energy efficiency or a competitive accelerator.

The final **steady**, strain-sensitive challenge adds a common moving support, patch stiffness and capacitive feedback. These invalidate the original calibration. With one new reference for both drawings, 64/64 tight but only 12/64 broad pairs passed after refitting. Neither a factory mass nor threshold selection rescued broad transfer. This last model has not passed a continuous-motion test.

## Executive decisions

| Question in order | Answer and strongest discriminator |
| --- | --- |
| 1. Defined computation? | Yes in simulation: signed sums, half-spaces, slabs, delayed decisions. Numerical precision is a harder requirement than correct sign. |
| 2. Necessary mechanical work? | In this implementation, yes. A disconnected path, single input, wrong drawing or deletion changes the answer. No acoustic exclusivity: an electrical network can do it. |
| 3. ML around the constraints? | Yes, including real image data with fixed, charged reduction and no learned output weights. No superior generalization claim. |
| 4. Learned information in the structure? | In the model, yes: the rule travels with the three contact fractions. No fabricated replication or persistent weight measurement. |
| 5. Retained information in a later operation? | Yes in simulated displacement and velocity. Matched state transplants change which label is correct. The previous **output** bit is instead electronic. |
| 6. Shared preparation? | A sign and a band of one projection, yes. Unrelated decisions increasingly require multiple observations and electronic weights. |
| 7. Complete advantage? | None established. The cheap direct operation needs neither extraction of a dense weight matrix nor a simulation of waves. |

## Motivation and prior art

The useful resource to test was a signed, passive relationship that can be applied to **new numbers**, not recognition of the apparatus. Our previous [fixed-H studies](lab_diary_20260603.md) were vulnerable to digital layers absorbing the physical transform. The [R27 mixer](CASSETTE_MIXER_RESULTS_20261214.md) had a nominal solution but failed variation. The [R90 state exchange](CASSETTE_STATE_PATH_RESULTS_20261214.md) showed how easily a latch can be mistaken for mechanical memory. Here the optimizer may move the contact across a nodal line; it may not choose electronically programmable input weights or compensate each test result. No external disturbance, fixture class, mass location or hidden answer table supplies a label.

This is **not** the first training of physical systems, mechanical stiffness, acoustic scattering or structure for inference. The following is a scoped comparison, not a patent search. Public primary records were consulted separately from the local numerical work. Some publisher pages provided only abstracts or metadata; no missing methods or end-to-end advantage is inferred from them.

| Precedent | Evidence and distinction |
| --- | --- |
| [Hughes et al., 2019](https://doi.org/10.1126/sciadv.aay6946) | Especially close: numerical wave recurrence, fixed ports, differentiated material distribution, three vowel classes, integrated probe energies normalized to probabilities. 86.3% mean test accuracy in five folds, not a built processor. Downsampling and training windows matter. A linear medium also did well. |
| [Wright et al., 2022](https://doi.org/10.1038/s41586-021-04223-6), [author preprint](https://arxiv.org/abs/2104.13386) | Physics-aware training demonstrated with real mechanical, optical and electrical systems. Physical forward path and model-based backward path. Controllable encodings and electronic stages must be counted. Our optimization is through simulation, **not** hardware in the loop. |
| [Lee, Mulder and Hopkins, 2022](https://doi.org/10.1126/scirobotics.abq7278) | Fabricated mechanical lattice, tuned beam stiffness for multiple loading behaviors. Strong physical precedent for structural adaptation; not evidence of fast arbitrary-data acoustic inference in these slides. |
| [Acoustic metamaterial-based neural network for task solving](https://doi.org/10.1121/10.0011235) | Abstract reports learned phase cells, object-scattered sound and experimental energy redistribution. This is task-designed acoustic inference, with a native sensing input. Our numerical question deliberately removes that advantage. |
| [Zuo et al.](https://doi.org/10.1038/s41598-018-27741-2), [Wang et al.](https://doi.org/10.1038/s41598-019-44769-0), [Ji et al., 2025](https://doi.org/10.1038/s41928-025-01436-9) | See the [local literature map](PHYSICAL_COMPUTING_LITERATURE_MAP.md). Designed acoustic mathematical operations (numerical), binary-phase interference logic and integrated nonlinear lithium-niobate frequency-domain computation respectively. A nonlinear phononic mixer is a different device from passive glass. Phase channels, masks and a matrix engine require actual simultaneous independence. |
| [Lin et al., 2018](https://doi.org/10.1126/science.aat8084), [Pai et al., 2023](https://doi.org/10.1126/science.ade8450) | Computer-trained diffractive masks were physically printed and tested; the 91.75% digit figure is numerical, the 50 printed digits were selected from simulation successes. Light generation, intensity detection and alignment still matter. Experimental photonic in-situ gradients are another path to training. Linear propagation through many surfaces is still linear before detection. |
| [Dion et al., 2018](https://doi.org/10.1063/1.5038038) | Measured silicon beam reservoir with Duffing nonlinearity, delay coupling and time-multiplexed virtual nodes. Evidence for neuromorphic MEMS, not intrinsic nonlinearity or a free delay line in Plate D. |
| [Ambrogio et al., 2023](https://doi.org/10.1038/s41586-023-06337-5), [Taalas HC1 vendor account](https://taalas.com/the-path-to-ubiquitous-ai/) | Analog in-memory speech chip versus model-specific hard-wired digital inference. The former is a real chip-level efficiency comparator; the latter describes a quantized model and optional adapters. No vendor throughput or energy figure used here. The transferable idea is to pay for a stable operator once, not to assume commercial silicon's precision or interconnect. |

The more specific experimental question is whether **only** exchanging passive links changes the mapping under identical electronics, while the prior mechanical contribution survives intervention and the same system streams without a hidden reset. Strong controls, a failed translation, real-valued probes and a falsifiable resource bound could make a methods paper. No claim of priority. A serious device paper needs independent fixtures, explicit real port physics, measured efficiency and blinded swaps.

## What was measured

The [November closeout](CLOSEOUT_202611.md) still controls. October Plate D was one 100 mm fused-silica plate and its electronics, approximately linear and moderately damped. Opening terminals changed lifetimes modestly, not by orders of magnitude. Deep receiver cancellation did not empty the plate. No verified programmable weight, nonvolatile activation, useful intrinsic nonlinearity or reservoir advantage. June E3 recorded changing spectra, not an independently rewritten bit. The [ledger](CWM_PHYSICAL_LEARNING_EVIDENCE.md) distinguishes these from prior digital masks, guessed capacities, corrected results, cassette simulations, actual CPU trials and the separate sensing branch through `37b8291`.

**R428, archive control.** The [replay](../analysis/cassette_learning_replay.py) verified the raw and metadata hashes for three October 29 records. Recomputed phase-free RMS nulls -43.82 and -60.35 dB, post-stop ratios .476 and .246. Not the original coherent scorer; do not replace its numbers. From the actual 73,727.33 Hz long-drive records, four-cycle phasor differences allow a 93/9/93 **reconstruction**, not an observed short burst. Early mean terms about 17-269i and -25-817i mV; later quiet scale 4.457 mV. The older term is far weaker. With simulated inputs all 28 later estimates passed bipolar XOR, mean balanced 100%; erase 50.28%. But equal-weight continuous $|x+y|<.65$ passed **0/28**, mean 72.95% versus direct 99.51%. Correct signs can hide bad weights. The 8 stops and 20 starts are correlated responses of one path including electronics, not separate prototypes. [Protocol](CWM_PHYSICAL_LEARNING_REPLAY_PROTOCOL.md) | [Records](../data/results/coupled_cassette/learning_replay_20261217/scores.csv)

## Model and evaluation

Use a mass-normalized passive oscillator network first. With a second bending shape, the extension of link i is $\sin(2\pi p_i)q_i-q_h$. The **positive** spring adds a positive semidefinite outer product to stiffness. The sign of transmission changes through the mode shape. It is not an independent complex coefficient. Three leaf PZTs at fixed positive lobes, one hub displacement, fixed 135-degree source reference. The first clock and damping scale come from the **fitted** October 73,737.07 Hz and Q293.48, not a slide identification. Link strength .30 relative to linewidth, damping .012 relative to intrinsic, contacts between 28% and 72% of the span. No learned channel gain in the primary test. Output units are isolated resonant displacement, not volts. Separate models below do not borrow one another's margins.

For $h=(q,\dot q)$, $F=[[0,I],[-M^{-1}K,-M^{-1}C]]$ and $A=\exp(FT)$, the update is $h'=Ah+Gx$, where G integrates the **finite sinusoidal** forcing, not a freely assigned matrix. Coast evolves both displacement and velocity. H is the sampled port response. Read the [full equations and proof of the threshold limitation](CWM_PHYSICAL_LEARNING_ARCHITECTURE.md), [solver](../simulations/cassette_learning.py) and [gradient implementation](../analysis/cassette_learning_fit.py). Central differences verified the complex-resolvent derivatives for A-E. We used derivative-free bounded optimization also, particularly for the smaller finite and distributed models. No gradient estimate is needed during inference.

**Scale of evidence.** Training inputs, held-out inputs and manufacturing draws are separate. Shared inputs, live noise and shared latent builds make comparisons paired, not millions of independent specimens. A threshold fixed before test is not evidence of a robust positive margin. We include near-boundary cases. Protocol commits, exact commands, SHA-256 and deviations are in the [diary](lab_diary_20261217_physical_learning.md). No tuning on the new test rows. The post-hoc random bank, permutation, re-fit and refinement analyses have explicit boundaries. Models trained with build draws do not all inject every live error during optimization.

**Assumed variation, not foundry statistics.** In the [neuron protocol](CWM_PHYSICAL_LEARNING_NEURON_PROTOCOL.md) a build has 40 ppm residual, 30 ppm thickness, 25 ppm modulus contribution and 25 ppm common support error in frequency (about 61 ppm combined RMS), damping 4%, bond area/stiffness 2.5% each with a 1.5% shared term, bond loss 10%, contact and PZT placement .0025 and .005 spans, capacitance 4%, gain 2%. Model 220 ohms and 4.1 nF by a normalized carrier response, not a piezoelectric co-simulation. Broad: 30 times frequency errors and four times others. Fresh operations in R417-R420 and R435 use three common temperature offsets over +/-0.5 C, 60 ppm/C, 1 degree phase RMS plus 50 ns equivalent clock motion, .002 read and .001 equivalent disturbance RMS. Device drifts persist; operating draws change. Disturbance is additive at observation, not a solved external contact. Phase-equivalent jitter is not independent on/off jitter. No aging data. The distributed calculations use their own, smaller error list.

![Mechanism, physical contacts, continuous sums and geometry-only task exchange](../data/results/coupled_cassette/learning_report_20261217/geometry.png)

## First neuron

R417-R420. Three fixed signed drivers, one reference, one high-Z receiver/gain and a signed sample or simple detector. No learned electronics or per-device correction. Three contact parameters except delayed XOR (two, third at node). From rest: 936 cycles (12.69 ms), or 93 early, 9 off, 93 later (2.64 ms). Rest and waveform generation are not free. 2,048 training and 4,096 held-out independent continuous triples; bipolar tasks use signs, not 4,096 distinct binary words. Nominal training scores below are finite responses on the training inputs, not evidence that the optimizer saw those held-out builds. [Designs](../data/results/coupled_cassette/learning_neuron_20261217/designs.csv) | [All scores](../data/results/coupled_cassette/learning_neuron_20261217/scores.csv) | [Sensitivity](../data/results/coupled_cassette/learning_neuron_20261217/stress.csv)

| Target | Train / test nominal | Trim mean | Trim / broad passes of 64 | Worst trim peak error or signed margin |
| --- | ---: | ---: | ---: | ---: |
| .16 (1,-.65,.30) | .000039 / .000039 | .07050 | 54 / 1 | .05635 |
| .16 (.5,1,.5) | .000047 / .000045 | .07310 | 53 / 0 | .06641 |
| .16 (0,-1,.4) | .000040 / .000042 | .07223 | 54 / 0 | .04598 |
| Line 0 | 99.95 / 99.88% | 98.80% | 64 / 17 | -.02458 |
| Line 1 | 99.85 / 99.76% | 98.63% | 64 / 14 | -.02022 |
| Bipolar XOR | 100 / 100% | 100% | 64 / 27 | +.11897 |
| Slab | 97.50 / 98.36% | 96.83% | 64 / 4 | -.03646 |
| Delayed XOR | 100 / 100% | 100% | 64 / 44 | +.03184 |

First three entries relative RMS (lower is better). Continuous sign accuracy; nonlinear balanced accuracy. Target <=.10 RMS, >=.93 sign, >=.99 XOR, >=.90 slab, at least 58 passing devices. The three analog sums **failed** this population criterion even though the means look good. Full peak-to-peak spans .624/.640/.448, RMS repeat differences about .00347/.00345/.00348; worst relative RMS .193/.210/.176. For row 0 a -10/+10 degree phase change gave .0105/.0281 relative RMS, -5/+5 C .0647/.1458, -20/+20% damping .3584/.2432 and .25/1/3 us later sampling .0156/.1366/.8854. Delay XOR survived those individual stresses except 3 us late (50%). Not a joint guarantee.

**Where the information is.** Sign labels alone trained p=(.2800,.6038,.4556) and (.4226,.2800,.4227). Same electronics and data. Cross the assignments: 49.40% and 48.85%; nominal random medians 53.05/62.38%, uniform 60.96/86.96%, first wire 82.59/62.45%, rotated contacts 40.16/77.39%. Digital linear fit 99.78/99.88%, exact weighted sum 100%. On clipped Gaussian inputs both nominal learned rows gave 99.85%. Contact changes affect the function, not just the sample ID. This is not a demonstration that the optimizer must run on glass.

**Where the nonlinearity is.** XOR has intersecting class convex hulls. A single linear threshold cannot separate it; the same is true of the central slab versus both tails. The [R419](CWM_PHYSICAL_LEARNING_NONLINEAR_PROTOCOL.md) detector accepts $|z|<.16$ for XOR or $|z|<.088$ for the slab. Squaring and comparing with the squared level is equivalent. One pin gave 50%/67.72%, a two-input sum with detector 100%/36%, a correctly weighted electronic row 100%/100%. The necessary operation is mixing **before** nonlinear detection, not a nonlinear elastic law. Nominal signed-only controls were near chance. No normalization by the trial waveform.

**Where the operand is.** [R420](CWM_PHYSICAL_LEARNING_DELAY_PROTOCOL.md) maximized the smaller of four nominal margins. The (.36,.32,.50) drawing gave taps .06297 and .06313, fixed window .052, minimum nominal slack .05184. With the first drive off, intervening on its propagated column is exact by linear superposition. Deletion 50.03%, reversal 0%, independent replacement 49.71%, exchange 51.66% against original and 100% against donor labels. Here the counterfactual sign uses the same physical draw and source error; R435 also transplants the complete state. Uniform passed cold, so this proves neither learning necessity for XOR nor acoustic exclusivity. An electrical bit register and XOR are exact.

## Prescribe, train or adapt

**R421.** Reproduced both [R27](CASSETTE_GEOMETRY_PROTOCOL.md) nominees to the registered tolerance. On the new fixed-support grid the normalized sum/difference reached .743% nominal error but only 34/64 frozen-scale trials within 10%. Identity and 30-degree rotation had 100% best error, common projection 70.71%. Under these mirrored ports and fixed reference the matrix has form $[[a,ib],[ib,-a]]$. Its trace vanishes and the off-diagonals are equal, so it is orthogonal to identity and real rotation; the all-positive target loses at least half its squared norm. A different reference or asymmetric layout changes this bound. [Four targets](../data/results/coupled_cassette/learning_class_20261217/matrices.csv)

**R422.** Three isolated stars, nine positions, three coherent fanouts per number, three pickups and an electronic argmax. Classification on new continuous triples: 97.51% trained over builds, 97.57% nominal training and 97.89% prescribed, all 48/48 trimmed. Only 9/9/8 of 48 respectively passed broad. The registered random bank was exceptionally poor (0.092% trimmed); the [post-hoc 256-bank nominal median](../data/results/coupled_cassette/learning_digits_20261217/extra.csv) was 31.75%, maximum 89.36%. Direct arithmetic is exact. Do **not** infer a general benefit of direct training over inverse design or of putting these banks in one coupled stack.

![Digit inputs, fit traces, decoder cost and frequency sensitivity](../data/results/coupled_cassette/learning_report_20261217/learning.png)

**R423-R424.** Locally bundled `sklearn.datasets.load_digits`, not MNIST, 3 vs 8 only. First 60% within each class train (213), remaining 144 test including 74 threes. No claim of disjoint writers. A test example and coefficient signs appear above. Take 16 non-overlapping means, omit upper left, divide by 8, subtract 1. A direct implementation can omit that block entirely: 60 pixel reads, 45 adds and 15 fixed scales/offsets, then **15 signed simultaneous encoders and drivers**, 16 mechanical regions, one 936-cycle launch, one sample/comparator. No learned preprocessing, serial reuse of the same input lane, or repeated reads hidden in A. Replacing 15 drivers with sequential playback would change the experiment.

| Plan | Learned mechanical / electronic | Fit calls | Trim balanced | Broad balanced | Broad >=80% /48 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prescribed logistic row, peak .16 | 15 / 0 | 26 | 86.88% | 77.58% | 26 |
| A nominal | 15 / 0 | 33 | 93.53% | 74.19% | 22 |
| A mean 12 trimmed | 15 / 0 | 54 | 93.84% | 74.53% | 22 |
| A mean 24, fourfold frequency spread | 15 / 0 | 39 | 93.86% | 76.80% | 24 |
| A smooth worst of same 24 | 15 / 0 | 67 | 93.72% | 77.22% | 25 |
| B add fixed detuning | 30 / 0 | 57 | 92.35% | 75.24% | 26 |
| C add coupling to A | 30 / 0 | 74 | 91.87% | 88.14% | 44 |
| D add coupling and loss to A | 45 / 0 | 81 | 91.92% | 88.61% | 46 |
| E add global bias to A | 15 / 1 | 49 | 93.90% | 74.02% | 21 |
| A mean plus 32-example device threshold | 15 / 1 | 54 + calibration | 93.60% | 89.60% | 45 |
| F fixed random, two phases and bias | 0 / 3 | digital | 58.84% | 68.26% | 8 |
| G fixed random, all displacements and bias | 0 / 17 | digital | 91.01% | 89.79% | 47 |
| H direct reduced logistic | 0 / 16 | digital | 91.14% | independent of build | n/a |

[Training settings and losses](../data/results/coupled_cassette/learning_digits_20261217/fits.csv) | [Scores](../data/results/coupled_cassette/learning_digits_20261217/summary.csv) | [Per-device masks](../data/results/coupled_cassette/learning_digits_20261217/masks.csv)

A mean nominal training/test 99.54/95.27%, trimmed training/test 99.51/93.84%, worst signed test margin -.04893. Its nominal prescribed-row error was **74.43%**, worse than the inverse fit's 62.72%. It learned a better decision under this amplitude convention. A different target gain or optimization of direction rather than scale could close the gap. Not an inherent learning advantage. Same learned row in software gave 95.27%; raw 64-pixel logistic 93.24%, reduced uncentered 91.18%, removing centering with weights frozen 92.18%, first pin 55.75%, off 50%. The small shared test set cannot establish superiority over digital inference.

Sixteen random geometries, same untrained zero comparator, median 49.93% trimmed, best 63.77%. A single cyclic shift was unusually good (91.22% trimmed); median 256 arbitrary permutations on known nominal images 50%, best 89.56%. Disturb the whole arrangement, not just a favorable symmetry. With one fixed random drawing, fitting polarity, phase among 16 and then phase plus threshold yielded 58.84/59.64/60.53% trimmed. The full digital decoder succeeded **by buying 16 readings, 17 numbers and 213 calibration labels per build**. Two readings need three numbers and 426 calibration observations; phase selection as charged uses 3,408. This ladder does not prove an absolute minimum. In the tested one-contact-position-per-input family a single calibrated threshold rescued broad A; it did not program the geometry.

At fixed other trim errors, A mean passed 48/48 at 2x and 4x frequency spread, 47 at 8x, 37 at 16x, 28 at 30x. The 24-device mean and smooth worst improved broad mean by 2.61 and 3.03 points over nominal with no decrease in passes. Neither reached 43/48. Coupling authority mattered more; several D values reached design limits. B uses modal shifts, not a fabricated mass map. C/D's independent stiffness and loss controls may not be physically separable. No certified worst-case solution.

## Dimension and fabrication

![Sensitivity, observability, slide count and whole program recovery](../data/results/coupled_cassette/learning_report_20261217/dimension.png)

**R425.** At a unit singular input and assumed six-RMS threshold .01342, compare ranks below. Numerical threshold $10^{-9}$ relative. The finite-horizon reach/observe product concerns a history of independent inputs, not new coordinates of one earlier vector. The local coefficient Jacobian probes the response to changing the design. The two-sided test also requires a feasible .02 step on both sides and three times projected RMS clearance including correlated errors. Boundary saturation can fail it even with a large derivative. [Spectra](../data/results/coupled_cassette/learning_capacity_20261217/spectra.csv) | [Directions](../data/results/coupled_cassette/learning_capacity_20261217/directions.csv) | [Programs](../data/results/coupled_cassette/learning_capacity_20261217/codes.csv)

| Region count | 2 | 3 | 4 | 8 | 16 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hub, one launch / three separate frequency probes | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| 32 hub looks / all displacements once | 1/1 | 1/2 | 1/3 | 2/7 | 2/15 |
| History product, 32 steps | 3 | 4 | 4 | 4 | 4 |
| Position Jacobian numerical rank | 1 | 2 | 3 | 7 | 15 |
| Trim, isolated .02-step directions | 0 | 0 | 1 | 2 | 0 |
| Binary word correct /128 trim | 128 | 128 | 128 | 128 | 128 |
| Same, broad | 110 | 102 | 105 | 102 | 77 |
| Loaded alternating TX/RX chain (R426) | 1 | 1 | 2 | 4 | 8 |

At N=16, seven numerical single-vector directions from the 32 release windows collapsed to two, nonzero-spectrum condition about $10^8$. For the image mean design only one survived; D gave three, but 45 knobs still span at most 15 real row directions. Its local Jacobian condition was 2.49 (heterogeneous parameter units), not 45 independent weights. One hub saturates; adding **paid** disjoint receivers grew roughly linearly over this small range. No quadratic scaling claim.

Binary code test: contacts .34 or .66 chosen independently, one separate unit probe per input, no calibration. Fifteen selected signs recovered together on 128/128 trimmed draws does not certify all 32,768 words or arbitrary analog precision. An illustrative bound conditional on iid uniform words and the assumed noise/build law: zero failures in 128 gives one-sided 95% word-error upper $p=1-.05^{1/128}\approx.02313$. Fano's inequality gives mutual information at least $15-h_2(p)-p\log_2(32767)\approx14.49$ bits **per 15-probe word** at that confidence, not per operation or for a specific build. The binary alphabet caps this at 15. With .005 pose resolution and no other adjustable quantities, the mechanical drawing upper bound is $15\log_2(89)=97.14$ bits, not a usable capacity. No nonzero experimentally proven lower bound for manufactured programs.

**R426-R429.** [Distributed solver](../simulations/cassette_learning_pack.py): simply supported Kirchhoff-Love shapes, finite patch averages with sinc factors, patch inertia as a mass outer product, relative-displacement links, modal loss. Condense onto ports or solve directly. A 75 x 25 x 1 mm soda-lime assumption gives 5,698 Hz bare and 5,442 Hz loaded for the selected branch, not 73.74 kHz. See the [plate assumptions](CWM_PHYSICAL_LEARNING_PACK_PROTOCOL.md). We modeled equivalent transverse force/displacement, **not** real piezo strain electrodes or a finite-mass common saddle. Unknown higher modes, rail impedance, bond loss, plate flatness, PZT footprint, mounting, capacitive pickup and calibration can all overturn this result.

The [layout screen](../data/results/coupled_cassette/learning_pack_20261217/layouts.csv) includes 2/3/4/8/16 slides, thickness, dimensions, loaded and bare clocks, alignment, alternating ends/faces/both, one/two rails, shared hub, opposing lobes, compliant links, alternating adhesive/load/detuning/loss, and a conditional distributed string segment. At 16, aligned, ends, faces and both were all eight above the real floor; a face-only inversion is a port sign conjugation and cannot change singular values. Twin rails increased leading gain (.282 vs .156); soft links gave six directions. Common hub gave one. Unequal loads, alternating detuning and 25 mm silica had seven; 100 mm silica eight. Different frequencies and the same assumed Q, **not a material ranking**. An oversized brass-backed disc without measured mass, aperture and bond is not a model input. A 20 mm footprint at one quarter of a 25 mm plate does not fit. No pack was measured.

The original R418 p transferred at only ~91%; no trimmed pair passed R427. Increasing 12 to 24 orders per axis changed complex rows by ~.1%, not enough to explain the miss. [R429](CWM_PHYSICAL_LEARNING_RETRAIN_PROTOCOL.md) trained the three positions against labels in that loaded solver. Fresh sets: 98.80/98.91% intended vs 49.86/49.90% crossed. **64/64** trimmed pairs passed at 12 and 24 orders and after rounding to .1 mm. Nominal-only training 98.84%; eight-build training 98.85%. Contact roll 59.05%, random pairs 42.21%, broken 49.84%, electronic copy 99.24%. Both training methods failed all 64 loose pairs. [Drawings](../data/results/coupled_cassette/learning_retrain_20261217/designs.csv) | [All paired controls](../data/results/coupled_cassette/learning_retrain_20261217/decisions.csv)

The important distinction is **training the relevant plant**, not merely optimizing harder. Trim for this model means 60 ppm RMS resonance, .1875 mm contact position, 2.5% spring and .2% equivalent patch mass. Loose means 2,000 ppm, .75 mm, 10% spring, 5% mass. At 5,442 Hz the first budget is .33 Hz, the latter 10.88 Hz; linewidth about 20 Hz. A 1 mm plate with all of the 60 ppm allocated to uniform thickness would allow roughly 60 nm effective thickness variation. The corresponding .15 g patch allowance is .3 mg. The 0.1 mm grid test only addresses location. Untouched short-term repetition on one plate cannot establish between-assembly control. No evidence hand assembly can meet the tight combined budget.

## Nonlinearity and memory

**R430-R431.** Independent train/test histories, warmup 256, input interval 80% driven, 20% free. T is measured in fitted amplitude lifetimes. Same R420 geometry; no task-specific retraining of its state. The old >=100 ms step was dozens of lifetimes. Earlier sampling addresses fading, not linear separability. Linear memory is the sum of positive held-out $R^2$ over lags 1..10, nonlinear over products of present and past. These are finite-sample scores, not independent information bits. The generous readout has eight state coordinates plus 36 products and a fitted intercept for each output.

| T/tau | .05 | .1 | .2 | .5 | 1 | 2 | 5 | 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hub linear memory | .112 | .420 | .850 | .874 | .502 | .036 | .001 | .001 |
| 44-feature linear / nonlinear | 1.38/.56 | 1.94/1.37 | 2.90/2.66 | 3.44/3.38 | 1.64/1.63 | 1.23/1.21 | .24/.24 | .001/0 |
| 44-feature temporal XOR % | 57.3 | 67.8 | 79.3 | 92.5 | 85.8 | 93.0 | 65.9 | 48.8 |
| Same, NARMA10 NMSE | .950 | .923 | .756 | .686 | .738 | .668 | .749 | .770 |

At .5, hub plus square XOR 58.97%, all linear 48.04%, local squares 81.66%, all products 92.45%. With those products, erase/negate/exchange earlier motion gave 50.05/7.26/50.12%. Matched electronic impulse convolution reproduced the state to the 1e-10 check. Three-sign parity 47.69%, order 94.98%, recurring pair 64.79%, last-four sum sign 84.39%. The ten-sample register plus products reached 93.82% XOR and .256 NARMA; an eight-unit GRU .428 NARMA, eight-state random tanh .634. Exact direct recurrence needs explicit histories, not prediction. No acoustic NARMA pass. Do not use the best of eight clocks as a new holdout. [Sequence tables](../data/results/coupled_cassette/learning_temporal_20261217/numbers.csv)

Known Tiny Shakespeare partitions, 8,192 training and 4,096 test pairs, scalar IDs. [Next-character accuracy](../data/results/coupled_cassette/learning_temporal_20261217/text.csv): majority 15.60%, current 16.09%, hub 15.50%, 44-feature 18.65%, register 18.09%, tanh 18.29%, GRU 18.65%, bigram 25.83%. Each full quadratic text decoder costs 2,925 learned scalars and argmax. This is a failed test of one encoding, not a bound on language models.

**R432.** For real coordinate vectors simultaneous coherent plus/minus detections give $\langle a,b\rangle=(\|a+b\|^2-\|a-b\|^2)/4$. With complex fields this is the real part. A single square includes both self energies and twice the cross term. The medium supplies superposition, detectors supply multiplication, electronics must supply subtraction, stored self terms, centering and reciprocal square root. For the frozen character transformer's **2,080** token-position variances the [ideal R243 calculation](CASSETTE_FACTOR_RESULTS_20261215.md) reproduced to 1e-10. New [receiver calculation](../data/results/coupled_cassette/learning_covariance_20261217/scores.csv): 64 signed coordinates, 72..135 kHz, 512 samples in 1 ms after settling, +/-16, 12 bits, .002 RMS, 150 kHz receiver pole. Dual path requires a duplicate matched structure and inverted second drive. Zero skew direct sum/differential relative RMS .020/.014%; 2% differential imbalance alone breaches 1%. Scalar-calibrated RC bypass 3.65/2.36%; hub **136/96%**. Its weakest/strongest transfer was 2.88e-7/.0678. Paying for 128 complex attenuation settings made the bypass viable but pushed the hub to its weakest signal, far below quantization and noise. Delays of 100/1,000 ns included. This task is not a transformer run; the eight-kilobyte digital correction table or ordinary variance remains preferable.

**R433.** One frozen line0 star, 2,048 training triples, 4,096 new and 32 trimmed draws. [Per-task configurations](../data/results/coupled_cassette/learning_shared_20261217/plans.csv), including differential, polarity, time, phase, local termination and separate frequency choices. Below, balanced accuracies. Each task shares three contact positions. Dedicated controls use a different drawing per task. Direct projections of the three already digital inputs are exact; applying the same nominal shared linear features in software needs no transduction.

| Task | Hub now | Best selected single | Two-term mask | All four | Dedicated |
| --- | ---: | ---: | ---: | ---: | ---: |
| Line 0 | 98.50 | 98.50 | 98.50 | 98.66 | 98.50 |
| Slab of line 0 | 96.83 | 96.83 | 96.82 | 96.84 | 96.12 |
| Line 1 | 48.56 | 83.13 | 91.94 | 98.90 | 98.70 |
| Equal sum sign | 59.75 | 70.01 | 86.05 | 98.55 | 98.29 |

Sign and central slab need only the same hub and distinct comparators (one fixed zero vs a learned symmetric window, plus mode). Selecting among 31 release features costs an address, polarity and possibly one gain; a sparse pair costs two coefficients and a selection. Full readout costs four coefficients per task, independent pickup paths and calibrated mixing, more than a direct three-vector. Nominal training used known simulated projections, no per-device readjustment. Best selections above used the cutoff, no extra propagation delay. Actual simultaneous use requires prebuffered channels with negligible backaction and a selector settled by the aperture, not a zero-time switch. Later waits span 1/16 to 93.75 cycles (about .85 us to 1.27 ms). A different carrier requires a different preparation. A loaded termination changes subsequent motion; the R433 proxy assumes displacement/velocity continuity, not a demonstrated switch or a free reconfiguration. No tested one-feature choice delivered the two unrelated rules above gate.

**R434.** Two separately trained stars. First sign controls the next drive, then a second sum with two independent new numbers. Electronic local activation; no intermediate waveform storage required. [Results](../data/results/coupled_cassette/learning_shared_20261217/stages.csv): 97.75% sign and 96.96% slab; 74.97/75.11% blocked. Selecting small hub termination changes alone 74.97%. Ideal digital second stage on actual first sign 99.44%; direct both exact. Linear unbounded diagnostic 98.61%, magnitude 98.44%, square 98.45%, rectification 98.83%, tanh 98.83%, each for its **own** target. First value scaled by .192 or .16 for the dedicated slab; magnitude, square and ReLU limited to unit amplitude. One comparator or one analog activation, one new encoding and second gain path; 1,872 active cycles plus release/settling and two from-rest assumptions. Not two passive nonlinear layers.

## Integrated test

![R435 timeline, matched interventions, full stream accuracy and example energy](../data/results/coupled_cassette/learning_report_20261217/cartridge.png)

**R435.** [Protocol](CWM_PHYSICAL_LEARNING_STREAM_PROTOCOL.md) | [Implementation](../analysis/cassette_learning_stream.py) | [Per-rule records](../data/results/coupled_cassette/learning_stream_20261217/scores.csv) | [Joint gates](../data/results/coupled_cassette/learning_stream_20261217/gates.csv)

For a newly supplied real triple, first inject two numbers together for 93 cycles, turn them both off for nine, then launch b alone for 93. The previous actual bit flips b. After these pulses a command selects sign or a central interval of the **same** scalar. The desired rule is

$$r=w_0 x_0+w_1 x_1+(-1)^{y_{t-1}}b,\quad y_t=\mathbf 1[r\ge0]\ \text{or}\ \mathbf 1[|r|<.65].$$

Actual comparator levels 0 and +/-.0312. Only the observed bit feeds back. The target trajectory uses its own correct bit and is read only by the scorer. An additional 285 cycles of paid decay, not reset, preserve residual motion. Electronic resources: three signed drivers, coherent reference, fixed timing sequencer and mode input, a sign-controlled path, one high-Z amplified receiver, three thresholds and selector, one persistent answer latch. No stored earlier x needed to answer. The simulator stores states and stimuli for diagnosis, not inference. Timing buffers, switch drivers, calibration records and the source of the current inputs still cost hardware.

Train only three positions against both cold decision losses; freeze before the sequence. Rule 0 (.39858,.56370,.37321) gave signed cold coefficients (.04912,-.03192,.04943). Rule 1 (.56485,.39829,.37317) gave (-.03246,.04922,.04944). Training sign/band 99.71/98.58% and 99.56/99.22%. Draws continuous; no exhaustive truth table. Results across **two rules on the same 64 paired draws and one common 4,096-frame schedule**:

| Intervention | Local accuracy | Accuracy against the independently evolving target |
| --- | ---: | ---: |
| Primary | 97.07% | 93.99% |
| Broad | 74.92% | 66.56% |
| Feedback off | 96.94% | 71.43% |
| No paid coast | 85.47% | 75.84% |
| Uniform contacts | 55.93% | 50.43% |
| Random contacts | 51.37% | 51.90% |
| Broken path | 50.52% | 50.59% |

On the actual trajectory, the wrong rule scored 46.32% locally. Counterfactual change **only** the pre-second-drive state with identical incoming latch and disturbance: erase 65.67%, reverse 43.74%, exchange with preceding prepared state 57.50%, replace with independent first pair 58.14%. Against the corresponding donor labels, 96.98/96.86/96.99% for reverse/exchange/replace. These diagnostic changes do not themselves propagate. The 65.67% deletion score need not be chance: b alone contains task information. Earlier motion performs necessary work here.

**63/64 joint passes**, not 63 perfect streams. Conditional on this schedule and iid simulated draws, exact 95% binomial interval approximately 91.6-99.96%, not a hardware yield interval. Sign 97.77%, band 96.33% local. Worst local margins -.01223 and -.01130. Device 34 rule 0 fell from 94.14% local to 88.28% recursive. The first failure was the decision at frame 8; 480 errors followed in total. All runs made mistakes. Removing only the idle failed the stream gate everywhere. Useful within-frame history competes with uncontrolled older motion. The trained setting is structural, x is in mechanical motion, y is in the latch. No clock table contains the earlier random inputs.

**R436.** [Independent circuit](../analysis/cassette_learning_control.py) used velocity-first states, passive coupling transforms and an augmented sine/cosine generator. Same bits on all 524,288 primary trials, maximum output difference 2.48e-14. On fresh histories/builds, mean stream accuracy 93.87%, 63/64 pairs above the stream threshold (not a repeat of every R435 gate). Conventional: keep $20x_0-13x_1$ or its exchange, add signed $20b$ and compare with zero or $13$ times full scale. Exact continuous target. Symmetric 4/6/8/10/12-bit encodings, smallest tested above 99% on both vs continuous: **8 bits** (99.73/99.71%, 100% vs the supplied quantized function). Same quantized launch on the modeled filter 93.81% vs continuous. A 14-bit signed partial and total at eight bits, a mode and feedback bit suffice, no weight fetch. A circuit equivalence is not a measured RLC product. [Scores](../data/results/coupled_cassette/learning_control_20261217/scores.csv)

**R437 and R439, a separate complete system.** [Real mass matrices](../simulations/cassette_learning_motion.py), all retained modes and velocities, four 75 mm slides, Q270, 5.442 kHz throughout, same cycle schedule, decision at 35.83 ms, period 88.20 ms. No 73.74 kHz results spliced into this example. Constant installed errors and additive noise only, no operating thermal or phase changes. Transferring R435 positions to six orders gave only 71.55% stream accuracy. Cold retrain at three orders, p approximately (.28,.55243,.28) and (.55287,.29014,.28001): 2/16 paired passes at three orders, 16/16 at six (92.51% mean), **0/16 loose** (57.85%). The common drawing is sensitive to modal truncation. [Convergence](../data/results/coupled_cassette/learning_motion_20261217/convergence.csv) | [Failures](../data/results/coupled_cassette/learning_motion_20261217/scores.csv)

With those positions unchanged on eight fresh trimmed installations, full 6/9/12 orders per axis: 92.29/92.12/92.05% mean stream. All eight passed at twelve orders (conditional 95% interval 63.1-100%). Local 95.73%, crossed 44.40%, erase 63.95%. Six versus twelve disagreed on up to 1.90% of decisions. Nine versus twelve at most .586% (12/2048), all 16 comparisons inside 1%. This is **numerical stability in that sampled model**, not a validation of simple supports, actuation or assembly spread. [Paired streams](../data/results/coupled_cassette/learning_resolution_20261217/scores.csv) | [Bit disagreements](../data/results/coupled_cassette/learning_resolution_20261217/comparison.csv)

### R440: can a single probe identify the program?

The 1,152 state coordinates are a numerical convergence choice. To measure the actual decision channel rather than borrow R425's capacity, freeze both learned rules from each of R429, R435 and R439. For the moving systems use open-loop signed inputs, pre-read-to-pre-read transition F including the paid idle, the timed three columns B and the hub observation C. The 32-by-96 matrix with blocks $C F^{i+j} B$, $i,j=0,\ldots,31$, had numerical rank three but **only one direction** above six RMS at unit input on both rules in both moving systems. The nominal 12-order reach/observe factors individually had numerical ranks 12 and 5. These are not twelve usable historical operands. Each frame ends in one real scalar, then a binary decision. The scheduled coast deliberately suppresses older frames; useful within-frame motion is compatible with very little across-frame storage.

For each actual cold row, finite differences on the three contacts gave rank three; halving the step changed J by <8e-8 relative. Nonzero-spectrum condition about 3.30-3.52 steady, 1.51-1.52 reduced, 2.72-2.76 loaded. Yet **zero** two-sided .02 position steps along those singular directions passed the three-RMS manufacturing and read criterion, even trimmed. Some directions are on design bounds. One-sided trimmed passes per rule: 2/2 steady, 0/1 reduced, 0/0 loaded. This does not prove every other codebook fails. A .005 grid gives at most $3\log_2 89=19.43$ drawing bits. Test a much coarser code: just the two already learned programs, a fixed unit vector $(1,-1,0)/\sqrt{2}$ and the pre-existing sign gate. The later operand is silent, so there is no hidden latch command in the probe.

| Unchanged pair | Trim certificates /16 | Worst trim spare | Broad certificates /16 | Individual adverse examples /32 broad |
| --- | ---: | ---: | ---: | ---: |
| R429 steady | 16 | .02948 | 6 | 12 |
| R435 moving | 16 | .04147 | 11 | 10 |
| R439 moving | 16 | .04654 | 7 | 16 |

New independent draws within each population, paired stress, constant parameters and no operating skew. Plate architectures share draws. Subtract a **bounded** three read RMS (.00671), not a bound on Gaussian noise. For moving systems subtract all older absolute taps through age 31 plus a tail. With $R=[B,FB,\ldots,F^{31}B]$, each remaining 32-frame input block has norm at most $\sqrt{96}$. Hence a sufficient tail is $\sqrt{96}\|CF^{32}\|_2\|R\|_F/(1-\|F^{32}\|_F)$ when the denominator is positive. Max trim older contribution .000681 reduced and .0007245 loaded. For a failed sample the saved older signs oppose the requested answer, with earlier ages zero and an adverse read error. Signed sources are independently bounded; even with feedback the arriving external amplitude can take either polarity. No unresolved cases. This is numerical enclosure under the declared model, not machine interval arithmetic. **One discriminable program bit on these trials**, not three independently writable analog weights, 1,152 bits, blind physical identity or a demonstrated persistent ROM. [Protocol](CWM_PHYSICAL_LEARNING_PROGRAM_PROTOCOL.md) | [Spectra](../data/results/coupled_cassette/learning_program_20261217/spectra.csv) | [Directions](../data/results/coupled_cassette/learning_program_20261217/directions.csv) | [Adverse probes](../data/results/coupled_cassette/learning_program_20261217/probes.csv)

### R441-R443: test the transducer assumption

The [strain challenge](CWM_PHYSICAL_LEARNING_SADDLE_PROTOCOL.md) addresses two places where the distributed displacement model was favorable. Real piezos impose a bending moment and respond to strain. Multiple bridges need a physical common junction. We did **not** measure either; the [new solver](../simulations/cassette_learning_saddle.py) introduces reciprocal uniform moment and area-averaged curvature plus a loaded saddle, all at steady state. Do not combine its receiver with the R439 dynamics to claim a single demonstration.

For patch-averaged displacement mode vector d, let $b_j=d_j k_j^2/k_{21}^2$, the curvature projection relative to the nominal (2,1) mode. A reciprocal source and sensor use b. With $v=i\omega R C$, eliminating the electrode voltage multiplies the drive by $1/(1+v)$ and adds a dynamic stiffness proportional to $v/(1+v)\,bb^T$, plus positive structural stiffness and loss. The receiver also has an inverse capacitance factor. Mass still acts on d. This is a reduced single-electrode model, not a circular brass-backed laminate FEM. The slow strain self-response tail uses sine completeness: subtract the retained squared patch averages from $LW/(4 A_{patch})$ and scale by inverse squared detuning factor. High-frequency material physics is not supplied by that numerical convergence trick.

Let each isolated, loaded plate have contact compliance $H_i$, free driven contact displacement $a_i$ and link impedance $k_i$. Condensation gives $w_i=(1/k_i+H_i)^{-1}$ and joint displacement $s=\sum_i w_i a_i/(Z_s+\sum_i w_i)$, where $Z_s$ contains saddle inertia, support stiffness and loss. The downstream contact force is $w_h s$. A finite-matrix explicit solve checks the reduction. The first rigid, no-load limit matched R429. At fixed 5,442.31 Hz and 135 degrees on the known inputs, strain alone still gave 99.61/99.85%. Adding the specified patch stiffness, lead damping and electrical terms together reduced it to **13.33/19.24%** before any finite saddle. The row-0 angle moved from 0.56 to 155.65 degrees and norm from .181 to .00108. Do not assign the failure to a single member of that joint intervention. A 5 mg supported saddle gave 92.26/90.70%, while 25 mg gave 99.37/99.46% **noiseless**. Magnitude and direction both change, not monotonically. All 22 ladder rows converged to within .006% from 48 to 96 orders. [Ladder](../data/results/coupled_cassette/learning_saddle_20261217/ladder.csv)

[R442](CWM_PHYSICAL_LEARNING_SADDLE_FIT_PROTOCOL.md) retained the registered 5 mg case. From 241 carriers and 16 common phases on the nominal model, select the same 5,464.49187 Hz / 157.5 degrees for both rules by maximizing their weaker signed target projection. This is **task-aware common development calibration**. It costs a search, but it never selects which rule the operator applies. No device-specific setting in the primary. Refit 24 orders, test 48, 96-order nominal change <=.023%. Independent test triples and 64 new physical-error draws; correlated common and local resonance, adhesive, PZT, support, capacitance, loading and loss spreads. See the [coefficients](../data/results/coupled_cassette/learning_saddle_20261217/designs.csv) and [all controls](../data/results/coupled_cassette/learning_saddle_20261217/summary.csv).

| Same new reference | Trim mean / paired passes | Broad mean / paired passes |
| --- | ---: | ---: |
| Original R429 drawing | 98.63% / 64 | 75.77% / 13 |
| Three contacts re-trained | 98.69% / 64 | 75.74% / 12 |
| Cyclic permutation | 58.42% / 0 | 57.37% / 0 |
| Random drawing | 42.61% / 0 | 44.19% / 0 |
| One factory trim | 98.69% / 64 | 79.11% / 12 |
| One calibrated threshold | 98.51% / 64 | 78.67% / 8 |

Re-trained nominal training/test 99.41/99.51% and 99.61/99.54%. Crossed trimmed 49.14%, disconnected 51.17%, exact electronic 100%. **The important adjustment was the common reference, not further training.** [R443](CWM_PHYSICAL_LEARNING_FACTORY_PROTOCOL.md) tested an optimistic noiseless factory pilot, 33 complex readings per drawing to maximize row magnitude over 0..10 mg extra hub load. It lifts mean broad accuracy 3.38 points but does not lift paired passes. Maximizing amplitude is not enough to preserve direction. A threshold trained on 32 noisy examples also missed. Neither qualifies as an economical rescue. The improvement over the original fixed clock is not permission to select the loudest frequency on a held-out device.

### Memory accounting

| Kind | Write, read, retention and erasure | What survived |
| --- | --- | --- |
| Structural | Choose p, mass bias, spring/film and losses once. Read with new amplitudes. Changing a drawing replaces a rule, not a bit in a deployed device. Thermal drift and a moving support disturb multiple coefficients together. | Three learned coordinates per basic drawing, not three independently guaranteed analog weights. No measured retention, endurance, yield or ROM. |
| Configurable | Termination or retained mechanical preload could change K,C. Restore previous boundary to erase; switches can exchange energy. Electronic masks are stored outside glass. | October reversible small frequency control, E3 one placement series, weak simulated boundary-only cascade. No demonstrated latch, rewrite endurance, independent addressing or usable persistent bit. |
| Dynamic | Drive displacement and velocity, sample by interference with later input, dissipate with time. Readout loading changes decay. Can reverse one contribution in simulation; a receiver null is not erasure. | One useful mixed early contribution in R435/R439, not separately readable operands, a passive register or an indefinite memory. Real Plate D decays on millisecond scales. |

## Cost and translation

**R438: scenarios, not measurements.** [Registered job](CWM_PHYSICAL_LEARNING_COST_PROTOCOL.md) | [Parameters](../data/results/coupled_cassette/learning_cost_20261217/regimes.csv) | [Bills](../data/results/coupled_cassette/learning_cost_20261217/prices.csv) | [Alternatives](../data/results/coupled_cassette/learning_cost_20261217/alternatives.csv) | [Reuse](../data/results/coupled_cassette/learning_cost_20261217/sensitivity.csv). Price per correct, on-time answer, no retries. Inherit the R436 8-bit mean for scenarios; frequency scaling, actual decision and switching delays, manufacturing and service accuracy at these prices are **not established**. In particular this is not a price measurement of R439.

For a sinusoid through R into C, resistive loss per drive is $V_{pk}^2 R(\omega C)^2 t/[2(1+(\omega RC)^2)]$ times squared signed amplitude. Sum over the actual quantized triples. Separate budgets for DAC, 279 driver-cycles, front end for 195 cycles including propagation, clock throughout, standby during the remaining 285, switching, three comparator decisions and latch/control. A single thermal scale $k_BT/(2\sigma^2)$ at 300 K and .002 RMS gives .518 fJ in a normalized single coordinate; divide by efficiency as a **favorable illustrative** launch requirement, not an attainable modal noise floor. Pricing omits detailed electromechanical back-action; required energy may be much higher. A placeholder .01 J of incremental setup/training/fabrication over a billion uses adds 10 pJ. These are explicit hypotheses, not component data.

| Scenario | Slot | Digital source: energy / correct | Waive launch for native input | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Macro, .5 V peak, 4.1 nF, 220 ohm | 6.510 ms | 2.003 microjoules | .674 microjoules | Historical-scale RC only; receiver and clock alone expensive. |
| Optimistic 10 MHz, 1 pF, .1 V | 48 us | 167.61 pJ | 68.78 pJ | Not a foundry projection. |
| Implausible 100 MHz, zero drive/bias costs, perfect efficiency | 4.8 us | 10.79 pJ | 10.72 pJ | Only here can sharing cross: >=3 independent outputs at a billion uses. |
| Direct fixed shift/add at assumed 5 pJ | after b, plus assumed 20 ns | 5.014 pJ | ADC price dependent | Exact on supplied 8-bit inputs. |

Macro per-request RC heat ~106.6 nJ, generation 1,135 nJ, receiver 397 nJ, clock 195 nJ, standby 38.7 nJ, remaining conversion/activation/control and calibration in the bill. No free idle. There is no avoided weight traffic relative to fixed shift-add; a 16-bit pair of small lookup tables for the two signed coefficients would use 1,024 bytes, or use fixed combinational shifts. No area or standby claim. The sensitivity table also grants direct SRAM, MCU, analog sum, capacitor hold, digital filter, RLC, analog/digital in-memory their own assumed complete event prices. Their state column counts the logical partial or latch, not the extra analog states, filter registers or layout area. Costs of their exact or ideal arithmetic are illustrative, not hardware validation. The analog hold and lookup paths must preserve sign until b. For a mechanical source the analog controls may also avoid conversion; the native column is an optimistic waiver, not a new sensor result. Uncertain demand for delayed sensing remains separate.

For n equally useful outputs let F be shared preparation energy, M marginal receiver plus per-result costs, c pilot fraction, S incremental setup, L uses, D direct cost, $a_h,a_d$ accuracies. The required inequality is

$$ n\left[D a_h/a_d-(1+c)M\right]>(1+c)F+S/L. $$

At 5 pJ direct the per-output ceiling is 4.704 pJ; optimistic M=44.43 pJ, so no positive efficiency, deployment lifetime, calibration rate or number of parallel outputs cures it. Even waiving setup and launch still fails. At the optimistic price a single excitation must replace at least 84 otherwise necessary 2 pJ MAC equivalents, **not** the three coefficients implemented. At the ideal limit one output requires about 2.18 billion uses to amortize .01 J; three independent outputs would require usable rank at least three, not two thresholds of one scalar. A shared digital projection can reuse its answer too. Without a verified system budget, the bound is a target, not an impossibility theorem for other technologies.

### MEMS feasibility

The smallest modeled delayed unit uses two active addressed inputs, the retained third leaf and one readout. The simplest **tested full rule** has three input regions, one receiver, three signed-overlap design variables, one decision and a feedback bit. No evidence for dropping the silent leaf without changing the dynamics. A useful chip study would pattern two-lobed beams or plates with compliant links landing on opposite sides of the node. Etch length/width/thickness and bridge width for frequency and g; patterned films for mass bias, electrode footprint and sign; anchors and lossy films for c. Etch, mass, stiffness and loss are correlated, not independent CAD sliders.

| Device | What carries over | First barrier |
| --- | --- | --- |
| Coupled beams or flexural plates | Signed nodal contacts and mode overlap, closest to the equations | Support motion, residual stress, shape and frequency match |
| Membranes or rings | Signed lobes and potentially close mode pairs | Tension gradients, degeneracy splitting and detuning control |
| Phononic defects / routed networks | Isolation, localized coupling and delayed returns | Dispersion, finite links, loss and port area |
| Surface / bulk acoustic wave devices | Delays and tapped filters / compact high-frequency modes | Electrode loading, path length and mode access; no assumed identical geometry |
| Piezo arrays plus CMOS | Local buffered probes, switches, pulse polarity and thresholds | DAC fanout, parasitics, thermal noise and analog overhead |

Preserve relative coupling to damping (.30), Q about 270-293, spacing divided by linewidth, $T/\tau$ (93 cycles about one lifetime, nine about .10, idle about three), launch uncertainty below the modeled fraction of a turn, and signal-to-disturbance rather than scaling kHz directly. 50 ns at 73.74 kHz is .00369 cycle, .369 ns at 10 MHz. At that example the 93-cycle burst is 9.3 us; a new command must settle before its aperture, and feedback before the next dependent b (387 cycles from the last read). A sampled unaliased 10 MHz carrier needs >20 MS/s plus transition bandwidth or a characterized analog sampler. The modeled RMS budget corresponds to at least nine ideal symmetric full-scale bits **if** quantization alone consumed that allowance. The ADC need not exist on a comparator-only production path. Keep input, clock and threshold errors separate.

60 ppm at Q270 is .016 linewidth. A pure length law $f\propto L^{-2}$ would allow about 30 ppm fractional length, 3 nm on 100 micrometers, before stress, thickness, anchors and PZT loading; a .0025-span pad position allowance there is 250 nm. Compare the effective mass ratio and terminal impedance to mechanical impedance through a **measured** electromechanical transformer, including noise and loading, before porting. No foundry covariance, trimming yield, endurance or energy measurements exist. A four-region unit has at most three fitted p variables; zero proven manufactured weights. Combining units requires modal isolation, simultaneous independent inputs, repeatable calibration and paid regeneration. Dividing 262,144 ideal regions into disjoint groups of four gives at most 65,536 such layouts before routing and defects, not evidence of that many independent units or dense layers.

## Assessment

Evidence scale: **0** no positive CWM support for the claim; **1** mechanism or indirect precedent; **2** reproducible but limited numerical evidence; **3** convergent controlled numerical evidence or direct evidence of a constituent effect; **4** complete measured CWM task; **5** independent physical replication at claimed scope. Judgment of readiness is not a probability. No computation here earns a 4.

| Dimension | /5 | Strongest support | Remaining obstacle |
| --- | ---: | --- | --- |
| Physical weighted summation | 3 | Plate superposition, simulated signed rows | No measured learned coefficients; precision failures |
| Programmable physical relationships | 2 | Reversible boundary shift and contact swaps in models | No reproducible programmed assemblies |
| Learned physical geometry | 3 | R429 swaps, R439 retained performance | Unknown actual transfer of support and patches |
| Nonlinear computation | 3 | Slab and delayed XOR with explicit detectors | Electronics perform the nonlinear step |
| Machine-learning inference | 2 | Held-out 3 vs 8 and three-class vectors | Restricted split and model-only plant |
| Transient physical memory | 3 | Measured ringdown, causal model transplants | Later computation not measured physically |
| Physical recurrent computation | 2 | Continuous R435/R439 | Latch, errors and filter equivalence |
| Fixed-weight compute-in-memory | 2 | Query directly sees designed coefficients | No replicated persistent physical operator |
| Reprogrammable compute-in-memory | 1 | E3 perturbation and small reversible shift | No retained, independently rewritable rule |
| Multi-task readout | 2 | Two related tasks at one hub | Independent tasks buy masks |
| Cascaded computation | 2 | Comparator re-drive | Two cold regions and no measured interface |
| Manufacturing robustness | 2 | Trim passes and sensitivity curves | Loose failures; spreads hypothetical |
| Effective computational dimension | 2 | Jacobian, code and history spectra | No measured multiport singular floor |
| Electronic resource reduction | 1 | Partial sum can be replaced by motion | Timing, source, detector and latch still needed |
| Energy plausibility | 0 | Only an unphysical limit crossed on reuse | Negative marginal budget; no power traces |
| MEMS feasibility | 1 | Dimensionless targets and external precedents | Foundry and transducer model missing |
| Scientific originality | 1 | Specific paired attribution protocol | Extensive wave-learning precedents |
| Publication readiness | 2 | Protocols, negative controls, verified artifacts | Independent replication and stronger coupling evidence |
| Commercial potential | 0 | No competitive implementation | Direct electronics win the tested job |

| Decision | Recommendation | Evidence that changes it |
| --- | --- | --- |
| Fundamental research | **GO** | Stop this mechanism if physically constrained strain/saddle models remove both swapped rules. |
| Macro prototype | **CONDITIONAL GO** | Safety clearance, explicit authorization and reproducible two-plate signed reversal before any pack. |
| Physical ML demonstration | **CONDITIONAL GO** | Independent blind rule swaps with matched dummy, same decoder and later session; stop if the loom predicts the answer. |
| Fixed-weight cartridge | **PIVOT** | Demonstrate a repeatable passive projection first; reconsider after yield, retention and a full service budget. |
| Reprogrammable architecture | **STOP** | Reopen only with repeatable retained writes, erase, independent read and endurance. |
| MEMS feasibility | **CONDITIONAL GO** | Desk-only process and impedance study; require tolerances from a real process and multi-device evidence before a fabrication decision. |
| Specialized commercial accelerator | **STOP** | Require an independently measured advantage at comparable accuracy over the simplest direct implementation. |
| Mechanical sensing branch | **GO** | Separate R416 question, no new hardware permission; require a genuine native signal and matched direct acquisition costs. |

**Next discriminator:** identify and validate the complex signed port response and shared-junction impedance independently. R441-R443 show why choosing a physical drawing without this information is premature. An actual contact crossing a node is the smallest decisive bench question, not a ten-class chip. Keep the [hardware hold](CWM_PHYSICAL_LEARNING_BENCH_PROTOCOL.md) and the original closeout intact. The model learned a physical relationship. Whether glass will hold it is still an experimental question.