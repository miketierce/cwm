# R213-R224 | What needs recomputing?

**A change can identify exactly which old inputs remain valid.** On 39 saved document revisions, 2,397,531 first-greedy-ID annotations needed refreshing. Keeping verified unchanged spans left 95,377 model windows. Looking anywhere in the preceding version for an identical 32-ID input and sharing duplicate work left **65,027**, with every answer exact. Keeping the entire per-file history saved only another 203 windows. These are update counts, not cold installation, wall-clock speedups or measurements of live editing.

**A separate plate simulation could produce the affected-window mask, but it did not earn the job.** Given an existing mixed voltage identifying changed locations, the modeled 32-pickup implementation needed 54.62 nJ per exact mask. A fixed electrical bank tied it and one sampled receiver needed 16.13 nJ. For documents the change information is already digital. No plate was used in the revision replay and no physical energy or tolerance was measured.

[Previous study](CASSETTE_EXPIRY_RESULTS_20261215.md) | [Diary](lab_diary_20261215_invalidation.md) | [Study inventory](../data/results/coupled_cassette/invalidation_20261215/inventory.json) | [Host inventory](../data/results/coupled_cassette/invalidation_host_20261215/inventory.json)

![Which 32-ID windows a flank change affects, work remaining on saved revisions, and separate estimated sensing prices and missed changes](../data/results/coupled_cassette/invalidation_20261215/invalidation.png)

Top left: one additional substitution relative to a cached center row. Top right: all saved updates, excluding the six first installs. Bottom: hypothetical change notifications, not the editor. Each stress bar is the worst geometry in its labeled group. The final zero is a fit to those 26 cases, not a new validation set.

## R213 | Two distances determine the surviving answers

In the [R211 challenge](CASSETTE_EXPIRY_SWITCH_PROTOCOL.md) each registered 63-ID span had a paid row of 32 predictions for its actual center ID. A second change anywhere on either flank caused the old service to refuse the whole row. Blindly trusting it instead made 18,541 wrong suggestions. The new question is not whether the *predicted ID* stayed the same. It is whether the *input* is identical to one already evaluated under the same model.

Index the span from 0 through 62. Every context starts at $t=0,\ldots,31$ and contains the center 31. Let $L$ be the nearest changed position on the left (or $-1$) and $R$ the nearest on the right (or 63). With a verified center row, the reusable starts are exactly

$$L+1 \le t < R-31.$$

The range can be empty. A missing or different center row authorizes nothing. Position 0 invalidates only start 0. Position 30 invalidates starts 0 through 30. With changes at 30 and 32 no start survives. More distant changes on the same side cannot matter once the nearest is known. Two boundary comparisons or direct equality of each window give the same permissions.

Replay the previous 216 sites, with 62 flank substitutions each. The rule copied **214,272 of 428,544** annotated windows and evaluated the remaining 214,272. Independent full inference agreed on every output. Every one of the 13,392 requests still required a nonempty model dispatch. This halves model inputs, not necessarily latency or calls. The balanced distance sweep makes the half exact; it is not an estimated editing frequency.

There is another question hiding in the failures. Among the changed inputs, **195,731** still produced the original greedy ID. We only know this after running the model. Neither input equality nor a streak of matches authorizes those copies. A useful future certificate would have to protect the winner *before* doing the work it hopes to avoid.

[Protocol](CASSETTE_INVALIDATION_PROTOCOL.md) | [Per-site replay](../data/results/coupled_cassette/invalidation_20261215/flanks.csv) | [Implementation](../analysis/cassette_invalidation.py)

## R214-R215 | Insertions, deletions and saved revisions

For a changed region $[s,e)$ in the new document mark starts $[s-31,e)$, intersect with legal starts and take the union. A deletion has $e=s$ but can still create **31** new cross-join windows. A single interior insertion can affect 32. Map windows wholly inside an unchanged run to the corresponding old start; after insertion or deletion that start is usually at a different offset. Merge runs only if adjacent in both documents. For snapshots without an edit list, match normalized lines, then verify common prefixes and suffixes of intervening regions and all complete copied runs. The alignment need not be optimal to be safe.

