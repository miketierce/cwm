# R225-R237 | Can an edit overturn the winning prediction?

**Yes, it is possible to bound the effect of work we did not do.** On 214,272 changed inputs, a conservative calculation skipped 573,930 intermediate rows after fallback and gave the same next character as the frozen transformer every time. In 92 cases it even confirmed a **different** winner without evaluating the omitted rows. The check does not assume the old answer is right.

**It was not the cheapest way to get the answer.** On 65,027 distinct misses from 39 saved revisions, finding a usable previous context and preparing its state cost more than the work saved. The best direct reader precomputed just the token-position projections and computed only the last query in layer two. It took **3.547 seconds** on this CPU versus **8.714** for the guarded route including search and preparation. These are times for the misses, not whole-document or generation speedups.

**The plate did not win the separate sensing comparison.** Given a very favorable hypothetical voltage already representing normalized model changes, a simulated high-gain plate authorized 47,522 copies. Squaring the terminal voltage directly authorized 79,445 at lower modeled cost. No physical device, input source, energy measurement, new training or powered experiment. No build.

[Previous study](CASSETTE_INVALIDATION_RESULTS_20261215.md) | [Diary](lab_diary_20261215_logit.md) | [Deterministic archive](../data/results/coupled_cassette/logit_20261215/inventory.json) | [Host archive](../data/results/coupled_cassette/logit_host_20261215/inventory.json)

![Agreement versus authorization, omitted rows surviving fallback, cost to prepare old states, and separate waveform decisions](../data/results/coupled_cassette/logit_20261215/logit.png)

Top: constructed single substitutions, excluding unchanged windows. Bottom left: real saved revision misses; same shared projection setup omitted from both points. Bottom right: modeled signal, different contract from either digital workload. Green is credit due to the source itself, not the resonator.

## R225 | Confidence is not tolerance

Keep the [R213 changed inputs](CASSETTE_INVALIDATION_PROTOCOL.md) only. Each of 216 fixed sites already has 32 annotations for a registered center substitution. Change one of the other 62 IDs to its successor modulo 65. Test only windows containing the new change: 992 per site, 6,696 at each position in the input. The 214,272 exact copies from R213 are excluded. Check the old answers against the frozen image and the new answers against the original R111 FP32 model. This is one greedy ID from a 65-character vocabulary, not equality of probabilities or a generated continuation.

Of 214,272 changed windows, 195,731 kept the same winner, 18,541 flipped. **12,612 flips were not to the old runner-up.** In final Shakespeare block 124, cursor 13, the old winner `u` led `r` by 6.99247. A change at input position 30 made `m` win, with `u` behind by 1.62245. Blindly trusting any gap above four still gives 267 wrong answers across 84 sites.

| Old gap strictly above | Copies | Wrong IDs | Sites with error |
|---:|---:|---:|---:|
| 0 | 214,272 | 18,541 | 216 |
| 0.5 | 134,881 | 9,083 | 215 |
| 1 | 82,367 | 5,231 | 215 |
| 2 | 35,743 | 2,036 | 206 |
| 4 | 5,332 | 267 | 84 |
| 8 | 0 | 0 | 0 |

With the new logits **already computed**, let $d$ be their change, $w$ the previous winner and $g$ its old lead over the runner-up. Testing $2\max|d|<g$ protects 158,302 cases. Subtracting common-mode motion, $\max d-\min d<g$, gives 161,231; $\max d-d_w<g$ gives 174,462. Comparing each rival's own deficit with its relative movement recovers 195,731, with no ties involving the old winner. All four are retrospective diagnostics. None saves a model calculation.

[Protocol](CASSETTE_LOGIT_PROTOCOL.md) | [Site totals](../data/results/coupled_cassette/logit_20261215/margins.csv) | [Blind thresholds](../data/results/coupled_cassette/logit_20261215/blind.csv) | [Largest failed leads](../data/results/coupled_cassette/logit_20261215/failures.csv)

## R226 | Turn every rival into a distance

The last head is layer normalization followed by a linear map. Let $P$ subtract the feature mean, $d=64$, $\sigma(x)=\sqrt{\|Px\|^2/d+\epsilon}$, and $n(x)=Px/\sigma(x)$ before learned scale and bias. Only centered movement matters. With $a_j$ the centered readout row including learned scale, and old logits $s$, a sufficient radius for the normalized input is

