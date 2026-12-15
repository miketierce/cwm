# R148-R150 | Do the cursors meet before the job ends?

**The two-speed rule is Floyd's cycle-finding algorithm.** It applies to the frozen greedy generator, but the first meeting would occur at ID 72, 90 or 108. Every job stops at 64. Running an independent slow cursor added 2,232 model evaluations and saved none.

**The useful variation here is to hold the slow cursor at the beginning of the last verified round.** Compare that complete state to the one actually reached. At depth eight this found every useful return found by the previous 16-state search with 506 instead of 5,956 full comparisons. It did not work at the other depths. All 70 successful returns were nine positions apart. This is a consequence of this proxy's loop and schedule, not a general speedup.

[Previous work](CASSETTE_NINES_RESULTS_20261214.md) | [Cycle protocol](CASSETTE_TWO_CURSOR_PROTOCOL.md) | [Cost and checkpoint protocol](CASSETTE_TWO_CURSOR_SERVICE_PROTOCOL.md) | [Differential protocol](CASSETTE_DELAY_COMPARE_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/two_cursor_20261214/inventory.json)

![The two-speed cursor would meet after the service deadline. Checking the start of the preceding verified round at depth eight saves the same target calls as checking 16 states.](../data/results/coupled_cassette/two_cursor_20261214/meetings.png)

Left: only the shaded projections extend beyond the real job. Right: checks are complete 32-ID comparisons, excluding index maintenance, which is charged separately. All branches returned the same 4,608 serial IDs on the known 72 prompts. These are offline evaluations and modeled costs, not new measurements of time or power.

## R148 | Two speeds

Let $S_t$ be the last 32 committed IDs after $t$ generated IDs. Here the model always restarts its position numbering and uses deterministic greedy selection. If $S_i=S_j$ for $i<j$, the next IDs must match, so the next states match too. This proves the intervening segment repeats. We can copy it to finish this job without discovering the cycle's entry or its shortest period. The proof does not hold with untracked positions, sampling, a changing model, other hidden state or externally chosen inputs.

Floyd advances one cursor by one step and the other by two. After $k$ turns it checks $S_k=S_{2k}$. The slow cursor must already be inside the loop and the separation $k$ must be a multiple of its period. For entry $\mu$ and period $\lambda$, the first positive fast position is

$$2\lambda\max(1,\lceil\mu/\lambda\rceil).$$

Here the transient lasts 31 to 52 IDs, then the primitive period is nine. Example: the first repeat from entry 31 is at 40, but the first usable multiple for the slow cursor is 36, so Floyd meets at 72. The projected fast positions are 72 for 53 prompts, 90 for 12, and 108 for seven. No real job was lengthened to manufacture a success. Reading the slow cursor from prior output avoids a second target calculation but requires history. Advancing both independently used 31 extra calls per prompt, omitting a useless check after the last ID.

| Serial check | Prompts caught | Paid target calls | IDs copied | Full comparisons |
| --- | ---: | ---: | ---: | ---: |
| None | 0 | 4,608 | 0 | 0 |
| Floyd, independent | 0 | 6,840 | 0 | 2,232 |
| Floyd, read history | 0 | 4,608 | 0 | 2,232 |
| Brent | 19 | 4,152 | 456 | 4,099 |
| Fixed lag nine, known control | 72 | 3,180 | 1,428 | 2,604 |
| Last 16 states | 72 | 3,180 | 1,428 | 42,240 |
| Latest matching character, then verify | 72 | 3,257 | 1,351 | 2,659 |
| Latest matching triple, then verify | 72 | 3,180 | 1,428 | 2,177 |

Brent holds one checkpoint and moves it at positions 1, 3, 7, 15, 31, 63, ... . The checkpoint at 31 works only on prompts already in the loop there. The short-key alternative uses content to **nominate a delay**, not approve a replay. Of 2,177 triple candidates, 2,105 were false matches. A later partial match can hide an older true one; a synthetic test exercises this. A full-state dictionary also saved 1,428 IDs but needs full tags. On a synthetic period 17 the last-16 check missed the loop, Floyd found it at 34 and Brent at 48. Neither algorithm is intrinsically inferior; the finite horizon matters.

