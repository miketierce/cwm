# R194-R201 | When does an exception stop mattering?

**The first veto saved readings. The last veto was more useful to the writer.** These are different results on different inputs.

* On simulated simultaneous tones, a strong early reading canceled **13,317 of 16,640** later digital captures. At the reference prices this still cost **20.44 nJ** per exact first-veto answer, against **15.43 nJ** for direct acquisition. At an expensive converter price the best plate route appeared to beat the switched circuit, 20.91 vs 22.53. Giving the circuit the same fixed wiring brought it to **20.85**. No demonstrated plate advantage.
* On the known digital writer trace, all 23 qualifying run starts vetoed the first default. The strict first-only rule supplied **zero** suggestions. Testing whether the last veto had passed at any eligible cursor supplied 27 uncached defaults, all that the full mask supplied here. But 23 were already unanimous. The other four were the **same context in four blocks**.

No build. This is offline inference from frozen greedy answers and an idealized small-signal simulation, not energy, fabrication or acquisition data. The [measured plate record](CLOSEOUT_202611.md) is unchanged. No new training, hardware operation or independent text test.

[Previous study](CASSETTE_LEVEL_RESULTS_20261215.md) | [Question](CASSETTE_FIRST_VETO_PROTOCOL.md) | [Figure](../data/results/coupled_cassette/first_veto_20261215/first_veto.png) | [Inventory](../data/results/coupled_cassette/first_veto_20261215/inventory.json) | [Diary](lab_diary_20261215_first_veto.md)

![Simulated early stops and service prices, exact permission counts, and the separate digital writer replay](../data/results/coupled_cassette/first_veto_20261215/first_veto.png)

Top: balanced waveform schedule with adverse meter offset. Guaranteed stops are a sufficient lower bound on those supports, not a second population. Bottom left: all admissible sets, not balanced probes. Bottom right: known text, single known predecessor, no waveform or physical price.

## R194 | One answer instead of 31

Keep the [R160 first-greedy-ID image](CASSETTE_RUN_GATE_RESULTS_20261215.md). For each public ending $b$ and run length $r=1,\ldots,31$, the default is the modal answer over all 64 possible earlier IDs $a\ne b$ for the complete window $a^{32-r}b^r$. A bit is set when the actual answer differs. With a nonempty set of 1-4 possible predecessors, the full [R176 word](CASSETTE_SPATIAL_RESULTS_20261215.md) is the OR of those masks. Now return **only the shortest vetoed length**, or 0 if none. This five-bit answer cannot reconstruct the full word.

If a run of $b$ follows at least 31 copies of $a$, and the writer keeps entering $b$, the earlier defaults before the first veto are safe for every member of the set. No claim about what the writer will type. A veto neither identifies a replacement nor says that all members disagree. The primary resource is **modeled nJ per exact answer by 4.568 ms** on the same analog input. No credit for hypothetical model calls.

Order clear internally as 32. The first veto of a set is the minimum singleton rank. Scan the frozen dense answers separately to verify the ranks. For a class of $m$ predecessors with $l$ less urgent members, exactly $\binom{l+m}{k}-\binom{l}{k}$ sets of size $k$ have that answer. This counts ties once. There are 265 classes summed over endings, at most ten for one ending. Only 200 classes need explicit tests: the least urgent is implicit when all others are absent. For **19 endings** that implicit answer is a real veto, not clear. Silence would invalidate this rule.

| Set size | Legal sets | First = 1 | Clear | First = 1 on 4,160 probes | Clear on probes |
|---:|---:|---:|---:|---:|---:|
| 1 | 4,160 | 2,674 | 850 | 2,674 | 850 |
| 2 | 131,040 | 109,390 | 13,444 | 3,357 | 485 |
| 3 | 2,708,160 | 2,440,654 | 186,505 | 3,663 | 331 |
| 4 | 41,299,440 | 38,362,878 | 2,211,675 | 3,861 | 226 |

The balanced schedule has 13,555 immediate vetoes, 1,892 clears, 776 second-position answers and just one answer of 31. Neither weighting is an observed language frequency. [Classes](../data/results/coupled_cassette/first_veto_20261215/domain.csv) | [Full histogram](../data/results/coupled_cassette/first_veto_20261215/frequencies.csv)

