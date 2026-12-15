# R159-R163 | Can a change in the waveform replace a model call?

**Yes, including on a first encounter. The material did not earn the saving.** In the simulation, a sequence of same/change decisions identified a small family of complete model inputs. A table of default answers with a bit saying when *not* to trust each one saved **41 calls beyond an exact full-context cache**. Storing the exception answers too saved 64. All 34,632 suggestions agreed with the frozen model. The direct electrical reader could make exactly the same decisions sooner and more cheaply.

At the 4.568 ms deadline, the complete modeled price per correct on-time answer was **994.95 nJ for the direct cache**, 996.60 nJ for the direct veto rule, and **1,005.58 nJ for the physical veto rule**. Do not build this selector. Keep the exact partial table and the test for whether the receiver contributes unique information or lower cost.

[R158](CASSETTE_NATIVE_RESULTS_20261214.md) | [Family](CASSETTE_RUN_GATE_PROTOCOL.md) | [Compiler](CASSETTE_RUN_ROM_PROTOCOL.md) | [Service and prices](CASSETTE_RUN_SERVICE_PROTOCOL.md) | [Follow-up bound](CASSETTE_RUN_BOUND_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/run_gate_20261215/inventory.json)

![Which two-run words need a veto, new skips versus cache hits, cost per suggestion, and the receiver penalty across repeat rates](../data/results/coupled_cassette/run_gate_20261215/run_gate.png)

Top left enumerates the entire restricted family, not its observed frequencies. Top right and bottom left are for the known writer replay. Bottom right changes the repetition rate while keeping the downstream program identical. The two bottom panels have different denominators: per **suggestion** and per **input frame**.

## R159 | Recognize the input, not the answer

R158's previous-answer register required a run of 33 identical symbols. Instead, consider the 31 boundaries *inside* the current 32-symbol window. If none changed, the input is constant. With exactly one change, it is

$$a^{32-r} b^r,\qquad a\ne b,\quad 1\le r\le31.$$

Here exponents mean repetition. Two six-bit counters hold the lengths of the latest and immediately preceding runs, saturating at 32. Increment the latest on equality; on change, move it to the preceding counter and restart at one. If their sum is below 32, abstain. Otherwise the latest count, last ID and, where needed, first ID determine the entire input. A change outside the window is irrelevant. Equal endpoints alone would miss two changes that restore the original ID.

This is **not 32 frames of mechanical memory**. R156's alternating Q600 stores compare only adjacent frames. Electronic counters retain the history. The incoming ID is recovered by the one-bit counter on changes or supplied by the retained previous ID on a certified repeat. The controller uses the actual comparison flags on the physical path. The electrical alternative decodes every frame and compares adjacent IDs. Both retain the context for fallback.

The equality history alone is insufficient. The frozen model returns `F` after 32 newlines and `t` after 32 spaces. Even knowing the current ID and its length can fail: a newline followed by 31 copies of `f` gives `o`, while a space followed by the same 31 copies gives `i`. The 31 internal equality bits agree. These are synthetic counterexamples, not training or writer examples.

## R160 | Manufacture the veto

Before consulting the writer stream, enumerate **65 constants plus 31 x 65 x 64 = 129,025 inputs**. Evaluate the first greedy ID with the unchanged two-layer R111 transformer. Evaluate again in reverse order with batches of 73 instead of 256. All answers agreed. Exhaustively round-trip the addresses and check every accepted answer of each representation. This is an exact partial implementation of this frozen greedy decision, not a proof about arbitrary text, a different model or sampling.

Group each two-run word by final ID and final run length. There are 2,015 rows, each with 64 possible earlier IDs. For each row choose the most frequent answer among those 64, breaking ties toward the smallest ID. No writer frequencies. **814 rows were unanimous.** In the other 1,201 rows the preceding ID mattered. Using the default unconditionally would make 19,884 mistakes, including 43 of the 4,160 two-run words ending with 31 identical symbols.

Store the default plus one 64-bit mask per row. Delete the current ID from the ordered predecessor alphabet to get a bit index from 0 to 63. Clear means answer now. Set means the default is wrong: consult the normal cache or model. In the patched variant, add a four-byte row offset and count the lower set bits to address one of the 19,884 replacement bytes. Store the 65 constant answers separately.

