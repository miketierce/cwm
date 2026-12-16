# R246-R252 | What must be stored for a rare retry?

2026-12-15, after [R238-R245](CASSETTE_FACTOR_RESULTS_20261215.md), local `55d1ef6`. [Lab diary](lab_diary_20261215_restore.md) | [Numerical inventory](../data/results/coupled_cassette/restore_20261215/inventory.json) | [CPU inventory](../data/results/coupled_cassette/restore_host_20261215/inventory.json)

**For this first-ID service, use the direct reader with fast first attention and a full-model retry on near ties.** It used 310,020 numerical bytes and took 3.647 s on the 65,027 revision misses. That is 29.74% less time than the previous no-table shortcut at the same size. The fastest point estimate, 3.452 s, needed a 2,364,676-byte table model and had an overlapping timing range. The measured advantage previously attributed to 97 responses over direct evaluation did not survive giving direct computation the same attention shortcut.

The useful exception is **a difference in how an operation was evaluated**. Retrying only the second layer works when the first layer was canonical. On the compiled readers it could make a correct answer wrong. Two alternatives worked here: compile the first projection in the original arithmetic order, or reconstruct the original operator when needed. The existing 97 FP32 responses plus **10,803 extra bytes** recovered the exact missing first-stage parameters. That is a storage result for an existing response bank, not a smaller or faster model than direct evaluation.

![Wrong first IDs by repair, address coverage, operator correction bytes and conditional loading costs](../data/results/coupled_cassette/restore_20261215/restore.png)

## R246 | The proposed repair fails on the compiled readers

[Protocol](CASSETTE_RESTORE_PROTOCOL.md) | [Implementation](../analysis/cassette_restore.py) | [All 250 probes](../data/results/coupled_cassette/restore_20261215/shapes.csv)

Use the frozen R111 two-layer character transformer, 32 input IDs, 65 output scores, first greedy ID with first-index tie break. No new training, change of target or target-dependent list at inference. Primary resource: persistent numerical bytes for a ready reader including fallback. Measure elapsed CPU separately. The R244 candidate top-two gap limits are unchanged: at most $2^{-13}$ for FP32, $2^{-8}$ for live16 and $2^{-11}$ for live20. The thresholds are empirical, not certified bounds.

Recover the ten R242 disputed inputs by exact hash and repeat each at batch sizes 1, 2, 32, 113 and 256. Each cell below counts **key/shape cases** out of 50 per reader; 256 copies are one case. The fast split matched its earlier implementation. The retained state is the complete first-layer output. The retry runs the original full masked second layer and head on the flagged rows, with no first-layer work.

| Reader | Flagged | Fast errors | Tail errors | Full restart errors |
|---|---:|---:|---:|---:|
| last32 | 45 | 4 | 0 | 0 |
| packed32 | 45 | 5 | 5 | 0 |
| fused | 45 | 2 | 5 | 0 |
| live16 | 50 | 45 | 45 | 0 |
| live20 | 45 | 5 | 5 | 0 |

At Shakespeare middle offset 60,933, hash prefix `5ecadd6a`, original FP32 returned ID 43 over 63 by 4.76837e-7. `last32` uses that original first layer and its full-tail retry always returned 43. The fused 97-record reader returned 63, 63, 43, 43, 43 before repair. Its full-tail retry returned **63 in all five cases**, with a deficit of 9.53674e-7 against the registered target. Three correct results became wrong. The original answer is not defined by a higher-precision approximation or by a majority vote.

Keeping 32 x 64 FP32 first-hidden entries means 8,192 bytes/window live through selection, up to 2,097,152 bytes in a batch, plus a gathered retry copy. This is an extended lifetime, not necessarily an extra allocation of the original hidden tensor. `last32` already owns all 310,020 model bytes, so this successful tail repair removes **zero** persistent bytes there.

## R247-R248 | Compile the operation in the right order

