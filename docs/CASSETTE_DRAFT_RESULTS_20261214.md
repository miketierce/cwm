# R111-R117 | Compile the mistakes of a frozen language model

**The useful moment was between training and serving.** Once a target is frozen, learn when a cheap continuation guess systematically fails. Compile those exceptions once. At decode time the target still checks the guess. A miss costs another evaluated window but need not corrupt the output. This is a place to seek model-specific hardware, not yet a reason to use glass.

The [Dec 11 cartridge idea](lab_diary_20261211_coupled_cassette.md) is broader than augmenting a wire. The question is which work a fixed material should own. The comparison is with a direct implementation of that work, not a simulation of the material. The old [train-through-H experiments](lab_diary_20260603.md) allowed adjacent learned weights to absorb a fixed operator. Here the target was frozen before compilation. No claim about the internals of a commercial ROM product follows from the Taalas analogy.

**Result:** a small digital table plus **892 profitable exceptions** matched 99,624 of 111,509 held-out greedy drafts (89.34%). It took 52,767 logical bits versus 1,922,375 for a dense three-symbol table. The glass-based late choice led to a useful coding rule, but the encoded candidates, trigger and exception information were all digital. No physical weight storage or whole-module energy win. Keep the job, not the present implementation.

## R111 | The missing token

[Protocol](CASSETTE_DRAFT_PROTOCOL.md) | [Frozen target](../analysis/cassette_draft_target.py) | [Weights and trace hashes](../data/results/coupled_cassette/draft_20261214/target/manifest.json) | [Compiler](../analysis/cassette_draft.py)

For visible context `x` ending in `u,v`, the target is working on `y = T(x)`. Can we prepare a good guess for `z = T(x,y)` before we know y? Freeze one row per `(u,v)` containing `trigger, normal, exception`. On arrival ask only `y == trigger?`. Choose exception if true, normal otherwise. Choose the trigger and the most frequent continuation on each side for maximum compilation agreement. No gain means duplicate the unconditional answer. Back off unseen visible pairs to the last symbol, then global. A digital contender can simply wait for y.

**Proxy:** local [Tiny Shakespeare](../data/tinyshakespeare.txt), 65 byte IDs, 32-token context. One CPU training run of a two-layer, four-head, 77,505-parameter causal transformer. Contiguous train/compile/evaluate lengths 892,315 / 111,539 / 111,540. No crossing windows. Frozen target perplexity 5.955 on the compilation split and 6.942 on the final split. This is a small language-model experiment, not a production LLM benchmark or physical inference. Draft accuracy is agreement with the target's own greedy continuation, **not** the fraction of corpus characters predicted correctly.

Compile on 111,508 windows. Of 4,225 possible visible rows, 1,014 were observed and 598 gained from a question. The last partition has 111,509 complete contexts, including 870 unseen suffixes. Also use 64 equally spaced prompts with 64 successive two-token requests each. Only 1,086 of those 4,096 generated contexts were distinct. No candidate sees the answer it has to predict.

## R112-R114 | Three different rules

[Frozen coding test](CASSETTE_DRAFT_RULE_PROTOCOL.md) | [Post-hoc alternatives](CASSETTE_DRAFT_FOLLOWUP_PROTOCOL.md) | [Quality counts](../data/results/coupled_cassette/draft_20261214/draft/quality.csv) | [Payloads](../data/results/coupled_cassette/draft_20261214/draft/storage.csv) | [Tables](../data/results/coupled_cassette/draft_20261214/draft/rom.npz)

| Draft rule | Logical bits | Text agreement | Generated pairs |
| --- | ---: | ---: | ---: |
| Blind `(u,v)` | 29,575 | 69.32% | 66.65% |
| Blind last three | 1,922,375 | 82.02% | 77.93% |
| One late question | 88,725 | 84.07% | 77.93% |
| Shuffle y inside `(u,v)` | control | 63.81% | 66.82% |
| Seven single-bit changes | 71,825 | 70.43% | 66.75% |
| Seven learned global masks | 71,874 | 78.25% | 77.61% |
| Masks per normal ID, exploratory | 75,010 | 82.86% | 77.91% |
| Direct y alone | 455 | 58.85% | 66.04% |
| Direct `(v,y)` | 29,575 | 78.55% | 66.72% |
| Direct `(u,v,y)` | 1,922,375 | 89.32% | 88.82% |
| `(v,y)` plus sparse exceptions, exploratory | **52,767** | **89.34%** | **88.82%** |