Local first-parent history through `b23dcff` supplied 45 versions of six files. These are actual saved revisions, not original keystrokes or an assumed request rate. Use the established 65-ID character encoding: each run of out-of-alphabet bytes becomes one space. Of 2,880,271 raw bytes, 257,325 were outside the alphabet, yielding 2,765,033 IDs across all snapshots. One README revision had no remaining normalized change. Results apply to this encoding and the frozen two-layer R111 model with a **fixed 32-ID receptive field**. They do not establish correctness for longer history, hidden state, absolute document positions, a different tokenizer, changing weights or stochastic decoding.

| Document | Updates | All windows | Verified runs | Previous, shared | All history |
|---|---:|---:|---:|---:|---:|
| README | 17 | 150,333 | 40,289 | 30,699 | 30,508 |
| Index | 6 | 49,137 | 9,592 | 4,303 | 4,298 |
| v18 | 12 | 1,934,784 | 37,426 | 26,015 | 26,008 |
| Core | 1 | 114,282 | 1,961 | 1,824 | 1,824 |
| Advanced | 2 | 112,109 | 4,923 | 1,004 | 1,004 |
| v19r | 1 | 36,886 | 1,186 | 1,182 | 1,182 |
| All | 39 | 2,397,531 | 95,377 | 65,027 | 64,824 |

The v18 file contributes about 81% of all update windows. The README needs proportionally much more new work. In the v19r revision all 35,700 original windows survived at **shifted** offsets. Same-offset matching alone recovered none. The documents are inputs only; no prior versions or frozen papers were changed.

| Refresh policy | Model windows | Group pending keys once | Also share copied keys |
|---|---:|---:|---:|
| No old annotations | 2,397,531 | 2,307,564 | 2,307,564 |
| Exact same offset | 1,675,572 | 1,618,607 | 1,606,222 |
| Common prefix and suffix only | 1,207,808 | 1,166,392 | 1,158,407 |
| Multiple verified runs | 95,377 | 86,498 | 84,350 |
| Anywhere in previous document | 69,082 | 65,027 | 65,027 |

There were 199 nonmatching regions including 68 insert-only and four delete-only regions. The run method recovered 1,581,150 windows at shifted offsets. An exact key map recovered 26,295 more occurrences, including moved and repeated text. Simply copying the old answer at the same cursor without verifying the input was wrong **1,448,630 times** in 2,351,134 comparable locations. None of those unverified copies enter a valid service.

The first versions cost 366,107 windows, or 353,298 distinct within their respective files. Including those distinct first installs, the previous-only plan costs **418,325** evaluations and unlimited same-file history 418,122. No cross-document sharing. After installation the previous-only reduction is 97.29% versus evaluating every occurrence; 38 of 39 revisions still required model work. Independent checks compared the full old and new input bytes and reconstructed answer arrays. A hash hit alone never authorizes a copy.

[Protocol](CASSETTE_INVALIDATION_SPLICE_PROTOCOL.md) | [Commit and blob identities](../data/results/coupled_cassette/invalidation_20261215/versions.csv) | [Changes](../data/results/coupled_cassette/invalidation_20261215/splices.csv) | [Revisions](../data/results/coupled_cassette/invalidation_20261215/revisions.csv) | [Totals](../data/results/coupled_cassette/invalidation_20261215/documents.csv)

## R216 and R223-R224 | Search the questions instead

After sharing the run hits, 84,350 distinct questions remained. Can we locate the 19,323 remaining previous-version hits without retaining a dictionary of every old answer?

**Sampled index.** Store sorted 32-bit offsets of every $s$th old position at which $33-s$ IDs fit. Every full 32-ID old window contains an anchor at the next multiple of $s$; try the $s$ possible offsets in the question. Then verify all 32 IDs. At stride 16 the largest extra packed index was 42,400 bytes instead of 678,300. The old text, annotations, temporary sorting workspace and pending keys are separate. Smaller isn't always better: stride 32 needed over half a billion complete comparisons. A direct substring scan also works without an index.