## R195-R196 | A low reading is not a no

Assume one already-present electrical burst of distinct 72-136 kHz integer-grid tones, amplitudes 0.441-0.561, arbitrary phases, 4 ms on every 4.568 ms. Public ending only. No free labels, occupancy, gain or phase. One total force on a Q300 tile per ending; one leaf per nonimplicit ID, **3,218 leaves** across the bank. Read twice the mean of terminal voltage times pickup velocity over 1 ms. The optimistic gain for an average over $m$ of $N$ leaves is $Nm$, up to **3,402x** on the early pickup. Separately cap that gain at 65x. Assume ideal timing, unloaded pickups, no saturation, and +/-0.02 error **after** amplification. No independent noisy-tap guarantee.

The first reading uses [1.998, 2.998] ms, with 1 us for logic. A decision at **2.999 ms** can cancel a [3, 4] ms fallback. A decision at 4.001 ms cannot: another 1 ms would finish after the deadline and outside the drive. Every branch still receives its scheduled full drive and carries its state forward, including across skipped reads. Only the unstarted work is saved.

Bound the quadratic work over allowed amplitudes, cross terms, phases and prior releases. The one-sided threshold is the first 1/2048 step strictly above the largest bounded no-first reading including error. **High authorizes 1. Low requests more evidence.** Only 3 of 65 single early pickups per design certified both outcomes. For a two-sided test use a rounded midpoint, split a failing group by original ID modulo four, then split failing lanes into singletons. All final two-sided plans qualified. Only a certified absence lets the late bound exclude current first-priority tones, never their history.

* `hybrid`: one high-only test; otherwise perform a complete sampled `first` read including priority one.
* `defer`: the same test; otherwise measure every late `parallel` channel, including priority one.
* `staged`: pay for all early presence/absence channels; on a certified absence read all remaining explicit classes in parallel. Two-class endings already have an answer.
* `parallel`: measure all explicit priorities late. No refund for logically irrelevant readings.

The [R179 schedule](CASSETTE_SPATIAL_REPLAY_PROTOCOL.md) includes 16,640 balanced probes, 11,254 reachable-word representatives and 1,584 pivotal probes. Replay nominal and stressed voltages, seed 20261217. Track the entire chronology within each run. Both polarities of meter error are checked; the adverse low side gets the primary bill. All 28 route/offset configurations returned 58,956 exact on-time answers each. These reuse the same inputs, not independent samples of demand. The ADC uses the same periodic voltage in either 1 ms aperture, with the prior sampled error challenge. Simulation of the launch waveform does not give the controller a decoded set.

| Early reader | Guaranteed stops | Replay, low | Replay, high | Low-side ADC fallbacks in hybrid |
|---|---:|---:|---:|---:|
| Restored glass | 10,051 | 13,317 | 13,553 | 3,323 |
| Glass, 65x cap | 136 | 331 | 13,541 | 16,309 |
| Switched RLC | 8,146 | 12,121 | 13,275 | 4,519 |
| Fixed RLC | 10,280 | 13,358 | 13,553 | 3,282 |

The guarantee uses the 16,640 specific supports but allows all permitted strengths, phases, errors and prior histories. It is computed offline, not used to decide. No upper bound proved a first-hit stop impossible. Charging every unproved stop as unresolved gives conservative costs on these supports, not exact worst cases or guarantees on an arbitrary traffic mix.

[Timing protocol](CASSETTE_FIRST_VETO_TIMING_PROTOCOL.md) | [Plans](../data/results/coupled_cassette/first_veto_20261215/plans.csv) | [Thresholds](../data/results/coupled_cassette/first_veto_20261215/channels.csv) | [Bounds](../data/results/coupled_cassette/first_veto_20261215/bounds.csv) | [Replay](../data/results/coupled_cassette/first_veto_20261215/replay.csv) | [Activity](../data/results/coupled_cassette/first_veto_20261215/activity.csv)

## R197-R198 | What was actually avoided?

