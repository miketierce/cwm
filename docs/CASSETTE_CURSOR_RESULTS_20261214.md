# R143-R146 | When the writer takes the rejected path

**A bad guess about the model can be a good guess about the user.** A local rule that copied up to two symbols following an earlier eight-symbol suffix saved 2,439 target calls over discarding speculative results at model disagreement. Of those net savings, 1,636 occurred at first-seen, nonperiodic inputs. All 34,632 suggestions matched the frozen model under every policy. This is a different job from [generating a continuation](CASSETTE_REUSE_RESULTS_20261214.md): the writer supplies the next symbol.

**Decision:** keep speculative results until the actual input rules them out, with an exact context check. Keep the selective, electronic copy rule as a control. No complete time win for the simulated material. The separate CPU sample does not establish a speedup over plain calls.

[Task](CASSETTE_CURSOR_PROTOCOL.md) | [Accounting](CASSETTE_CURSOR_SERVICE_PROTOCOL.md) | [Host protocol](CASSETTE_CURSOR_HOST_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/cursor_20261214/inventory.json) | [Period follow-up](CASSETTE_NINES_RESULTS_20261214.md)

![Successful speculative answers by whether the model would have pruned them, and net calls avoided under independent schedules.](../data/results/coupled_cassette/cursor_20261214/cursor.png)

Left: the dashed 50% line is the bare utilization needed to repay a half-price extra window before overhead or additional trip delay. Right: each policy is replayed independently. A hit changes where the next proposal starts. The green portion of a bar on the left need not equal the change in calls on the right.

## R143 | One exact answer per cursor

Replay 72 known R118 text blocks of 512 encoded symbols, 481 windows of 32 per block. The first 32 symbols are revealed initially, then one new observed symbol at a time. The correct answer is the target's first greedy ID at that cursor, not what the writer types and not the second ID scored by R141. Reset all retained data at block boundaries. Batching in the simulation is across independent blocks only.

On a miss the controller can ask the target to process the current state and several shifted windows built from guesses before the next input arrives. It returns the current answer immediately after that round. At the next request it serves a saved result **only** if the whole shifted 32-ID state equals the incoming state. A mismatch invalidates the remaining path. No result is returned just because a suffix matches. With greedy pruning, discard the speculative path at the first disagreement with the target; in the alternative, wait for the actual input. Both pay for every evaluated window, useful or not.

Example: at block 0, cursor 317, the text ends in `- Sec`. The target suggests `o`. The last matching eight-symbol suffix suggests `ti`. The actual next character is `t`, so the already evaluated answer for that new context is usable: `i`. When the writer types `i`, the next saved answer is `l`. Both agree with the target at the corresponding cursors. The first prediction was wrong about the target, yet two later calls were unnecessary. [Saved examples](../data/results/coupled_cassette/cursor_20261214/witnesses.csv).

The frozen ROM was compiled to agree with the model, not the writer. At all 34,560 eligible origins its first ID matched both 5,687 times, only the model 15,481 times, only the writer 1,673 times and neither 11,719 times. These are possible origins, not a schedule. The base alone had 1,695 writer-only matches. [Agreement census](../data/results/coupled_cassette/cursor_20261214/agreement.csv).

## R144 | Actual work

`word` uses R136's manufactured exception match and electronic word, `gate` speculates only on a correction but pays for every check, `base` follows the suffix table alone. `echo8` and `echo3` find the latest equal suffix in earlier requests in the same block, using only previously observed continuation symbols. The numeric depth is the maximum submitted guesses. `block` adds exact full-state memoization. A cache-hit response launches no further work.

| Policy | Target calls | Evaluated windows | Used shifted answers | Of which off greedy path | Exact memo hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh singles | 34,632 | 34,632 | 0 | 0 | 0 |
| Last 16 exact answers | 34,271 | 34,271 | 0 | 0 | 361 |
| All earlier states in block | 33,721 | 33,721 | 0 | 0 | 911 |
| Frozen draft, one, prune | 30,286 | 60,511 | 4,346 | 0 | 0 |
| Frozen draft, one, retain | 28,867 | 57,675 | 5,765 | 1,578 | 0 |
| Corrections only, one | 33,585 | 37,954 | 1,047 | 168 | 0 |
| Frozen draft, eight | 27,273 | 243,487 | 7,359 | 2,107 | 0 |
| Repeat eight, predict two, prune | 34,323 | 42,706 | 309 | 0 | 0 |
| Repeat eight, predict two, retain | 31,884 | 35,404 | 2,748 | 2,573 | 0 |
| Same plus exact block cache | 31,565 | 34,448 | 2,182 | 2,022 | 885 |

[All 35 policies](../data/results/coupled_cassette/cursor_20261214/verification.csv) | [Block totals](../data/results/coupled_cassette/cursor_20261214/blocks.csv) | [Pruned comparisons](../data/results/coupled_cassette/cursor_20261214/comparisons.csv) | [Novelty controls](../data/results/coupled_cassette/cursor_20261214/subsets.csv)

For `echo8_2`, 2,573 off-path answers were actually served. Replaying with pruning took 2,439 more calls: 68 blocks improved, four tied, none worsened. Net savings as a fraction of requests: 7.04%, paired 95% block interval [4.87%, 9.49%]. Among 33,031 globally first-seen inputs with no period 1 through 16, 1,746 off-path answers were served and net savings were 1,636. This mask is retrospective and does not alter the order or remove the preceding text needed for a prediction. It is not a fresh holdout.

