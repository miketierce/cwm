# R202-R212 | Thirty matches, then the exception returns

**Agreement is not expiry.** In one real passage from the frozen model's evaluation text, changing a comma to a hyphen changed the next prediction, left the next 30 predictions alone, then changed the last prediction before the edit left the context. Waiting for a run of matches cannot certify that it is safe to stop.

**There was a useful smaller program, but it stored sets of answers, not a timer.** At a fixed edit site in each of 216 passages, 256 bytes of extra persistent state sufficed to remember every requested substitution, in any order, with the same model work as a 1,800-byte packed memo. This is a bound for these exact passages and this model. The cache starts empty and needs a real model evaluation on the first encounter with each replacement.

**The workload matters.** On 128 uniform substitutions per passage in the systematic CPU sample, the switching cache took 1.812 ms per 32-answer edit versus 4.105 ms recomputing, 3.586 ms for an equally sized literal cache, and 1.768 ms for the larger memo. On ordinary text, an extremely generous search found only six one-character neighbors in 137,402 distinct questions. This does not justify a general typing accelerator or a physical build.

[Previous study](CASSETTE_FIRST_VETO_RESULTS_20261215.md) | [Lab diary](lab_diary_20261215_expiry.md) | [Deterministic inventory](../data/results/coupled_cassette/expiry_20261215/inventory.json) | [CPU inventory](../data/results/coupled_cassette/expiry_host_20261215/inventory.json)

![Late changes after apparent recovery, wrong streak decisions, the work left by 48-byte programs, and guaranteed sizes for 216 fixed passages](../data/results/coupled_cassette/expiry_20261215/expiry.png)

Top: absolute counts, logarithmic above one; the right panel uses the registered streak lengths as categories. Bottom left excludes construction and counts individual model windows, not CPU calls. Bottom right includes membership and format flag for the grouped escape path, not decoder scratch space. No simulated or measured glass appears in this figure.

## R202 | Ordinary writing has almost no exact neighbors

The [prior result](CASSETTE_FIRST_VETO_RESULTS_20261215.md) depended on 29 hyphens followed by three spaces, one word repeated across four independently cold blocks. Test more varied language first. Use **all 111,508** contiguous 32-ID windows of the R111 middle tenth of Tiny Shakespeare (111,470 distinct) as a fixed library. Give the reader every replacement at every position, free perfect addressing, and even perfect knowledge of expiry. For an extra hit beyond the exact library, 31 IDs must match at the same locations and the other ID must differ. Compare the entire key. Count a question at most once.

| Source | Questions | First in block | Distinct | Exact library hits | Distinct one-edit neighbors |
|---|---:|---:|---:|---:|---:|
| Final Shakespeare | 104,377 | 104,367 | 104,339 | 0 | 6 |
| Technical | 34,632 | 33,721 | 33,063 | 0 | 0 |

The six have ages 0, 0, 19, 20, 31, 31 and all have at least two adjacent changes. Deleting the same position from each candidate and, independently, matching a complete 16-ID half followed by a Hamming check agreed. These six are **upper bounds**, not earned model skips. The technical stream was previously filtered for novelty against Shakespeare, so its zero exact hits are expected. The two earlier text splits are separate, not newly collected blind data. [Protocol](CASSETTE_EXPIRY_PROTOCOL.md) | [Coverage](../data/results/coupled_cassette/expiry_20261215/natural.csv)

## R203-R204 | A controlled edit is a different job

Consider reviewing a **known passage** after substituting one character. The application wants the frozen model's first greedy next-ID annotations at all 32 affected positions. It already has the 63 original IDs around a fixed editable center and their 32 annotations. These are not suggestions recursively fed back to the writer. Age 0 ends at the changed ID; age 31 starts there. Age 32 no longer contains it and earns no savings.