**Matched comparison (review clarification).** The 892 exceptions start from `direct2[v,y]`: **87,589 / 111,509 (78.55%)**. Add 13,948 rescues and subtract 1,913 spoils to get **99,624 (89.34%), +10.79 percentage points**. The 69.32% blind predictor uses the same number of symbols, but the *older* pair `(u,v)` before y exists. It is the control for the late question, not the base of the exception table. The `rescued` and `spoiled` columns in the original quality CSV use blind throughout. No archived counts have been changed.

| When | Information available |
| --- | --- |
| Before target emits y | Blind last two or last three use only the visible context. The late and mask policies can fetch their `(u,v)` row, not choose its branch. |
| Once y is confirmed | The late, fixed, learned and relative rows compare y with their trigger. Direct policies use y, `(v,y)` or `(u,v,y)`; sparse checks `(u,v,y)` and falls back to `(v,y)`. Shuffling y is an offline control. |
| After proposal | The frozen target supplies the true next ID and the tentative successor for greedy verification. Neither is a predictor input. |

The reported **97.25% reduction** is `1 - 52,767 / 1,922,375` in logical bits versus the dense three-symbol lookup only. A byte per base answer and a 32-bit word per sorted exception would instead occupy 7,793 bytes before alignment and control. Address arithmetic, a base read, key search (up to ten binary-search probes plus equality), multiplexing, buffers and verification are separate costs. The late acoustic model selects two electronically supplied candidates; it never recognizes one of these 892 keys. The later masks, sparse policy, recovery and rebound analyses were developed on these results and are exploratory, not fresh validation.

**1. Use the late fact.** The question rescued 16,889 blind errors and spoiled 435 text hits. Net +14.76 points on text and +11.28 on generated pairs, above the five-point gate against the same-key blind draft. This is information supplied by y, not a material advantage. Even an oracle choosing between these same two stored candidates could hit only 94,575 text requests. The sparse control hits 99,624. Improving the readout alone cannot close the gap.

**2. Never send an agreement.** The [earlier weak joins](CASSETTE_RETURN_STRESS_RESULTS_20261214.md) were late `11 -> 01` and `00 -> 10`. Put exception in the older sign and normal in the newer one. If their bit agrees, retain it and leave that lane quiet. Otherwise transmit `01` or `10`. This removes **both** forbidden predecessors. It does not rely on a negative margin always inverting. A quiet slot is paid; the bound retains older motion. Both addresses must work for each active bit. The same rule collapses digitally to `normal XOR (match ? mask : 0)`.

[Routing counts](../data/results/coupled_cassette/draft_20261214/draft/routing.csv) under the inherited R106 joint model:

| Encoding | Earlier / later plate variants passing | Worst signed mV | Driven bit slots, text | Actual address uncertified | Either address vulnerable |
| --- | --- | --- | ---: | ---: | ---: |
| Send all seven | 57/60, 55/60 | -1.505, -3.170 | 780,563 | 18,925 | 43,093 |
| Differences only | 60/60, 60/60 | +3.425, +1.413 | 338,670 | 0 | 0 |

That is 56.61% fewer driven bit slots on text. Some 14,639 requests needed no launches. In generated pairs 28,672 fell to 16,638. The capped electronic three-mode control passes both. These are signed bounds for an ideal independent-lane array using reconstructed historical step differences, not measured errors or seven simultaneous physical paths. The 60 substitutions per archive are correlated. No claim outside the [existing hard assumptions](CASSETTE_RETURN_STRESS_PROTOCOL.md), including +/-0.25 us launch phase, +/-5 Hz shared rotation and 1% shape disks. No readout of the unselected branch is required.

**3. Compile exceptions, not a universal inversion.** Seven global masks learned from compilation gains (`59,42,27,5,26,56,52`) lost 5.83 points on text, missing the one-point diagnostic. Seven masks per normal token recovered much of that but still lost 1.21 points. These losses are not repaired by good results on repeated prompts.

