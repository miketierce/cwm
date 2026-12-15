# R136-R138 | Manufacture the continuation, not just the correction

**One recognition can select several useful guesses.** The frozen 892 exceptions and 4,225 defaults need only **285 distinct eight-ID continuations**. One simulated junction read can select a nine-bit electronic word address. It does not execute eight transformer steps. The continuation is computed at compilation, and the target still verifies every emitted ID.

**Keep the compilation rule. Do not build this reader.** The eight-guess replay required 596 launches instead of 2,474. But every prompt entered a nine-ID loop, and a single key supplied 3,338 of 3,930 accepted guesses. At the favorable target price the simulated module used 648.36 nJ per verified ID versus 645.20 for the identical dictionary selected by wired predicates. These are conditional prices, not measurements.

[Prior study](CASSETTE_PHASE_PLANE_RESULTS_20261214.md) | [Compilation protocol](CASSETTE_PHRASE_PROTOCOL.md) | [Service protocol](CASSETTE_PHRASE_SERVICE_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/phrase_20261214/inventory.json)

![The accepted drafts from som dominate the eight-guess schedule. The wired selector has lower support cost at every tested depth.](../data/results/coupled_cassette/phrase_20261214/phrases.png)

Left: accepted draft IDs by starting key, plus the one real correction or successor returned per target round. All are verified. Right: same dictionary on both paths, excluding identical target work. The underlying module costs are in the [ledger](../data/results/coupled_cassette/phrase_20261214/costs.csv).

## R136 | One recognition, one word

The first guess is the frozen function `F(a,b,c)`: a correction when the triple is exceptional, otherwise `B(b,c)`. Compile the next guess as `F(b,c,first)` and continue on the guessed path. In particular, an ordinary word starts with `B` but **also uses F later**. Nobody supplies future target IDs. This is manufactured data, not learning or a new model. All 274,625 inputs and 2,197,000 positions agree exactly with applying the original function repeatedly.

**Why the dictionary stops growing.** After the third guess the state of this draft is just its three guessed IDs. Two identical three-ID prefixes must have identical remaining predictions at any depth, by induction. In the saved eight-ID vocabulary the distinct prefix counts at lengths 1, 2, 3, 4 and 8 are 47, 218, 285, 285 and 285. The number of codes stops growing, not the length of each stored word. The transformer still sees 32 IDs and need not agree with that continuation.

* Keep the R127 hybrid, its 2,120 plates, 567 pickups, 614 signed comparisons and 1 us aperture at the end of a 4 ms drive. A single firing selects a word, otherwise use the suffix table. The 278 two-prefix groups keep one word each: same last two IDs and same first correction. The 47 opposed groups already have a comparator for each sign. **34 must keep the signs separate**: joining them after the decision preserves the first guess but damages 34 longer words. Only 13 retain their local OR. The sign that once canceled a desired signal is now an output address bit.
* This gives 601 word lines. At depth eight direct straps take 33,656 potential bits and 14,947 connected bits. Selecting a code instead takes 5,409 potential bits and 2,310 connections, plus 4,225 two-byte suffix codes and 285 eight-byte words. Charged storage: 11,407 bytes (including rounded strap bytes), versus 38,007 for raw words. The physical key geometry and interconnect are **not** counted as free equivalent silicon area. The saved `branch_to_line` array describes fixed wiring, not a runtime key lookup.
* [Independent checks](../data/results/coupled_cassette/phrase_20261214/identity.csv): brute-force every comparator on every address, then decode the [saved image](../data/results/coupled_cassette/phrase_20261214/image.npz). Exactly 892 activations, no conflicts or incorrect words. The indexed digital and literal repeated lookups agree too. [Resource counts](../data/results/coupled_cassette/phrase_20261214/hardware.csv).
* [Physical controls](../data/results/coupled_cassette/phrase_20261214/controls.csv): the R127 bound still covers 892 keys with arbitrary prior motion, +/-10% launch gain, +/-0.25 us equivalent phase, +/-0.02 receiver error, 1% mean-monitor bias and 2% hidden per-row bus gain. Minimum normalized margin only 0.00001559; at 5% hidden gain just 47 keys certified. A common -1 um side change damages 723 words / 4,741 draft IDs from rest. Adding 0.5% mass or rotary inertia loses all 892 words. The uncoupled electrical sum is nominally correct and certifies 852. The output load is assumed isolated; no demonstrated device, supply price, tolerance or settling time.

## R137 | What survives verification?

Use the same R118 72 prompts and 64 generated IDs each, not unseen data. After one real ID, load one complete word. Submit as many guesses as fit, reserving one position for the target. Evaluate the original 32-ID window and each successively shifted speculative window in the round. Accept through the first mismatch, **using the target at that mismatch**, or append its real successor after a perfect prefix. Throw away every later evaluation on a wrong path. No reuse across prompts. All 12 schedules reproduced all 4,608 serial greedy IDs. A separate walk of the serial contexts reproduced every full-policy start and accepted prefix.

| Word length | Launches | Submitted | Accepted | Accepted after first | Target rounds | Evaluated windows | Discarded |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 2,474 | 2,474 | 2,018 | 0 | 2,590 | 5,064 | 456 |
| 2 | 1,569 | 3,110 | 2,953 | 1,449 | 1,655 | 4,765 | 157 |
| 4 | 1,070 | 4,178 | 3,452 | 2,436 | 1,156 | 5,334 | 726 |
| 8 | 596 | 4,522 | 3,930 | 3,377 | 678 | 5,200 | 592 |