Use three separate sources: middle tenth for calibration, final tenth, and the known technical text. Take 72 evenly spaced complete 512-ID blocks per source and substitute at offset 255, zero based. Hold every other ID fixed. Try all 64 replacements, not just plausible typos. The 147,456 edited 32-ID inputs per source were all distinct within that source. Every original prediction agreed with the earlier archive. The unchanged frozen two-layer character transformer returned the same edited IDs in reverse evaluation order with batches of 113 as in forward batches of 256. This tests exact greedy ID equality, not equality of logits, next-character accuracy or downstream decoding.

For one edit, mark each prediction differing from the original. Expiry is one plus the last marked age, 0 if none. That is a retrospective endpoint unless already compiled. A relapse is any disagreement after at least one agreement, even if the initial prediction agreed.

| Source | Edits | Changed IDs | Never changed | Expired by age 8 | Relapsed | Changed at age 31 | Safe suffix positions |
|---|---:|---:|---:|---:|---:|---:|---:|
| Calibration | 4,608 | 13,038 | 98 | 3,986 | 2,649 | 4 | 123,378 |
| Final Shakespeare | 4,608 | 13,135 | 98 | 3,828 | 2,687 | 24 | 121,401 |
| Technical | 4,608 | 13,960 | 78 | 3,659 | 2,889 | 0 | 120,682 |

On final Shakespeare **134,321** answers agreed, but **12,920** of them came before the last difference. Block 170, replacing ID 6 with 7, gives a particularly clear counterexample: at age 0 the prediction changes from newline to hyphen; at 31, from space to newline. Nothing in the 30 identical greedy predictions tells the reader that the final answer will change. On technical block 62 the changed ages were 0, 1 and 27.

Calibrate the latest disagreement per ordered edit pair on the middle sample only. Unseen pairs abstain. Transfer that rule unchanged and it incorrectly copies **1,079 Shakespeare and 1,696 technical IDs**. A single global cutoff transfers without error by skipping nothing. Monitoring a streak is causal: pay through the confirming prediction and then copy without consulting future labels. Even a streak of 24 failed on both samples.

| Required streak | Shakespeare copied | Wrong IDs | Failed edits | Technical copied | Wrong IDs | Failed edits |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 134,154 | 4,441 | 2,687 | 133,930 | 5,042 | 2,889 |
| 4 | 113,314 | 1,241 | 1,025 | 112,265 | 1,488 | 1,153 |
| 8 | 90,178 | 391 | 383 | 87,953 | 341 | 319 |
| 16 | 50,445 | 84 | 84 | 48,082 | 39 | 38 |
| 24 | 16,597 | 33 | 33 | 14,554 | 8 | 8 |
| 31 | 98 | 0 | 0 | 78 | 0 | 0 |

The 31-match rule saved at most one ID per qualifying edit on these probes, not a transferable guarantee. A fixed wait of 31 with no confirming checks was wrong 24 times on the Shakespeare sample. A single wrong suggestion disqualifies a proposed exact service.

[Edit protocol](CASSETTE_EXPIRY_EDIT_PROTOCOL.md) | [Transfer protocol](CASSETTE_EXPIRY_TRANSFER_PROTOCOL.md) | [Expiry totals](../data/results/coupled_cassette/expiry_20261215/expiry.csv) | [Every mask](../data/results/coupled_cassette/expiry_20261215/events.csv) | [Age counts](../data/results/coupled_cassette/expiry_20261215/ages.csv) | [Examples](../data/results/coupled_cassette/expiry_20261215/examples.csv) | [Transfer failures](../data/results/coupled_cassette/expiry_20261215/transfer.csv)

## R205-R206 | Pay for a wake-up, or store the exception set

Now explicitly **compile** all 64 replacements per fixed path. The answers are used for compilation and verification, not given to the deployed decoder. Count exact target windows avoided on one visit per replacement after installation. These queries are all cold by full input identity. The budget is 48 extra bytes per passage except where stated. A mask or a bound does not identify a changed answer unless a program actually stores it.