| Table | Deployed bytes | Exact answers / 129,025 | Refusals |
| --- | ---: | ---: | ---: |
| Constants only | 65 | 65 | 128,960 |
| Unanimous rows only, plus constants | 2,080 | 52,161 | 76,864 |
| Defaults with veto (primary) | 18,200 | 109,141 | 19,884 |
| Defaults with repairs | 46,144 | 129,025 | 0 |
| Dense byte table | 129,025 | 129,025 | 0 |

The small unanimous table uses one byte per row with 255 for refusal. It needs no mask or earlier-ID selector. Patched and dense give identical answers; the former stores 35.76% as many bytes. These are electronic layouts, not fabricated glass. [Compiled arrays](../data/results/coupled_cassette/run_gate_20261215/images.npz) | [Exhaustive checks](../data/results/coupled_cassette/run_gate_20261215/layouts.csv) | [By final run length](../data/results/coupled_cassette/run_gate_20261215/ages.csv)

## R161 | Which hits are new?

Replay the same 72 independent 512-symbol blocks of [known text](../paper/v19r.md), 36,864 frames. The writer, not the model, advances the window. An answer is due starting in frame 32. Both nominal and stressed [R158 inputs](CASSETTE_NATIVE_LEDGER_PROTOCOL.md) start at the common hypothetical electrical terminal. There is no free parallel ID. The 400 ksample/s direct reader and the 0.5-1.5 ms early gate with counter fallback recovered every ID. The early gate saved 6,296 full acquisitions. Its [conditional guard](../data/results/coupled_cassette/run_gate_20261215/guard.csv) covers all 65 tones at this fixed spacing, with the prior ideal gain, bounded sampled errors, isolated band, exact grid and timing. No new hardware evidence.

Try the table **before** the 512-entry, full 32-ID cache. Do not probe or populate the cache on a table answer. A refusal uses the cache and then a real model evaluation on any miss. Every occurrence of the same window has the same table eligibility. We verified at every cursor that the paid windows are precisely the original block-first windows without a table answer. The baseline cache already supplied 911 answers, leaving 33,721 calls.

| Rule | Table answers | Already cached | Extra calls avoided | Calls still paid |
| --- | ---: | ---: | ---: | ---: |
| Cache alone | 0 | 0 | 0 | 33,721 |
| Constants | 382 | 368 | 14 | 33,707 |
| Unanimous | 415 | 378 | 37 | 33,684 |
| Veto | 420 | 379 | 41 | 33,680 |
| Patched or dense | 452 | 388 | 64 | 33,657 |

Of the 452 eligible windows, **299 were all spaces and 83 all hyphens**. Only 70 contained a change. Blindly trusting their defaults would give 32 wrong suggestions. The veto avoided those errors; 23 of those 32 were not already cached. Of the veto table's 41 new skips, 14 were constants, 23 were unanimous two-run cases, and just four needed the extra mask to authorize a non-unanimous row. The remaining 532 cache hits and 33,680 calls account for the other requests.

All 64 possible additional skips occurred in just 12 blocks. There were only **21 distinct eligible words across the whole replay**, of which 14 passed the veto table. A block-first hit is not necessarily a first-ever hit. The favorable cases are concentrated in formatting; these are not forecasts of new language workloads. [All opportunities](../data/results/coupled_cassette/run_gate_20261215/opportunities.csv) | [Block accounts](../data/results/coupled_cassette/run_gate_20261215/blocks.csv)

## R162 | Price the complete service

Both receivers pay for acquisition, active support, all 512 slots per block, working storage, table standby, counter updates, lookups, actual memo probes, and paid targets. Use the R158 conditional 1,000 nJ and 1 ms per target, 1 nJ per command, 1 pJ per local bit event, 1 uW idle plus 1 pW per stored bit. Startup is 1,000 nJ per pass. No input generation charged on either side. The table is already installed; compilation is separate below. The primary ledger charges two update commands per noncold comparison; the sensitivity folds both into the existing context write, retaining the local bit costs.

