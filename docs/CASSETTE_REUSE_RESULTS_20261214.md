# R139-R142 | Which repetition saves a round trip?

**Reusing the draft avoids a lookup. Recognizing a repeated complete state can avoid the model call.** They are different operations. A one-entry register removed 376 of 596 simulated launches without changing a single target round. An exact state check then removed 170 of 678 target rounds. Replacing serial with parallel search of the same contents did not change the number of target calls.

**Keep the software rule, not a claim of speed from the material.** On the local CPU the eight-guess path with a last-word register and exact state detection took 0.142 ms per correct ID versus 0.337 for a minimal greedy loop. All 72 known prompts eventually repeated a full state every nine IDs. The numbers describe this repetitive frozen proxy. There is no measured glass timing or supply energy here.

[R138](CASSETTE_PHRASE_RESULTS_20261214.md) | [Reuse protocol](CASSETTE_REUSE_PROTOCOL.md) | [Timing model](CASSETTE_REUSE_TIMING_PROTOCOL.md) | [Host protocol](CASSETTE_REUSE_HOST_PROTOCOL.md) | [Run inventory](../data/results/coupled_cassette/reuse_20261214/inventory.json)

![Target rounds versus modeled time. Caching a word reduces physical slots, exact state reuse reduces target work, and the same schedule runs without physical wait using wired predicates.](../data/results/coupled_cassette/reuse_20261214/trips.png)

Figure: **modeled**, not CPU measurements. Orange includes the entire nonoverlapped slot. A round is one dependent target invocation evaluating one or more shifted windows, not a network packet. No simulated cache crosses a prompt. All 35 schedules return the same 4,608 greedy IDs.

## R139 | Retain a decision

The three-symbol draft has 274,625 possible addresses and 892 exceptions. Match the complete 19-bit address, never a hash fragment. Retain the entire proposed word, even on a rejection: it is the answer of the fixed draft function and will be verified again. Compare a last register, the 16 most recent request tags searched newest first or in parallel, and 16 directly mapped slots with full tags. The previous 567-pickup signed map and [phrase image](../data/results/coupled_cassette/phrase_20261214/image.npz) are unchanged. Every miss pays for the lookup, including ordinary words. All first visits start cold.

| Maximum guesses | Loads without reuse | Last register | Serial or parallel 16 | Direct 16 | Target rounds for all five |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 2,474 | 2,474 | 675 | 1,369 | 2,590 |
| 2 | 1,569 | 1,569 | 482 | 483 | 1,655 |
| 4 | 1,070 | 1,070 | 346 | 346 | 1,156 |
| 8 | 596 | 220 | 220 | 220 | 678 |

The eight-guess schedule frequently returns to the same triple `som` after eight accepted guesses and a real successor. In the shorter schedules repeat visits are separated by other lookups. A one-entry register then misses every time. At eight, the serial store needed 774 dependent search steps; parallel needed 596 queries plus priority selection and paid for all valid comparisons. The one-entry register matched their hit count. A larger associative store is not automatically better.

**Is the decision still in the waves?** [No-drive bounds](../data/results/coupled_cassette/reuse_20261214/coast.csv) use the R127 passive modes, 4 ms integer-cycle burst, 4.568 ms slot, Q 300 and original sign comparators. After switch-off, sum absolute contributions of both drive frequencies for a real sinusoid, maximize over allowed tones, then sum older releases with at least one slot between bursts. For pole rate `p`, the release factor contains `abs(1-exp(p*drive))`; the prior train contributes at most `1/(1-exp(real(p)*slot))`. Every term in the resulting upper envelope decreases with quiet time, so it also bounds a later aperture mean. Include 1.1 launch gain, 1.02 downstream transfer, +0.02 receiver magnitude error and even the lowest legal held monitor `0.9*0.99`.

At 0.568 ms quiet, 238/567 rows are necessarily below threshold; the rest are inconclusive. At the earliest reuse after a one-guess verification (2.068 ms quiet), **all 567 are below**, with the largest upper bound just 0.440 of its threshold. At eight guesses (5.568 ms) it is 0.072. This closes passive reread with this receiver and schedule, not motion itself, other observables, faster targets or actively sustained systems. The reusable word in this experiment is electronic.

## R140 | Retain verified content

The target is a deterministic greedy function of exactly 32 IDs with positions restarted for each evaluation. If the current 32-ID window equals one reached `lag` positions earlier, it must produce the same next ID. Shifting in that ID leaves equal windows again. By induction the intervening verified segment repeats. Check at a round boundary against the last 16 overlapping **committed** windows, including windows inside earlier accepted phrases. Copy only to the requested output length. No guessed or discarded token is a source for this shortcut. Sampling, changing weights, extra hidden state, absolute positions or longer context would invalidate this equality test unless accounted for.

