# R238-R245 | Can 97 responses replace 2,080?

2026-12-15, after [R225-R237](CASSETTE_LOGIT_RESULTS_20261215.md), local `35c0496`. [Diary](lab_diary_20261215_factor.md) | [Numerical inventory](../data/results/coupled_cassette/factor_20261215/inventory.json) | [Measured CPU inventory](../data/results/coupled_cassette/factor_host_20261215/inventory.json)

**Yes for the projection table, with one joint normalization per pair. No for the claim that this shrinks the original model.** The FP32 representation falls from 2,129,920 to 100,100 bytes, but the full model with those factors takes 334,856 bytes versus 310,020 without a table. A faster version stores one extra scalar per pair. A rare near tie makes the exact greedy answer sensitive even to how many windows the caller submits together.

On the 65,027 actual revision misses, including preparation and a full-model retry for close scores, the fast table took **3.451 s and 2,439,940 numerical bytes**, the fused factors **3.768 s and 418,440 bytes**, and direct last-query evaluation **5.170 s and 310,020 bytes**. The factors save 82.85% of the table implementation's bytes for 9.18% more time. Against the smaller direct implementation they save 27.13% of the time for 34.97% more bytes. These are alternatives at different budgets, not a win on both resources. No response deadline was selected to turn this into a win after the fact.

![First-stage and complete model sizes, coefficient precision, retries and ideal coherent timing](../data/results/coupled_cassette/factor_20261215/factor.png)

## R238 | The identity

The job is the first greedy ID of the [frozen R111 target](../analysis/cassette_draft_target.py) on a complete 32-character context. It has two pre-normalized causal layers, four heads, width 64 and 65 input symbols. No training, free old answers, continuation quality or production-model inference is claimed. Primary resource: persistent numerical bytes for the first projection, then complete model bytes. Compare exact IDs and elapsed time separately. [Protocol](CASSETTE_FACTOR_PROTOCOL.md) | [Implementation](../analysis/cassette_factor.py)

Let $C$ subtract the feature mean, $t$ and $p$ be the token and position vectors, $W$ stack the 192 query/key/value projection rows, and $b$ be the bias. Store the original residual coordinates and $U(x)=W(\gamma\odot Cx)$ for each of 65 tokens and 32 positions. Store $a=W\beta+b$ once. First attention receives

$$r=t+p,\qquad QKV=a+\frac{U(t)+U(p)}{\sqrt{\operatorname{var}(r)+\epsilon}},\qquad \epsilon=10^{-5}.$$

The two projected responses add. The normalization does not: $\operatorname{var}(t+p)=\operatorname{var}(t)+\operatorname{var}(p)+2(Ct)^T(Cp)/64$. Use population variance. Do not normalize the skip input. `joint` computes the denominator from that raw sum. `scalar` stores 2,080 inverse denominators; `fused` combines the same correction with one token embedding gather and `addcmul`. `separate` stores only 97 individual variances and loses the cross term.

Across all 2,080 pairs the raw residual was exact. Joint and scalar peak discrepancies versus the original projection table were 6.22e-15 in FP64 and 3.34e-6 in FP32, with FP32 RMS 2.56e-7 across all 256 fields. Every pair differed numerically somewhere. Omitting covariance raised the FP32 peak to 1.01035. The identity is algebraic, not bitwise. [Grid](../data/results/coupled_cassette/factor_20261215/grid.csv) | [Prices](../data/results/coupled_cassette/factor_20261215/prices.csv)

| Reader | Records | First bytes | Deployed bytes | Projection build MACs |
|---|---:|---:|---:|---:|
| original | 0 | 75,264 | 310,020 | 0 |
| packed32 | 2,080 | 2,129,920 | 2,364,676 | 25,559,040 |
| joint | 97 | 100,100 | 334,856 | 1,204,224 |
| scalar | 97 | 108,420 | 343,176 | 1,204,224 |
| separate | 97 | 100,488 | 335,244 | 1,204,224 |