| Stride | Anchor IDs | Peak index bytes | Probes | Complete checks | Paid windows |
|---:|---:|---:|---:|---:|---:|
| 1 | 32 | 678,300 | 84,350 | 19,323 | 65,027 |
| 4 | 29 | 169,580 | 307,968 | 64,846 | 65,027 |
| 8 | 25 | 84,792 | 606,368 | 266,585 | 65,027 |
| 16 | 17 | 42,400 | 1,203,307 | 2,231,432 | 65,027 |
| 24 | 9 | 28,268 | 1,799,867 | 12,986,416 | 65,027 |
| 32 | 1 | 21,204 | 2,396,725 | 532,245,510 | 65,027 |

**Reverse lookup.** Group the unresolved new windows by their complete input, then scan the old document once. No old index persists. The peak temporary pending-key and 32-bit location payload was 430,596 bytes, not a measurement of Python heap or total workspace. The whole reverse scan used 2,353,904 old probes for 21,471 distinct hits.

There is a sharper rule. First share each known retained key with all identical pending keys. A remaining old occurrence cannot be inside an unchanged run: that would have supplied a copy already. Only windows crossing a change in the **inverse** edit script can still help. On these updates that meant 67,169 old probes for 19,323 hits. But propagation itself scanned 2,286,735 new retained positions to find 2,148 keys. Omitting that pass still found 20,362 hits among the discarded windows and paid for 1,109 more distinct inputs, without a single wrong answer. This is a place where a deliberately incomplete search can be useful: failure means a model call, not permission to guess.

**Measured CPU.** All eight implementations returned the same complete annotation arrays. Single-threaded frozen PyTorch inference, batches of at most 256 within one revision. Include run detection, key comparison, index construction where used, grouping, real target work and assembly. Exclude Git I/O, normalization, installation of the first annotations, model load and independent checking. Three rotated rounds on this arm64 Mac. Time below is the sum of per-update medians; target medians are separate. Round ranges are totals of entire rounds, so they need not enclose the sum of medians. The p95 pools individual full revisions, not keystrokes.

| Reader | Windows | Batches | Total s | Target s | Round min s | Round max s | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| History cache | 64,824 | 274 | 9.875 | 9.228 | 9.919 | 9.945 | 829.79 |
| Discarded only | 66,136 | 279 | 10.028 | 9.393 | 10.054 | 10.178 | 818.60 |
| Previous dictionary | 65,027 | 276 | 10.137 | 9.243 | 10.137 | 10.195 | 808.43 |
| Reverse scan | 65,027 | 276 | 10.220 | 9.248 | 10.257 | 10.658 | 835.77 |
| Propagate then inverse | 65,027 | 276 | 10.280 | 9.304 | 10.396 | 10.690 | 828.05 |
| Substring search | 65,027 | 276 | 12.367 | 9.242 | 12.353 | 12.628 | 1,291.56 |
| Verified runs, pending duplicates | 86,498 | 356 | 13.003 | 12.323 | 13.016 | 13.244 | 994.89 |
| Anchor stride 16 | 65,027 | 276 | 16.570 | 9.280 | 16.544 | 16.773 | 1,357.65 |

The rolling history map was fastest here and retained up to 170,640 keys. The discarded-only plan came close without retaining an index between updates. Its round range overlaps the previous-dictionary range. Do not claim that a 0.109 s difference is a dependable advantage. These are times for these particular host implementations, not physical sensor timings, energy measurements or a benchmark of training or generation.

[Anchors](CASSETTE_INVALIDATION_ANCHOR_PROTOCOL.md) | [Index costs](../data/results/coupled_cassette/invalidation_20261215/indices.csv) | [All searches](../data/results/coupled_cassette/invalidation_20261215/anchors.csv) | [Reverse protocol](CASSETTE_INVALIDATION_REVERSE_PROTOCOL.md) | [Reverse counts](../data/results/coupled_cassette/invalidation_20261215/reverse.csv) | [Host protocol](CASSETTE_INVALIDATION_HOST_PROTOCOL.md) | [Raw trials](../data/results/coupled_cassette/invalidation_host_20261215/trials.csv) | [CPU summary](../data/results/coupled_cassette/invalidation_host_20261215/summary.csv)