$$R_n=\max\left(0,\min_{j\ne w}\frac{s_w-s_j-0.002}{\|a_w-a_j\|_2}\right).$$

Clamp a zero norm from below at $10^{-14}$. Require **strictly inside**; ties and exhausted margins defer. The reserve allows 0.001 absolute error on each score. Centering removes a direction that cannot affect normalization; it does not remove a possible rival.

If centered motion is bounded by $t$, then throughout the segment the normalization scale is at least $\sigma-t/\sqrt d$. Its Jacobian norm is at most the reciprocal scale. Bound normalized motion by $t/(\sigma-t/\sqrt d)$ for positive denominator, or use the global bound $2\sqrt d$. Invert to get a sufficient radius for the final residual. One step earlier, after second attention but before its feed-forward branch, also allow $G$ times this bound for the branch, where $G$ is the product of the two effective spectral norms times 1.13 for GELU. Here $G=37.187$. Invert the sum of the residual and branch bounds to obtain $R$ at that earlier point.

| Where the new vector is known | Strict old-winner approvals | What remains avoidable |
|---|---:|---|
| Normalized head input | 152,515 | Linear readout |
| Final residual | 150,389 | Final normalization and readout |
| After second attention | 86,113 | Final feed-forward and head |

These opportunities overlap; do not sum them. The last test alone saved no first-layer work. The radius depends on the old context, not just edit age or the old top-two gap.

**Numerical scope.** The derivation is for the mathematical model with a declared numerical allowance. Bounds were evaluated in FP64. Maximum direct FP64 versus canonical FP32 logit error on the controlled changes was 0.00001905. Even FP32 incremental updates were within 0.000111. No tested direct control changed a winner. The largest positive difference between a computed proxy displacement and its bound was below $6\times10^{-13}$, within the $10^{-10}$ audit tolerance; the test adds $10^{-9}$ slack for omitted rows. This is not a rounding proof for all inputs, devices or kernels. No numerical cancellation fallback was needed on the scored population.

[Radius protocol](CASSETTE_LOGIT_RADIUS_PROTOCOL.md) | [Radii](../data/results/coupled_cassette/logit_20261215/radii.csv) | [Numerical checks](../data/results/coupled_cassette/logit_20261215/numeric.csv) | [Implementation](../analysis/cassette_logit_radius.py)

## R227 | Give the direct controls the useful shortcuts

Only the final query is needed in the second layer. Other rows still supply keys and values. Because the first-layer embedding, normalization, query, key and value depend only on **one token and its position**, there are 32 times 65 = **2,080** possible projection records. Tabulate them once for all documents. Each record holds four vectors of length 64. This is 2,129,920 bytes in FP32 or 4,259,840 in FP64, in addition to the 77,505-parameter model. It is not a 2,080-answer model. Attention and both nonlinear branches remain. It was the fastest measured route on the revision misses.

For a single substitution at $p$, earlier hidden rows are untouched. A `suffix` control keeps the old second-layer keys and values and evaluates just the affected rows of the first feed-forward and second key/value projections. It can use a regular causal attention kernel. `update` additionally keeps the old first-layer weighted means, attention probabilities and log normalizers. Recompute the edited query. At each later query only one key/value changed. With old mean $y$, old weight $a$ at $p$ and new unnormalized weight $b$ relative to the old denominator, the exact new mean is

$$y'=(y-a v_{old}+b v_{new})/(1-a+b).$$

This is not a deletion. Earlier rows still participate in the final query. A malformed or multi-edit input must take a full path; instability requires direct fallback. The peak FP64 logit difference between incremental and direct calculations on the controlled inputs was $1.22\times10^{-13}$. The additional cache costs 83,200 bytes **per old window** in this FP64 implementation.

[Control protocol](CASSETTE_LOGIT_UPDATE_PROTOCOL.md) | [Projection and update paths](../analysis/cassette_logit_update.py)

## R228-R230 | Sometimes we can certify a new answer