97 **vector records**, not 97 parameters: $(97\times256+192+1)\times4$ bytes including affine offset and epsilon. Each record contains 64 raw and 192 projected coordinates. The 77,505 original FP32 parameters include 18,816 replaced embeddings, first normalization and input-projection weights and biases. Charge the remaining 234,756 bytes once. A test poisons the replaced parameters after compilation. The grid saves 95.30% of the lookup bytes and 85.84% of the table model bytes but is 8.01% larger than the original. Build counts include the affine projection, not setup overhead, normalization, attention or inference. Numerical arrays exclude code, generated indices, activations, allocator space and the harness reference. They are not measured RAM usage.

## R239-R241 | Precision and exceptions

[Service protocol](CASSETTE_FACTOR_SERVICE_PROTOCOL.md) | [Precision protocol](CASSETTE_FACTOR_PRECISION_PROTOCOL.md) | [Live protocol](CASSETTE_FACTOR_LIVE_PROTOCOL.md) | [Input and label hashes](../data/results/coupled_cassette/factor_20261215/jobs.csv) | [Per-job scores and failures](../data/results/coupled_cassette/factor_20261215/scores.csv)

R239 replays 214,272 changed windows at 216 controlled sites, 65,027 previous-version misses on 39 saved document updates and all 129,025 constant or two-run words. R225 literal IDs, the R215 version hashes and the R160 dense image agreed with canonical FP32. These are 408,324 decisions on 407,594 distinct inputs. They are not 408,324 fresh examples. `joint` and `scalar` matched every ID, as did both table layouts and the direct last-query control. `separate` missed 9,549 edits, 2,911 revision misses and 3,948 run words: **16,408 errors**.

R240 keeps the residual, offset and epsilon in FP32, then quantizes 97 x 192 projected coefficients. Signed codes use one FP32 scale per channel, nearest-even rounding and actual little-endian packed bytes. Half uses no scales. The primary width was 21 bits because it fits below the original weights by four bytes. Expanded readers all occupy **334,856** numerical bytes in use. The coefficient statistics in the [image ledger](../data/results/coupled_cassette/factor_20261215/precision.csv) exclude the unchanged residual, unlike the grid RMS.

| Reader | Stored first bytes | Whole packed bytes | Edit errors | Revision errors | Run errors |
|---|---:|---:|---:|---:|---:|
| int8 | 44,996 | 279,752 | 673 | 305 | 525 |
| int12 | 54,308 | 289,064 | 34 | 18 | 47 |
| int16 | 63,620 | 298,376 | 1 | 0 | 5 |
| int18 | 68,276 | 303,032 | 0 | 0 | 2 |
| int19 | 70,604 | 305,360 | 0 | 0 | 1 |
| int20 | 72,932 | 307,688 | 0 | 0 | 0 |
| int21 | 75,260 | 310,016 | 0 | 0 | 0 |
| int22 | 77,588 | 312,344 | 0 | 0 | 0 |
| int24 | 82,244 | 317,000 | 0 | 0 | 0 |
| half | 62,852 | 297,608 | 19 | 9 | 13 |

Twenty was the lowest **tested** passing width on those tasks. It saves 2,332 bytes versus the original only in packed form. R241 reads the requested packed 16- or 20-bit rows directly, also testing integer addition in a wide accumulator before the common scale. The two orders differ numerically but made the same greedy mistakes. The 16-bit reader made six distinct errors. Store those exact 32-byte keys, six answer bytes and a four-byte count: **202 bytes**, 298,578 total. Charge all 408,324 target and candidate evaluations for compilation. Full-key lookup repaired all six. [Fixed image](../data/results/coupled_cassette/factor_20261215/exceptions.bin) | [Hit ledger](../data/results/coupled_cassette/factor_20261215/dictionary.csv)