## R217 | The separate waveform question

Suppose a native electrical burst already represents which 1-4 distinct flank positions changed relative to a known center row. No source of this kind was established by the document history. Position $j$ is a tone at $72+j$ kHz. A sensor must return the 32-bit **dirty mask**: mark precisely the windows containing a changed ID. It does not see the replacement text, predict whether the answer changes, or supply the replacement answer. This only covers aligned substitutions. It would make no sense to encode already known digital changes as tones and credit the sensor for discovering them.

| Changes | Legal sets | Distinct masks | All dirty | Dirty positions | Reusable positions |
|---:|---:|---:|---:|---:|---:|
| 1 | 62 | 62 | 0 | 992 | 992 |
| 2 | 1,891 | 526 | 496 | 45,632 | 14,880 |
| 3 | 37,820 | 523 | 19,840 | 1,066,400 | 143,840 |
| 4 | 557,845 | 519 | 400,520 | 16,844,160 | 1,006,880 |

Enumerated all 597,618 sets. For size $k$, a given window is clean for $\binom{31}{k}$ sets. There are $(k+1)\binom{31}{k}$ sets with any surviving window. Counting by the nearest left and right changes gives the same masks as OR-ing the full incidence columns. Any proper nonempty interval of clean starts, plus empty, is possible: **528 outcomes**. All are witnessed by singletons and pairs. Therefore an arbitrary fixed-depth binary reader needs at least ten bits.

For a stronger but narrower result, suppose every meter computes an OR over sites and activates a fixed output mask, and the masks combine by OR. Take the required pairs (site, window) $(0,0),\ldots,(30,30),(62,31)$. Any two have at least one forbidden cross-pair. A single channel covering two pairs would activate that cross-pair on a singleton. So this family needs **32 meters**, even with ideal gain and no prior motion. One pickup per window attains it logically. The argument does not cover non-OR coding, multiple levels or variable-depth sensing.

[Protocol](CASSETTE_INVALIDATION_WAVE_PROTOCOL.md) | [Counts and grouping losses](../data/results/coupled_cassette/invalidation_20261215/domain.csv) | [Incompatible pairs](../data/results/coupled_cassette/invalidation_20261215/witnesses.csv)

## R218-R219 | What the simulated reader costs

One ideal Q300 massless hub has 62 distinct leaves and one total force. An overlapping pickup reads the mean of 31 sites with gain $62\times31=1,922$. Count **992 tap connections**, not 992 separate leaves. The 65x cap cannot certify any of these whole 31-site pickups. Splitting and merging identical channels reduces that plan to the same 62 individual site meters at 62x. The matched electrical control has 62 permanently wired independent unit-peak Q300 series branches. All readers receive the same existing voltage, without position labels or cardinality. Assume no pickup loading, adequate headroom and +/-0.02 final scalar error after gain. No independent error on every tap is covered.

Each launch drives 4 ms every 4.568 ms, on-grid tone amplitudes 0.441-0.561, arbitrary phase. Read twice the mean of terminal voltage times velocity or current over [3,4] ms. Account for prior launches; do not reset between questions. Use the earlier diagonal, cross-term and release bounds with grid-rounded thresholds. The direct control uses a shared 140-sample five-bit folded FFT and two priority encoders. Test 3,968 balanced launches per run (992 per size), then all 1,953 singletons and pairs. Nominal and stressed streams, both analog error endpoints. On nominal geometry each exact route returned all masks correctly. The balanced schedule had 97,560 dirty and 29,416 clean positions, including 1,452 all-dirty masks. This mix is not the exhaustive-set weighting or the saved edits.