## R145 | Full price and delay

Time is nonoverlapped modeled ms per exact response. The target costs 1 ms per invocation plus 0.5 ms per extra window. All alternatives pay controller, cache, comparison, output, startup and standby costs. Physical checks retain the complete 4.568 ms slot, signed 1 us aperture, monitor, readout, code dictionary and arbitration. The prior image was rechecked against direct lookup and the unchanged prior-motion guard; its dimensional and receiver failures remain. No physical measurement. The 4.568 ms ceiling is for the proposal stage, not an end-to-end guarantee.

| Warm path | Mean ms | p95 ms | Worst ms | nJ/answer, +500 | nJ/answer, +1,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh singles | 1.000 | 1.000 | 1.000 | 1,003.03 | 1,003.03 |
| Exact block cache | 0.974 | 1.000 | 1.000 | 980.09 | 980.09 |
| Repeat eight, predict two | 0.971 | 2.000 | 2.000 | 979.37 | 1,030.19 |
| Same plus exact block cache | 0.953 | 1.000 | 2.000 | 964.05 | 1,005.68 |
| Frozen draft, one, dense digital | 1.249 | 1.500 | 1.500 | 1,261.49 | 1,677.40 |
| Same, simulated junction | 5.049 | 6.068 | 6.068 | 1,286.55 | 1,702.47 |
| Initial correction only, simulated junction | 5.454 | 6.068 | 6.068 | 1,070.00 | 1,333.08 |

The fastest nominal policy (`echo8_2_block`) has no material selector. It saved 3,067 calls versus singles but only 184 evaluated windows. It cut modeled time by 4.69% (paired difference -0.047 ms, 95% interval [-0.067, -0.029]). First response 1.000043 ms; a speculative miss can double the wait. At full extra-window price the exact block cache is cheaper. The same frozen one-ID word via wired predicates or indexed lookup took 1.24946 ms; the simulated junction took 5.04928 ms. Optional 65-slot qualification took its mean to 5.05785 ms and first cold request to 302.99 ms. Keeping receivers awake for 1 ms raised warm energy to 1,757.73 nJ at +500.

**Round-trip sensitivity:** Add the same nonnegative delay per target call to every warm path. The best switches from `echo8_2_block` to `echo8_4_block` at 0.415 ms, then to `echo3_2`, `echo3_4`, `echo3_8` and dense `word_8` at 0.892, 3.088, 11.988 and 750.37 ms. These are model crossovers, not network tests. No junction wins at any delay because the matched electronic word path needs exactly as many calls. [107 bills](../data/results/coupled_cassette/cursor_20261214/costs.csv) | [2,000 paired resamples](../data/results/coupled_cassette/cursor_20261214/intervals.csv) | [Envelope](../data/results/coupled_cassette/cursor_20261214/envelope.csv).

## R146 | Measured digital control

Single-thread CPU on 12 evenly spaced blocks (5, 11, ..., 71), 5,772 synchronous requests each pass. Three rotated passes per policy. Mean is the sum of median block times divided by 5,772. Tail is the p95 of individual timed requests across passes. Measurements include the controller, not static construction or disk access. No simulated device times added.

| Host path | Mean ms | p95 ms | Throughput vs fresh, paired 95% interval |
| --- | ---: | ---: | --- |
| Fresh | 0.3350 | 0.369 | 1.000 |
| Exact block cache | 0.3315 | 0.375 | 1.011 [0.995, 1.038] |
| Frozen one, prune | 0.4175 | 0.522 | 0.802 [0.784, 0.818] |
| Frozen one, retain | 0.4010 | 0.517 | 0.836 [0.810, 0.857] |
| Repeat eight, predict one, prune | 0.3501 | 0.478 | 0.957 [0.924, 0.985] |
| Repeat eight, predict one, retain | 0.3308 | 0.470 | 1.013 [0.996, 1.037] |
| Same plus exact cache | 0.3293 | 0.462 | 1.017 [0.990, 1.064] |
| Repeat eight, predict eight | 0.3329 | 0.372 | 1.006 [0.981, 1.043] |

The two-guess modeled winner was not one of the eight predeclared CPU paths. The fastest observed host mean has a worse p95 than fresh calls, and its interval includes no benefit. The earlier 2.37x on looping generation does not transfer as a claim here. The timing sample and all 72 blocks are known data. [Trials](../data/results/coupled_cassette/cursor_20261214/cpu_trials.csv) | [Host summary](../data/results/coupled_cassette/cursor_20261214/cpu_summary.csv).

## Reproduction

[Controller](../analysis/cassette_cursor.py) | [Replay](../analysis/cassette_cursor_study.py) | [Prices](../analysis/cassette_cursor_cost.py) | [Host](../analysis/cassette_cursor_host.py) | [Tests](../tests/test_cassette_cursor.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_cursor_study --output "$out/cursor"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

Use a fresh destination, keep other benchmarks off the CPU and expect timing variation. All 2,520 block totals, 107 bills, six delay intervals and 288 host trials were checked independently. No hardware, network, new data or training.