* `end` stores one six-bit expiry per replacement. `pruned` removes ages that never change. `alarm` additionally pays to wake at a few public ages even after expiry. Two 32-bit masks and 64 five-bit counts fit exactly. Greedily add a wake only when total paid work falls. This handles isolated late changes without paying for every preceding match.
* `sparse` gives a direct alternative 32 explicit exception tags plus a dense-age mask. A public four-byte age mask plus 50 perfectly addressed seven-bit answers is another generous literal control, not a limit on all encodings.
* `ranked_copy` groups exceptions by age. Instead of repeating the age in every tag, store the size and combinatorial index of the subset of replacement ranks that need a model answer. `ranked` may also store a different common answer for an age and guard it the same way. A 64-bit directory and an exact bit-budget allocation include all payloads. No free addresses, per-passage codebook or missing rejection list.

| Available without evaluating a model window | Extra bytes | Final Shakespeare | Technical |
|---|---:|---:|---:|
| Public age mask | 4 | 108,608 | 105,536 |
| Public plus ideal literal dictionary | 48 | 112,208 | 109,136 |
| Expiry | 48 | 121,401 | 120,682 |
| Pruned expiry | 48 | 127,431 | 125,447 |
| Expiry plus wake-ups | 48 | 129,696 | 128,521 |
| Sparse tags | 48 | 129,631 | 127,936 |
| Guarded columns, sorted rank lists | 48 | 132,193 | 130,639 |
| Ranked columns, originals only | 48 | 133,825 | 132,843 |
| Ranked columns plus new IDs | 48 | 136,199 | 134,702 |
| All original-agreement bits | 256 | 134,321 | 133,496 |

Wake-ups saved 8,295 more Shakespeare evaluations than bare expiry but only 65 more than ordinary sparse tags. Ranked columns with new IDs beat wake-ups on all 216 passages. They returned **3,444** changed Shakespeare predictions and **2,966** changed technical predictions directly, which is why the 48-byte table could exceed the original-only bitmap. It is still a partial program. It must fall back when the guard says so.

[Wake protocol](CASSETTE_EXPIRY_ALARM_PROTOCOL.md) | [Direct programs](CASSETTE_EXPIRY_COLUMN_PROTOCOL.md) | [Plans by passage](../data/results/coupled_cassette/expiry_20261215/plans.csv) | [Wake and sparse bytes](../data/results/coupled_cassette/expiry_20261215/alarm.csv) | [Column bytes](../data/results/coupled_cassette/expiry_20261215/columns.csv)

## R207 | Count the work before the first request

Each installed 64 by 32 program costs **2,048** model windows to build per passage, or 147,456 over 72 passages. An independent second pass adds as much again. The following comparison includes one build; the original annotations are already available. Otherwise add 2,304 original windows per source to the common setup. Initial model training, decoder work and storage are not measured by the window count. One edit can batch its missing windows, so 32 model windows do not mean 32 sequential calls.

For each site, repeatedly request substitutions relative to the same original, never compounded edits. One cold session per traffic pattern. `eight` samples eight recurring ranks, `uniform` samples all 64, and `sweep` cycles a permutation. These are controlled probes, not measured editor traffic. `delta` stores only complete previously evaluated rows, including a record for an unchanged row. The 48-byte version has 31 twelve-bit units plus a count. A miss can evict least-recent rows. No entry means pay, never assume unchanged.

| Final Shakespeare, 512 requests per site | Extra bytes | Single | Eight | Uniform | Sweep |
|---|---:|---:|---:|---:|---:|
| Recompute | 0 | 1,179,648 | 1,179,648 | 1,179,648 | 1,179,648 |
| Literal recent rows | 48 | 2,304 | 939,592 | 1,147,908 | 1,179,648 |
| Recent changes | 48 | 2,304 | 139,488 | 1,029,216 | 1,179,648 |
| Compiled expiry | 48 | 373,760 | 345,946 | 354,704 | 355,896 |
| Compiled wake-ups | 48 | 290,816 | 287,545 | 289,405 | 289,536 |
| Compiled ranked columns | 48 | 238,592 | 239,135 | 237,462 | 237,512 |
| Full on-demand memo | 1,800 | 2,304 | 18,432 | 147,424 | 147,456 |