The stronger digital control starts with `z0 = direct[v,y]`. Store an override only if the extra symbol u strictly improves the number correct on the compilation split. Of 2,542 observed three-symbol keys, **892** did. The budget permitted 1,747. Each override takes a 19-bit key and seven-bit value: `4,225 * 7 + 892 * 26 = 52,767` bits (6,596 bytes rounded up). On text it fired 18,177 times, rescuing 13,948 and spoiling 1,913 versus the two-symbol lookup. The 27-hit difference from the dense table is explained by retaining the shorter default on compilation ties; do not treat it as significant. Logical payload excludes the search circuit and memory layout. The archive stores arrays, not a bit-packed chip. A sorted search is not a single free read.

## R115 | A rejected draft still returns a token

[Verifier](../analysis/cassette_draft_decode.py) | [Per-prompt measurements in software](../data/results/coupled_cassette/draft_20261214/draft/prompts.csv) | [Call counts](../data/results/coupled_cassette/draft_20261214/draft/decode.csv)

One bootstrap call yields y. Now evaluate two target windows together: the actual prefix ending in y, and its tentative continuation ending in the guessed z. On agreement append z and the successor. On rejection append **only the actual z** returned by the first window and throw away the second result. Advance from the corrected prefix. Use one ordinary call for a final single position. This is lossless for this deterministic greedy target; it is not a sampling algorithm.

All policies reproduced all 8,192 serial output IDs by **greedy verification of this frozen proxy**. The acoustic policies used archived response models, not a live device or 60 independent hardware demonstrations. The variable-step loop visits different positions from the fixed pairs above. Counts sum independent prompt schedules, not Python batches or elapsed times. Fewer rounds are not measured speed or energy savings.

| Policy | Single calls | Paired calls | Accepted / rejected | Target rounds | Windows evaluated |
| --- | ---: | ---: | --- | ---: | ---: |
| Serial | 8,192 | 0 | 0 / 0 | 8,192 | 8,192 |
| Blind | 106 | 5,370 | 2,716 / 2,654 | 5,476 | 10,846 |
| Late, digital or bounded difference | 99 | 4,509 | 3,584 / 925 | 4,608 | 9,117 |
| Relative masks | 99 | 4,508 | 3,585 / 923 | 4,607 | 9,115 |
| Direct `(v,y)` | 99 | 4,523 | 3,570 / 953 | 4,622 | 9,145 |
| Direct dense or sparse | 104 | 4,475 | 3,613 / 862 | 4,579 | 9,054 |

Every acceptance removes one serial round and every rejection adds one evaluated window. Neither is equivalent to wall-clock speed or power. The physical path was represented by its bounded sign logic, not by a connected target and cassette.

## R116 | Can a miss schedule the next round?

[Recovery contract](CASSETTE_DRAFT_RECOVERY_PROTOCOL.md) | [Schedule replay](../analysis/cassette_draft_schedule.py) | [Totals](../data/results/coupled_cassette/draft_20261214/schedule/totals.csv) | [Differential energy](../data/results/coupled_cassette/draft_20261214/schedule/differential.csv)

The next visible suffix is already known **only conditional on the verification result**. It is `(y,guess)` on acceptance, `(v,y)` on rejection. Continuous early service prepares both if different and needed, before knowing which will be used. Recovery prepares only the acceptance branch; after a miss it spends one useful serial step preparing a valid row. It does not skip a required target check. Replayed both policies from confirmed histories; all 128 continuous prompt schedules matched R115.

| Policy | Rounds | Windows | Early rows | Driven lanes | Unused launches, in lane pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Late continuous | 4,608 | 9,117 | 8,962 | 35,405 | 15,065 |
| Late recovery | 5,046 | 9,078 | 4,891 | 18,498 | 2,143 |
| Sparse continuous | 4,579 | 9,054 | 0 | 0 | 0 |
| Sparse recovery | 4,611 | 8,643 | 0 | 0 | 0 |

No free scheduling win. Recovery reduced late launches by 47.75% but added 438 target rounds. Ignoring changes in draft costs, the late policy trades 477 paired calls for 915 singles; the sparse one trades 443 for 475. Recovery then saves target energy only if paired-to-single cost exceeds 1.9182 or 1.0722 respectively. Charge the actual calls and supporting costs as well.

### Complete-module gate

