# R119-R120 | Manufacture the exceptions?

**A conditional yes for compiling the keys, no case for fabrication of this design.** In an ideal plate model a drawing chosen in advance recovered the 892 exceptions on all 274,625 inputs. It required 2,676 independent resonators and readouts. Sharing reduced that to 154 but put the model-specific key combinations in the wiring. Neither version established repeatability or lower complete energy than direct lookup. No hardware was built.

[Protocol](CASSETTE_FIXED_ROM_PROTOCOL.md) | [Exploratory challenge](CASSETTE_FIXED_ROM_CHALLENGE.md) | [Full drawing list](../data/results/coupled_cassette/fixed_rom_20261214/full_layout.csv) | [Inventory](../data/results/coupled_cassette/fixed_rom_20261214/inventory.json)

## What is fixed

[R118](lab_diary_20261214_exception.md) changed the load on an existing plate. Here each part is specified once. No return to a previous state is required. The model, base predictor and override set are unchanged. This is a physical implementation hypothesis for a **draft helper**, not a replacement for the target that verifies drafts.

The [compiler](../analysis/cassette_fixed_rom.py) assigns one square side length to each symbol. It writes shuffled rows containing only three dimensions and seven output connections. Within the assumed simply supported plate law, fundamental frequency varies as thickness divided by side squared. We invert this relation and round to 1 um. The 65 drawings span 1,968-2,704 um; the closest two differ by 7 um. No arbitrary transfer matrix or fitted per-key gains.

| [First two rules](../data/results/coupled_cassette/fixed_rom_20261214/pair_layout.csv) | First side | Second | Third | Output straps |
| --- | ---: | ---: | ---: | --- |
| `he<space>` | 2,112 um | 2,140 um | 2,686 um | `0111001` = s |
| `He<space>` | 2,392 um | 2,140 um | 2,686 um | `0111001` = s |

**One query.** After the arriving symbol is known, IDs 46, 43, 1 produce 118, 115, 73 kHz on three common buses. Every row sees the same input. Each plate filters one tone. A fixed magnitude threshold on each output and a three-input AND select the first row, not the second. Changing just the first dimension changes the recognized key. Exactly one hit selects its wired value. Zero or conflicting hits use the digital base. At no point does the encoder ask whether the key exists. The target verifies the proposal and discards a wrong successor.

**Where the function lives:** dedicated plates encode the three symbols by dimensions and grouping. Electronics generate the tones, integrate and compare the responses, combine the hits, arbitrate, supply the seven correction bits and base, then verify. The corrections are **not stored in glass**. In the shared version the 59, 54 and 41 filters are symbol decoders. Choosing which three outputs meet at each AND already specifies each key. Driving those lines from the available digital IDs removes the entire acoustic stage without changing the logic.

## Physics and failures

[Dynamics](../simulations/cassette_fixed_rom.py) | [Process cases](../data/results/coupled_cassette/fixed_rom_20261214/grid.csv) | [Address tests](../data/results/coupled_cassette/fixed_rom_20261214/addresses.csv) | [Load challenge](../data/results/coupled_cassette/fixed_rom_20261214/load.csv)

* Assumed 100 um fused silica with ideal supports, isolated cells and centered uniform half-side drive and pickup patches. For odd indices the squared overlap relative to the fundamental is `1/(n*m)^2`; the centered footprints cancel even indices. Velocity under fixed total force has a common ideal resonance scale because modal mass times fundamental frequency is independent of side at fixed thickness. No per-part normalization at inference.
* A 4 ms cosine, last 1 ms synchronous magnitude, 0.568 ms remaining in the slot. The real oscillator solution includes both frequency signs. For each pole, bound previous motion by the largest end state across drive tones, quiet decay and a geometric sum over slots. Bound omitted modes above index nine using the remaining squared overlaps and minimum frequency gap. Include 0.9-1.1 gain and 0.02 additive allowance. This bound is for the stated model, not for arbitrary supports, coupling, nonlinearities or a physical transducer.
* At Q=300, worst intended response 0.768 versus strongest rival 0.279 with threshold 0.5. All addresses passed including prior motion. A flat path lost all corrections. Permuting first-column parts caused 1,400 wrong drafts relative to the compiled function. Ideal electronic correlation also passed. These controls isolate the role of tuned selectivity, not a special property of glass.
* Q=150 caused **892 actual misses from rest**. Rotary inertia alone gave zero cold errors, but 274 addresses lost their guarantee. A -1 um side and +0.1 um thickness combination lost 347 guarantees. In [one-axis samples](../data/results/coupled_cassette/fixed_rom_20261214/tolerance.csv) the first losses occurred at 1.9 um side or 0.19 um thickness displacement. These are not tolerances measured on a production process.
* R120 tried one common threshold, 0.40. With just 0.5% extra distributed mass at nominal dimensions, 884 rows individually cleared the bounds, but the full map still had eight uncertified addresses. A bad row can interfere with another. With Q, dimensions and rotary uncertainty together, the weakest intended bound was 0.244 versus a rival bound of 0.696 even before added mass. No single threshold certifies that family. Absence of a guarantee is not a measured error rate.