At 64 uniform requests per site the small recent-change cache beat ranked columns 129,696 to 158,791. At 128 it lost 258,592 to 170,048. The latter is a sampled crossover, not a fitted break-even. Even at 512 uniform requests, the ranked program still made 35,246 online dispatches for 36,864 requests, while the full memo needed 4,607. Reducing paid positions can leave nearly every batch launch intact.

[Service protocol](CASSETTE_EXPIRY_SERVICE_PROTOCOL.md) | [Per-passage work](../data/results/coupled_cassette/expiry_20261215/traffic.csv) | [All horizons, charged builds and batches](../data/results/coupled_cassette/expiry_20261215/costs.csv)

## R208-R209 | Store a small complete answer table

Instead of one row per edit, consider one column per age. If all outputs match the original, store no payload. Otherwise store the modal output and group the remaining ranks by **which answer they actually need**. Encode each group as a subset of the ranks still available. The remaining ranks take the modal answer. No target is needed to read a fully installed table.

| Full 64 by 32 table, bytes per 72 sites | Calibration | Final Shakespeare | Technical |
|---|---:|---:|---:|
| Dense seven-bit IDs | 129,024 | 129,024 | 129,024 |
| DEFLATE, rank order | 17,432 | 17,181 | 18,031 |
| DEFLATE, age order | 16,229 | 16,120 | 16,685 |
| XOR with original, DEFLATE | 16,592 | 16,247 | 17,065 |
| Explicit exception tags | 29,762 | 29,978 | 31,830 |
| Indexed row deltas | 30,153 | 30,361 | 31,580 |
| Grouped answers | 10,565 | 10,293 | 11,220 |

Variable lengths include one four-byte end offset per passage. Original-dependent tables also require the original 32 IDs of annotations (2,304 bytes per source), unlike dense and plain DEFLATE. All live services here use a verified 63-ID template. Grouped payloads alone averaged 138.96 bytes on final Shakespeare, or **142.96 bytes** with the offset, compared to 1,792 dense. Fixed pitches using the respective largest grouped payloads would occupy 16,272, 15,120 and 15,840 bytes per source. These are logical packed bytes, not CSV hex, Python objects or working memory.

**Learn it on demand.** Use the prior 256-byte agreement bitmap budget for a fixed-size cache, not a prebuilt table. Reserve eight bytes for exact membership, and encode only visited ranks. At a new rank pay for 32 actual annotations together and insert them. On an overflow retain the prior state, not a guess. When a result row is entirely unchanged it still gets a membership bit. A matching original is not evidence about an unseen replacement.

For a full active column with $D$ distinct IDs and multiplicities $n_i$ among $N$ replacements, let $M=N!/\prod_i n_i!$. The product of the successive subset counts is $M$ regardless of which ID is left implicit. Rounding each of the $D-1$ indices up to a whole number of bits costs at most $\max(D-2,0)$ bits above the rounded total. Thus a sufficient per-column bound is

$$13D+\lceil\log_2 M\rceil+\max(D-2,0).$$

The header for the mode and each group costs 13 bits. Adding one observed rank cannot decrease $D$ or $M$: the multiplicative factor for $M$ is $(N+1)/(n_i+1)\ge1$. Once active, a column cannot become inactive by adding ranks. So the full-set bound covers **every subset and insertion order**, even when the mode changes. Sum the bounds, add 32 activity bits and 64 membership bits, and round up once. This audit uses the complete label table offline. Online admission does not read future labels.

| Source | Sites | Peak used, grouped | Any-order bound | Bound plus switch flag |
|---|---:|---:|---:|---:|
| Calibration | 72 | 234 | 237 | 238 |
| Final Shakespeare | 72 | 218 | 221 | 222 |
| Technical | 72 | 228 | 231 | 232 |

Every one of the 216 specific tables fits. We verified the full retained state after each insertion in a complete permutation per site and read back every row in reverse. An adversarial high-diversity test caused bypass as required. The theorem does **not** say all 63-ID passages fit, that edit answers transfer across passages, or that a real system needs only 256 bytes of RAM.