Compute the first attention residual changes, but leave some low-impact first-layer feed-forward and second key/value rows unevaluated. Use their old keys and values in an approximate last attention. Always compute the new last query exactly. For each omitted row bound the score change $e_i$ at that query and value change $u_i$ using centered normalization, projected weights and the first branch gain. The uncomputed rows' true answers are not inputs to the controller.

For one head let $a_i$ and $y$ be the **approximate** attention probabilities and mean after computing the retained rows. For omitted set $S$, a sufficient error bound is

$$B=\frac{\sum_{i\in S} a_i[(\exp(e_i)-1)\|v_i-y\|+\exp(e_i)u_i]}{1-\sum_{i\in S}a_i(1-\exp(-e_i))}.$$

Subtract the approximate mean before renormalizing: terms outside the omitted set cancel. The denominator allows for loss of attention mass. Combine heads in quadrature and multiply by the centered output projection norm. Call this residual error bound $E$.

1. If the approximate movement from the old attended vector plus $E$ is strictly below the old $R$, return the old ID. This avoids the final branch and head.
2. Otherwise score the approximation. With no omissions this is the exact path. With omissions, compute a **new radius around its own winner**. If $E$ fits, keep that prediction even if it differs from the old one.
3. Otherwise buy all omitted rows, recompute last attention and final scores. Never count restored work as saved.

The first scheduler omitted rows based on score bounds alone. The follow-up spends a fraction of the old radius on an estimated error contribution, using a provisional attention pass, then sorts cheapest first. This ordering has **no authority** to approve a prediction. Recheck using the actual approximate probabilities after buying the other rows.

| Scheduler | Limit | Old ID early | Proxy accepted | New ID among proxies | Exact finish | Retry | Rows proposed | Net rows skipped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Score | 0.01 | 79,651 | 15,545 | 68 | 111,582 | 7,494 | 250,058 | 222,414 |
| Score | 0.05 | 52,781 | 17,250 | 45 | 102,743 | 41,498 | 509,728 | 301,336 |
| Score | 0.25 | 19,799 | 9,734 | 22 | 85,426 | 99,313 | 916,718 | 237,182 |
| Score | 1.00 | 8,092 | 3,154 | 3 | 65,410 | 137,616 | 1,406,195 | 159,853 |
| Budget | 0.05 | 85,890 | 14,297 | 77 | 114,070 | 15 | 352,276 | 352,234 |
| Budget | 0.25 | 84,412 | 22,903 | 92 | 106,895 | 62 | 574,228 | 573,930 |
| Budget | 1.00 | 74,043 | 41,207 | 92 | 98,671 | 351 | 805,839 | 803,850 |

Primary limits are 0.25 for each rule; their units differ. At the quarter budget, 573,930 of 3,535,488 affected rows avoided the first feed-forward branch and second key/value projections. They did **not** avoid the entire model. All 214,272 returned IDs matched at each setting. The wider budget skipped more rows but was not selected retrospectively for the host test. In the first four positions measured from the newest character, the quarter budget protected no old ID early. Even the oldest position had 15 flips out of 6,696. Distance alone is not a license.

[Bound and routing](CASSETTE_LOGIT_OMISSION_PROTOCOL.md) | [Scheduling](CASSETTE_LOGIT_BUDGET_PROTOCOL.md) | [Routes](../data/results/coupled_cassette/logit_20261215/routes.csv) | [By position](../data/results/coupled_cassette/logit_20261215/positions.csv) | [Witnesses](../data/results/coupled_cassette/logit_20261215/witnesses.csv) | [Implementation](../analysis/cassette_logit_omission.py)

## R231-R232 | Old state is not free

Use all 39 [previously registered revisions](CASSETTE_INVALIDATION_SPLICE_PROTOCOL.md), after previous-document exact lookup and deduplication. Only **2,193 of 65,027** misses had a single-edit neighbor, in 36 updates. Match either 16-ID half and verify the full input. Pick the earliest eligible old start, never the largest margin. An independent search deleting one aligned character at a time found the same owners. Building the index over all old starts used 4,738,646 offsets in aggregate and 2,948,484 candidate checks. Peak key and 32-bit offset payload was 6,012,024 bytes before dictionary overhead.