`first` acquires 140 five-bit samples and uses a shared FFT, tests the first mask, then consults other explicit masks only when needed. It reads 23,414 masks with 2,186 secondary stages but **still pays for every capture**. `rank` reduces occupied ranks directly. `select` visits 359,827 selected eight-bit coefficients serially on already acquired buffers. The separate `word` boundary starts with digital occupancy and costs 8.01 nJ; it is not an analog competitor.

Primary prices: 1 pJ per sample or local event, 1 nJ per command, 1 uW per active receiver, reference, drive or meter, 1,000 nJ startup, idle 1 uW plus 1 pW per retained bit for the complete schedule. Include control maps, descriptors, workspace, reading and storage of thresholds, taps and fallback. No upstream cost to generate the common input. These are specified accounting prices, not component quotes. The reference [31-bit service](CASSETTE_SPATIAL_RESULTS_20261215.md) cost 17.96 nJ digitally; that is a different output.

| Design | Policy | Early reads | Late reads | ADC captures | Mean ms | p95 ms | Max ms | nJ/result |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| direct | rank | 0 | 0 | 16,640 | 1.00100 | 1.001 | 1.001 | 16.12505 |
| direct | first | 0 | 0 | 16,640 | 1.00113 | 1.002 | 1.002 | 15.42985 |
| direct | select | 0 | 0 | 16,640 | 1.02262 | 1.052 | 1.064 | 17.57966 |
| glass | hybrid | 16,640 | 0 | 3,323 | 3.19923 | 4.002 | 4.002 | 20.44451 |
| glass | staged | 549,632 | 6,774 | 0 | 3.13063 | 4.001 | 4.001 | 53.65965 |
| glass | defer | 16,640 | 15,015 | 0 | 3.19910 | 4.001 | 4.001 | 20.91360 |
| glass | parallel | 0 | 84,992 | 0 | 4.00100 | 4.001 | 4.001 | 24.02111 |
| capped | hybrid | 16,640 | 0 | 16,309 | 3.98120 | 4.002 | 4.002 | 22.46889 |
| current | defer | 16,640 | 22,619 | 0 | 3.27112 | 4.001 | 4.001 | 22.52932 |
| wired | hybrid | 16,640 | 0 | 3,282 | 3.19676 | 4.002 | 4.002 | 20.43812 |
| wired | defer | 16,640 | 14,068 | 0 | 3.19663 | 4.001 | 4.001 | 20.84999 |

Restored glass needed 2,147 installed early and 135 late channels for `staged`, versus 332 late for `parallel`. The one-sided `defer` installs 65 plus 332. It cuts actual meter uses from 84,992 to 31,655, counting the extra first reads. It does not shorten the slot. The 65x cap reduced useful early stops enough that `defer` cost 68.68 nJ, worse than capped parallel at 66.82.

**Break-even against the fallback alone.** The glass hybrid canceled 80.03% of captures (1,864,380 conversions), including no credit for the 238 first hits that still needed a fallback. Relative to direct `first`, the meter, reference, configuration, drive, taps, logic and extra threshold storage add 7.09063 nJ per launch. Each canceled capture saves $2.454 + 0.140p$ nJ including the first mask, for $p$ pJ/sample. Secondary masks still need exactly the same work. The required saving per stopped capture is 8.86 nJ, versus 2.594 available at reference prices. The tie is **45.76 pJ/sample** on this replay, **66.32** using only guaranteed stops. Waiving drive for both families makes those 10.06 and 19.02. These are not ties with the best alternative.

**Why the apparent high-price win disappeared.** At 100 pJ/sample, direct `first` rises to 29.29 nJ. Glass `defer` at 20.91360 beat the switched 65-branch `current` at 22.52932. The latter pays for per-branch switches, configuration maps and independent possible histories. R198 gave `wired` the same specialization as glass: 3,218 dedicated, uncoupled unit-peak Q300 electrical branches across 65 tiles, one common drive and coherent previous excitation per selected tile. It uses 311 late channels instead of 332. Its `defer` cost **20.84999**, 0.06361 nJ below glass. Upper costs charging all unproved stops are **22.05262 wired vs 22.25716 glass**, not measurements or a proof of pointwise dominance. The analogous hybrid upper costs at 1 pJ/sample are 20.91795 wired and 20.95364 glass.