Remove all R239 keys and subsequent repeats before the challenge. Keep 111,470 middle-tenth and 111,471 final-tenth continuous Shakespeare contexts, then 131,072 uniform random words (seed 20261227). These 354,013 inputs are disjoint by full key; the text was already known to earlier work. Across both populations there are **762,337 decisions, 761,607 unique inputs**. The dictionary had no hits on the challenge and missed one final-text and two random decisions. Both live 20-bit readers and the expanded primary int21 each missed one middle-text decision. The FP32 joint, scalar and fused paths passed the scheduled batches, but all their output vectors differed numerically from canonical FP32. Omitting covariance missed another 20,117. No extrapolation of the other packed widths beyond R239.

## R242 | A one-window counterexample

[Protocol](CASSETTE_FACTOR_TIE_PROTOCOL.md) | [Disputed inputs](../data/results/coupled_cassette/factor_20261215/failures.csv) | [Batch replays](../data/results/coupled_cassette/factor_20261215/shapes.csv) | [Original text batches](../data/results/coupled_cassette/factor_20261215/natural.csv)

Ten keys accounted for all R242 discrepancies. At middle-tenth offset 60,933 (SHA-256 prefix `5ecadd6a`) canonical FP32 chose ID **43** by 4.76837e-7 in its original batch and in all five repeated-input shapes. The same frozen weights promoted to FP64 chose **63** by 7.14715e-7. Higher precision does not redefine the target. Even `last32`, which retains the original first layer, failed on the scheduled input. Quantized projections cannot be the only explanation.

| Reader | 1 | 2 | 32 | 113 | 256 |
|---|---:|---:|---:|---:|---:|
| original | 43 | 43 | 43 | 43 | 43 |
| last32 | 63 | 43 | 63 | 63 | 63 |
| packed32 | 63 | 63 | 63 | 63 | 63 |
| joint | 63 | 63 | 43 | 43 | 43 |
| scalar | 63 | 63 | 43 | 43 | 43 |
| live20 | 63 | 63 | 63 | 63 | 63 |

The later fused reader also returned 63, 63, 43, 43, 43 on this post-score probe. All five R244 retry paths returned 43 throughout. The extra repeated batches are diagnostic and are not added to the decision counts. No claim of correctness independent of shape for the bare factors.

## R243 | What the waves would need to do

[Protocol](CASSETTE_FACTOR_WAVE_PROTOCOL.md) | [Four corners](../data/results/coupled_cassette/factor_20261215/corners.csv) | [Sampled detector](../data/results/coupled_cassette/factor_20261215/wave.csv) | [Solver](../analysis/cassette_factor_wave.py)

A fixed linear readout of independently selected token and position responses can only produce $A_i+B_j+c$. For any scalar field the alternating sum over a rectangle must vanish. On normalized projection channel 101, tokens 4 and 15, positions 3 and 25, the four values are 4.36150, -6.17502, 2.17372 and -5.25137. The alternating sum is 3.111436. By the triangle inequality every purely additive implementation must err by at least **0.777859** somewhere. This bounds projection error, not winner flips. Raw residual and numerator mixed differences were zero and 1.78e-15. The best least-squares additive grid had normalized RMS 0.07726 and peak 1.20338. Its FP32 reader kept the raw skip intact and missed 21,817 R239 winners. This argument does not exclude joint addressing, nonlinear detection or other representations.

The useful operation is the cross term. Put the 64 centered coordinates of each input on the **same** 72 through 135 kHz cosine tones, signed amplitudes scaled by $\sqrt{2/64}$. For a steady 1 ms integer-cycle window, coherent mean-square detection of their sum equals $\operatorname{var}(t+p)$. It includes the covariance through a quadratic detector, not linear superposition alone. Delaying one contribution by $\tau$ multiplies each same-frequency cross term by $\cos(2\pi f_k\tau)$. The 512-sample detector matched the analytic expression within 2.23e-14 across all pairs and delays. Simulation uses FP64 detector values with a once-rounded inverse, otherwise the FP32 numerical path. Only the correction is perturbed.