* The eligible questions required **2,064 old templates** across revisions, peak 488 in one update. Of 2,193 questions, 883 flipped, 818 to someone other than the old runner-up. A 91% agreement rate on controlled edits does not transfer here.
* The quarter budget kept 692 old IDs early, accepted 150 approximate results, used 1,350 exact finishes and made one retry. It skipped 9,326 of 32,575 affected rows. Of 2,163 eligible questions absent from **all** earlier same-file versions, 678 kept the old ID early and 9,036 rows stayed omitted. All other misses take full inference.
* One real revision confirmed a **changed** winner without restoring seven omitted rows: v18 version 2, owner index 41 in the eligible old-template list, substitution at position 0. The old prediction was space, the new one newline. The measured approximation error was 0.00002264 against a bound of 0.003300. The same revision also contains a refusal that had to restore 13 rows. These indices are not raw file offsets.

Count matrix and weighted-update MAC equivalents, not elapsed time. A skipped row saves 24,576; an old-ID early exit saves 20,544. A retry costs another 28,736 after restoring the rows. Charge effective query projection and provisional attention to the respective policies. One shared input-table installation costs 25,559,040 MACs. Rebuild old states at 1,017,920 per required input when the cache has only annotations. No double credit for earlier exact hits. SVD setup, scalar operations, nonlinearities, sorting, indexing, memory and operating precision are not fully represented by this count. See the timed comparison.

| Reader | Controlled online MAC/window | Bytes per old window | Revision online GMAC | Revision GMAC with setup and rebuild |
|---|---:|---:|---:|---:|
| Last query | 1,411,136 | 0 | 91.762 | 91.762 |
| Shared projection table | 1,017,920 | 0 | 66.192 | 66.218 |
| Suffix | 551,680 | 33,024 | 65.044 | 67.171 |
| Incremental update | 511,008 | 83,200 | 64.977 | 67.103 |
| Late radius | 502,752 | 83,728 | 64.962 | 67.089 |
| Quarter budget | 445,288 | 100,640 | 64.751 | 66.878 |

On controlled inputs the quarter budget cuts this narrow online count by about **12.9%** relative to the exact update. On revisions even the favorable arithmetic comparison reverses once prior states must be built. Peak numerical payload for the guarded FP64 path was 53,438,784 bytes for the shared data and 488 old inputs. This excludes the model, job buffers, neighbor index and any additional FP32 fallback table. Holding states for *every* old window in advance would be a different, larger commitment.

[Revision protocol](CASSETTE_LOGIT_REVISION_PROTOCOL.md) | [Eligibility and outcomes](../data/results/coupled_cassette/logit_20261215/revision.csv) | [Cost rules](CASSETTE_LOGIT_COST_PROTOCOL.md) | [All arithmetic bills](../data/results/coupled_cassette/logit_20261215/costs.csv) | [Search](../analysis/cassette_logit_revisions.py) | [Ledger](../analysis/cassette_logit_cost.py)

## R233 | Measured CPU time

Single-threaded arm64 Mac. Three rotated rounds, real model execution. The controlled host subset has eight fixed sites in the final Shakespeare and technical samples: 496 independent requests, 7,936 changed windows. The revision test covers **all** 39 updates, 65,027 misses. No batching across independent edit requests or revisions. Every reader returned identical IDs. Sum per-job median elapsed times plus median shared setup. The warm column omits prior search, preparation and shared setup; it is **not** a complete result. p95 is per request for edits and per revision for misses, excluding shared setup.

| Reader | Edit total ms | Edit p95 ms | Revision warm s | Revision total s | Revision p95 ms |
|---|---:|---:|---:|---:|---:|
| Original | 1,101.57 | 3.905 | 9.250 | 9.251 | 767.81 |
| Last FP32 | 638.16 | 2.227 | 5.102 | 5.102 | 422.30 |
| Table FP32 | 472.43 | 1.653 | 3.546 | 3.547 | 317.88 |
| Table FP64 | 944.68 | 3.453 | 8.331 | 8.332 | 738.00 |
| Suffix FP32 | 436.39 | 1.430 | 3.570 | 8.762 | 621.99 |
| Update FP32 | 429.17 | 1.295 | 3.498 | 8.627 | 593.72 |
| Update FP64 | 670.32 | 2.155 | 3.571 | 8.907 | 617.21 |
| Late FP64 | 686.47 | 2.181 | 3.558 | 8.712 | 647.34 |
| Score cap FP64 | 1,071.48 | 3.392 | 3.612 | 8.836 | 721.77 |
| Quarter budget FP64 | 1,056.99 | 3.255 | 3.605 | 8.714 | 624.44 |