| Reader | Meters | Taps | Extra windows | Mask nJ | With model nJ |
|---|---:|---:|---:|---:|---:|
| Shared FFT | 0 | 0 | 0 | 16.129 | 24,602.82 |
| Plate sites | 62 | 62 | 0 | 86.246 | 24,672.94 |
| Plate windows | 32 | 992 | 0 | 54.619 | 24,641.31 |
| Fixed electrical sums | 32 | 992 | 0 | 54.619 | 24,641.31 |
| Plate groups of 2 | 16 | 512 | 1,628 | 36.776 | 25,033.75 |
| Plate groups of 4 | 8 | 272 | 4,704 | 27.854 | 25,800.03 |
| Plate groups of 8 | 4 | 152 | 10,048 | 23.393 | 27,142.34 |
| Plate groups of 16 | 2 | 92 | 18,616 | 21.163 | 29,299.39 |
| Recompute everything | 0 | 0 | 29,416 | 0.000 | 32,000.00 |

Illustrative nJ per request, with **extra windows summed across 3,968 requests**. Meter and converter prices are from the [registered ledger](CASSETTE_INVALIDATION_READER_PROTOCOL.md), including commands, drive, reference, acquisition, routing, processing, storage standby and startup. At 1 pJ/sample and 1 uW drive the shared FFT finishes by 1.001 ms; late readers by 4.001 ms. An already-digital occupancy word costs 8.706 nJ in this accounting, a different input boundary. The `with model` sensitivity adds 1,000 nJ per flagged position, not measured energy or completion of inference within the sensor deadline. A grouped decision may request extra recomputation; it may never license reuse of a changed window.

Even eliminating drive, configuration, taps, reference, extra storage and processing, ten 1 nJ meters with common costs require **22.868 nJ**, above direct at the reference price. At 100 pJ/sample direct is 29.99 nJ; at 1,000 it is 155.99 nJ. At that extreme, 32 electrical sums also cost 54.62 nJ. The two-window grouped plate would need each extra target evaluation to cost less than 43.49 nJ to beat that exact control. It has the same grouped electrical alternative. No plate-specific win in the tested price grid.

[Plans](../data/results/coupled_cassette/invalidation_20261215/plans.csv) | [Thresholds](../data/results/coupled_cassette/invalidation_20261215/channels.csv) | [Replay](../data/results/coupled_cassette/invalidation_20261215/replay.csv) | [Bills](../data/results/coupled_cassette/invalidation_20261215/costs.csv) | [Comparisons](../data/results/coupled_cassette/invalidation_20261215/matched.csv) | [Lower bounds](../data/results/coupled_cassette/invalidation_20261215/floors.csv)

## R220-R222 | A low reading can be dangerous

An isolated 0.5-amplitude cosine from rest passed every exact window test at the four initial geometries. This did **not** establish safety on the actual varying, history-bearing stream. At a common -1 um shift and low meter offset the original 32 window gates missed 265 dirty bits in 60 balanced requests. At slot 24, location 58 was present but window 27 was not flagged. The 62-site route missed 1,445 bits in 164 requests. This would permit stale reuse, regardless of whether a particular model label happened to agree.

For each channel the dangerous case is a false clean. Bound the minimum present response across nominal, common +1 and -1 um side changes and a 0.001 added mass fraction, including meter error. Lower any unsafe threshold to the last 1/2048 step strictly below that minimum. The absent-response bounds still lay below those thresholds for **all 94 channels**, so no extra dirty bits were necessary. Test the same thresholds without further tuning on 20 local side patterns and two combined shifts with added mass, using a new waveform seed.

| Thresholds and geometry | Windows: unsafe masks | Windows: missing bits | Sites: unsafe masks | Sites: missing bits |
|---|---:|---:|---:|---:|
| Original, +1 um | 1 | 1 | 12 | 57 |
| Original, -1 um | 60 | 265 | 164 | 1,445 |
| Revised, four design cases | 0 | 0 | 0 | 0 |
| Revised, 20 local cases | 5 | 5 | 0 | 0 |
| Revised, two combined cases | 74 | 153 | 495 | 5,009 |
| Refit, all 26 design cases | 0 | 0 | 0 | 0 |