| Relative delay (ns) | Peak variance error | Peak FP64 projection error | Wrong IDs / 408,324 |
|---:|---:|---:|---:|
| 0 | 1.55e-14 | 2.31e-14 | 0 |
| 1 | 1.49e-7 | 1.95e-7 | 0 |
| 10 | 1.49e-5 | 1.95e-5 | 0 |
| 100 | 1.49e-3 | 1.95e-3 | 38 |
| 1,000 | 1.43e-1 | 1.76e-1 | 4,237 |

This is ideal signal arithmetic, **not a measured glass response**, clock tolerance or energy advantage. A single serial detector observing every pair anew would spend at least 32 ms per context on observation alone. Even precomputing all 2,080 corrections once that way takes 2.08 s serial, versus about 1.6 ms to prepare the complete digital scalar reader here. Parallel detectors or a different waveform change the premise and cost. Digital indices already exist. Two selectors, signed encoding, timing, overlap, response, detection, conversion, reciprocal square root, 192 signed projected outputs, raw residual and downstream computation still need a price. The alternative is an 8,320-byte digital scalar table or variance of the existing sum. No instrument power, acquisition, fabrication or hardware recommendation.

## R244 | A rule instead of a list

[Protocol](CASSETTE_FACTOR_RETRY_PROTOCOL.md) | [Decisions](../data/results/coupled_cassette/factor_20261215/retries.csv) | [Resident prices](../data/results/coupled_cassette/factor_20261215/retry_prices.csv)

Inspect the candidate's own top-two gap. If it is at most $2^{-13}$ for FP32, $2^{-8}$ for live16 or $2^{-11}$ for live20, rerun just those inputs through the original FP32 model. The thresholds were set after observing prior errors. This is an empirical repair, **not** a certified bound. Unlike dictionary membership, a close gap can identify a previously unseen unstable result. All five rules repaired their mistakes without breaking a correct ID on this replay.

| Reader | Wrong before | Retries | Wrong after | Resident bytes | Shared-embedding floor |
|---|---:|---:|---:|---:|---:|
| last32 | 1 | 57 | 0 | 310,020 | 310,020 |
| packed32 | 1 | 57 | 0 | 2,439,940 | 2,439,940 |
| fused | 0 | 57 | 0 | 418,440 | 393,608 |
| live16 | 9 | 2,419 | 0 | 373,640 | 348,808 |
| live20 | 1 | 269 | 0 | 382,952 | 358,120 |

The original model stays ready. `last32` already has it. The other implementations retain its weights in addition to their compiled first-stage arrays. Aliasing the 24,832 identical raw embedding bytes where possible is a hypothetical lower bound, not the timed implementation. Neither compact code width undercuts the original with a paid ready fallback.

## R245 | Measured CPU

[Protocol](CASSETTE_FACTOR_HOST_PROTOCOL.md) | [Setup](../data/results/coupled_cassette/factor_host_20261215/setup.csv) | [All trials](../data/results/coupled_cassette/factor_host_20261215/trials.csv) | [Summary and ranges](../data/results/coupled_cassette/factor_host_20261215/summary.csv)

One arm64 Mac, Torch CPU 2.8.0, one thread, warm libraries, three rotated rounds. Input and answer hashes matched. Eight sites give 496 independent edit requests (7,936 windows); 39 document updates include one empty request. Sum median elapsed per site or update plus median setup once. Include ID validation, data preparation from loaded weights, quantization or decoding where used, remaining model, selection, retries and output assembly. Exclude loading the common model, common old-version lookup, creation of the reference and disk I/O. No batching across independent requests. P95 is over individual whole requests across all rounds. No errors on any timed request; the timing subset alone misses the counterexample above.

