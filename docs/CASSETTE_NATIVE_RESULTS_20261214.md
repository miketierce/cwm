# R155-R158 | What if the signal is already a waveform?

**Read the old motion earlier. Do not build this decoder.** In the reduced model, a 0.5-1.5 ms comparison preserved enough information to recognize every one of 6,296 repeated tones without a full electrical decode. Even a change left time to recover the symbol and call the model. But a one-bit electrical counter decoded every input more cheaply and sooner. The gate saved **no additional model calls**.

At the same accuracy, 4.568 ms deadline and adjacent answer register, the counter cost a modeled **1,009.07 nJ per correct on-time suggestion** versus **1,018.06 nJ** with the gate. The gap favored the counter in all 72 blocks. With the full context cache the same comparison was 994.95 vs 1,003.94 nJ. All prices and times are assumptions, not instrument or CPU measurements. The transformer outputs are real evaluations of the frozen model on known text.

[Previous result](CASSETTE_LIFETIMES_RESULTS_20261214.md) | [Source protocol](CASSETTE_NATIVE_PROTOCOL.md) | [Timing and service](CASSETTE_NATIVE_SERVICE_PROTOCOL.md) | [Fixed ledger](CASSETTE_NATIVE_LEDGER_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/native_20261214/inventory.json)

![Timing of paid model calls, maximum decoder savings versus gate costs, and sensitivity to the 8-bit converter price](../data/results/coupled_cassette/native_20261214/native.png)

Left: a repeated **input** can still require a fresh model call. Blue is acquisition; the late reader buffers samples before the test and decodes on a miss afterwards. Microsecond control intervals are included but not visible at this scale. Middle: savings and incremental cost per arriving frame, including the 72 cold starts. Right: changing only the price of an 8-bit conversion cannot penalize the one-bit alternatives.

## R155 | What the terminal supplies

Assume the same pre-existing, band-isolated electrical input on every path: one sinusoid at 72-136 kHz in integer kHz steps, arbitrary phase, amplitude 0.882-1.122, 4 ms on every 4.568 ms. Neither side pays to generate the signal. Both pay for timing, band selection, reception and all subsequent work. No reader gets a parallel ID, gain, phase or future frame. **This is synthetic input, not a recording or evidence that language arrives in this format.** The single-tone contract also makes the direct alternative very simple.

Each 1 ms sampled interface separately obeys $\|e\|=\sqrt{2\,\mathrm{mean}(e^2)}\leq0.02$ before quantization. This is not a continuous noise specification. Assume exact frequency and sample timing. Two direct decoders qualify:

* **140 ksample/s, 8-bit FFT.** The upper Nyquist band folds onto 65 distinct positive bins, 68 down to 4. A normalized bin magnitude is the norm of an orthogonal projection, so analog and nearest-step errors contribute at most $0.02+(2/128)/\sqrt{2}=0.031049$. No clipping under the pointwise bound. The true bin is at least 0.850951; all rivals are below 0.031049. One previous-bin test on the same paid samples with rounded 16-bit coefficients increases the error bound to 0.031135. A 0.5 threshold still separates the two cases. That test saves FFT work, not conversions.
* **400 ksample/s, one bit.** Count sign transitions in 400 samples, including last to first. Half that count is the number of cycles per millisecond; subtract 72 for the ID. With $N$ samples the pointwise error cannot exceed $p=0.02\sqrt{N/2}$. Let $d$ be the folded phase step in $(0,\pi)$ and $a=\min(d,\pi-d)$. If $p<0.882\sin(a/2)$, only samples within $a/2$ of a zero can change sign. No two such samples are adjacent, and their two neighbors have fixed opposite signs. Either sign contributes exactly one transition across those two edges. The closing edge is valid because the frame contains an integer number of cycles. At 400 ksample/s the worst margin is +0.142064, covering all 65 tones for arbitrary phase.

**Failure controls.** The 140 ksample/s sign counter passed the nominal sweep but the same bound covers only 53 tones. For ID 0, changing one positive sample from 0.118394 to -0.01 between two negative neighbors costs just 0.015346 in scaled RMS. Two transitions vanish and the folded counter returns ID 1. The FFT still returns 0. Also, a 68 kHz image can imitate 72 kHz at 140 ksample/s. All 4,160 tested image cases fooled the folded readers. They were rejected by the faster counter. Exact silence was rejected by all six service paths, including after a valid first frame; a noisy dropout need not be rejected by a sign counter.