The incremental update worked best when a previous state was repeatedly useful. On saved revisions, searching for the quarter-budget neighbors alone took about **4.69 s** in summed medians, plus 0.39 s of state preparation. Its total would not win even on the warm figures here. The guarded variants also lost to the unguarded FP64 update on controlled edits, so precision alone does not explain the timing penalty there. On revisions unmatched windows use the common fast FP32 table in every neighbor-based path. The FP32 table's three full revision rounds spanned 3.514-3.798 s before setup; do not rank close results by tiny differences. Exclude common Git I/O, model loading, original exact lookup, query construction and external checking. No claim for other implementations or larger models.

[Timing protocol](CASSETTE_LOGIT_HOST_PROTOCOL.md) | [Summary](../data/results/coupled_cassette/logit_host_20261215/summary.csv) | [Trials](../data/results/coupled_cassette/logit_host_20261215/trials.csv) | [Setup](../data/results/coupled_cassette/logit_host_20261215/setup.csv) | [Host code](../analysis/cassette_logit_host.py)

## R234-R236 | What could glass decide?

**This is a separate, hypothetical input.** Suppose the new and old exact second-attention residuals already exist. A source centers their difference $x$, scales by the old radius $R$ and supplies 64 simultaneous tones, 72-135 kHz, with signed amplitudes $0.5\,\mathrm{clip}(x_i/R,-1,1)$. If $R=0$, refuse and send silence. Only the last feed-forward and head can be avoided. No such producer was measured. Creating these voltages from digital model data would add cost, not remove it.

If $\|x\|_2\ge R>0$, clipping either leaves the norm unchanged in scaled coordinates or saturates a component. With independent gains 0.882-1.122, the coefficient norm of an unsafe signal is therefore at least 0.441 and at most 4.488. All phases are allowed. A simple electrical meter integrates twice mean squared voltage over 1 ms. Orthogonality gives the coefficient norm squared without identifying any tones. The plate and matched fixed RLC bank use twice mean terminal voltage times velocity or current over [3,4] ms. Keep the 4 ms drive, 4.568 ms slots and +/-0.02 final error. Ideal taps and linearity throughout; one 64-leaf Q300 tile, restored gain 4,096 or separately capped at 65.

The prior four-tone result cannot cover 64 simultaneous tones. Use a real 128-dimensional quadratic matrix for the current contribution. Its minimum eigenvalue times squared norm, less a linear history term and meter error, lower-bounds the reading. Sum the first eight release operator norms and a geometric tail to infinity. Minimize over the entire unsafe norm interval. Permit a copy only below a positive 1/2048 grid threshold strictly below that minimum. Independently check the time integral with prior launch and intervening silence. In the replay 93 cases had zero radius and 96,743 clipped a component. The largest required reciprocal scaling factor exceeded 17,942 and a conservative sum-of-amplitudes peak on the probes exceeded 33 normalized units. No actual amplifier headroom is established.

| Reader | Threshold | Stressed copies, adverse error | Front end nJ | Completion tie nJ | Total at 100 nJ |
|---|---:|---:|---:|---:|---:|
| Digital norm, vector available | n/a | 86,113 | 0.066 | 0.16 | 59.88 |
| Terminal square | 0.174316 | 79,445 | 12.595 | 33.97 | 75.52 |
| Fixed RLC | 0.038086 | 51,306 | 18.659 | 77.93 | 94.71 |
| Plate, restored | 0.032715 | 47,522 | 18.659 | 84.13 | 96.48 |
| Plate, 65x | disabled | 0 | 0 | n/a | 100.00 |

These are modeled **incremental** prices at the stated decision boundary, including every refusal at the assumed remaining cost, not measured energy for inference. The direct terminal decision takes 1.001 ms and the resonant one 4.001 ms under these assumptions. The tie is against always completing, not against the best alternative. At 1 or 10 nJ per completion no active voltage-only gate pays. With plate sides 1 um smaller the unsafe lower floor becomes negative and no positive threshold was certified. That is not an observed false approval or a yield estimate.