[Complete formats](CASSETTE_EXPIRY_COMPLETE_PROTOCOL.md) | [On-demand protocol](CASSETTE_EXPIRY_LAZY_PROTOCOL.md) | [Packed tables](../data/results/coupled_cassette/expiry_20261215/complete.csv) | [Size totals](../data/results/coupled_cassette/expiry_20261215/cartridge.csv) | [Per-passage bounds and states](../data/results/coupled_cassette/expiry_20261215/cache.csv)

## R210-R211 | Make overflow a change of representation

Try standard DEFLATE on the transpose of the seen rows. Restrict it to **active** ages and the number of full images exceeding 256 bytes fell from 39 to six. Spend one byte on a flag, initially zero. If the next insertion would exceed the remaining space, convert the enlarged table once to grouped form. Keep the very answer that triggered the switch. No second model call. The grouped bounds above leave room for the flag. `active_zip` can instead refuse insertion and pay on the next miss.

| Uniform, 512 requests per passage | Extra bytes | Shakespeare windows | Technical windows |
|---|---:|---:|---:|
| Eight packed rows | 256 | 1,032,928 | 1,034,752 |
| Recent changes | 256 | 399,168 | 420,352 |
| Age-order DEFLATE | 256 | 161,856 | 164,768 |
| Active ages, DEFLATE | 256 | 147,744 | 148,064 |
| Grouped on demand | 256 | 147,424 | 147,424 |
| Switch on overflow | 256 | 147,424 | 147,424 |
| Full packed memo | 1,800 | 147,424 | 147,424 |

Two passages per source switched on each high-diversity schedule; none needed to switch with one or eight ranks. No switch-cache bypasses. The slot is **85.8% smaller** than the packed full memo. Including the same 95 shared bytes gives 351 versus 1,895 bytes per site, an 81.5% reduction. Plain packed memo can also dispense with original annotations if never asked for the unchanged center. A reader may prefer to spend those extra bytes to avoid decoding. All-order fit refers to these registered templates, not to a distribution from which they might have come.

The template check is essential. Keep the same center replacement and change each of the other 62 IDs in turn. Blindly trusting the center row would have given **18,541 wrong predictions** in 7,565 of 13,392 doubly edited spans. Exact byte comparison rejected all 13,392 and paid for all 428,544 windows. This is deliberately conservative. Some windows no longer contain the second edit. A different model/version requires a new cache.

[Codec comparison](CASSETTE_EXPIRY_CODEC_PROTOCOL.md) | [Switch and scope protocol](CASSETTE_EXPIRY_SWITCH_PROTOCOL.md) | [Second-edit challenges](../data/results/coupled_cassette/expiry_20261215/flanks.csv)

## R212 | Measured CPU time

Actual synchronous CPU timings on this arm64 Mac, PyTorch 2.8.0, one thread. Each session starts cold. Each request supplies the full current 63-ID span, checks the unchanged flanks, then returns **32 first greedy IDs**. Each miss is one model batch of 32, never a batch across future requests. Include lookup, updates, answer collection and real model execution. Exclude common template and original annotation preparation, model load, request generation, validation of results and warm-up. Timed paths use only actual arrivals, not R203 answer labels. The archive verifies the result afterward.

Systematic sample: four fixed sites per evaluation source, eight sites total, 128 requests per site and traffic type, three rotated runs. Times below are microseconds per edit, using the median elapsed time per session across runs, then pooling sessions. The p95 is over individual requests; separate first and second halves use pooled per-request times. Do not interpret small differences within timing noise as robust speed rankings.