At both gain endpoints and 32 phases per tone, the FFT and faster counter passed all 4,160 cases each at offsets of 0 and +/-100 Hz. At +600 Hz, the FFT had 4,096 wrong and 32 invalid results; the faster counter had 2,908 wrong and 36 invalid. The off-grid trials are counterexamples and diagnostics, not an expanded guarantee or field error rates. [Bounds](../data/results/coupled_cassette/native_20261214/limits.csv) | [Single-sample witness](../data/results/coupled_cassette/native_20261214/witness.csv) | [All challenges](../data/results/coupled_cassette/native_20261214/challenges.csv)

## R156 | Compare before the reference fades

Alternate two 65-plate Q600 collectors. While one is driven, project the other collector's free motion onto the actual current voltage and its 2.5 us delayed copy. Keep the R154 phase-insensitive score and $1/\sqrt{2}$ cutoff. A weak old trace or degenerate tap pair cannot authorize reuse. On a strong match return only the preceding **decoded input ID**. On a miss decode the incoming waveform. There is no driven fast region, old-ID regeneration or selective frequency launch.

The simulator applies a fixed linear map from one period of raw samples to the release of the full 4 ms periodic burst. It propagates every mode and older writes, with no ideal resets within a block. This shortcut is exact on the allowed periodic span, not a claim about arbitrary transients. Only the simulated plant uses that map; the reader measures the two current taps and old motion. Tests compare it to direct free-response trajectories across switches and check all 4,225 isolated pairs.

Recompute the R154 principal-angle bound on the 400-point grid at **fixed** spacing. The earliest older write in the read port began three slots ago. Sum a worst-case geometric envelope over that release and all subsequent two-slot increments. Add 0.02 old-waveform error, independent 0.02 errors on each tap, and 0.02 each on strength and score. Round the required strength up to a multiple of 1/2048. The 65-fold old-signal gain is before the error. Assume nominal drawings, ideal force copying, exact delays and no other forcing error.

| Read window (ms) | Minimum isolated old norm | Older writes bound | Strength gate | Wrong score at most if enabled | Equal score lower bound | Guaranteed equal IDs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5-1.5 | 0.521006 | 0.067117 | 355/2048 | 0.705684 | 0.907362 | 65/65 |
| 3-4 | 0.093667 | 0.025456 | 238/2048 | 0.706503 | 0.643646 | 32/65 |

Both reject wrong matches under these bounds. The early window admits all true matches even with carry. The late window guarantees only IDs 0-31, or 5,883 repeats here. R154's eight guaranteed IDs had to survive variable waits too. This does not overturn the earlier nine-slot failure or demonstrate persistent storage. [Guards](../data/results/coupled_cassette/native_20261214/guards.csv)

## R157 | Reuse the right thing

Replay 72 independent 512-symbol blocks from the [known technical text](../paper/v19r.md). All 36,864 frames must be received. Each block's first answer is due in frame 32, giving 481 requests per block. The writer advances with the observed symbol, never a suggestion. Run unity gain and zero phase, then independent uniform phases and gains (seed 20261215), one full-norm first-sample perturbation on each electrical acquisition and +0.02 on the comparison strength and score. The latter offsets favor acceptance, not worst-case rejection. The analytic bounds, not these examples, establish coverage.

Every path recovered all symbols in both runs. The early gate saved 6,296 acquisitions (17.08%); 30,568 still needed complete decodes. The previous-bin path skipped the same number of full FFTs but acquired every frame. The late reader prebuffered every frame, accepted 6,272 repeats nominally and 6,296 under the stress setting. Its weak-reference counts were 2,274 and 9 respectively. [Receivers](../data/results/coupled_cassette/native_20261214/receivers.csv) | [Per-block records](../data/results/coupled_cassette/native_20261214/blocks.csv)

**A repeated symbol is a bad key for the answer.** Of 5,921 repeats with a previous suggestion available, substituting the preceding correct suggestion independently would be wrong 1,171 times (19.78%). Adjacent 32-symbol windows are identical only after 32 consecutive equalities, a run of 33 identical symbols. That saves 360 target calls, the same spaces and hyphens as R154. A full block index keyed by all 32 IDs saves 911 calls including nonadjacent repeats. Every receiver gets exactly the same downstream opportunities.

The frozen CPU transformer evaluated paid windows from reconstructed IDs, batched across independent blocks at a common cursor. All 34,632 first-ID suggestions matched the archived oracle in each of 36 runs (six receivers, three policies, two stimuli). Paid calls per stream: fresh 34,632, adjacent 34,272, full memo 33,721. These are per-request work counts, not Python invocation times. The later deadline test is separate from correctness.

