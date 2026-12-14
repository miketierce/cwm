# R68-R76 | The direction left after cancellation | 2026-12-14

After [R63-R67](CASSETTE_RECEIVER_RESULTS_20261214.md), local `c535a5b`. [Lab diary](lab_diary_20261214_gap.md) | [Decision figure](../data/results/coupled_cassette/gap_read_20261214/gap.png) | [Input/output hashes](../data/results/coupled_cassette/gap_read_20261214/inventory.json)

**The two opposing inputs failed to cancel. The sign of what remained identified their order.** In the existing quiet interval after B, `10` left positive perpendicular projection Q and `01` negative Q. A different projection I separated these mixed pairs from `00` and `11` after a threshold change. Neither A, B nor C is supplied digitally to the wave decoder. Reversing Q, initially a deliberately broken control, turned out to be a useful command. It changes which way a differing digit votes while leaving ties alone.

This is a **simulation on archived response estimates**, not an observation of gates, byte ordering or memory on hardware. Inputs, control logic, short pulses and older-wave evolution are modeled. The 60 plate variants come from 20 rises and 10 grounded releases, each with two assumed lifetimes. They share disturbances and are not independent devices. The threshold and the extra operations were selected after inspecting this archive. Keep [fabrication on hold](WAVE_LOOKUP_DECISION_20261122.md).

![Pre-C field, read reversal, priority map and wrong winners at higher scatter](../data/results/coupled_cassette/gap_read_20261214/gap.png)

Panel A shows nominal current contributions from rest, 30 edge records, four turns and three placements, not measured triples. Panel B uses the two comparison outputs, not all four outputs, as denominator. Panel C compares each intervention to the normal run for the same input. Panel D counts wrong winner indices, including a correct byte selected at the wrong duplicate position.

## Setup

Keep the R62 centered periodic commands at 105,087.57 Hz. A occupies cycles 0-106, B 128-163, C 185-224 (end exclusive). The new signed four-cycle projection G ends at cycle 183, during the second 22-cycle quiet interval. I is its real part and Q its imaginary part. E ends at 224, L at 256 and D is L minus one third of held E. Pay another 224 idle cycles. Only an electronic bit preset changes at a word boundary. Motion continues. The current C tap of G is identically zero; an earlier C contributes through history. The same disturbed A and B are present at G, E and L.

[Gap reconstruction](../analysis/cassette_gap_study.py) uses the same archived least-squares sine/cosine/DC fits, reference and axes as E/L. Step start/end ages at G are 183/77 and 55/20 cycles. Reconstruct from rise and release separately. Each window can move independently by -1, 0 or +1 acquisition sample (1.28 us). Move the R62 paid-idle pole estimate to the actual earlier age; do not add a second first echo. The first older triple is explicit, the earlier prefix is bounded by absolute magnitude to infinity. Test all 64 predecessor/current pairs plus startup, and each of four fixed turns. Opposite choices of present C give identical G. The same single-pole electrical control uses its own frozen commands.

Hard conditions: independent gain 0.9-1.1 and phase equivalent to +/-0.25 us per launch. Common receiver reference +/-1 degree, independent G and L slips +/-1 degree and an extra +/-1 degree Q skew. Enclose rotation arcs, including interiors. Charge three quiet RMS per projection (quiet RMS 5.178151 mV), 2% of one calibrated level for each decision threshold, relative subtraction weight +/-5%, hold tau >= 10 ms through full retention and 1 mV additive hold error. For R71 onward the I threshold also has independent +/-5% scale tolerance. Bounds and actual counterexamples are different results. The shared switch still clears by only three ticks. Independent switch edges were not established.

Random runs use the R65 joint receiver at turn zero unless noted. They share gains, Gaussian launch phase, aperture placements and receiver perturbations across policies. Use real and imaginary parts of the same noisy G, independent later window noise, random endpoint phase signs and 10 ms hold in the joint arm. RMS noise is not a hard bound; there is no imposed worst-case level offset on these streams. Each arm feeds **its own selected result** into the next C. An error can be local to the launched triple, inherited from a previously wrong C, or accidentally cancel an earlier error. Count actual stage mismatches and final mismatches separately.

## R68-R70 | The first selector failed

[R68-R69 protocol](CASSETTE_GAP_READ_PROTOCOL.md). Mixed if abs(I) < one level, 238.036 mV. Choose E on UPDATE or mixed, D otherwise. Do not send XOR to the wave arm.

