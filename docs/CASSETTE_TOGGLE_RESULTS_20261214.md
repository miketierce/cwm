# R77-R89 | Using a wrong sign to write a running state | 2026-12-14

Continuation of [R68-R76](CASSETTE_GAP_RESULTS_20261214.md), local `401bfe0`. [Diary](lab_diary_20261214_toggle.md) | [Figure](../data/results/coupled_cassette/toggle_20261214/toggle.png) | [Inventory](../data/results/coupled_cassette/toggle_20261214/inventory.json)

**An earlier decision can choose the polarity of the next operation.** This turns the last differing digit's priority into a running parity bit. The polarity and C paths can also carry different bits. An incorrect update order makes a copy instead of a swap. An inverted C connection that failed the swap truth table helps drive an eight-state cycle. Finally, a reversal that sent a reset to the wrong destination became a conditional write.

The strongest result is a simulation of **two writes from unknown starting positions**, not passive storage. A previous calculation chose the last command. All 46,080 modeled writes at 0.25 us RMS reached the position requested by the actual calculation. Three final values disagreed with the intended answer: two earlier votes were wrong and one subsequent transition slipped. The strict end-to-end gate failed. A simpler split electrical control had no primary errors. Keep [fabrication on hold](WAVE_LOOKUP_DECISION_20261122.md).

![State order, partial recovery, blind convergence and two sampled states](../data/results/coupled_cassette/toggle_20261214/toggle.png)

**Scope.** Synthetic internal inputs. No new acquisition, board, firmware or deployment. Long-drive edge projections from 20 rises and 10 grounded releases, each with two assumed tail lifetimes, produce 60 correlated plate models. Counts include replays on shared draws, not independent devices. No measured computation or physical bit retention. Here *position* or *phase* means a discrete index in a logical cycle, not acoustic carrier phase. The ring is clocked and continuously powered. Three electronic state bits, a temporary result, switches, signed projections, thresholds and a held value are part of it. Motion continues between commands but the same logic is specified to work from rest. Nothing here requires an older wave to store a bit across slots.

## Fixed conditions

At 105,087.57 Hz keep 106/35/39 drive cycles separated by 22 quiet cycles. A four-cycle gap reading ends at cycle 183 before C, using the in-phase I and quadrature Q projections. Mixed if abs(I) < 317.381 mV. On mixed, select the sign of +Q when P is one and -Q otherwise. On equal inputs use the sign of D = L minus held E/3, with E ending at 224 and L at 256. Pay 224 additional idle cycles. The launch program gets A, B, C; the wave decoder gets the projections and P, not a software pair comparison. A, B and C are driven even when one read is sufficient. The carry result drives subsequent launches, never the reference answer.

Recomputed the [R71 hard bounds](../data/results/coupled_cassette/toggle_20261214/bounds/cases.csv) and all 576 predecessor/control rows, including startup. Every one of 64 previous/current pairs and eight starts is covered for both polarities. The [two feedback wirings](../data/results/coupled_cassette/toggle_20261214/bounds/pairs.csv) simply choose among those already bounded cases. All four turns, each aperture shifted independently by -1/0/+1 recorded sample of 1.28 us, 0.9-1.1 launch gains, hard +/-0.25 us phase, +/-1 degree common plus relative slips and extra Q skew, three quiet RMS per projection, 2% level offsets, +/-5% gap threshold and held subtraction scale, tau >= 10 ms, 1 mV stored error. Keep the previous triple explicit and older motion absolutely bounded. Same [source assumptions](CASSETTE_GAP_ORDER_PROTOCOL.md). Minimum +31.358 mV, 60/60 plate variants. The single pole failed both variants. Separate electrical sum and difference with an electronic tie latch passed at +66.380 mV.

Three different questions: the analytical bound above, a replay clipping 0.25 us Gaussian launch phase and read noise to the hard limits, and unbounded 0.25/0.5 us RMS replays. The latter two use the R65 joint arm, turn zero, random discrete window placements, random endpoint slip signs, nominal thresholds, 10 ms hold and shared disturbances across arms. Only the clipped 0.25 us draw is scored in `bounded` rows. An RMS standard deviation is not a maximum. The hard claim also assumes correct digital connections and timely latches. No one measured setup, settling, launch validity or energy.

## R77-R79 | Yesterday's vote

[Protocol](CASSETTE_TOGGLE_PROTOCOL.md) | [State routing](../simulations/cassette_toggle.py) | [Programs](../data/results/coupled_cassette/toggle_20261214/programs/summary.csv) | [Interventions](../data/results/coupled_cassette/toggle_20261214/faults/summary.csv)