Shorter matches have a different job. Look for the last three IDs in the previous 16 positions of the visible history. The latest occurrence supplies up to eight **guesses**, using periodic extension when the source overlaps the destination. Verify them normally and discard everything beyond a mismatch. On a miss use a single target call or the frozen word bank. This is an online content-based draft, not a learned change. A separately reported fixed lag of nine is a favorable control informed by the known loop.

| Policy | Word loads | Target rounds | Windows evaluated | IDs copied on exact state | Modeled ms/ID |
| --- | ---: | ---: | ---: | ---: | ---: |
| Greedy | 0 | 4,608 | 4,608 | 0 | 1.000 |
| Greedy with state check | 0 | 3,180 | 3,180 | 1,428 | 0.690 |
| Eight guesses, junction | 596 | 678 | 5,200 | 0 | 1.229 |
| Last word, junction | 220 | 678 | 5,200 | 0 | 0.856 |
| Last word and state, junction | 220 | 508 | 3,996 | 1,204 | 0.707 |
| Recent content, single on miss | 0 | 1,495 | 4,697 | 0 | 0.672 |
| Recent content and state, single on miss | 0 | 1,365 | 3,763 | 934 | 0.556 |
| Recent content and state, junction on miss | 218 | 508 | 3,996 | 1,204 | 0.705 |
| Same, wired on miss | 218 | 508 | 3,996 | 1,204 | 0.489 |

Parallel history comparison where applicable. The 508-round schedules encounter a usable exact repeat on 70 prompts; the other two finish before their next decision boundary. The serial baseline checks at every position and sees all 72. The fixed-lag control gets the same state-only result here; that does not make nine a general property of the model. With state reuse, `windows + copied = 4,608 + discarded`. We checked each prompt, not just the aggregate. [Verified work](../data/results/coupled_cassette/reuse_20261214/verification.csv) | [Per prompt](../data/results/coupled_cassette/reuse_20261214/prompts.csv).

### Control outside the generated loop

Use the known 34,632 R118 text requests in 72 blocks. For each visible context, `c` has already arrived; the new state is the last 31 visible symbols followed by `c`. The next target is `z`. Reset stores at block boundaries. The requests are not one generated stream: do not extend a verified cycle across them. This is not new validation data.

* Of 32,967 distinct resulting states and 2,121 distinct triples, only **383 requests (1.11%)** had a matching full state among the preceding 16 requests. There were 34,249 without such a match. The 16-request content store reused **5,636 drafts (16.27%)**. Serial search made the same decisions in 475,012 dependent steps versus 34,632 parallel queries. Direct mapping reused 5,736 because an unconflicted slot can survive more than 16 requests. The last register reused 3,908.
* Treating the latest target for a three-ID tag as authoritative would have caused **246 wrong answers** among the 5,636 hits. For example `ear` was followed by target `s` and later `t`; the full states differed in 27 positions. All legitimate draft stores retain the original 28,521 correct proposals, never authorizing one by tag alone.
* Within the current visible history, the recent-content proposal fired on 381 requests. Its first guess was right on 106 versus 328 for the frozen word on those same requests. The generated loop makes this shortcut look much more useful than this control supports.

[Text results](../data/results/coupled_cassette/reuse_20261214/text.csv) | [Blocks](../data/results/coupled_cassette/reuse_20261214/text_blocks.csv) | [Concrete aliases](../data/results/coupled_cassette/reuse_20261214/aliases.csv)

## R141 | What must be slow for content to win?

The original speed intuition applies when one content query replaces **dependent work that the alternative actually performs**. The latest task is exact lookup on short, already digital keys. Electronics can also index them. On the 218-load schedule, a flat stored-order search would inspect 174,171 keys, the suffix directory needs only 526 prefix probes, and a dense table needs 218 addressed reads. The physical selector matches its rows in parallel, but must wait through 218 paid slots. The wired predicates compute the same function and have the same 508 target calls.

In the [modeled ledger](../data/results/coupled_cassette/reuse_20261214/costs.csv), a round costs 1 ms plus 0.5 ms per extra window. Charge all comparisons, controller work, storage standby, fills, history retention, copy reads, outputs and discarded windows. Retain the prior pricing of 1 ns / 1 nJ per control, 1 pJ per compared bit, 1 uW idle, 1 pW/bit and 1,000 nJ startup. A parallel query pays one issue and a priority operation. No overlapping slots or inter-prompt batching. The modeled candidate path fits 4.568 ms; physical precision and timing have not been demonstrated.