No plate bill beat the best tested matched control in the 96 comparisons with fixed wiring admitted (1, 10, 100, 1,000 pJ/sample; 1 or 0 uW extra drive; replay and bound variants). The small differences are sensitive to support prices. In particular the model grants high gain, cheap wiring, isolation, and one drive regardless of branch count. It does not establish equivalent practical area, losses or source capacity.

**Independent transfer check.** Treat velocity as voltage, force as current, mass as capacitance, damping as conductance and reciprocal stiffness as inductance in normalized time. For leaf admittance $Y_i=s m_i+d_i+k_i/s$ and link admittance $Y_c=k_c/s$, the voltage divider is $D_i=Y_c/(Y_c+Y_i)$. The source node has voltage $I/\sum_i Y_i D_i$. Its product with $D_i$ matched the mechanical transfer for all **209,170 leaf-frequency pairs** within $1.45\times 10^{-13}$ absolute. That coupled electrical star is an ideal linear analogue, not the simpler scored `wired` control. At identical transduction and support prices the equations alone cannot establish an advantage. No physical star or matched source was built.

[Service prices](CASSETTE_FIRST_VETO_SERVICE_PROTOCOL.md) | [Post-score fixed control](CASSETTE_FIRST_VETO_CONTROL_PROTOCOL.md) | [Bills](../data/results/coupled_cassette/first_veto_20261215/costs.csv) | [With and without fixed wiring](../data/results/coupled_cassette/first_veto_20261215/matched.csv) | [Star audit](../data/results/coupled_cassette/first_veto_20261215/star.csv)

## R199-R200 | When the default becomes safe again

On the known R143 text, the input is digital, not a naturally ambiguous tone set. Use 72 independent 512-symbol blocks, 34,632 first-ID questions and a cold exact 32-ID cache per block. Only **70** windows in 12 blocks have exactly two runs. Exclude 382 constants. No future writer actions are assumed. A strict start requires at least 31 identical previous symbols in the same block. Other rules may enter when the actual 32-ID window first becomes eligible, even in the middle of a run.

| Rule | Exact defaults | Uncached | Uncached beyond unanimous |
|---|---:|---:|---:|
| First veto, strict start | 0 | 0 | 0 |
| Last veto, strict start | 5 | 4 | 4 |
| Before first, any entry | 10 | 9 | 0 |
| Unanimous for this ending and length | 33 | 23 | 0 |
| After last, any entry | 38 | 27 | 4 |
| Outside both boundaries | 38 | 27 | 4 |
| Full current-position mask | 38 | 27 | 4 |
| Next veto, refreshed as needed | 38 | 27 | 4 |

All 23 strict starts had first veto 1. The next-veto control looks at or beyond the current position on entry and refreshes after a veto only if the run continues. It made 59 lookups in 70 windows. These are opportunities with memoization, **not** a priced physical writer service.

For the four incremental cache misses, the earlier ID is hyphen (7) and the ending space (1). The mask is 3: only lengths 1 and 2 veto. On block 17, cursors 416-418, the default was `t`, while the model chose `a`, `a`, then `t`. The third space makes the default safe again. The identical **29 hyphens plus three spaces** occurs uncached at (17,418), (19,195), (55,171) and (65,20), zero based. Four cold-block opportunities, one distinct word. A single stored exact context could cover this retrospective example. Do not present it as four independent generalizations.

**Reverse the priority.** The last veto of a union is the maximum singleton last position, with 0 for clear. After it passes every remaining position through 31 is safe on the specified path. This was a post-score digital diagnostic, not a second physical output or a redefinition of the scored job. A packed 65 by 64 singleton table needs 20,800 bits (2,600 bytes) for one boundary, 41,600 for both, or 128,960 for full masks, excluding defaults, addressing and control.

Across 44,142,800 sets and 31 lengths there are 1,368,426,800 decisions, 918,724,845 safe. For each length, count subsets drawn only from singleton masks satisfying the rule. Subtract all-clear sets once when joining prefix and suffix. An independent count by OR-word multiplicities gave the same result.

| Sufficient permission | Safe positions retained | Safe positions missed |
|---|---:|---:|
| Before first | 79,696,966 | 839,027,879 |
| After last | 884,726,363 | 33,998,482 |
| Either | 889,636,635 | 29,088,210 |