[Attention protocol](CASSETTE_RESTORE_ATTENTION_PROTOCOL.md) | [Order protocol](CASSETTE_RESTORE_ORDER_PROTOCOL.md) | [Projection intervention](../data/results/coupled_cassette/restore_20261215/bias.csv) | [Attention cases](../data/results/coupled_cassette/restore_20261215/attention.csv) | [Batch stress](../data/results/coupled_cassette/restore_20261215/stress.csv)

CPU operator tracing on the counterexample found three relevant differences. The original native layer used an unbiased matrix product **then** bias, scaled the query by 1/4, and used batched matrix products and native masked softmax. The old table included bias in the linear call. The fast first layer used CPU flash attention. These are algebraically compatible, not generally equivalent in FP32.

With normalized inputs, orientation and strides held fixed, changing only the bias order changed **250,317 of 399,360** projected FP32 values across all 2,080 pairs, maximum 2.14577e-6. The old and new tables each matched their corresponding direct operation. Replaying native attention with the old table still failed five shapes. Fresh products in original order with ordinary masked-fill softmax also failed five. Even the fitted-factor result with ordinary softmax that passed the probes was an exact tie on the critical key.

[Ordered compilation](../analysis/cassette_restore_order.py) stores the original 64 skip coordinates and 192 ordered Q/K/V values per record in the same 2,129,920 bytes as the old packed table. Its **unconditional** original-style attention and full tail reproduced all tested hidden and score values. One random batch at each height 1 through 256 gave 32,896 windows, all 2,080 addresses and zero FP32 bit mismatches in products, hidden rows or logits, including signed zero. It also passed the ten disputed keys at every tested shape. This uses the nonpublic CPU operator `aten._masked_softmax` on Torch 2.8.0. Do not assume other backends, implementations or versions have the same contract.

## R249 | From probes to service

[Protocol](CASSETTE_RESTORE_SERVICE_PROTOCOL.md) | [Jobs](../data/results/coupled_cassette/restore_20261215/jobs.csv) | [Decisions](../data/results/coupled_cassette/restore_20261215/service.csv) | [Witnesses](../data/results/coupled_cassette/restore_20261215/witnesses.csv) | [Reader prices](../data/results/coupled_cassette/restore_20261215/prices.csv)

All 375 R245 jobs matched by input and answer hashes: 214,272 changed windows, 65,027 revision misses, 129,025 exhaustive two-run words and 354,013 challenge inputs. Add the first 131,072 distinct training-text windows not previously present, through original offset 131,117. That text influenced the frozen weights; this is a disjoint input test, not blind model validation. There were **893,409 decisions on 892,679 distinct inputs**. Exclude `suite=shapes` (4,040 replicated rows) throughout. Repeated identical shape witnesses carry `copies`; the service records count actual rows.

The unconditional ordered replay matched the original bit patterns across 1,829,701,632 first-hidden FP32 fields and 58,071,585 final score fields. **Selective** replay instead uses the fast output except on flagged windows. Each alternative starts from the same raw prediction: `tail` reuses hidden rows; `native` regathers this reader's projections and runs original-style attention and full tail; `restart` uses the original model from tokens. The no-table controls use fresh canonical-order products for `native`. No path silently calls the next one.

| Reader | Flagged windows | Fast errors | Tail errors | Native errors | Restart errors |
|---|---:|---:|---:|---:|---:|
| last32 | 68 | 1 | 0 | 0 | 0 |
| packed32 | 68 | 1 | 1 | 1 | 0 |
| fused | 68 | 0 | 1 | 1 | 0 |
| live16 | 2,793 | 10 | 10 | 10 | 0 |
| live20 | 320 | 1 | 1 | 1 | 0 |
| ordered | 68 | 1 | 1 | 0 | 0 |
| direct | 68 | 1 | 1 | 0 | 0 |

No wrong raw decision escaped the gate here. The new live16 failure (`7f17ae0e`, training job 12,288, row 3,670) returned 56 instead of 39. Repeating the arithmetic on quantized features did not repair it. `ordered` needed native arithmetic on 68 windows (0.00761%), without keeping the original input weights. In normal service at most one ordered window per batch was flagged. Regathering it returns 32,768 bytes of skip and Q/K/V fields; a hidden retry copies 8,192 bytes instead. The live16 peak was 15 windows, live20 two. Neither count includes attention, decoder or allocator workspace. The selective path matched all tested IDs; it does not promise bitwise scores or future decisions.

