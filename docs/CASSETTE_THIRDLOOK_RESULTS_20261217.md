# R385-R403 | Let the echo arrive early

**A third reading broke every previous match and still did not solve the problem.** For every choice of three times on the original 29-point grid, a different sparse history could give the same three digitized values as a persistent train. The useful change was to leave the source clock alone and make the wave return seven ticks early. Each additional round trip then put an older event seven ticks earlier in the listening window.

In the model, one pickup gave four readings spanning **416.67 us** from events spanning **9.25 ms**. Moving both contacts 1.08 mm in the same direction, without changing their separation, improved the readout further. On a fresh set of 96 stiffer assemblies it recovered **every one of 81 ordered words** of positive, absent and negative events on every assembly. A nonzero event had to be at least 0.25 of full strength. Earlier activity did not have to stop. On softer supports only 61 of 96 passed at base timing.

This is a **simulation of a marked source and a hypothetical guide**. It does not count 32 events, recover arbitrary waveforms or supply its own clock. Precise four-amplitude recovery failed under drift. A direct sign register or four switched holds also served the word task. The opportunity is to leave the history in motion until asked, where a mechanical input and a usable timing reference already exist. [Lab diary and reproduction](lab_diary_20261217_thirdlook.md).

![Simulated sensitivity to the four most recent events, binary decisions and paired results when both contacts move](../data/results/coupled_cassette/thirdlook_20261217/thirdlook.png)

## What the third reading ruled out

[R384](CASSETTE_CYCLEFOLD_RESULTS_20261217.md) left 96 examples where three events at ages 0, 6 and 9 matched the two readings of a 32-event train. Age 0 means the latest source marker. Of the available times, index 19 gave the largest minimum split on those examples. But on the nominal guide a new pair at indices 7, 16, 19 gave **137, 55, -1** on both histories. The sparse history used ages 1, 7 and 15. The train strengths varied, and both histories used older activity. This was not a match of two quiet-start center examples. [Replay](../data/results/coupled_cassette/thirdlook_20261217/replay.csv), [third times](../data/results/coupled_cassette/thirdlook_20261217/legacy.csv), [opposing histories, noise and codes](../data/results/coupled_cassette/thirdlook_20261217/clocks.npz).

R385 strengthened the **binary** question. One class has 32 consecutive events of a common sign, each independently between 0.9 and 1.1 times 0.14258513 in magnitude. The other has at most three events anywhere in those slots, each of either sign up to unity, or a train of alternating signs in the same magnitude band. In both classes all preceding strengths are independently in $[-1,1]$. Zero amplitudes in the 4,960 triples cover smaller supports. The two alternating orientations bring the total to 4,962 rival boxes. No event labels are available to the reader.

On the original 213.12 mm guide, **all 29 readings together** separated those boxes at nominal settings. The tightest support was 1, 7, 15: half-distance 0.000389113, independently evaluated projection margin 0.000389103, charge 0.000347022, leaving just 0.000042081 in normalized voltage. An eight-reading solution at 5, 7, 12, 14, 16, 18, 19, 26 left 0.000014839. Three shorter attempts missed 141, 6 and 4 boxes. Eight is sufficient, not proven minimal. We retained the full projections and used merged banks of eight directions for 29 inputs and nine for eight. [Separation](../data/results/coupled_cassette/thirdlook_20261217/screen.csv), [selection](../data/results/coupled_cassette/thirdlook_20261217/attempts.csv), [merged banks](../data/results/coupled_cassette/thirdlook_20261217/cover.csv).

R386-R388 and R393 tested actual shared ADC codes, not just a failure to find a separator. Each of the 3,654 possible triples on the original guide had a collision, including all 27 extensions of 7 and 16. Of these, 3,297 needed no older activity. **Every triple on each of the two new nominal guides below also collided**, there even with quiet prehistory. Four readings suffice on each of those two guides, so four is minimal there for fixed, nonadaptive choices on this grid and this binary question. No such minimum is claimed for continuous time, adaptive sampling, other hardware or the later translated contacts. [All 10,962 schedules](../data/results/coupled_cassette/thirdlook_20261217/clocks.csv).

## A return that shifts with age

One tick is 1/48000 s or 2.88 mm of nominal travel. Markers stay 148 ticks apart (37 slots, 3.08333 ms). Let $g$ be the direct gap in travel ticks and $148+s$ the round trip. The direct path with $n$ extra round trips from an event $n$ markers ago arrives, in the ideal nondispersive picture, at

$$
t_n = g + n(148+s) - 148n = g + ns \quad \text{ticks after the latest marker}.
$$

