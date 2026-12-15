# R147 | What nine can do for us

**The useful trick is to compare a stream with a delayed copy.** A six-bit counter can prove equality of two consecutive sliding 32-symbol states at a chosen separation. Nine works for this model's generated loop; the rule works at any delay. A digit sum can reject a mismatch but cannot prove a match.

This was an independent follow-up to Mike's arithmetic question. [Separate protocol](CASSETTE_NINES_PROTOCOL.md) | [Unchanged cursor study](CASSETTE_CURSOR_RESULTS_20261214.md) | [Inventory](../data/results/coupled_cassette/nines_20261214/inventory.json)

## Three different nines

**Decimal nine.** Folding finger $n$ leaves $n-1$ fingers to its left and $10-n$ to its right. The identity is $9n=10(n-1)+(10-n)$, so seven gives six tens and three ones. Casting out nines and digit-sum subtraction both follow from $10\equiv1\pmod{9}$: every decimal place has weight one modulo nine, and subtracting the digit sum leaves a multiple of nine.

**Encoding.** Our digits are IDs 0 through 64. The triple is $65^2 a+65b+c$. Modulo nine it reduces to $4a+2b+c$, not $a+b+c$. Modulo **64**, every place has weight one. For a 32-ID rolling window, remove the oldest ID and add the newest for the mod-64 sum; for the positional mod-nine residue the update is $(2h-4\,old+new)\bmod 9$. Those are cheap negative tests. Neither proves equality. For instance moving a 1 by six places in an otherwise zero window can preserve both sums and the positional mod-nine residue because $2^6\equiv1\pmod 9$.

**Time.** All 72 archived *serial* runs reach one primitive orbit up to rotation: `the some` followed by a space, nine characters including both spaces. The repeating full state is present before any speculative scheduling. Its nine ID values sum to 353, remainder 2 modulo nine. Consistently renumbering a vocabulary changes the arithmetic but preserves the sequence's period. There is no evidence of a base-ten mechanism, a universal nine law or a nine-cycle glass mode.

## Scheduling

For a cycle of length $p$, a full step of $s$ IDs visits $p/\gcd(p,s)$ distinct starting phases before returning. The last ID of a successful round comes from the target, so $s$ is guesses plus one. On this cycle the frozen draft makes one mistake: after a space and `so`, it predicts a space instead of `m`. Start just after that error at `som`.

| Guesses | Full advance | Phases if all passed | Actual starts before return | Misses on orbit |
| ---: | ---: | ---: | --- | ---: |
| 0 | 1 | 9 | 0 1 2 3 4 5 6 7 8 | 0 |
| 1 | 2 | 9 | 0 2 4 6 8 | 1 |
| 2 | 3 | 3 | 0 3 6 | 0 |
| 4 | 5 | 9 | 0 5 | 1 |
| 8 | 9 | 1 | 0 | 0 |

Two guesses plus a return and eight guesses plus a return both leave the troublesome position to the real target. With eight, `som` proposes `e the so`, the target supplies `m`, and the same key comes back. In [R138](../data/results/coupled_cassette/phrase_20261214/visits.csv) that occurred 395 times at full depth. The actual schedule shortens a round at a mismatch, which is why the coprime rows differ from their ideal orbits. The arithmetic describes alignment, not proof that a guess is right. [Phase table](../data/results/coupled_cassette/nines_20261214/phase.csv).

**Counterexample outside generation:** among 34,632 observed cursors, 235 states matched nine places earlier. **Every one matched one place earlier too.** Of the 361 cursors matching any lag 1 through 16, the shortest lag was one at 360 cursors and twelve at one. Nine was never the shortest. Repeated symbols produce many apparent periods. A delay-nine hit is not evidence of a primitive cycle of nine. [Delays](../data/results/coupled_cassette/nines_20261214/delays.csv).

## Exact cancellation

At each newly committed symbol $x_t$ and delay $d$, increment a counter if $x_t=x_{t-d}$ and reset it on a mismatch. Saturate at 32. Its value is the length of the consecutive equal suffix, capped at 32. Hence it reaches 32 **if and only if** every position in the current context matches the context $d$ symbols earlier. Include the prompt during initialization. No future or rejected ID counts. This requires values 0 through 32, or six bits per delay. Sixteen counters take 12 bytes beyond the stored history. One mismatch resets the evidence; a single repeated symbol does not authorize replay.

In wave terms the analogous operation is taking a difference against a delayed copy and detecting any nonzero residual. Opposing errors could cancel in a signed sum. Zero *sum* is not zero at every point. These tests use exact digital symbols, not a measured delay line, noise-free subtraction or a physical zero detector.

| Workload, delays 1-16 | All 32 symbols in parallel | Newest first, stop at first mismatch | Running comparisons |
| --- | ---: | ---: | ---: |
| Serial target, stop at first repeated state | 1,351,680 | 83,070 | 77,952 |
| Eight-guess schedule, check at round starts | 190,592 | 11,360 | 81,536 |
| Externally advanced text, check every symbol | 17,418,240 | 904,496 | 580,032 |

Units are individual symbol comparisons, not instructions or latency. For text the arithmetic saves 35.9% against early exit, not a 30x end-to-end speedup. When checking only after a group of guesses, early exit is substantially cheaper: it need not maintain all counters on every intervening symbol. For one known delay of nine on serial generation, the figures are 83,328, 40,556 and 4,836. The one-delay test is informed by this particular workload. All lag matches agreed with the direct full comparisons, including the prior 72 serial and 70 phrase early stops, preserving the 4,608 emitted IDs. For observed text only the exact current answer can be reused, not future writing.

**Why not use the checksum as the decision?** Among the 544,320 eligible text pairs, 3,924 were genuinely equal. A simple sum modulo nine also let through 71,005 unequal pairs; 53,238 of those had different next IDs. Base-65 positional modulo nine let through 62,925 unequal pairs, and modulo 64 let through 22,391. The latter still included 11,401 with different target answers. A last-symbol-only check left 80,688 unequal candidates. These are candidate pairs, not wrong outputs of the guarded controller. [Full counts](../data/results/coupled_cassette/nines_20261214/work.csv) | [Block checks](../data/results/coupled_cassette/nines_20261214/blocks.csv).

**Cost limit.** Hold all R141 target, control, history and other support prices fixed. Replace only the 1 pJ/bit full comparator work with seven bit comparisons per update plus counter storage at the earlier standby rate. Even free arithmetic saves at most **1.935 nJ/ID of 697.77** (0.28%) on serial generation with 16 lags, and **0.166 of 497.55** on the eight-guess example. Break-even incremental counter update prices are 114.38 and 9.36 pJ respectively. An extra 1 nJ operation per update loses both comparisons. The [sensitivity](../data/results/coupled_cassette/nines_20261214/costs.csv) is relative to parallel full comparisons, not proof of a gain over short-circuit software. Neither approach removes additional target calls beyond exact reuse.

**Decision:** use period and stride to explain or test schedules. For a dense stream, rolling equality is an exact, bounded alternative. At sparse checkpoints prefer testing the actual state on demand. Never authorize an output with a checksum or assume a universal lag of nine. No build recommendation.

## Reproduction

[Implementation](../analysis/cassette_nines.py) | [Tests](../tests/test_cassette_nines.py). Run `.venv/bin/python -m analysis.cassette_nines --output <fresh-folder>` with the same single-thread environment as the cursor study. The diagnostic verifies the previous inventory and reads the original traces; it does not repeat the CPU benchmark. The offline regression suite passed 494 tests including periods 1, 3, 8, 9, 10 and 16, deliberately broken cycles and unequal states with coincident residues.