## R250 | Store the missing information, not the exceptional addresses

[Protocol](CASSETTE_RESTORE_RESIDUE_PROTOCOL.md) | [Coverage](../data/results/coupled_cassette/restore_20261215/coverage.csv) | [Implementation](../analysis/cassette_restore_residue.py) | [Inverse estimates](../data/results/coupled_cassette/restore_20261215/estimate.csv) | [Images](../data/results/coupled_cassette/restore_20261215/images.csv)

The ordered and fused readers flagged the same 68 windows. They touched **1,109** of 2,080 token-position pairs. Cumulative coverage after edits, revisions, runs, challenge and training was 259, 409, 754, 1,012 and 1,109. Not one subsequent retry could be completely supplied by pairs encountered in earlier suites. A small number of events need not imply a small address set.

Instead, the 97 raw embeddings and their 192 projected responses are observations of the first projection matrix. Write $X$ for centered embeddings times normalization gain $\gamma$, and $Y$ for the stored responses. In exact arithmetic $X$ annihilates the direction $v\propto1/\gamma$ (elementwise reciprocal, normalized). The smallest observed singular value was 3.78e-7 versus 2.345 for the next one. Store the 192 FP32 entries of $Wv$ once. The augmented system has singular values between 1.000 and 15.035. Estimate the matrix in FP64:

$$\widehat W^T=\begin{bmatrix}X\\v^T\end{bmatrix}^{+}\begin{bmatrix}Y\\(Wv)^T\end{bmatrix}.$$

With the FP32 bank only 1,897 of 12,288 weights matched exactly before correction. Never infer with this estimate alone. Cast to FP32, map sign and magnitude to ordered integer keys, and encode the signed modular differences using zigzag, byte planes and DEFLATE. At each nonempty retry batch reconstruct from the bank, restore the original bits, verify SHA-256 and recompute the flagged rows. Fail closed on a mismatch. A different numerical solver or platform may require recompilation. No labels are needed to compile the correction.

| Bank | Direct compressed bytes | XOR bytes | Signed correction bytes | Complete signed reader | Reload batches | Final errors |
|---|---:|---:|---:|---:|---:|---:|
| fused | 44,201 | 11,783 | 10,803 | 353,979 | 68 | 0 |
| live16 | 44,201 | 24,194 | 23,221 | 321,597 | 1,730 | 0 |
| live20 | 44,201 | 17,477 | 16,039 | 323,727 | 295 | 0 |

Sharing the 24,832 raw embedding bytes leaves 50,432 original operator bytes before compression. All compressed charges include 40 bytes for header and digest and 1,280 bytes for normalization and bias. Predictive methods also include 768 anchor bytes. The [FP32 correction](../data/results/coupled_cassette/restore_20261215/fused_delta.bin) saves **75.56% of the directly compressed fallback**. The entire fused implementation shrinks 15.41% versus R244's 418,440 bytes, but remains 14.18% larger than the direct model. The recovered operator occupies 50,432 temporary bytes, plus nontrivial solve and decode workspace: the augmented FP64 design and response alone are 50,176 and 150,528 bytes, respectively, and the FP64 solution is 98,304 bytes. These are sizes of individual arrays, not peak RSS.

All nine images recovered the exact weights and all projection records. Every selected score matched a full restart bit for bit; 165 further checks covered all eleven disputed keys, three banks and five batch sizes. Tests also disabled the original parameters after compilation. [Per-job reloads](../data/results/coupled_cassette/restore_20261215/reloads.csv) | [Repeated checks](../data/results/coupled_cassette/restore_20261215/recovered.csv)

## R251 | If the bank itself were physical