For $g=40$, $s=-7$, the four ages 0 through 3 give 40, 33, 26, 19 ticks. **Oldest first.** For $g=17$, $s=+7$, they give 17, 24, 31, 38. **Newest first.** These are path times, not the ADC peaks. The finite guide calculation retains both ends, reflected paths, dispersion, loading and the cold receiver. It selects which past event dominates each measurement, not a reversal of the waveform.

| R390 reader | Round trip (ticks) | Length (mm) | Gap (mm) | Loss (/s) | Indices by age 0,1,2,3 | Binary levels by age | Last (us after cue) |
|---|---:|---:|---:|---:|---|---|---:|
| Reverse | 141 | 203.04 | 115.20 | 120 | 25 19 12 5 | 157 100 64 39 | 572.917 |
| Forward | 155 | 223.20 | 48.96 | 75 | 2 10 17 24 | 142 115 70 53 | 552.083 |

The reverse receiver samples in chronological order **5, 12, 19, 25**. Indices start at zero, half a tick after wake. For the binary decision, orient each signed code by the nominal response. All four must exceed their own levels with one common sign. Every three-event support leaves at least one of the four ages empty. To make that useful, the weakest train at each chosen time must clear what the three largest unrelated coefficients and **all** earlier motion could produce there. We then checked each full rival box and both alternations against the frozen integer decisions. No pilot or live fit.

R389 screened 155 layouts and loss settings; 58 passed the simple age test. None passed with the original 30/s loss or with synchronous returns. R390 recomputed the two choices over the full history: spare binary margins 0.007507 and 0.007155. At the reverse gain, restoring 30/s or removing slip at the same 40-tick gap exceeded the sampled range. Even allowing a new span and schedule did not recover the simple criterion there. These comparisons do not isolate the effect of direction: the two successful layouts also differ in placement and loss. [Designs](../data/results/coupled_cassette/thirdlook_20261217/layouts.csv), [full checks and controls](../data/results/coupled_cassette/thirdlook_20261217/frozen.csv).

## What a pass means

The source may launch one signed sine-squared lobe of duration 83.333 us per marker at a known phase. The nominal 10 um tensioned guide has speed 138.24 m/s, bending, two moment-free end supports and two loaded contacts with normalized inertia 1 us and drag 0.02 each. The receiver is off before the cue at tick 16 and starts cold at 18. **The guide is not reset.** Last acquisition by tick 48 (1 ms from the latest marker), fourth-order 12 kHz low-pass, signed 12-bit nearest-even ADC, normalized additive error up to 0.0001. Full signed-input headroom is checked at all 29 guard samples, even for a four-read decision. This is not continuous-time saturation protection.

For each sampled installation and timing record we bound every allowed input, not just a trial waveform. The response retains 384 turns (1.184 s) and charges [the R369 bound](CASSETTE_CYCLEFOLD_TAIL_PROTOCOL.md) for still earlier motion and transform images plus a tested numerical allowance of $10^{-5}$ before scaling. Linear extrema over interval inputs follow by choosing a sign for each coefficient. Floating projections pay half a code as well; integer tests use the actual half-bin boundaries. A miss of a sufficient bound is unresolved unless a legal history gives an error or the range gate denies service.

Each cohort contains 96 new simulated installations. Stiffer supports use independent nominal $Z/k$ draws from 0 to 0.25 us, softer copies eight times those values. Include construction, contact impedance, receiver and subsequent parameter changes, including up to 20% changes to support compliance and drag. Parameters stay constant within each record. Base period variation is +/-100 ppm; **5x** multiplies only that draw. Independent interval wander and launch offsets are each +/-0.25 us, sample jitter +/-0.05 us. Columns reuse the same installations, not four independent populations. Counts are conditional on those draws and this model, not manufacturing yield.

| R392 binary passes /96 | Stiffer | Stiffer 5x | Softer | Softer 5x |
|---|---:|---:|---:|---:|
| Reverse, 4 | 96 | 96 | 55 | 60 |
| Forward, 4 | 96 | 96 | 50 | 54 |
| Aligned, 8 | 0 | 0 | 0 | 0 |
| Aligned, 29 | 0 | 0 | 0 | 0 |

At stiffer base the fixed aligned 29-reading rule gave 90 witnessed errors and six unresolved cases; the eight-reading rule gave 88 and eight. This does not rule out other decoders. The reverse rule's smallest passing margin there was 0.003392. At softer base it gave 39 witnessed errors and two unresolved. [R392 results](../data/results/coupled_cassette/thirdlook_20261217/services.csv).

