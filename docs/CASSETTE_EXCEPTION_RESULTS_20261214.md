# R118 | Can one load program one exception?

**CLOSE THIS IMPLEMENTATION ROUTE.** A changed load changed which input the receiver selected. It did not reliably select the **requested** input. None of 6,840 allowed single-tone designs separated the two chosen keys, even before requiring a return. This rules out the tested E3 detector for this job, not every physical cartridge. Keep the frozen sparse software predictor.

[Protocol](CASSETTE_EXCEPTION_PROTOCOL.md) | [Prior result clarified](CASSETTE_DRAFT_RESULTS_20261214.md) | [Accounting assumptions](CASSETTE_EXCEPTION_ACCOUNTING.md) | [Inventory](../data/results/coupled_cassette/exception_20261214/inventory.json)

## What lives where

[Verified](../analysis/cassette_exception.py) against [the original code](../analysis/cassette_draft_decode.py) on all 274,625 addresses. Before the target emits `c`, only the visible suffix `a,b` is known. The actual digital predictor then does:

```text
row = 65*b + c
key = 4225*a + row
return stored_correction[key] if key exists else direct2[row]
```

The original **matched** base was 78.55%, not the 69.32% blind `(a,b)` guess. The 892 exceptions added 10.79 points. The 97.25% saving was logical payload versus dense triple lookup, not implemented area or energy. The later choices were exploratory. Failed compression, recovery and post-miss rules remain in the prior report.

**Test one bit, not 892 cells.** The [top compilation pair](../data/results/coupled_cassette/exception_20261214/mechanism/programs.csv) sharing a suffix and correction was `he<space>` and `He<space>`. In separate programs only one should change `t` to `s`. Electronics keep the base, row 2796, one correction, row gate and mux. The plate must distinguish the first symbol from 64 rivals. It never receives the answer or a hit flag. A prior digital exception lookup followed by pulses would be transmission, not recognition.

**One [query](../data/results/coupled_cassette/exception_20261214/service/examples.csv), compilation index 121.** `h` (46) sets `319550 + 50*46 = 321850` Hz regardless of the suffix. One F4 transmitter, one NW receiver, one scalar from the archived Hann FFT peak search, one fixed test `< 0.2581 mV`. Initially 0.2331 mV passes. `e` (43) and the arriving space (1) enable the row, so the electronic constant `s` (57) replaces `t` (58). The frozen greedy target agrees. After removal the same command gives 2.4091 mV; the draft is `t`. The verifier commits the true `s` and discards the speculative successor. No correction value is stored in glass. Even the frequency origin and threshold benefited from knowing the desired keys at design time.

## Physical evidence