| Modeled nJ per correct on-time suggestion | Direct | Early physical | Direct, fused updates |
| --- | ---: | ---: | ---: |
| Cache alone | 994.95 | 1,003.94 | 994.95 |
| Constants | 996.66 | 1,005.64 | 994.54 |
| Unanimous | 996.08 | 1,005.06 | 993.96 |
| Veto | 996.60 | 1,005.58 | 994.48 |
| Patched | 997.02 | 1,006.00 | 994.90 |
| Dense | 1,000.24 | 1,009.22 | 998.12 |

Every path returned all 34,632 correct suggestions on time under both stimuli. From frame opening, the veto path had mean / p95 / worst response **1.975 / 2.002 / 2.002 ms** direct and **3.303 / 3.502 / 3.502 ms** physical. Mean first answers took 1.988 and 3.252 ms from frame 32; the first 31 intervals add 141.608 ms from cold start. No overlapping target calls. These are schedule assumptions, not CPU timings.

The physical veto penalty was **10.631 nJ/answer** against the direct cache (paired block interval 9.676-11.400), or **8.980** against the identical direct veto rule (8.806-9.133). The resample uses 2,000 draws of 72 blocks with seed 20270614; it reflects text mix, not uncertainty in prices. Even with free transduction and fused updates, the best tested physical layout, unanimous, was 998.68 nJ. [All 66 bills and timing distributions](../data/results/coupled_cassette/run_gate_20261215/service.csv)

**A smaller digital rule is worth retaining as a hypothesis.** With fused updates the 2,080-byte unanimous table saved 0.988 nJ/answer against the cache (paired savings 0.382-1.779). The veto table saved just 0.473 (interval spans zero). Without fusion both lose. Merely enumerating 129,025 model windows at the illustrative price costs 0.129025 J. The unanimous version would require at least 3,770 passes at this cold-block volume and mix to repay that, or 7,539 with independent re-evaluation. The 65-byte constant control needs only 65 windows and could repay them in five such passes, ten with the audit. These optimistic floors exclude host compilation and fabrication. Replaying the identical input against an unlimited warm cache is a different comparison.

## R163 | A limit on change-only programs

This follow-up is an accounting and information argument, not a new accuracy test. Under the R156 certificate the noncold physical signal is exactly the bit $[x_t=x_{t-1}]$ and the service reconstructs every ID. The direct receiver has those IDs by 1.001 ms and can compute the bit from the rolling context. The physical path cannot supply the flag before 1.501 ms. Starting from equal state, feeding the same ID and bit to the same deterministic update gives the same next state and action. By induction, **no downstream program of these observations alone can uniquely save a model call for this material**. The remaining question is whether acquiring those observations costs less.

Let $R$ be repeats in a 512-frame cold block, $0\le R\le511$, and $P$ the incremental drive power in uW (0 or 1). Subtract matched bills, in nJ per block:

$$\Delta E=512(3+0.065+4P+4\times 8\times10^{-6}\times4.568)+511(2+0.031-0.007)-3.80R.$$

The first term covers arm, switch, result and reset commands, 65 taps, drive and four additional retained bytes. The second covers the two active receive paths and local test, crediting the physical path for avoiding the electronic seven-bit comparison. A repeat avoids 3.80 nJ of electrical decoding. The table, memo, update policy and model cancel. We verified the formula against the receiver ledger at all 512 counts for each power setting and against every matched block. Both extremes were also replayed from stressed voltage samples.

Even at 511 repeats the physical penalty is **5.293 nJ/frame**, or **1.293 nJ/frame with free drive**. More repetition or a larger exception library cannot reverse this particular comparison. This is not a universal lower bound on wave computing. It assumes the R158 always-active receiver, complete decoded stream, timing, bit costs and valid single-tone inputs. A new physical proposal should identify what the direct reader would have to acquire or compute that the material can avoid, then price the strongest direct way to get just that decision. [Bounds](../data/results/coupled_cassette/run_gate_20261215/bounds.csv)

## Reproduction

[Compiler](../analysis/cassette_run_gate.py) | [Causal service and ledger](../analysis/cassette_run_service.py) | [Runner](../analysis/cassette_run_study.py) | [Tests](../tests/test_cassette_run_gate.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_run_study --output "$out/run_gate"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

The runner refuses existing folders and verifies the R158 dependency chain. It archives the byte images, seven tables and figure with 15 input and nine output hashes. The tables and greedy calls are reproducible software results; the receivers, energy and response time are conditional simulations. No new data, training, powered work or build.