At eight, 246 loaded lanes were never submitted because of the length limit. Of 596 proposals, 476 started on exceptions, 120 on defaults, and 533 accepted at least two guesses. Of the 3,377 later accepted guesses, 507 were themselves compiled overrides. The material did not perform 507 more lookups. With the selector disabled but full continuations behind the default, the same depth took 9,005 windows. Repeating only B took 13,071. The initial selection matters even though electronics can do it.

[Verified schedules](../data/results/coupled_cassette/phrase_20261214/verification.csv) | [Lane accounting](../data/results/coupled_cassette/phrase_20261214/lanes.csv) | [Per prompt](../data/results/coupled_cassette/phrase_20261214/prompts.csv) | [Examples](../data/results/coupled_cassette/phrase_20261214/examples.csv)

**The loop is doing most of the work.** Post-hoc [cycle audit](../data/results/coupled_cassette/phrase_20261214/cycles.csv): 69 prompts already have period nine over the final 48 IDs. All 72 repeat a complete 32-ID target context nine positions apart by output 61. On the common `the some ` cycle, key 244321 (`som`) selects `e the so` instead of the default `ment the`. The true successor is `m`. This returns the decoder to `som` after exactly eight guesses and one target return. On 395 launches that key supplied all eight guesses and returned to itself. In contrast the draft is wrong for the triple space-`so` on that cycle. A longer word can therefore avoid drafting the very position that regularly defeated a shorter one. This explains why the window counts are not monotone.

Of 596 launches, 448 started at `som`. Every one of its 3,338 submitted guesses was accepted. All other keys together supplied 592 of 1,184 submitted. On just the **first** launch per prompt, 57/72 accepted at least two guesses, but only 11 started on an exception and just 6 of those accepted two or more. Thirteen first launches accepted all eight. The initial prompt `no` followed by space on one such trial selected `me the s`; the target supplied `o`. [Visit breakdown](../data/results/coupled_cassette/phrase_20261214/visits.csv). These are not independent success probabilities. No key, depth or policy was retrained from the replay.

## R138 | What does the launch buy?

Use the existing 1,000 nJ single target price. The favorable extension charges 500 nJ per additional window in the round; the conservative one charges 1,000. No price discount for rejected windows. A round occupies an illustrative 1 ms plus 0.5 ms per submitted guess. Wider-call prices are extrapolations. The module also pays startup, standby and stored bits, control operations, input fanout, monitors, references, readout, polarity and output contacts, arbitration, and a nonoverlapped 4.568 ms physical reservation. All warm candidate models fit that proposal ceiling under the assumed controller speed; the target verification is subsequent work. Neither the time nor the energy was measured.

| Maximum guesses | Best physical at +500 nJ | Best same-depth direct at +500 nJ | Best physical at +1,000 nJ |
| ---: | ---: | --- | ---: |
| 1 | 853.38 | 837.63 dense | 1,121.82 |
| 2 | 713.59 | 703.79 repeated dense | 1,051.04 |
| 4 | 718.27 | 712.46 repeated dense | 1,171.61 |
| 8 | 648.36 | 645.20 wired dictionary | 1,139.03 |

Supply nJ per correct verified ID. Serial is 1,003.22 and wins when every extra window costs a full single. Two guesses use the fewest target windows among the word policies. Eight use the fewest rounds. At eight and the favorable price, a dense word table costs 655.07, repeated dense 646.11, indexed 645.39. Beating only the wide dense table would misstate the result. A 1 ms awake receiver raises the coded physical price to 721.62; 65 qualification slots with aperture-only receivers give 648.85. Sum of charged times over prompts is 5,661.56 ms for the warm coded reader versus 2,939.03 for wired and 4,608.01 for serial. Fewer target rounds are not a speed claim.

**Matched break-even.** Full eight-guess target work costs 637.80 nJ per ID at the favorable price. The direct selector leaves 57.21 nJ per launch for all support; the physical one spends 81.63. The **24.415 nJ extra per launch** does not come from which guesses survive. Against the same dictionary the controller adds 7 nJ, the drives 12, extra standby about 4.985, receivers 0.567, and the net of comparisons, inverted contacts and removed digital coincidences is -0.137. The shared target, dictionary and remaining wiring cancel. More correct guesses dilute that gap per ID but cannot reverse it at these prices. The gap is positive even before the standby and drive charges if the monitor remains.

[Limits](../data/results/coupled_cassette/phrase_20261214/limits.csv) | [Paired prompt resampling](../data/results/coupled_cassette/phrase_20261214/uncertainty.csv). The eight-guess gap is 3.16 nJ per ID, paired 95% interval [3.06, 3.26] from 2,000 resamples of the 72 prompts with one startup per service. This quantifies variation within this repetitive workload, not uncertainty about real component prices, target scaling or new text.

**Decision:** keep the signed word address and finite-state continuation compiler. Close the one-recognition-per-request energy claim. The next useful control is to remove requests whose result a simple last-key register could reuse and evaluate nonrepeated contexts separately. A physical proposal needs to displace something the matched electronic path still pays for, not just widen a word both can read.

## Reproduction

[Compiler and selector](../analysis/cassette_phrase.py) | [Verification](../analysis/cassette_phrase_decode.py) | [Prices](../analysis/cassette_phrase_cost.py) | [Runner](../analysis/cassette_phrase_study.py) | [Tests](../tests/test_cassette_phrase.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_phrase_study --output "$out/phrase"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

The runner checks the predecessor chain and refuses an existing destination. The image stores `vocabulary`, `default_codes`, `line_codes` and `branch_to_line`. Positive branches follow the 567 R127 rows, then negative branches in ascending opposed-row order. Use `allow_pickle=False`. Two runs produced identical outputs. 408 tests passed; all 61 bills and durations independently reconciled. No training, hardware use or outside data.