For an observed bit S, send C = S and P = S. The result is S toggled only on `01`. With P = NOT S it toggles only on `10`. Equal pairs preserve S through D, not an injected digital copy. `01` parity is parity of the set bits in `B AND NOT A` accumulated over each prefix. Both wirings matched all 2,097,152 byte/preset prefix checks **digitally**. On an unchanged field the alternate polarity changes the sign only when the branch is mixed. Each independent feedback path uses its own result thereafter.

* Random paired presets plus first-event, last-event, repeated, alternating and tie chains, both wirings: clipped 0/5,160,960 wrong stages. At 0.25 us RMS, 13 local misses, 39 inherited, 52 wrong stages, 13/645,120 wrong finals. At 0.5 us RMS, 243,724 wrong stages and 49,300 wrong finals. A second local mistake can cancel the first; the scorer checks the XOR of the local faults at every prefix. The [surviving examples](../data/results/coupled_cassette/toggle_20261214/programs/examples.csv) are not independent events. All primary failures used seed 20268714.
* Random forward target at 0.25 us RMS: 2/92,160 wrong finals versus 45,720 forced high, 45,721 forced low, 37,680 one slot stale and 45,902 without the C drive. A fixed-polarity priority operation is not parity.
* Fork each word from its matching live prehistory; flip one wire once and let all subsequent results feed back. All 256 mixed/equal position masks, both presets. At 0.25 us RMS, P alone changed 122,880/245,760 finals, exactly the mixed positions; C alone changed the other 122,880. Both together changed every final. The fixed priority control retained only 30,600, 30,600 and 61,200 respectively. A wrong bit is no longer erased by the next mixed pair. At 0.5 us RMS the forward final-change map missed 3,927, 4,797 and 3,235 respectively. A correct influence map by itself is not proof of correct data.

## R80-R81 | A failed swap copies

[Protocol](CASSETTE_EXCHANGE_BITS_PROTOCOL.md) | [Two-port truth table](../data/results/coupled_cassette/toggle_20261214/pairs/truth.csv) | [Three-register routes](../data/results/coupled_cassette/toggle_20261214/routes/summary.csv)

Prepare X and Y by actual earlier Q decisions. First read with (C,P) = (X,Y); second with (Y,X). A and B are the same command pair both times. The receiver sees neither operand directly. Retain original X until the second read, or deliberately replace X too soon with the new first bit H.

| A B | Buffered outputs | Immediate outputs | Invert second C only, buffered |
|---|---|---|---|
| `00`, `11` | X, Y | X, Y | X, NOT Y |
| `10` | Y, X | Y, Y | Y, X |
| `01` | NOT Y, NOT X | NOT Y, Y | NOT Y, NOT X |

Clipped: immediate writeback was wrong as a swap on 11,520/46,080 first applications but exactly matched its own copy rule. Inverting second C made 23,040 wrong first applications, **yet all 46,080 double applications restored the input**. A round trip does not identify the operation. At 0.25 us RMS the buffered and live paths each missed two first applications and two repeats. No claim of a universally correct copy operation.

Six buffered operations on three registers, then the same commands in reverse order, restored all 23,040 clipped runs. Same-order replay missed 12,600 finals, early overwrite 18,540. One forced sign error in an eligible operation left exactly one changed bit in all 18,900 clipped challenges. At 0.25 us RMS the ordinary inverse missed 3/23,040 finals and 21 intermediate state checks; all three involved release 6. The inverse is logical, not a reversal of physical motion.

## R82-R84 | The running state

[Protocol](CASSETTE_PHASE_RING_PROTOCOL.md) | [All 96 digital layouts](../data/results/coupled_cassette/toggle_20261214/ring/layouts.csv) | [Running code](../simulations/cassette_phase_ring.py) | [Phase results](../data/results/coupled_cassette/toggle_20261214/ring/summary.csv)

Use a third actual vote K to drive A and fix B = 0. Use the buffered connection with the previously wrong inverted second C. If K = 0 the two results H,T are X,NOT Y; if K = 1 they are Y,X. The code does not select on K digitally; K drives the launch, G makes the branch decision. Wire the next registers to H,NOT K,T. No per-step mask, index or correct state enters this loop. Of the 96 investigated wirings, 24 gave a single eight-state cycle. Freeze this one:

```text
position     0    1    2    3    4    5    6    7    0
K X Y      000  011  110  001  010  111  101  100  000
```

Eight prepared starts, 128 transitions each, three seeds. All 1,440 plate runs at 0.25 us RMS matched **184,320/184,320 transitions**; the clipped run did too. Untapped second C also has period eight but follows `02613754` instead of `03612754`, with 74,880 wrong positions and no failed eighth-step returns. At 0.5 us RMS the intended loop had 3,594 local slips, 101,286 wrong positions, 1,122 wrong ends and only 243 perfect runs. Every raw register pattern is valid, so membership detects nothing.