[All schedules](../data/results/coupled_cassette/two_cursor_20261214/generation.csv) | [Per prompt](../data/results/coupled_cassette/two_cursor_20261214/prompts.csv) | [Paired uncertainty](../data/results/coupled_cassette/two_cursor_20261214/uncertainty.csv)

## R149 | Let the verifier set the pace

After a speculative round, the actual advance is the accepted prefix length plus one real correction or successor. Save the old boundary. Compare it with the **committed** new boundary, not the proposed end. If equal, the verified segment between them is sufficient. The last-round variant was added after inspecting the first batch comparison. It requires no fixed lag or suffix directory. It can miss any loop longer than one advance or poorly aligned with the chosen starts.

| Maximum guesses | No check | Compare last round | Latest triple + full check | Last 16 states |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2,590 | 2,590 | 1,772 | 1,772 |
| 2 | 1,655 | 1,655 | 1,163 | 1,163 |
| 4 | 1,156 | 1,156 | 857 | 857 |
| 8 | 678 | 508 | 508 | 508 |

Entries are total charged target calls. Among eight-guess rounds the last-round method saved 170 [157, 183] calls and copied 1,204 IDs. That is **the same** 508 calls as R141, not an additional saving over that result. The last two prompts finished before another check could help. The comparison count fell 91.5% versus R141. A triple directory used only 288 full comparisons, but required 3,386 index writes. The fixed-nine control used 360 comparisons. All of these had 220 word loads, 3,488 submitted guesses, 3,996 evaluated windows and 592 discarded windows. Intervals resample the same 72 known prompts in 2,000 paired draws and do not quantify generalization.

Floyd saved nothing even if the watch inspected every committed ID. Brent saved nothing at round boundaries but saved 57 calls and copied 397 IDs with intermediate inspection. The original 16-state check gained nothing from extra checks. The trace first executes the complete frozen verifier. For each candidate stop, charge the exact prefix of whole issued calls. A mid-round meeting is checked again at the paid boundary. No speculative window is refunded or used as loop evidence.

**Cost.** For the eight-guess aperture reader, replacing R141's 16-state check by the last-round comparison reduced total local bytes beyond the selector from 29 to 22, including the last-word register. At the +500 nJ window price, total modeled nJ per verified ID fell from 497.55 to 497.17, about 0.075%. The matched wired and indexed paths were 496.00 and 496.06. Time remained 0.707 ms/ID versus 0.489 wired. At the more conservative +1,000 nJ price the corresponding last-round estimates are 875.64 versus 874.48 wired. Counts of comparisons are not speed or power measurements. [All prices](../data/results/coupled_cassette/two_cursor_20261214/costs.csv).

### External cursor

On 34,632 R143 writer-driven requests, an exact return can supply the **current** suggestion. The next transition belongs to the writer. Floyd selected nine reuses, Brent 63, last-round 360, last-16 361, triple nomination 512 and the full-state dictionary 911. No unsafe continuation was used. Among 908 dictionary hits with another request available, the next input differed 61 times and copying the earlier next suggestion would have been wrong 58 times. At block 13 positions 119 and 120 the same state suggests `t`; the earlier next input was a space and the new one a newline. The suggestion after that newline is `B`, not `t`. This is why the earlier [rejected-path rule](CASSETTE_CURSOR_RESULTS_20261214.md) waits for actual input.

[Writer totals](../data/results/coupled_cassette/two_cursor_20261214/writer.csv) | [Blocks](../data/results/coupled_cassette/two_cursor_20261214/blocks.csv) | [Divergences](../data/results/coupled_cassette/two_cursor_20261214/divergence.csv)

## R150 | Can motion detect the change?

Test one symbol pair at a time for R147's known lag-nine **rolling** control, not the full tag of the previous section. The old IDs are retained and regenerated electronically. The passive calculation uses the same 65 square drawings and the R121 fundamental-mode spring law extrapolated to a 65-part junction. Apply two uniform, opposite cosine drives. Read the mean velocity in the last millisecond of a 4 ms burst. The useful electronic score is $\sqrt{2\,\mathrm{mean}(v^2)}$; the signed mean missed every one of the 4,160 changes. Pooling untagged positions before squaring also fails: exchanging two symbols can give exactly zero. Keep the order and accumulate comparisons, not signed sums.