[Protocol](CASSETTE_RESTORE_SIDEBAND_PROTOCOL.md) | [Loader](../analysis/cassette_restore_sideband.py) | [Bytes](../data/results/coupled_cassette/restore_20261215/sideband.csv) | [Error probes](../data/results/coupled_cassette/restore_20261215/errors.csv)

This is **conditional model loading**, not inference on a plate. Suppose 18,624 signed, column-normalized response values are already readable with arbitrary absolute errors bounded by $2^{-p}$. A point correction depends on exactly the same predictor; every nonclean in-bound probe changed at least one estimated FP32 key. Instead retain the low bits of the **true** weight keys. Propagate the coordinate error box through the absolute row sums of the inverse, including the column scale. Include the discrepancy to the true weight, outward endpoints and a numerical reserve. If the estimated key stays strictly within half the residue period, the nearest compatible key is unique. Otherwise widen the field or use a 32-bit literal. The primary format shares one five-bit width code per eight weights. A digest checks the restored first stage before use.

| Error exponent | Response side bytes | Literal weights | Direct symbol side bytes | All digital bytes |
|---:|---:|---:|---:|---:|
| 8 | 47,748 | 6,616 | 25,577 | 44,201 |
| 12 | 37,202 | 496 | 16,265 | 44,201 |
| 16 | 30,623 | 48 | 6,953 | 44,201 |
| 20 | 24,456 | 8 | 1,320 | 44,201 |
| 24 | 18,501 | 0 | 1,320 | 44,201 |

Each exponent passed 132/132 in-bound probes, including both signed extrema of each inverse row simultaneously across channels. All 128 doubled-error corners per exponent were refused. This is not a formal machine-error proof or a measured read tolerance. At the primary $p=12$ the [response side image](../data/results/coupled_cassette/restore_20261215/side12.bin) saves 6,999 digital bytes relative to direct compression if the bank is fixed and already available. But if the same coordinates are freely writable, $2^p$ evenly spaced levels in [-1,1] have spacing strictly greater than twice the bound. They hold 27,936 bytes directly here. Adding the identical 259,588 raw and common bytes gives 296,790 digital bytes with response correction, 275,853 with direct symbols and 303,789 without the medium. These are load images; the original model is reconstructed in memory.

**No physical advantage established.** The assumptions require access to all coordinates, stable scaling, addressing, signed acquisition, conversion and computation. No evidence of this channel in the historical glass, no measured energy or loading speed and no powered lab activity. A fixed pre-existing response and an equally capable programmable store are not interchangeable assumptions.

## R252 | Measured CPU comparison

[Protocol](CASSETTE_RESTORE_HOST_PROTOCOL.md) | [Timed code](../analysis/cassette_restore_host.py) | [Installed bytes](../data/results/coupled_cassette/restore_20261215/plans.csv) | [Setup](../data/results/coupled_cassette/restore_host_20261215/setup.csv) | [Trials](../data/results/coupled_cassette/restore_host_20261215/trials.csv) | [Summary](../data/results/coupled_cassette/restore_host_20261215/summary.csv)

Arm64 Mac CPU, one Torch thread, three rotated rounds after warm-up. The 496 independent edit requests cover 7,936 changed windows at eight sites. The 39 saved document updates include one empty update and all 65,027 previous-version misses. Sum median elapsed per site or update plus median setup once. Request p95 uses individual durations across all rounds. Include validation, preparation from loaded weights, quantization/compression where applicable, all actual retries and output assembly. Exclude common invalidation, model load, reference preparation, disk I/O, code and allocator space. No request batching across edit or update boundaries. All timed answers matched.