The electrical tests found collisions for all 364 triples of parallel leaky states, all 14 cascade-plus-one choices and the last three direct samples. Of four four-pole designs, two separated nominally, one was unresolved and one collided. The two fixed banks passed 11 and 0 of 96 at base timing despite both getting all 96 center examples right. Four consecutive equal nonempty direct signs and the 100 ms holds passed 96/96 at both clock settings. With the same 0.05 threshold the oldest 10 ms hold faded too far; this is not a limit on optimized holds. [Electrical search](../data/results/coupled_cassette/thirdlook_20261217/electrical.csv), [direct controls](../data/results/coupled_cassette/thirdlook_20261217/direct_summary.csv).

**What did the positive answer mean?** On all 96 new stiffer base assemblies in R399, just four same-sign center pulses in the last four slots, quiet elsewhere, also triggered the reverse binary rule. Four events are outside the promised alternatives. The direct four-sign rule accepts them too. Neither detector proves 32 occurrences.

## Four strengths failed

R394-R398 asked for the actual four signed strengths, each within 0.05, with every older strength arbitrary. On the binary timings the nominal worst bounds were 0.078160 reverse and 0.115397 forward; using 29 readings gave 0.011637 and 0.023559. Searching **all 23,751 quartets on each** produced opposing histories with the same four zero codes for every quartet. The smallest resulting error lower bounds were 0.078069 and 0.115355. Adding readings greedily got reverse to 0.049412 at seven and 0.033808 at eight; seven is not proven minimal. [Strengths](../data/results/coupled_cassette/thirdlook_20261217/retrieval.csv), [quartets](../data/results/coupled_cassette/thirdlook_20261217/square.csv), [additions](../data/results/coupled_cassette/thirdlook_20261217/additions.csv).

More loss deliberately forgets interfering history. Across 155 layouts and 3,681,405 four-time combinations, 41 layout winners passed the full nominal check. With the forward dimensions but **240/s** loss, indices 2, 10, 17, 24 gave 0.019144: 0.013417 older leakage and 0.005727 electronics and allowance. The trade was a maximum inverse row gain of 16.00. Independent scaling of the four readings without removing their mutual interference gave 0.195866. [Loss search](../data/results/coupled_cassette/thirdlook_20261217/forgetting.csv).

| R398 high-loss guide, stiffer base | Fixed /96 | Pilot /96 | Fixed worst | Pilot worst |
|---|---:|---:|---:|---:|
| At installation | 8 | 61 | 0.329124 | 0.076743 |
| Timing variation only | 8 | 57 | 0.329559 | 0.078392 |
| Full drift | 8 | 7 | 0.401083 | 0.200815 |

Calibration cost 64 zero markers, one known pulse and three zeros: 68 turns (209.67 ms), four cold windows and 16 conversions. Unknown preceding history still counted. At installation the central pilot codes would pass all 96, but only 61 passed for the entire allowed calibration interval. Under drift, 87 fixed and 76 calibrated misses had actual counterexamples; one and 13 remained unresolved. Even the original reverse 29-reading fixed inverse passed only 2/96 there. The high-loss guide's separate binary rule passed 0/96. **A good nominal inverse was not a stable register.** [Live bounds](../data/results/coupled_cassette/thirdlook_20261217/strength_summary.csv), [binary check](../data/results/coupled_cassette/thirdlook_20261217/register_binary_summary.csv).

Direct capture and both hold times passed 96/96 at both rates with worst bounds 0.010672, 0.016567 (100 ms) and 0.025111 (10 ms). This comparison assumes **known nominal droop compensation** for the strengths, unlike the uncorrected binary thresholds. [Peak controls](../data/results/coupled_cassette/thirdlook_20261217/peak_summary.csv).

## An empty slot exposed the geometry

R399 instead asked for an **ordered word**. Each of four recent markers may independently be zero, positive in $[0.25,1]$ or negative in $[-1,-0.25]$. Every older marker is arbitrary. Each code independently gives its sign above its magnitude threshold and zero otherwise. Keep the R390 times, nominal gain and no pilot. Levels in age order are 220, 134, 84, 51 reverse and 204, 151, 106, 71 forward. A pass requires all four outputs for **all 81 words**, including every allowed magnitude and all earlier interference. Nothing is promised inside the missing band between zero and 0.25.

| R399 word passes /96 | Stiffer | Stiffer 5x | Softer | Softer 5x |
|---|---:|---:|---:|---:|
| Reverse, minimum 0.25 | 92 | 93 | 39 | 36 |
| Forward, minimum 0.25 | 1 | 15 | 0 | 1 |
| Reverse, minimum 0.125 | 0 | 0 | 0 | 0 |
| Reverse, minimum 0.5 | 92 | 93 | 74 | 75 |