* [One-level screen](../data/results/coupled_cassette/gap_read_20261214/gap/summary.csv): 37/60 plate variants passed, equal margin +146.260 mV, mixed -32.118 mV. From rest the minimum was +19.778 mV. One preceding three-pulse command was enough to produce a wrong mixed classification in 21 variants; no equal classification failed. Cycle 21 passed 57/60, not a replacement for 20. The single pole and a memoryless electrical sum passed the one-level branch test.
* [R69 feedback](../data/results/coupled_cassette/gap_read_20261214/feedback/summary.csv): at 0.25 us RMS, 25/92,160 table and 31/183,660 program branch mistakes, yet 0/184,320 table decisions and 0/368,640 program stages wrong. At 0.5 us RMS: 3,859 wrong branches, 325 local and 891 inherited errors, 1,216 stages and 96/46,080 wrong finals. The digital selector had 414 stage errors and two wrong finals on the same higher-scatter draws.
* [R70 protocol](CASSETTE_GAP_OVERLAP_PROTOCOL.md). On a mixed pair E is correct under the hard challenge. To fail, the same drives must carry I outside the threshold and make D wrong. For each threshold side form its inside slack g and D's signed slack d, with full guards. If neither is separately proven, bound (g + d)/2 after combining each physical launch's complex coefficients. Strict positivity rules out simultaneous failure; a negative certificate is not a replay. There is no averaging in the receiver. [59/60 certified](../data/results/coupled_cassette/gap_read_20261214/overlap/cases.csv), eight of ten [ambiguous placements](../data/results/coupled_cassette/gap_read_20261214/overlap/overlap.csv) remained unresolved, all rise 13 with long tail, `000 -> 011` or complement. The 21 short examples with both C values made zero wrong output signs on those specific [42 challenges](../data/results/coupled_cassette/gap_read_20261214/overlap/challenges.csv).
* [Actual two-word failures](../data/results/coupled_cassette/gap_read_20261214/replay/words.csv): G cleared all eight wrong finals on the 40 saved R66 pairs. But choosing drives adverse to d + 0.5g produced eight new failures: all turns and both signs. Example, eight `000`, preset 1, then KEEP on `011`: turn zero, gap/E/L shifts +1/-1/+1, shared launch gains 1.1/0.9/0.9 on the crossing. I including noise was -237.333 mV at a 233.275 mV threshold. Gap slack -4.058 mV, D -4.464 mV. A wrong zero persisted through seven more KEEP stages. This rejects the original one-level selector even as a shortcut to the correct answer.

## R71-R73 | Use the residual

[Post-hoc protocol](CASSETTE_GAP_ORDER_PROTOCOL.md). The R68 mixed and equal bounds left an unclaimed threshold interval of 270.153-384.296 mV. Fix 4/3 of one level, 317.381 mV, with 301.512-333.250 mV scale endpoints before offset. Do not refit the launches, the times or the subtraction. Mixed if abs(I) is below the new threshold. The two input pairs that failed to disappear have opposite Q signs. [Decoder](../simulations/cassette_gap_order.py): each table entry is a signed voltage, return one if positive.

| Instruction | Mixed A,B | Equal A,B | Digital reference only |
|---|---|---|---|
| UPDATE | E | E | majority(A,B,C) |
| KEEP | E | D | C |
| GREATER | Q | D | majority(A,not B,C) |
| LESS | -Q | D | majority(not A,B,C) |

For comparison, a differing digit sets a new flag. Equal digits must keep the actual prior flag through D. Least-significant digits go first. C starts at zero for strict, one for inclusive order. No operand is complemented at launch. No digital bit is substituted for D in the plate runs.

**Hard screen:** [60/60](../data/results/coupled_cassette/gap_read_20261214/order/cases.csv) on the declared model. The weakest mixed threshold margin was +31.358 mV, equal +51.046 mV, direction on mixed +134.501 mV, E +51.268 mV and D on equal +55.172 mV. The [per-join table](../data/results/coupled_cassette/gap_read_20261214/order/pairs.csv) uses previous = 8 for startup. The new threshold and both endpoints cleared all [21 branch examples](../data/results/coupled_cassette/gap_read_20261214/order/branches.csv) and all [48 old and shared word pairs](../data/results/coupled_cassette/gap_read_20261214/order/replay.csv). These are matched adversarial replays, not holdouts.

**The reversal experiment.** [R72 balanced table](../data/results/coupled_cassette/gap_read_20261214/table/summary.csv), 0.25 us RMS joint arm, 92,160 triples, four answers each. The nominal decoder made zero errors. Removing Q made 46,080 errors. Reversing Q made **92,160**: both comparison signs flipped every time on `010`, `011`, `100`, `101` and nowhere else. Not one UPDATE or KEEP changed. Removing D made 69,120 errors on `001` and `111`. A disabled projection is zero, not the correct bit.