Sums at -0.02, 3,968 balanced probes per geometry. Ten of the 20 local geometries retained the complete bound for the 32-window layout, but only three showed actual misses. All 20 retained the bound for the individual sites. Combining +1 um with added mass defeated both. The distinction between losing a sufficient bound and observing a wrong mask matters.

Finally **reclassify** the 26 geometries as a finite design list, explicitly after seeing those failures. One new per-channel threshold set separated both states at all 26 under the stated ideal equations. A fresh waveform replay had no misses or extras. Smallest remaining present-side margins were only 0.00001518 (windows) and 0.000000642 (sites) beyond the included allowance. A finite fit is not a guarantee for independent manufacturing variation, intermediate dimensions, loading, temperature, changing parameters, or arbitrary sensor noise. The original failures stand. No physical prototype or fabricated chip was tested.

[Singletons](../data/results/coupled_cassette/invalidation_20261215/singletons.csv) | [Four-case protocol](CASSETTE_INVALIDATION_GUARD_PROTOCOL.md) | [Guards](../data/results/coupled_cassette/invalidation_20261215/common.csv) | [Mixed replay](../data/results/coupled_cassette/invalidation_20261215/mixed.csv) | [Local protocol](CASSETTE_INVALIDATION_CHALLENGE_PROTOCOL.md) | [New offsets and failures](../data/results/coupled_cassette/invalidation_20261215/local.csv) | [Finite refit protocol](CASSETTE_INVALIDATION_ENVELOPE_PROTOCOL.md) | [Refit](../data/results/coupled_cassette/invalidation_20261215/envelope.csv) | [Replay](../data/results/coupled_cassette/invalidation_20261215/envelope_replay.csv) | [Cost sensitivity](../data/results/coupled_cassette/invalidation_20261215/guard_prices.csv)

## Decision and reproduction

Use exact previous-input reuse as the digital comparison. Keep conservative failure semantics: an inconclusive match costs a model evaluation; it must not silently authorize a copy. A plate can implement the hypothetical mask under strong assumptions, but the digital editor already knows its changes and the direct receiver wins or ties on voltage. No build. A sharper next test is to bound whether a context change can overturn the model's winning logit, pricing the certificate itself against simply running the frozen model. Start with the changed inputs that already defeated exact identity, not the easy unchanged majority.

From the repository root, use two nonexistent destinations and a local history containing `b23dcff` and its first-parent ancestors. The [runner](../analysis/cassette_invalidation_study.py) verifies predecessor inputs, outputs and snapshot identities without checkout or network. Edit seed 20261219 plus block; waveform schedule and stress 20261220, local offsets 20261221, independent voltages 20261222, finite refit replay 20261223. Single-threaded Python 3.9.6, NumPy 2.0.2, PyTorch 2.8.0 CPU. No training, acquisition or powered lab work. The [measured plate closeout](CLOSEOUT_202611.md) is unchanged.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m analysis.cassette_invalidation_study --output /tmp/cwm-invalidations
.venv/bin/python -m analysis.cassette_invalidation_study --host-from /tmp/cwm-invalidations --output /tmp/cwm-invalidations-host
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

764 offline tests passed. Two deterministic runs matched across all 25 files, 49 input and 24 output SHA-256 hashes, 2,650 table rows. Timings are separate and will vary: 49 inputs, linked study hash, two hashed outputs and 944 rows. Independently checked the Git inputs, normalized identity and damage counts, 192 sensor bills and all 936 timed refreshes.

[Alignment](../analysis/cassette_invalidation_splice.py) | [History](../analysis/cassette_invalidation_history.py) | [Lookup](../analysis/cassette_invalidation_anchor.py) | [Timing](../analysis/cassette_invalidation_host.py) | [Masks](../analysis/cassette_invalidation_wave.py) | [Reader](../analysis/cassette_invalidation_reader.py) | [Prices](../analysis/cassette_invalidation_cost.py) | [Tests](../tests/test_cassette_invalidation.py)