Use the predeclared level $1/\sqrt{2}$ after an optimistic 65-fold gain **before** the receiver error. Native mean levels are divided by 65 but the +/-0.02 reading error is not. For matching frequencies bound the largest phasor difference, including +/-10% launch, 2% hidden per-drive transfer and +/-0.25 us source phase. For unequal tones, steady responses are orthogonal on the integer-cycle aperture. Bound the finite turn-on via the exact exponential integrals for any phase. Add the worst decayed earlier releases over slots at least 4.568 ms apart. The following are bounds, not distributions.

| Control | Equal upper | Different lower | Certified equal / 65 | Certified different / 4,160 |
| --- | ---: | ---: | ---: | ---: |
| Direct electrical tones | 0.5053 | 1.2273 | 65 | 4,160 |
| Amplified junction Q 150 | 0.6171 | 0.7817 | 65 | 4,160 |
| Amplified junction Q 300 | 1.1200 | 0.8669 | 0 | 4,160 |
| Amplified junction Q 600 | 3.4574 | -0.8324 | 0 | 0 |

* At native Q 300, equal IDs 7/7 and unequal IDs 7/12 can both read 0.002252 with legal offsets, below threshold 0.010879. That rules out a guaranteed decision from that scalar, even with a different classifier. At gain 65, a low residual at Q 300 certifies equality **under the assumed working drives**. But equal IDs 64/64 with gains 0.882 and 1.122 and opposite phase errors can read 0.76687 above the 0.70711 threshold. A high residual is not proof of change. Two disconnected sources also look equal; that fault lies outside the guard.
* The lower Q result came from the predeclared stress, not a search. At Q 150 the earlier-motion allowance falls from 0.326 to 0.0132 while the unequal response still clears threshold. **For detecting a new difference, forgetting the previous one can help.** The guarantee assumes fixed nominal dimensions and ideal preamplification; it does not include unknown loading, independent errors per plate, added transducer modes or amplifier noise ahead of that gain. At Q 300, adding 0.5% mass caused 1,308 actual missed changes. Losing a conservative bound alone is not proof of an error.
* Both Q 150 and Q 300 gave the right first returns on all 72 archived trajectories in both the nominal and opposed-error examples, with old motion propagated between comparisons. Each case used 4,836 checks, including 23 prompt comparisons per stream. The high-Q counterexample was not exposed by these trajectories. A separate real spring matrix evolution checked consecutive unequal then equal drives at Q 150.

[Bounds and stresses](../data/results/coupled_cassette/two_cursor_20261214/change.csv) | [Witnesses](../data/results/coupled_cassette/two_cursor_20261214/witnesses.csv) | [Carry replay](../data/results/coupled_cassette/two_cursor_20261214/carry.csv) | [Equal-work cost](../data/results/coupled_cassette/two_cursor_20261214/change_costs.csv)

**No build.** At equal serial work (3,180 target calls, 4,608 IDs) the seven-bit electronic comparison and counter cost an illustrative 0.690 ms and 696.44 nJ per ID. Direct tones take 1.740 ms and 703.79 nJ. The amplified plate path takes 5.484 ms and 713.96 nJ even assuming the ideal gain is nearly free. It has to regenerate the old ID and pay one slot for every comparison. This is a separate schedule from the eight-guess price above. No evidence of acoustic storage, measured hardware gain or an improved complete module.

## Reproduction

[Controller](../analysis/cassette_two_cursor.py) | [Service and runner](../analysis/cassette_two_cursor_study.py) | [Differential model](../simulations/cassette_delay_compare.py) | [Cycle tests](../tests/test_cassette_two_cursor.py) | [Motion tests](../tests/test_cassette_delay_compare.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_two_cursor_study --output "$out/two_cursor"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

The runner refuses an existing destination. All 11 numeric tables matched between dry and archived runs; 3,816 prompt records and 152 bills checked. 525 offline regression tests passed. No new data, training, firmware, network or powered work.