After-last retained **96.30% of safe positions**, not 96.30% of all requests or target calls. On balanced probes the corresponding counts were 62,210 before first, 367,183 after last and 370,741 either, out of 386,652 safe positions. Neither endpoint representation is lossless. For ending 0, predecessors 1 and 2 have masks 3 and 511, both first at 1 but different at 3. Worse, predecessors 16 and 31 have masks 5 and 7: both first at 1 and last at 3, yet only the former permits length 2.

[Writer protocol](CASSETTE_FIRST_VETO_DEMAND_PROTOCOL.md) | [Reverse question](CASSETTE_FIRST_VETO_SUFFIX_PROTOCOL.md) | [Cursor decisions](../data/results/coupled_cassette/first_veto_20261215/writer.csv) | [Demand](../data/results/coupled_cassette/first_veto_20261215/demand.csv) | [Balanced permissions](../data/results/coupled_cassette/first_veto_20261215/permissions.csv) | [Exact by length](../data/results/coupled_cassette/first_veto_20261215/positions.csv) | [First collision](../data/results/coupled_cassette/first_veto_20261215/first_collision.csv) | [Both boundaries](../data/results/coupled_cassette/first_veto_20261215/boundary_collision.csv)

## R201 | An extra read or a wrong answer?

Freeze geometry-dependent settings and change all plate sides together, or add 0.001 mass fraction. Each legal singleton is a fresh 0.5-amplitude cosine from rest. Below: restored gain, -0.02 meter offset, 4,160 probes including 2,674 first hits. Missed first hits trigger fallback; a false early positive would be irreversible.

| Condition | True early stops | Missed first hits | False stops | Hybrid wrong | Defer wrong | Parallel wrong |
|---|---:|---:|---:|---:|---:|---:|
| Nominal | 2,668 | 6 | 0 | 0 | 0 | 0 |
| +1 um | 2,473 | 201 | 0 | 0 | 4 | 4 |
| -1 um | 1,968 | 706 | 0 | 0 | 27 | 28 |
| Added mass | 2,665 | 9 | 0 | 0 | 0 | 0 |

At -1 um, ending 0 and tone ID 41, `defer` returned clear instead of 2. Even with zero meter offset it made one mistake across the 4,160 probes. With the 65x cap and negative offset it made 41. No tested singleton produced a false high, so digital fallback converted these early losses into extra work. This is **not** a tolerance guarantee for simultaneous tones, arbitrary phases, prior motion, or electrical parts. No retuning or new cost credit.

[Tolerance protocol](CASSETTE_FIRST_VETO_TOLERANCE_PROTOCOL.md) | [Per-ending witnesses](../data/results/coupled_cassette/first_veto_20261215/stress.csv) | [All offsets](../data/results/coupled_cassette/first_veto_20261215/stress_summary.csv)

## Decision and reproduction

Keep two rules: a one-sided physical test can save real downstream work when indecision triggers fallback, and a model exception can have an **expiry** on a specified path. Do not manufacture this reader on the present evidence. Before pricing another substrate, look for expiry rules on more frequent, nonconstant paths. Require distinct uncached opportunities on separate text beyond a public lookup and a small exact dictionary. Only then ask what a physical implementation could avoid.

From the repository root, choose a nonexistent output directory. The [runner](../analysis/cassette_first_veto_study.py) checks predecessor inventories, including the R193 input and output hashes, before writing. Seed 20261217. The [compiler and consumer](../analysis/cassette_first_veto.py), [solver](../simulations/cassette_first_veto.py), [service](../analysis/cassette_first_veto_service.py), [ledger](../analysis/cassette_first_veto_cost.py) and [tests](../tests/test_cassette_first_veto.py) are hashed inputs.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m analysis.cassette_first_veto_study --output /tmp/cwm-first-veto-replay
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

694 tests passed. Two final runs identical across all 20 files, 38 input and 19 output SHA-256 hashes, 25,082 table rows. Existing output directory rejected. Independently verified set counts by accumulating OR multiplicities, results against R159, all 208 bills from activity and installations, and 192 comparisons including ties with the sampled fallback. Use only the offline test scope above.