## A useful omission?

The exploratory [reduced drawing](../data/results/coupled_cassette/fixed_rom_20261214/guarded_layout.csv) omits any rule using a symbol that failed the nine Q=300 dimensional cases or the separate rotary test. No digital rescue table. Only 55 symbols and 359 rules survived. This subset passed those cases for its **own** mapping; it omits 533 intended exceptions. It does not solve the combined challenge.

| Known R118 replay | Agreement, 34,632 requests | Distinct contexts | Distinct triples | Target rounds / windows |
| --- | ---: | ---: | ---: | ---: |
| Base | 72.34% | 71.61% | 53.27% | 2,637 / 5,164 |
| Reduced 359 | 75.70% | 75.08% | 58.03% | 2,595 / 5,074 |
| Full nominal and digital 892 | 82.35% | 81.93% | 65.86% | 2,590 / 5,064 |

[Agreement](../data/results/coupled_cassette/fixed_rom_20261214/replay.csv) | [Actual greedy verification](../data/results/coupled_cassette/fixed_rom_20261214/verification.csv). Five extra rounds on repetitive greedy prompts conceal a 6.65-point loss on the text. All policies emitted the same 4,608 verified IDs on 72 prompts. No new language validation, measured speedup or physical demonstration. The loaded replay is from rest only.

## Cost boundary

[Resources](../data/results/coupled_cassette/fixed_rom_20261214/resources.csv) | [Prices](../data/results/coupled_cassette/fixed_rom_20261214/costs.csv) | [Break-even](../data/results/coupled_cassette/fixed_rom_20261214/headroom.csv) | [Accounting assumptions](CASSETTE_FIXED_ROM_CHALLENGE.md#service-accounting-fixed-before-scoring-the-replay)

Bare face area alone is 12,547 mm^2 dedicated or 789 mm^2 shared, before gaps, contacts, routing or isolation. Sharing still needs 2,676 input connections, 892 row decisions, 6,244 correction bits and up to 173 loads on a decoded output. The new row-indexed digital table stores only 14,461 bytes. It needs 6,180 key probes instead of 24,722 on the same prompts, plus directory access. One can also spend 274,625 bytes to get a single dense lookup. All three direct tables agreed everywhere.

| Illustrative input nJ per verified ID, warm | Paired target costs 1.5 singles | Costs 2 singles |
| --- | ---: | ---: |
| Serial target, no helper | 1,003 | 1,003 |
| Sorted sparse / indexed / dense | 848 / 840 / 838 | 1,116 / 1,109 / 1,106 |
| Full hardwired digital copy | 841 | 1,110 |
| Full dedicated / shared plates | 2,289 / 933 | 2,557 / 1,202 |

At the cheaper paired price the full bank can spend only **4.35 nJ per request** above the common base and verification costs before losing to dense lookup: 1.62 pJ per dedicated channel or 28.22 pJ per shared channel, **before** routing, transduction and extra standby. At the higher price even the free bank loses to serial. These are conditional thresholds, not measured power or a universal impossibility result.

**Decision: no build of this per-symbol filter bank.** The strongest falsifier of the physical premise is a pair of independently built neighboring sizes under real drive and pickup loading. With a fixed calibration each must accept its assigned tone and reject its neighbor across swaps, repeated runs and prior-tone reversals. Even success would not remove the cheap digital bypass. A stronger cartridge would need the material to perform the association across symbols, not deliver one electrical line per decoded symbol.

## Reproduction

Use the existing frozen inputs, NumPy 2.0.2 and CPU PyTorch 2.8.0. New directories only. [Tests](../tests/test_cassette_fixed_rom.py) include an independent time-domain oscillator integration, collisions, swapped dimensions and duplicate lookup paths.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_fixed_rom --output "$out/rom"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

Drawing order seed 20270714. Verified the R118 inventory and its frozen predecessors, all eight new inputs and 13 output hashes, all compiled key/value pairs by independently inverting the dimensions, and 24 cost rows. 353 tests passed. The CSVs are model specifications, not manufacturing-ready CAD.