| Control | Demonstrated and independently adjustable | Limit |
| --- | --- | --- |
| [April pattern changes](lab_diary_20260417.md) and [June E3](lab_diary_20260605.md#L214) | Handling/loading changed spectra. E3 moved one 50 mg mass among three sites, then removed it. | Supports distinguishable responses. Only 5/10 peak tracks stable, separation/drift proxy 1.8. One coupled state, not independent band writes. No repeated loaded state. |
| [Readout masks](lab_diary_20260424.md#L838) and [July matching](PHYSICALLY_WRITTEN_TEMPLATE_BANK_WORKLIST.md) | Choose frequency subsets, relay or scoring rule. | Changes the meaning of a response. Same-session template replay did not program a chosen mapping. |
| [October boundaries and drives](lab_diary_20261029.md) | On a different plate, two drive settings and joint open/grounded termination; reversible 21-40 Hz shifts. | A receiver null left motion. No independent mode tuning, permanent erase or E3 termination data. |
| [Timing and coupling](CASSETTE_DRAFT_RESULTS_20261214.md) | Read windows selected supplied signs in an archived response model. | The 60 correlated variants were not independent devices. Neither programmable inter-plate links nor simultaneous filters demonstrated. |

The cartridge needs **chosen mapping**, beyond state discrimination or mask selection. Following the [November corrections](CLOSEOUT_202611.md), credit the measured transfer of the **whole path**; E3 has no matched dummy isolating glass from pickup.

## Intervention

Same encoder and decoder throughout each row. Archive order bare/A/B/C/bare2, not an isolated rewrite trial. No fitted matrix or new capture. [Exhaustive truth test](../data/results/coupled_cassette/exception_20261214/mechanism/truth.csv): each cell is **missed key / false triggers** over all triples, including 192 single-symbol neighbors per key and the excluded `ie<space>` override.

| Detector | Bare: want h | Load A: want H | Return: want h |
| --- | ---: | ---: | ---: |
| Fixed 56 kHz grid | 0 / 7 | 1 / 3 | 1 / 3 |
| Best calibrated grid | 0 / 0 | 1 / 1 | 1 / 0 |
| Flat wire, no selectivity | 0 / 64 | 0 / 64 | 0 / 64 |
| Ideal electronic correlation or direct equality | 0 / 0 | 0 / 0 | 0 / 0 |

All plate false triggers would issue wrong corrections on nonkeys. No correct detection returned the wrong stored value. The best [observed selection](../data/results/coupled_cassette/exception_20261214/mechanism/tones.csv) was **h, digit 3, nothing**. Under load, `H` gave 0.2593 mV but `3` gave 0.2569 mV. A low comparator admitting H admits 3. Best two-state margin -0.0012 mV; even [refitting with return data](../data/results/coupled_cassette/exception_20261214/mechanism/family.csv) gave at best -0.0900 mV. These are ordering failures, not estimates of rewrite variance. The ideal wire uses the same tone spacing and one tunable reference, not a measured circuit.

## Fresh test

Locked policies, unchanged weights, previously unscored technical text, no overlap with original 32-symbol contexts. Different domain, not another model. [Agreement](../data/results/coupled_cassette/exception_20261214/service/quality.csv) with the frozen proxy before verification; paired 95% percentile ranges from 2,000 whole-block resamples of 72 blocks.

| Weighting | Base | Sparse | Gain in points |
| --- | ---: | ---: | ---: |
| 34,632 requests | 72.34% | 82.35% | +10.01 [9.24, 10.75] |
| 33,063 distinct contexts | 71.61% | 81.93% | +10.32 [9.64, 10.99] |
| 2,121 distinct triples | 53.27% | 65.86% | +12.60 [11.26, 14.05] |

[Sparse rescued 4,123, spoiled 656](../data/results/coupled_cassette/exception_20261214/service/errors.csv). First bare calibrated: 151 rescues, no spoils, +0.44 points [0.35, 0.53], identical to one digital equality. Return missed all 151. **No uppercase positives** in this text; only the exhaustive test covers that mapping. No inference of perfect recall from an empty class.

## Advantage

[Greedy verification](../data/results/coupled_cassette/exception_20261214/service/verified.csv) reproduced all 4,608 serial IDs per policy on 72 prompts. Sparse used 2,590 target rounds but 5,064 windows, including 456 discarded successors and 24,722 key probes. The single-key and base paths used 2,637 rounds and 5,164 windows. No measured speedup.

The [E3 acquisition](../tools/e3_perturbation.py) alone takes 50 ms settling plus 82.575 ms acquisition per query, **over 29 times** the 4.568 ms deadline. Even gating on the suffix cannot fix a required read. Of 2,527 calibrated tone queries, 2,485 were unused by the row gate. A byte-aligned comparator needs 4,229 helper bytes; even an exact copy of all 65 responses as decisions needs only 4,237. Full sparse needs 7,793 plus search logic.

[Illustrative total input nJ per verified ID](../data/results/coupled_cassette/exception_20261214/service/costs.csv), paired call at 1.5 or 2 single calls: sparse **848 / 1,116**, equality **853 / 1,127**, serial **1,003 / 1,003**. Late, ineligible controls: wire filter **885 / 1,159**, calibrated E3 warm **1,208 / 1,483**, including calibration **2,083 / 2,357**. These assumed prices change the ranking; they are not measurements. No MEMS extrapolation.

**Smallest falsifier:** with unchanged electronics and load A, alternate blinded 320,550 Hz (`H`) and 320,000 Hz (`3`) under the same enabled row. Require H below and 3 above 0.2581 mV. The archive already fails both. A repeat would need a matched electrical dummy, no-drive control and independent reload; passing that pair would not establish all 65 decisions or economics. No powered work proposed.

## Reproduction

CPU PyTorch 2.8.0, NumPy 2.0.2, existing checkout and frozen files. [Mechanism](../analysis/cassette_exception.py) | [Evaluation](../analysis/cassette_exception_holdout.py) | [Costs](../analysis/cassette_exception_cost.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_exception --base "$out"
.venv/bin/python -m analysis.cassette_exception_holdout --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```