| Plan | Installed bytes | Setup ms | Edits ms | Revisions ms | Update p95 ms | Retry batches on revisions |
|---|---:|---:|---:|---:|---:|---:|
| original | 310,020 | 0.022 | 1084.194 | 9328.259 | 778.313 | 0 |
| last32_restart | 310,020 | 0.008 | 638.738 | 5189.904 | 424.030 | 11 |
| last32_tail | 310,020 | 0.008 | 643.694 | 5180.342 | 425.336 | 11 |
| direct_restart | 310,020 | 0.013 | 480.468 | 3646.590 | 298.617 | 11 |
| packed32_restart | 2,439,940 | 0.747 | 453.572 | 3482.814 | 296.129 | 11 |
| ordered_native | 2,364,676 | 1.124 | 455.661 | 3452.136 | 307.446 | 11 |
| ordered_all | 2,364,676 | 1.006 | 1105.431 | 9458.430 | 844.139 | 0 |
| fused_restart | 418,440 | 1.761 | 483.748 | 3810.107 | 336.362 | 11 |
| fused_shared | 393,608 | 1.640 | 479.588 | 3793.437 | 331.132 | 11 |
| fused_deflate | 387,377 | 3.941 | 480.763 | 3795.766 | 318.766 | 11 |
| fused_delta | 353,979 | 4.480 | 481.849 | 3807.930 | 336.647 | 11 |
| live16_deflate | 342,577 | 3.719 | 699.990 | 5937.010 | 521.788 | 155 |
| live16_delta | 321,597 | 4.189 | 702.220 | 6132.060 | 511.841 | 155 |
| live20_deflate | 351,889 | 3.862 | 994.267 | 8778.194 | 775.848 | 30 |
| live20_delta | 323,727 | 10.880 | 997.875 | 8775.220 | 724.253 | 30 |

`direct_restart` calculates the projections normally with bias, applies flash attention in the first layer and computes only the final query downstream. It keeps the same original weights for a full restart. `ordered_native` uses the ordered table on the fast route and regathers only flagged rows for original-order attention and the complete tail. `ordered_all` computes that complete path every time. Bitwise replay on every row cost 9.458 s, versus 9.328 s for the original. The cheaper selective routes are an **ID contract tested here**, not the same computation for every score.

Excluding setup, revision sums were 3.647 s direct, 3.451 s ordered selective and 3.803 s fused with correction. Whole-round spans were 3.638-3.850, 3.474-3.697 and 3.812-4.066 s. A sum of per-job medians can be outside the whole-round range. The ordered table removed 75,264 bytes versus the older table with a backup, but a 5.33% point advantage over direct is not a robust speed claim at 7.63 times the storage. The fused correction also did not beat direct on either point estimate. The 239 live16 revision retries required 155 decodes; live20 required 30 for 32 selected windows. No energy inference from CPU time.

**Next test:** can a single direct weight image serve two precisions? Put the immediately usable high bits of the original projection in the fast path and decode only the remaining bits on difficult inputs. Compare against the 310,020-byte direct reader and the 303,789-byte directly compressed load image, charging both storage and decoding. First test the eleven known disputed keys, then disjoint inputs. Do not treat a small number of retries as a guarantee of few required bytes.

## Reproduction

[Runner](../analysis/cassette_restore_study.py) | [Tests](../tests/test_cassette_restore.py). Use a fresh path per output from the repository root. Requires the frozen R245 and earlier inputs and local Git history through `b23dcff1ce065bb7ba873d2d5438a0c77448697a`. No checkout, network, new weights or hardware. Python 3.9.6, Torch CPU 2.8.0, NumPy 2.0.2, SciPy 1.13.1, matplotlib 3.9.4 and zlib 1.2.12. Seeds: 20261219 plus block, 20261227 challenge, 20261228 batch stress, 20261229 signal stress. Run timing by itself.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
.venv/bin/python -m analysis.cassette_restore_study --output /tmp/cwm-restore-study
.venv/bin/python -m analysis.cassette_restore_study --host-from /tmp/cwm-restore-study --output /tmp/cwm-restore-host
```

828 offline tests passed. All 33 deterministic files reproduced byte for byte, 99 input hashes, 32 output hashes and 7,605 rows. Separate linked timing archive: 99 inputs, 3 outputs, 2,190 rows. Independent checks covered all fourteen binary images, interval endpoints, full-key exclusion, grouped diagnostic counts, all 2,115 timing trials and 30 summaries. Timings are measurements, not reproducibility targets.