**[R73 programs](../data/results/coupled_cassette/gap_read_20261214/programs/summary.csv).** Six tasks per seed: both comparisons, a difference only at bit zero, equality, eight alternating overwrites and interleaved instructions. The nominal joint plate arm had 0/2,211,840 wrong stages and 0/276,480 wrong finals at 0.25 us RMS. Reversing Q on the LSB-only stream made all 46,080 first decisions wrong and all 322,560 subsequent decisions inherit them. At 0.5 us RMS the nominal joint arm made 52,285 stage errors and 8,732 wrong finals across the six tasks; LSB-only alone lost 3,010 finals.

**The full tolerance sweep did not pass the random criterion.** At the low threshold, aperture-only arm, 0.25 us RMS, seed 20268416 word 223, `10` on bit zero was mistaken for equal. Four long-tail rises (4, 9, 17, 19) shared the same B launch error of -0.893 us, outside the hard +/-0.25 us limit. [Four first errors and 28 inherited](../data/results/coupled_cassette/gap_read_20261214/reversal/endpoint.csv), four wrong finals. The same arm on LESS made six wrong branch choices without a wrong answer. Do not convert bounded margins into a Gaussian error guarantee.

## R74-R75 | Program the order

[Protocol](CASSETTE_REVERSAL_PROTOCOL.md). To test whether A precedes B, read -Q on mixed digits, reversing to +Q where one internal mask bit is set. Inverting the same position on two numbers changes their order there if and only if they differ. Thus the final comparison is `(A XOR key) < (B XOR key)`. No digital pre-XOR is used in the drive path. Key 0 gives unsigned order, 128 two's-complement signed order, and any other key gives order by unsigned XOR distance, **not** Hamming distance or numerical closeness. All 16,777,216 byte-pair/key combinations and 134,217,728 prefixes were checked digitally, not simulated as separate physical trials.

**Same incoming bits, same projections, different answer.** [255 versus 1](../data/results/coupled_cassette/gap_read_20261214/reversal/polarity.csv) matched G, E, D and C across all 480 paired stages. The sign-bit read alone changed. Example rise 13, long tail: I -48.918 mV, Q +339.158 mV. Unsigned 255 < 1 is false. Signed -1 < 1 is true.

[Winner scan](../analysis/cassette_winner.py): launch one challenger and the actual incumbent, eight stages with C preset zero; the selected flag chooses the next incumbent. On a tie retain the first position. No motion reset across comparisons or lists. The [same list](../data/results/coupled_cassette/gap_read_20261214/winner/lists.csv) `177 0 35 171 196 0 11 228` (seed 20268514, index 1) produced these winners:

| Order | Winner byte | Reason |
|---|---:|---|
| Unsigned | 0 | first of the two zeros |
| Signed | 171 | -85, the smallest signed value |
| XOR key 222 | 196 | 196 XOR 222 = 26, smallest XOR value |

[R75 results](../data/results/coupled_cassette/gap_read_20261214/winner/summary.csv). Three orderings on the same 192 synthetic lists. Each ordering has 11,520 plate-model replays. At 0.25 us RMS all 241,920 comparison flags and 34,560 winner indices were correct. Disabling mask control missed 11,280 signed and 9,360 keyed winners. **R75 still failed its strict gate**: five branch mistakes and 19/1,935,360 wrong intermediate flags. At 0.5 us RMS there were 30,454 wrong stages, 4,560 wrong comparison flags and 2,628 wrong indices (2,194 wrong values).

[Every primary error recovered at the next mixed pair](../data/results/coupled_cassette/gap_read_20261214/priority/recovery.csv). The 11 initiating mistakes share two times in seed 20268515. Tick 1894: five signed-path misses of a mixed pair, B -0.758 us. Tick 3348: six wrong direction decisions despite correct classification, A -0.920 us. Eight further errors inherited a wrong flag. A later, higher differing digit overwrote it. There was no error detector or retry. If only ties follow, the error can persist to the end, as in R73.

## R76 | A programmable priority bit

[Priority protocol](CASSETTE_PRIORITY_PROTOCOL.md). Use GREATER as a one-bit write operation. `10` writes 1, `01` writes 0, `00` and `11` retain C. LESS reverses the two writes, leaving retention alone. In this interpretation the last differing slot has priority. Equal is a driven instruction, not silence. The mixed/equal pattern is supplied to the reference only after generating A and B; the decoder sees neither those bits nor a priority index.

For every one of 256 slot patterns and both presets, run one ordinary stream and eight more with one slot reversed. Never inject the expected flag. The [example](../data/results/coupled_cassette/gap_read_20261214/priority/pattern.csv) `0x25` has active slots 0, 2, 5. Reversing slot 0 changes bits 0-1. Reversing 2 changes 2-4. Reversing 5 changes 5-7, so only 5 changes the final value. Reversing an equal pair has no effect.