**Use overload as a refusal.** A different source can copy immediately when every $|x_i|<R/8$, refuse when any $|x_i|\ge R/4$, and drive only the middle. Then the history bound sees a maximum norm one quarter as large. Keep motion during silent slots. The source alone protected **60,879**. Of 18,130 measured launches the plate contributed **12,999** more copies, versus 16,930 for terminal squaring. At a 100 nJ completion the source alone cost 72.71 nJ on average; source plus plate 72.54; source plus terminal 70.19. The small apparent gain over source alone is not a plate advantage over direct sensing. When the vector already exists digitally, a sum of squares avoids the entire transduction problem.

[Meter protocol](CASSETTE_LOGIT_METER_PROTOCOL.md) | [Bound solver](../simulations/cassette_logit_meter.py) | [Thresholds and stress](../data/results/coupled_cassette/logit_20261215/meters.csv) | [Chronological results](../data/results/coupled_cassette/logit_20261215/voltage.csv) | [Prices](../data/results/coupled_cassette/logit_20261215/meter_prices.csv) | [Source protocol](CASSETTE_LOGIT_BOX_PROTOCOL.md) | [Conditional decisions](../data/results/coupled_cassette/logit_20261215/box.csv) | [Conditional prices](../data/results/coupled_cassette/logit_20261215/box_prices.csv) | [Service](../analysis/cassette_logit_meter.py)

## R237 | Manufacture only the flips?

The artificial successor workload has exactly 992 possible questions per registered site. Here a direct table needs 187,488 bytes for the 214,272 seven-bit answers. A 32-bit mask and 16-bit payload offset per cursor, followed by packed seven-bit corrections and four bytes per site to locate each image, needs **58,657 bytes**. The masks alone are 27,648 bytes but require inference on 18,541 changes each pass. Add 20,520 shared bytes for the fixed templates and old predictions. Check the whole old context and that the replacement is exactly its registered successor. Malformed changes cannot use this table.

Generating either complete table costs all 214,272 model windows, about 218.14 billion counted MACs with shared setup. On one pass this buys no target savings. On a second identical sweep it avoids another 214,272 target windows; a lazy exact memo could also fill once. On real revisions only 305 of the 2,193 eligible neighbors even followed the successor rule and **none** had an installed old template. The storage result is real for the enumerated job but does not confer a general-purpose inference cache.

[Protocol](CASSETTE_LOGIT_LITERAL_PROTOCOL.md) | [Images](../data/results/coupled_cassette/logit_20261215/literal.csv) | [Lookup](../analysis/cassette_logit_literal.py)

## Decision and reproduction

Keep the all-rival radius and the rule of restoring uncertain work, but do not build this plate or deploy the guarded host path. The reusable computation with the clearest observed benefit was independent of edit history: the first-layer projection of a token at a position. Next test factoring that table into token and position contributions plus the normalization correction. Compare exact winners, storage and full timing against the 2,080-record table, not the slower original forward pass. A digital win is not evidence that the same work belongs in glass.

Run from the repository root with local first-parent history through `b23dcff` and two nonexistent output paths. The [runner](../analysis/cassette_logit_study.py) verifies the earlier study chain and checks each saved revision's digest. Seeds 20261219 plus block for controlled edits, 20261225 for dense voltage and 20261226 for conditional launches. Python 3.9.6, PyTorch 2.8.0 CPU, NumPy 2.0.2. The [original measured plate closeout](CLOSEOUT_202611.md) remains unchanged.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m analysis.cassette_logit_study --output /tmp/cwm-logit-replay
.venv/bin/python -m analysis.cassette_logit_study --host-from /tmp/cwm-logit-replay --output /tmp/cwm-logit-host
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

787 tests passed. Two final deterministic runs matched byte for byte across 18 files; 56 input and 17 output hashes, 19,891 table records. Host archive: 56 inputs, linked study hash, three hashed outputs, 1,460 records. Independently checked every revision admission, all 214,272 packed answers, 18 arithmetic bills, 57 sensing prices and 1,410 timed jobs. Host durations vary. [Tests](../tests/test_cassette_logit.py) | [Population and diagnostics](../analysis/cassette_logit.py)