## R158 | Complete service

Direct capture is [0,1) ms. The early comparison ends at 1.5 ms; the last sample is 2.5 us before the boundary, leaving time for the decision. A miss captures [1.5,2.5) ms. Cold frames use direct acquisition. The late path waits until 4 ms before using its paid buffer. Allow 1 us per stage and another 1 us for a conditional buffered FFT. A model miss adds 1 ms. No target calls overlap. All clocks are from the opening of the relevant frame. The 31 prior warmup intervals add 141.608 ms to the first response from a cold block start.

| Adjacent register, stressed input | Receiver nJ/frame | First mean ms | Mean ms | p95 / worst ms | Late / 34,632 | nJ/on-time answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One-bit counter | 8.800 | 2.001 | 1.991 | 2.001 / 2.001 | 0 | 1,009.07 |
| Folded FFT | 9.390 | 2.001 | 1.991 | 2.001 / 2.001 | 0 | 1,009.72 |
| Previous bin then FFT | 11.147 | 2.002 | 1.991 | 2.002 / 2.002 | 0 | 1,011.61 |
| Early gate then counter | 17.243 | 3.265 | 3.319 | 3.501 / 3.501 | 0 | 1,018.06 |
| Early gate then FFT | 17.732 | 3.265 | 3.319 | 3.501 / 3.501 | 0 | 1,018.60 |
| Late gate then buffered FFT | 18.098 | 5.002 | 4.991 | 5.002 / 5.002 | 34,272 | 98,026.60 |

The late reader delivered only the 360 cached answers on time. All work, including failed work, remains in the numerator. With no memo it delivered zero on time, so its price per on-time answer is undefined. At a relaxed 5.568 ms deadline, all paths pass, including late at 1,018.99 nJ with the adjacent register. Relaxation does not change the 4.568 ms arrivals. The 36,864 slots consume 168.394752 s across cold blocks, plus any late final tail per block. Avoiding a read cannot accelerate this source.

Receiver costs above include front end, commands, active paths, conversion and local logic. Full bills add storage standby throughout the schedule, context and answer-policy work, a single 1,000 nJ startup and 1,000 nJ per target call. The counter costs 1 pJ per one-bit sample plus 1 pJ per transition test. The reference ADC price is 1 pJ per 8-bit sample. Controls cost 1 nJ per operation. See the [ledger](CASSETTE_NATIVE_LEDGER_PROTOCOL.md) for storage, fanout, gain, taps and timing. [Complete bills](../data/results/coupled_cassette/native_20261214/service.csv) | [Converter and transduction sensitivities](../data/results/coupled_cassette/native_20261214/sensitivity.csv)

**The decision rule.** Only 3.80 nJ of each counter decode is avoidable. At a hit rate of 6,296/36,864, the entire added gate can cost at most 0.649 nJ per arriving frame (0.650 nJ per noncold test) to tie. It costs 9.092 nJ, or 5.092 nJ even if driving the plates costs nothing. Even perfect repetition after every cold frame can save only 3.793 nJ/frame. The extra cost is 8.987 nJ per answer, paired 72-block resample interval 8.813-9.140 (2,000 draws, seed 20270614). This describes variation across known blocks, not component uncertainty.

Holding the hit rate and gate bill fixed, each hit must replace **53.24 nJ** of otherwise necessary work, or **29.82 nJ** with free drive. Raising the ADC price gives an apparent tie against the FFT at 349.90 pJ/sample (182.61 with free drive). The one-bit counter needs no such ADC and still wins. [Break-even calculations](../data/results/coupled_cassette/native_20261214/budget.csv)

**Keep the early read and the cost test.** An expiring signal can still make a reliable decision before the frame ends. The useful question for another job is what expensive operation that decision eliminates beyond what a direct reader can already skip. More repetition alone cannot rescue this gate at these prices. No build, hardware measurement, new corpus, training or claim of a physical advantage.

## Reproduction

[Electrical readers](../analysis/cassette_native.py) | [Modal simulation](../simulations/cassette_native.py) | [Service and billing](../analysis/cassette_native_service.py) | [Runner](../analysis/cassette_native_study.py) | [Tests](../tests/test_cassette_native.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_native_study --output "$out/native"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

The runner rejects existing folders, verifies the R154 dependency chain and reconciles the R149 calls and R154 per-block counts. The archive includes nine tables, a figure and an inventory with 14 input and 10 output hashes.