* [Results](../data/results/coupled_cassette/gap_read_20261214/priority/summary.csv): bounded replay and 0.25 us RMS each matched every predicted A-write value, including 215,160 changed intermediate outputs and **30,600 changed finals**, no additional changes. Per slot the final counts were 120, 240, 480, 960, 1,920, 3,840, 7,680, 15,360. Exactly one reversal matters per nonempty pattern, neither preset changes for an empty pattern. These are 60 correlated models on 512 input words, not independent hardware trials.
* The first pilot used LESS as the default: the influence map passed but 1,936,440 stages disagreed with A. This exposed a polarity convention error. Reran both explicitly; the B-write control reproduced that count against A and had **zero** errors against B. In the table `stage_errors` and `final_errors` always score against A; `versus_b` and `finals_versus_b` score against B. Checking the map alone would have missed the inversion.
* At 0.5 us RMS, A-write across all nine passes made 40,281 wrong stages, 6,910 wrong finals and 1,436 mismatches in the predicted final-change map. The clipped test bounds just the 0.25 us Gaussian phase draws and read noise, not the full physical waveform. It is distinct from the analytical bounds and the unbounded stream.

## Costs and controls

The matched single pole could identify equal pairs but failed the Q sign and D hold. [Electrical comparison controls](../data/results/coupled_cassette/gap_read_20261214/order/electrical.csv) explicitly retain C on equal pairs. A lone sum cannot recover order. Putting sum and difference on one ideal complex channel missed the hard gate (-1.526 mV). **Separate sum and difference channels passed with +66.380 mV**, versus +31.358 mV on the plate. The separate control made 0/32,256 stage errors at 0.25 us RMS and only three wrong winner indices out of 576 at 0.5 us. A digital priority encoder or comparator and latch remains simpler. No material, energy or throughput advantage is shown.

* [Gap service](../data/results/coupled_cassette/gap_read_20261214/feedback/costs.csv): 17.752 us from the latest G end to nominal C start; G does not have to choose C. At least 387.591 us to the E endpoint. Charge two I thresholds, a branch bit, a Q sign test and a direction bit when comparing. On equal comparisons, still need E, its analog hold and L, subtraction and a final comparator. The simulated unselected projections are diagnostic, not free data used downstream. [Program ledger](../data/results/coupled_cassette/gap_read_20261214/programs/costs.csv) counts selected reads assuming the intended branch.
* [Winner ledger](../data/results/coupled_cassette/gap_read_20261214/winner/costs.csv): 480 cycles per stage = 4.568 ms; 36.541 ms/byte. Seven comparisons per list, 56 stages, 168 pulse selections, 112 gap projections plus two more projections per equal branch, 56 polarity choices, an eight-bit key, winner routing and index storage. Total 255.787 ms/list. With a late sample and the shared switch's earliest make, conservative time to the next **first** slot is 268,337 ticks (2,129.659 us), before unmeasured setup. This is not a measured deadline. A single priority result takes eight stages; the intervention map pays nine passes, not one.

## Reproduction

Use the local archive referenced by the manifests. No raw files are added. R69 seeds 20268314-316, R72-R73 20268414-416, R74-R75 20268514-516, R76 20268614. Launch/E/L draws +10,000, receiver draws `[seed + 10000, 65]`, G `[seed + 10000, 68]`, Q skew `[seed + 10000, 72]`. Reuse the frozen predecessor tables and a fresh directory. The [audit](../analysis/cassette_gap_report.py) verifies manifests, threshold orientation, signed polarity, winner indices and values, errors and the intervention pattern. [Nine archive-free tests](../tests/test_cassette_gap_read.py) added. 218 related tests passed; 84 input and 41 output hashes verified. Predecessor inventories unchanged.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_gap_study --output "$out/gap"
.venv/bin/python -m analysis.cassette_gap_programs --output "$out/feedback"
.venv/bin/python -m analysis.cassette_gap_overlap --base "$out"
.venv/bin/python -m analysis.cassette_gap_replay --output "$out/replay"
.venv/bin/python -m analysis.cassette_gap_order --base "$out"
.venv/bin/python -m analysis.cassette_order_table --output "$out/table"
.venv/bin/python -m analysis.cassette_order_programs --output "$out/programs"
.venv/bin/python -m analysis.cassette_reversal --output "$out/reversal"
.venv/bin/python -m analysis.cassette_winner --output "$out/winner"
.venv/bin/python -m analysis.cassette_priority --base "$out"
.venv/bin/python -m analysis.cassette_gap_report --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```