At each start, flip P, C or both for either read of one transition. At 0.25 us RMS all 46,080 [matched phase comparisons](../data/results/coupled_cassette/toggle_20261214/slip/cases.csv) including no-effect cases followed the predicted offsets for sixteen steps. At 0.5 us RMS 8,404 offsets disagreed. Reversing both paths on the second read always moved the ideal position by an **odd** offset relative to the ordinary next state. All offsets here are measured in logical steps modulo eight.

## R85-R86 | Partial recovery

[Protocol](CASSETTE_PHASE_READ_PROTOCOL.md) | [Wiring search](../data/results/coupled_cassette/toggle_20261214/readout/search.csv) | [Readout and feedback](../data/results/coupled_cassette/toggle_20261214/readout/summary.csv)

Search 4,096 fixed connections per bit. The three binary digits of the current position are obtained by three more votes with `(A,B,C,P)` set to `(Y,X,K,K)`, `(0,Y,K,X)`, `(X,K,Y,Y)` respectively. No lookup in execution. Motion from reads affects subsequent operations. The plain counter held the right state but made two wrong reads out of 47,520 at 0.25 us RMS. Seed 20269215, raw start 4, step 3, rises 4 and 9 with long tails: position 2 read as 6, B -0.868 us. The all-decision criterion failed.

Connect the **actual low vote** to both inversions of the second transfer. Every start enters `1 -> 5 -> 7 -> 3 -> 1` in one transition. That arm had zero wrong positions or reads at 0.25 us RMS. Force the low vote wrong once after step 8: all 1,440 moved to an even position, all returned to an odd position on the next transition, but only **720** recovered the original phase. At 0.5 us RMS the ordinary odd loop lost 522 final positions as read. Rejoining a set is not full phase recovery.

## R87-R88 | Blind convergence

[Protocol](CASSETTE_HOME_PROTOCOL.md) | [Complete reachable subsets](../data/results/coupled_cassette/toggle_20261214/home/graph.csv) | [Command results](../data/results/coupled_cassette/toggle_20261214/home/summary.csv) | [Forced errors](../data/results/coupled_cassette/toggle_20261214/home/faults.csv)

N advances normally. O reverses both second-slot paths if the low vote is one. A always reverses both, E does so on an even vote. S reverses **only polarity** on an odd vote. Without S the reachable subsets never have fewer than four members. With S the graph has 231 reachable subsets, including all eight singletons. Breadth-first search gives a shortest string of nine commands over these five choices. This is not optimality against other wirings or a direct digital load.

```text
fixed command     O S N O S N O S O
possible starts 8 4 4 4 3 3 3 2 2 1   -> position 3, raw 001
```

The fixed sequence consumes one actual low read plus two transfer slots per command, no phase table or knowledge of the starting state. Test seven prior histories (normal and six interventions), all eight starts, all variants and seeds, then read all digits, advance eight times and read again. At 0.25 us RMS 10,080/10,080 plate runs converged and stayed correct. Replacing S with N missed 7,560 targets; replacing O missed 6,300; ordinary advance missed 8,820. The split electrical path also passed. At 0.5 us RMS the plate missed 1,161 target states, 1,730 target reports and 2,267 states after the extra revolution. There were 740 runs where a correct destination hid an intermediate deviation.

Reversing only the ninth low decision sent **all 1,440 challenged starts to position 0** instead of 3, with correct convergence after a second paid sequence at 0.25 us RMS. This destroys previous state; it does not restore data. The first trial allocation was five slots short on the final two-pass fork. The scored run reserved 437 disturbance draws per stream, preserving the 49-slot control and 54-slot retry timelines.

## R89 | A computed write

[Protocol](CASSETTE_PHASE_WRITE_PROTOCOL.md) | [Running calculation](../analysis/cassette_phase_write.py) | [Results](../data/results/coupled_cassette/toggle_20261214/write/summary.csv) | [Trace examples](../data/results/coupled_cassette/toggle_20261214/write/traces.csv) | [Direct failure replay](../data/results/coupled_cassette/toggle_20261214/failures.csv)

For all 256 four-bit operand pairs in three shuffled streams, compute parity of `01` by four R77 votes. Retain this actual bit through the last command. One leaves the last O alone, zero reverses its low vote. Afterward neither advance nor read has a payload argument. Subsequent writes start from the surviving state. Read the low position bit after four steps and again after twelve. Ideal trajectories:

| Payload | Written position | Position at both later reads | Raw registers then | Reported bit |
|---|---:|---:|---|---:|
| 0 | 0 | 4 | `010` | 0 |
| 1 | 3 | 7 | `100` | 1 |