* **Common target delay.** The fastest simulated junction schedule needs 3,247.86 ms total. The quickest history-only alternative takes 2,564.03 ms but makes 857 more target calls. A common additional delay above `683.83 / 857 = 0.798 ms` per round reverses that pair. At +1 ms/round they cost 0.815 and 0.853 ms/ID. But the wired equivalent costs 0.599 and still wins: its call count is also 508. No common target delay erases the matched 995.83 ms slot and control premium. These are sensitivities, not network measurements.
* **One-sided lookup delay.** Holding everything else fixed, the slow-list control would need another 5.72 us **per entry**, or the indexed control another 1.89 ms **per prefix probe**, for the physical branch to tie them on aggregate. They are different hypotheses. They do not slow down a local dense or wired lookup. [Crossover table](../data/results/coupled_cassette/reuse_20261214/limits.csv).
* **Supply and uncertainty.** At 1,000 nJ per round plus 500 per additional window the 218-load comparison costs 497.92 nJ/ID for aperture-only junctions, 496.77 wired, 496.82 indexed and 564.42 history-only. Keeping receivers on for 1 ms raises the junction to 524.72, and adding 65 qualification slots to the short-aperture case gives 498.41. At 1,000 per additional window the fixed-lag serial control costs 695.03 versus 876.40 for this junction path. The paired time premium over the wired equivalent is 0.216 ms/ID, 95% interval [0.191, 0.243] across 2,000 paired prompt resamples. This interval does not cover uncertain component assumptions. [Modeled intervals](../data/results/coupled_cassette/reuse_20261214/uncertainty.csv).

## R142 | Measured software check

Local Darwin arm64, Python 3.9.6, PyTorch 2.8.0, one CPU thread. Each static method returned the identical eight-byte word on every address. Warm median / p95 for pre-encoded keys: linear search **5.250 / 5.417 us**, binary 0.292 / 0.334 us, hash 0.125 / 0.167 us, dense slice 0.125 / 0.167 us. Timer and call floor 0.042 / 0.084 us, not subtracted. These are host operations including Python overhead, not estimates of CAM cycle time. Five rotated passes of all known text requests. [Lookup timing](../data/results/coupled_cassette/reuse_20261214/cpu_lookup.csv).

One prompt at a time, three rotated timing passes. Every output matched serial. Sum the prompt medians and divide by 4,608. No model construction, file access or comparison against the reference inside the timed region. All bank paths in this table use the **digital hash**, not a physical simulator or device.

| Host implementation | CPU ms/ID | p95 ms per 64-ID prompt |
| --- | ---: | ---: |
| Minimal greedy | 0.3365 | 21.75 |
| Generic controller, greedy | 0.3516 | 22.71 |
| Greedy + exact state | 0.2528 | 20.84 |
| Recent content + state, single on miss | 0.1840 | 16.68 |
| Eight-guess words | 0.1847 | 14.88 |
| Last-word cache | 0.1845 | 15.13 |
| Last word + exact state | 0.1422 | 14.80 |
| Recent content + state + words, serial search | 0.1460 | 14.57 |
| Same, vectorized search | 0.1446 | 14.76 |

[Summary](../data/results/coupled_cassette/reuse_20261214/cpu_summary.csv) | [Raw prompt timings](../data/results/coupled_cassette/reuse_20261214/cpu_prompts.csv). On this host, eight guesses reduced dependent calls from 4,608 to 678 and gave 1.82x the minimal greedy throughput **despite evaluating 5,200 windows**. With the register and state check the overall factor was 2.37x [2.23, 2.51]. That is not all due to caching. The register alone gave 1.001x [0.991, 1.010] relative to words alone. The state check added 1.30x [1.26, 1.34] relative to the register path. Vectorizing both history searches gave 1.009x [0.999, 1.020] versus sequential comparisons. Intervals here are a post-hoc paired bootstrap of ratios of summed prompt medians, same seed and 2,000 draws. They quantify prompt variation, not repeated-system performance or independent language evidence.

**Decision.** Use a short key to propose; use a complete state to authorize skipping a call. Keep the content shortcut where the avoided resource is a dependent model invocation. Do not infer an acoustic speed advantage from avoiding a linear scan. The next meaningful gate is a workload with costly trips and little cyclic generation, with the same direct indexed and history-only alternatives. The present fixed bank still does not displace work unavailable to electronics.

## Reproduction

[Online controller](../analysis/cassette_reuse.py) | [Decay bound](../simulations/cassette_reuse.py) | [Accounting](../analysis/cassette_reuse_cost.py) | [CPU check](../analysis/cassette_reuse_host.py) | [Study](../analysis/cassette_reuse_study.py) | [Tests](../tests/test_cassette_reuse.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_reuse_study --output "$out/reuse"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

Run the timing pass without competing tests. Existing destinations are refused. Route labels are source, depth, draft store, exact-state search, recent-content search. The runner checks the frozen chain and writes hashes for its inputs and outputs. Host elapsed times will vary. 431 tests passed. Independently reconciled 2,520 simulated prompt records, 224 bills, and 1,944 single-prompt host trials. Entirely offline. No new target, instruments, firmware or fabrication.