With the same thresholds, making present events twice as strong did not repair the four reverse stiffer base misses. Of 7,776 word/fixture pairs, 7,719 were certified at minimum 0.25. In **all four** missing fixtures the limiting case was an **empty age 3** that looked occupied. Age 7 had the largest unrelated coefficient in each. Removing the terms older than the four desired events would have given 96/96. That was a diagnostic only. [Words](../data/results/coupled_cassette/thirdlook_20261217/word_summary.csv), [interference](../data/results/coupled_cassette/thirdlook_20261217/breakdown.csv).

The ideal age-3 direct return is at tick 19. The two single-reflection paths from age 7 coincide near tick $70.5-7\times7=21.5$. **Sliding both contacts together** leaves the direct distance and the round trip alone but lengthens one reflected route and shortens the other by twice the slide. At 1.08 mm (0.375 tick) their ideal times become 20.75 and 22.25. The contacts move to 45.00 and 160.20 mm along the same 203.04 mm guide. This changes the whole loaded response; it does not selectively erase age 7.

R401 used 25 offsets, three losses and six end settings. **No nominated design cleared the full stress grid.** Before R402 we froze the unchanged layout, a threshold-only control (223, 152, 82, 29), the 1.08 mm move with unchanged thresholds, and a 1.80 mm move with new levels (223, 157, 99, 50). Same gain, clock and acquisition times. Compare within a **new** cohort at minimum 0.25, not against the 92 in R399. [Design grid](../data/results/coupled_cassette/thirdlook_20261217/grid.csv), [nominations](../data/results/coupled_cassette/thirdlook_20261217/selected.csv), [decision rule](CASSETTE_THIRDLOOK_TRANSLATE_PROTOCOL.md).

| R402 word passes /96 | Stiffer | Stiffer 5x | Softer | Softer 5x |
|---|---:|---:|---:|---:|
| Unchanged | 93 | 93 | 39 | 39 |
| Levels only | 14 | 28 | 7 | 5 |
| Move 1.08 mm, same levels | 96 | 96 | 61 | 57 |
| Move 1.80 mm, new levels | 96 | 87 | 49 | 45 |

The 1.08 mm move gained **3, 3, 22 and 18** complete passes, losing none in any paired column. It met the predeclared rule. Minimum remaining stiffer margins were just **1.322 and 0.829 ADC codes**. The 1.80 mm version lost eight previously passing fixtures under stiffer timing stress and had two range denials in each softer column. All other word arms had zero range denials. Direct signs, 100 ms and 10 ms holds each passed all 96 at both rates. [Paired comparison](../data/results/coupled_cassette/thirdlook_20261217/paired.csv), [direct results](../data/results/coupled_cassette/thirdlook_20261217/moved_direct.csv).

The separate binary check stayed at 96/96 for both stiffer columns on all three geometries. Softer results went from 51 and 51 to 77 and 75 at 1.08 mm and 91 and 90 at 1.80 mm. The larger movement helping one question more does not make it the better word reader. [Binary comparison](../data/results/coupled_cassette/thirdlook_20261217/moved_binary_summary.csv).

## What the delay buys

The resource named first was **electronic capture before the cue**, then late conversions and receiving paths. The guide needs no pre-cue electronic snapshots of the input. It does need a continuing marked source (324.32 opportunities/s), timing reference, two contacts, two supports, controlled loss, physical state and a cold receiver. Four 12-bit values pack into six bytes. At ten isolated queries/s that is 40 gated conversions/s. Sampling every bin through the last reading instead costs 26 bins per reverse query or 25 forward. Reverse leaves 93.75 us to the deadline, forward 114.58 us. These are acquisition times, not measured decoding times.

A direct marker comparator can update a sign and a counter saturating at four, or retain four ternary entries, with **no multibit ADC**. Four 12-bit amplitudes take 48 bits if sampled at every marker. Four switched holds take early samples at the same rate but also need just 40 late conversions/s through one buffered path, finishing nominally 114.58 us after the cue. The model charges hold offset, noise at capture and read, and decay. The four leaky channels instead keep four continuous states and require four paths. [148 resource comparisons](../data/results/coupled_cassette/thirdlook_20261217/cost.csv).

No complete-module advantage in energy, speed, area or cost has been measured. For an already electrical source, use the direct solution. The result worth carrying forward is narrower: a small mismatch between propagation and repetition can turn **age into reading time**, and contact placement can change interference without changing that spacing. The next question is whether a real class of already mechanical, phase-marked signals can meet the needed timing, loss and support margins without spending more on preparation than a direct recorder needs.