Y is zero in both final codes. Copying Y fails on 43,200 of 92,160 bounded read attempts. **K alone also distinguishes these two codewords at these two times.** This control does not rule out ordinary digital storage. The result demonstrates a particular active encoding and decoding, not a requirement for wave storage.

| Plate regime | Transactions | Wrong computed votes | Wrong destination vs actual vote | Wrong vs intended bit at 4 | Wrong at 12 |
|---|---:|---:|---:|---:|---:|
| Clipped | 46,080 | 0 | 0 | 0 | 0 |
| 0.25 us RMS | 46,080 | 2 | 0 | 3 | 3 |
| 0.5 us RMS | 46,080 | 2,085 | 6,243 | 6,694 | 10,759 |

The unbounded primary run also had five low-control read errors that did not change the requested destination. End-to-end **not** a pass. Directly summed 65 actual command contributions per slot over 171 affected slots; all 513 branch and polarity checks matched. All three bad endpoints used release 6, with two distinct disturbance times:

1. Seed 20269416, transaction 218, inputs 0 and 15. Four toggles should restore zero. The first `01` instead had Q +2.652 or +4.940 mV for the two lifetime assumptions. A/B errors -0.736/+0.661 us. The vote was one, position 3 was correctly loaded, and one came back both times.
2. Seed 20269415, transaction 227, inputs 2 and 3. Vote one and load 3 were correct. During the third advance, `10` gave Q -0.053 mV, A/B -0.736/+0.709 us. Position 5 went to 3 instead of 6, so both later reads returned zero. The readout reported the actual position correctly. These are not three failures of the read circuit.

## Costs and decision

[Feedback timing](../data/results/coupled_cassette/toggle_20261214/bounds/timing.csv) | [Ring timing](../data/results/coupled_cassette/toggle_20261214/ring/timing.csv). A slot costs 480 cycles, 575,520 ticks, 4.568 ms. From the latest L to the next earliest G aperture there are 3,832.325 us, to C make 3,890.095 us, and for feedback into A only 2,129.659 us. All exceed the modeled 200 us allowance. These are separate from the **three ticks** of shared switch clearance. Independent edge timing still fails.

Each slot pays three pulse selections, two G projections, two I thresholds, Q sign and polarity routing; ties add E and L, a held analog value, subtraction and comparator. R77 needs a feedback bit. R80 buffered swap needs old X and Y plus a temporary bit. The ring retains K,X,Y and one temporary bit, not a material-only state. A transition costs 9.135 ms, an eight-step revolution 73.082 ms. Reading all bits before every transition takes five slots (22.838 ms). Nine synchronization commands take 27 slots (123.326 ms), not nine pulses. A second pass costs another 27. R89 needs an additional payload latch through the command and 57 slots per transaction: four compute, 27 load, 24 advance and two low reads, 260.354 ms. Three initialization votes per continuous stream are extra.

The split electrical control did the same 768 write transactions at 0.25 us RMS with zero errors; the single-pole path lost 797/1,536. A digital parity accumulator, three-bit counter or direct register load is cheaper. Do not infer a performance advantage. Next internal test: do any of these operations **require** previous wave motion when the same electronic latches are preserved? Use a matched zero-history control and the complementary test of removing the electronic state path. Preserve failing Q histories; do not tune on them as if they were unseen data.

## Reproduction

Use the local archived inputs in the manifests and a fresh output root. R78 20268714-716, R79 20268814, R80-R81 20268914-916, R83 20269014-916, R84 20269114, R85-R86 20269214-216, R87-R88 20269314-316, R89 20269414-416. R77 and R82 also use deterministic enumeration. Launch and noise seed +10,000, receiver/G/skew generators as in R65/R69/R72. [Audit](../analysis/cassette_toggle_report.py) verified 104 input and 48 output hashes. 230 cassette and lookup tests passed, including [12 new archive-free tests](../tests/test_cassette_toggle.py). Previous three inventories unchanged. No raw archive added.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_toggle_study --output "$out/bounds"
.venv/bin/python -m analysis.cassette_toggle_programs --output "$out/programs"
.venv/bin/python -m analysis.cassette_toggle_faults --output "$out/faults"
.venv/bin/python -m analysis.cassette_exchange_bits --output "$out/pairs"
.venv/bin/python -m analysis.cassette_unroute --output "$out/routes"
.venv/bin/python -m analysis.cassette_phase_study --output "$out/ring"
.venv/bin/python -m analysis.cassette_phase_slip --output "$out/slip"
.venv/bin/python -m analysis.cassette_phase_read --output "$out/readout"
.venv/bin/python -m analysis.cassette_home --output "$out/home"
.venv/bin/python -m analysis.cassette_phase_write --output "$out/write"
.venv/bin/python -m analysis.cassette_toggle_report --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```