| Reader | Extra bytes | Eight us | Uniform us | Uniform p95 us | Sweep us | Second sweep us |
|---|---:|---:|---:|---:|---:|---:|
| Recompute | 0 | 4,086.98 | 4,104.51 | 4,386.86 | 4,085.65 | 4,115.65 |
| Eight packed rows | 256 | 261.04 | 3,586.01 | 4,333.39 | 4,111.00 | 4,121.56 |
| Grouped on demand | 256 | 337.16 | 2,078.27 | 4,699.97 | 2,407.23 | 349.77 |
| Active DEFLATE | 256 | 265.93 | 1,803.51 | 4,324.99 | 2,083.43 | 9.07 |
| Switch | 256 | 266.16 | 1,811.66 | 4,344.83 | 2,076.69 | 9.12 |
| Full packed memo | 1,800 | 260.33 | 1,767.86 | 4,260.56 | 2,044.99 | 4.53 |
| Full byte memo | 2,056 | 256.22 | 1,762.81 | 4,234.25 | 2,039.84 | 1.55 |

The switching reader used 14,176 model windows across 1,024 uniform requests per round, the same as either full memo, against 32,768 fresh. The systematic sample did not need to switch. Uniform sweep-to-sweep variation matters: for the switch reader the three aggregate uniform rounds ranged from 1,798.92 to 1,829.39 us per edit. A lower average does not remove the cold miss or its latency. With eight alternatives, eight literal rows already solve the retention problem.

**The selected four overflow sites tell a different story.** On two complete sweeps, the switching reader did 8,192 model windows versus 8,448 for active DEFLATE, but took **2,368.96 vs 2,151.74 us** per edit. Its second sweep cost 550.33 us/request versus 142.77, including DEFLATE's repeated misses. The Python grouped decoder expands all columns and ranks; paying for a few extra model calls was faster. Full packed memo took 2,065.81 us. No claim of an overall speed win. The selected cases are not part of the systematic means.

[Timing protocol](CASSETTE_EXPIRY_HOST_PROTOCOL.md) | [Summary](../data/results/coupled_cassette/expiry_host_20261215/summary.csv) | [Trials](../data/results/coupled_cassette/expiry_host_20261215/trials.csv) | [Raw actions and nanoseconds](../data/results/coupled_cassette/expiry_host_20261215/traces.csv)

## Decision and reproduction

Preserve **exact membership plus grouped exceptions** as a digital storage result. Avoid expiry as an authorization rule on new text. The experiment has not found a job that requires the material. It has made the required competitor smaller: a complete, exact, on-demand cache already fits in a 256-byte slot for each of these sites. There is no price for a hypothetical plate in this result. No new training, external data, acquisition, instruments or powered lab work.

Next ask whether **the affected positions, not a whole passage**, can authorize reuse. A second edit invalidates a cached suggestion only if its 32-ID input actually changed. Compare exact per-window overlap, including insertions and deletions, with a rolling exact-context cache on separate revision traces. First establish demand; do not treat the controlled request mix as observed editing.

From the repository root, use two nonexistent output directories. The [runner](../analysis/cassette_expiry_study.py) checks its predecessor chain and rejects overwrites. Inputs: frozen R111 CPU weights, original annotations, prior technical answers, registered code and protocols. NumPy schedule seed 20261219 plus actual block number. Timing verifies the separate deterministic inventory first.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m analysis.cassette_expiry_study --output /tmp/cwm-expiry-replay
.venv/bin/python -m analysis.cassette_expiry_study --host-from /tmp/cwm-expiry-replay --output /tmp/cwm-expiry-host
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

733 offline tests passed. Two deterministic runs matched byte for byte across 17 files: 37 input hashes, 16 output hashes, 25,587 records. Host archive: the same inputs, linked study hash, three hashed outputs and 1,204 records. Independently checked all masks against decompressed answers, subset bounds by factorial counts, all 1,440 service totals and 75,264 individual CPU measurements. Host durations will vary.

[Editing](../analysis/cassette_expiry.py) | [Transfer](../analysis/cassette_expiry_transfer.py) | [Alarms](../analysis/cassette_expiry_alarm.py) | [Guard compiler](../analysis/cassette_expiry_columns.py) | [Service](../analysis/cassette_expiry_service.py) | [Lossless tables](../analysis/cassette_expiry_complete.py) | [Live cache](../analysis/cassette_expiry_lazy.py) | [CPU](../analysis/cassette_expiry_host.py) | [Tests](../tests/test_cassette_expiry.py)