Keep **input energy per correct, on-time emitted token**. Let $S$ be single calls, $A$ paired calls, $E_1$ and $E_2$ their respective target costs including state access, and $B$ the total remaining draft, lookup, branch, verification control, clock, conversion, buffering, loading and idle costs. For equal service compare $(S E_1 + A E_2 + B)/8192$ with serial and all direct policies on the same boundary. Before incremental overhead the sparse policy needs $E_2/E_1 < 1.80737$ versus serial, the late policy needs $<1.79485$. Likewise for sequential elapsed time if no other work is overlapped. These are crossover conditions, not measured ratios. No optimized KV cache or production verification kernel was tested.

For the **same late predictor and verification schedule**, identical work cancels. A digital copy can wait for y and fetch just the used row. Under [R110 allowances](CASSETTE_PARITY_ENERGY_PROTOCOL.md) the historical branch costs 2.529 uJ per driven lane including conversion. Pay one fine reference per slot and standing costs plus calibration for all 14 or seven lanes; charge switching only on issued drives and selected acquisitions. Even crediting removal of seven entire electronic XOR blocks every round leaves **11.723 uJ extra per emitted token** continuous and **6.113 uJ extra** recovery in this scenario. This is before charging 4,453 or 859 extra ROM fetches and any additional routing, host or queuing cost. It is an illustrative difference, not an absolute system measurement or universal bound. A different physical encoding must re-establish the sign margins.

At 105,087.573 Hz, assumed y and verification result availability at cycle 160 is 1.523 ms after launch. A four-cycle read ending 207 or 267 leaves 407.903 us from availability to the earliest aperture and 2.026 ms after the latest read to the end of the 4.568 ms slot, allowing one sample of placement error. Both speculative branches would have to meet that timing, including preparation, comparison and settling. No measured target latency or hardware certification. **No energy or speed claim.**

## R117 | A seductive failure rule fails

[Test declared after the loop observation](CASSETTE_DRAFT_REBOUND_PROTOCOL.md) | [Visits](../data/results/coupled_cassette/draft_20261214/rebound/visited.csv) | [Third-step results](../data/results/coupled_cassette/draft_20261214/rebound/text.csv)

Only 6 of 851 eligible sparse rejections were followed by another rejection. But **668 were the very same context**. Just 179 contexts were distinct. For the late rule 46 of 914 missed again, with 657 repetitions of one context. The generated loop is not a reliable instruction to prioritize the next proposal.

Compute a third target token on every text context. At the same one-position horizon after either a hit or a miss, supply the true z and ask the predictor for the next token. After a hit this is a counterfactual, since the verifier already returned that token.

| Predictor | Agreement after miss / hit | Difference on unique contexts | Difference on disjoint windows | After matching z, all |
| --- | --- | ---: | ---: | ---: |
| Late | 62.90% / 88.90% | -25.99 pp | -29.43 pp | -18.11 pp |
| Sparse | 81.22% / 90.63% | -9.39 pp | -12.95 pp | -6.23 pp |

The direction reversed. Reject the proposed rebound rule. These are observational comparisons on known text, not evidence that a miss causes another or that automatic cooldown is optimal.

## Reproduction

Use the existing local environment with CPU PyTorch 2.8.0 and NumPy 2.0.2. No download, instrument access or deployment. From the repository root into a fresh directory:

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_draft_target --output "$out/target"
.venv/bin/python -m analysis.cassette_draft_study --base "$out"
.venv/bin/python -m analysis.cassette_draft_schedule --base "$out"
.venv/bin/python -m analysis.cassette_draft_rebound --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```

Training seed 20270414, 2,048 AdamW batches of 32, shuffle 20270514. Frozen answers and weights permit scoring without retraining by using the unchanged target folder in a fresh root. Different numerical backends can change greedy ties; use the archived weights and check the transcript. [R111-R116 inventory](../data/results/coupled_cassette/draft_20261214/inventory.json) and [R117 manifest](../data/results/coupled_cassette/draft_20261214/rebound/manifest.json) jointly cover 24 input and 16 result hashes plus the prior inventory digest. Independently counted the 892 overrides from raw compilation choices, reconciled 512 live and 256 replay schedules. 268 related tests passed. The follow-ups reuse the same target and held-out text; a second model and new prompts are needed before treating them as general rules.