| Plan | Setup ms | Edits ms | Edit p95 ms | Revisions ms | Update p95 ms |
|---|---:|---:|---:|---:|---:|
| original | 0.009 | 1078.639 | 3.854 | 9281.343 | 777.399 |
| last32 | 0.006 | 633.940 | 2.213 | 5152.091 | 426.185 |
| table32 | 0.467 | 476.079 | 1.654 | 3585.657 | 291.315 |
| packed32 | 0.775 | 442.467 | 1.545 | 3412.230 | 298.113 |
| joint | 0.183 | 664.138 | 2.391 | 5626.110 | 460.623 |
| scalar | 1.627 | 480.205 | 1.674 | 4031.974 | 330.895 |
| fused | 1.582 | 465.566 | 1.626 | 3738.023 | 324.612 |
| int21 | 3.181 | 667.192 | 2.387 | 5599.757 | 475.920 |
| live20 | 1.985 | 970.159 | 3.485 | 8601.198 | 758.986 |
| retry_last32 | 0.009 | 647.151 | 2.224 | 5170.369 | 449.148 |
| retry_packed32 | 0.705 | 457.376 | 1.565 | 3451.090 | 304.689 |
| retry_fused | 1.630 | 469.344 | 1.641 | 3767.823 | 308.157 |
| retry_live16 | 1.653 | 688.661 | 2.435 | 5840.465 | 495.599 |
| retry_live20 | 1.901 | 978.015 | 3.498 | 8610.293 | 733.780 |

With setup excluded, `retry_packed32` and `retry_fused` sum to 3.450 and 3.766 s on revisions. Their whole-round totals span 3.460-3.495 and 3.776-3.827 s. A sum of job medians need not equal any one round. Edit ranges overlap (445.6-466.5 vs 460.7-479.7 ms). Do not claim a stable small edit advantage. Both readers retried 11 revision windows and no timed edits. Using 97 records without the scalar cache was slower here than computing the first layer directly. Packed storage did not mean faster execution. Measurements say nothing about hardware energy.

**Next test:** `last32` changed a winner despite retaining the canonical first layer. Can a flagged input reuse the candidate's first-layer hidden rows and restore only the original second layer and head? Start with all ten disputed keys and all five shapes. Count retained activations (8,192 FP32 bytes per window for 32 x 64 values), missed repairs and any remaining full-model fallback. This could remove the need for two first-layer representations; it has not been demonstrated.

## Reproduction

From the repository root with the local history through `b23dcff1ce065bb7ba873d2d5438a0c77448697a` and frozen data present. No checkout, network, new training or device access. Python 3.9.6, NumPy 2.0.2, SciPy 1.13.1, matplotlib 3.9.4. Use new output names each time. Run timing alone. [Runner](../analysis/cassette_factor_study.py) | [Tests](../tests/test_cassette_factor.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
.venv/bin/python -m analysis.cassette_factor_study --output /tmp/cwm-factor-study
.venv/bin/python -m analysis.cassette_factor_study --host-from /tmp/cwm-factor-study --output /tmp/cwm-factor-host
```

Supplemental check for the fused reader and guarded plans on the fixed R242 near tie, using the same environment and `torch.inference_mode()`:

```python
import torch
from analysis.cassette_factor_host import build, request
from analysis.cassette_factor_retry import LIMITS
from analysis.cassette_factor_tie import SHAPES, natural_inputs
from analysis.cassette_logit import frozen_model

with torch.inference_mode():
    model = frozen_model()
    word = torch.from_numpy(natural_inputs()['compilation'][60933].copy())
    for plan in ('fused', *('retry_' + name for name in LIMITS)):
        reader = build(model, plan)
        print(plan, [int(request(reader, word.repeat(size, 1), plan.startswith('retry_'))[0][0])
                     for size in SHAPES])
```

809 offline tests passed. Two deterministic builds were identical across all 26 files. Inventory: 80 inputs, 25 outputs, 12,482 CSV rows; linked timing archive: 80 inputs, 3 outputs, 2,044 rows. Independent checks covered packed payloads, key exclusions, four corners, corrections, retry bills, and all 28 timing summaries. CPU times are observations, not expected to reproduce byte for byte.