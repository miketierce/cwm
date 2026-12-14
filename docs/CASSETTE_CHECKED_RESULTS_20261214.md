# R52-R54 | Can the pack check its own phase update?

2026-12-14. [Protocol](CASSETTE_CHECKED_PROTOCOL.md) | [Previous result](CASSETTE_CONTINUOUS_RESULTS_20261214.md) | [Lab diary](lab_diary_20261214_checked.md) | [Inventory](../data/results/coupled_cassette/checked_20261214/inventory.json)

**Use the direct electronic adder for this digital workload.** A remainder check recovered the right number in all 258,048 primary-band update requests across three transient-fault runs at 0.5 us RMS. It also accepted 6,462 of 16,128 faulted operations. A correct number is not a receipt for the launch, reference or timing. At the higher frequency a retry produced a wrong number with the right remainder. No tested policy met the whole contract. No fabrication.

These are offline calculations from previously explored long-drive records, not observed computation, observed faults or a measured cost advantage. The phase is an electronic register, not nonvolatile state in a plate. The [November workload decision](WAVE_LOOKUP_DECISION_20261122.md) stands.

![Errors, accepted invalid attempts, service lost on a repeated fault, and a wrong phase that propagates](../data/results/coupled_cassette/checked_20261214/checked.png)

## R52. Give the output a job

A proposed slow sequencer accepts a byte increment and a fine bit, adds them to its current phase, returns the wrap and keeps the low byte for the next command. Its phase is **not** the carrier that runs the adder. The 20 updates/s service target is a design assumption, not application demand. The [electronic reference](../simulations/cassette_checked.py) reuses a full adder for eight steps with a carry latch. It matched all 131,072 input triples and all 1,536 commands in the [three digital streams](../data/results/coupled_cassette/checked_20261214/streams/digital.csv).

Each seed supplies 32 starting phases and blocks of 16 independent random steps and fine bits. The [runner](../analysis/cassette_checked_study.py) feeds back the emitted carry at each bit, then the accepted phase at each update. One retry uses the original 17 bits with fresh disturbances. A second rejection withholds that result and inhibits the rest of the block. The next supplied start restores the digital phase only. No correct answer or fault indication enters the checker.

Use the R48 centered periodic source and receiver with 64 history frames. At 73,727.33 Hz use 20 rise and 8 release estimates, at 105,087.57 Hz 20 rise and 10 release estimates. Each has two tail assumptions. Releases lack a fully recorded first echo. Two single-pole electronic filter variants per band are controls. These are correlated reconstructions, **not** separate devices or independent fault trials. Launch gains vary from 0.9 to 1.1 with Gaussian phase-equivalent scatter and the archive-derived quiet noise. RMS streams assume whole pulses, not bounded jitter or proven switching.

Use seed + 10,000 for disturbances. Reserve two eight-frame draws per request, matched across policies. Unused draws do not decay the field or cost frames. Each actual attempt spans two complete rotations. Earlier failed attempts remain in the wave. This is a back-to-back activity test, not a claim that a 50 ms periodic idle has the same memory. The controller has no reset or free wait between attempts.

## R53. What can the checker tell?

- **Level:** latch a warning for readings within 0.25 normalized units of -2, 0 or 2, inclusive. Same measurement, no extra reference.
- **Mod 5:** start a three-bit register at four times the returned wrap. From bit 7 to bit 0 double it, add the two input bits, subtract the output bit, add the fine bit at bit 0 only and reduce modulo five. Reject a nonzero final remainder. There is no second exact sum.
- **Both:** reject on either condition. **Blind:** neither. Never retry a retry.

Let $a_i,b_i$ be the operand bits, $c_i$ the carry actually used (starting with the fine bit), and $n_i=s_i+2c_{i+1}$ the decoded count. Internal carries cancel in the sum:

$$
\widehat W-W=\sum_{i=0}^7 2^i (n_i-a_i-b_i-c_i).
$$

One wrong count contributes a signed 1, 2 or 3 times a power of two. None is divisible by five. All 96 single substitutions were checked. Multiple errors can cancel modulo five, as can a perfectly correct result produced without a required input. The identity is local to the phase actually supplied: it cannot repair an earlier bad phase.

Inject one update in each block, using each position twice per seed. With zero-based event number across blocks and seeds, remove slot `event % 3` or turn the reference 90 degrees on bit `event % 8`. For late feedback remove only the carry pulse on bit `1 + event % 7`. A transient does not recur on retry. Separately remove the same launch again on retry or use R48's broken-path control throughout. Only scoring sees the schedule. A skipped request never counts as an injection or a success.

### Primary results

73.73 kHz, 0.5 us RMS, 86,016 requested updates per row per fault. Within a cell the order is **missing pulse / reference / late carry**. Wrong includes inherited errors. Withheld includes both the rejected command and later inhibited commands. Invalid accepted is a separate count, not additional wrong answers.

| Policy | Wrong outputs | Invalid accepted | Withheld | Streams passing out of 168 |
|---|---:|---:|---:|---:|
| Blind | 24,676 / 26,634 / 29,893 | 5,376 / 5,376 / 5,376 | 0 / 0 / 0 | 0 / 0 / 0 |
| Level | 5,323 / 17,112 / 5,079 | 850 / 3,362 / 820 | 12 / 38 / 34 | 0 / 0 / 0 |
| Mod 5 | 0 / 0 / 0 | 2,512 / 2,144 / 1,806 | 0 / 0 / 0 | 0 / 0 / 0 |
| Both | 0 / 0 / 0 | 271 / 1,282 / 181 | 23 / 35 / 34 | 12 / 0 / 48 |

Level and both encountered 5,375 injections per transient because an earlier rejection prevented one update. Blind and mod 5 encountered 5,376. The screen requires no wrong or invalid accepted output, at least 99% of **requested** outputs exact in each 512-update stream and no service budget violation. Switching is a separate gate. On the blind missing-pulse stream, 21,810 of 24,676 wrong answers were locally correct additions to an already wrong phase. These counts cannot be compared directly to R49's independent byte pairs.

On clean primary streams, blind and mod 5 each delivered all outputs correctly. The level rule retried 31 correct answers and withheld 12 requests, failing one stream. At 0.25 us RMS the combined check still accepted 149 / 1,093 / 81 faulted attempts. Repeating the missing launch at 0.5 us RMS cost mod 5 **16,738** outputs and both **40,776**. On the broken path mod 5 delivered 3,416 wrong; both withheld all 86,016. Silence is not success.

The primary electronic filter also delivered every clean output with mod 5, but accepted 93 / 75 / 115 invalid attempts out of 192 per transient. Neither path solves validity. At stress, 0.5 us RMS, even clean blind streams produced 4,716 wrong plate updates and 16 wrong filter updates. The remainder policy had zero wrong on those clean streams but withheld 82 plate updates, passing 178/180 plate and 6/6 filter streams. The filter has only six streams per condition. At 0.25 us RMS both checks together passed all six stress-filter deadline streams, not all fault families.

[All 17,280 cases](../data/results/coupled_cassette/checked_20261214/streams/cases.csv) | [192 summaries](../data/results/coupled_cassette/checked_20261214/streams/summary.csv) | [First examples by failure type](../data/results/coupled_cassette/checked_20261214/streams/blocks.csv)

### The collision

At 105.09 kHz and 0.5 us RMS, seed 20267516, update 84, the inputs were 37, 150 and 1. Expected **188**. On rise 2 with the nominal tail the overdue carry at bit 7 changed count 1 to 2. The first answer, 316, was rejected. On retry there was no injected fault. Bit 2 read +1.95648 (count 2 instead of 3, worth -4). Bit 6 read -1.99013 (count 1 instead of 0, worth +64). The retry returned **248**. The difference of 60 passed mod 5. Both readings were near thresholds.

The next addition used 248, not 188. Its 468 was locally correct but the requested result was 408. The phase stayed 60 counts ahead modulo 256 until the next supplied start. Five response variants shared this same stimulus failure: 5 bad retries plus 55 inherited errors, **60/92,160**. They are not 60 independent causes. The combined policy delivered no wrong answers in this arm but withheld 8,456 outputs and accepted 764 invalid attempts.

The [independent audit](../analysis/cassette_checked_report.py) checked the command, phase, remainder, warning policy and disposition for all 4,880 saved example rows. It reconstructed the five failing streams by summing echoes at their physical ages instead of using the rolling state. All stream counts reconciled across 21,392 active frames. [First and retry decisions](../data/results/coupled_cassette/checked_20261214/collision.csv)

## R54. Charge the work

- The digital interface holds 17 original input bits and returns 9 result bits. The direct control uses two XOR, two AND and one OR operation per bit and retained carry. At a hypothetical one step per 126 MHz tick it would take 8 ticks, 63.49 ns. It has no carrier faults to inject. Digital logic faults are not modeled. This is not a measured clock or energy comparison.
- Each primary wave or filter attempt uses 8 frames, **2,556,664** carrier-counter ticks, 24 scheduled selections, 8 four-cycle projections and 24 threshold comparisons. Stress uses 2,148,608 ticks. Charge 156 table bits, 11 counter bits, plus slot and phase control, waveform driver, reference, receiver, carry and output storage. Commands lost after scheduling are still charged. Digitizing the projection instead requires at least 8 scalar conversions per attempt.
- Level adds 48 threshold comparisons per attempt for six extra boundaries per read and a sticky bit. Mod 5 adds three state bits and eight digit steps **after** the wrap. Checked policies add retry and inhibit bits and one decision tick. At one tick per step, primary mod 5 costs 20.291 ms per attempt, 40.582 ms for two. Total busy time divided by exact updates was 20.967 / 21.053 / 21.133 ms on primary transient streams at 0.5 us RMS. This ratio is not an availability or latency guarantee. The [cost ledger](../data/results/coupled_cassette/checked_20261214/costs.csv) charges retries but gives no execution credit to withheld results.
- The 50 ms budget covers this modeled work. It does **not** prove immediate feedback. For the split 32-tick shared interlock and 32 ticks of gate motion, earliest break and make relative to the nominal end of the last projection are the outer epoch minus 32 ticks, then minus/plus 16. Primary plate: -1 and +31 ticks. If break is preprogrammed and selection need only be ready by make, a nine-tick check leaves **22 ticks (175 ns)** for readout and setup. If the selection must be latched by break, there is no time. Stress plate make is at -77 ticks; filter makes are at -16 and -19. The earlier 200 us intra-word carry allowance is not a post-word decision budget. No extra delay or field decay is credited. These are conditional deadlines for this schedule, not a general impossibility result.
- The [hard bounds](../data/results/coupled_cassette/checked_20261214/timing.csv) are inherited from R50-R51, not refit to these streams. At +/-0.25 us the primary plate has +2.019 mV minimum arithmetic margin and **one tick** of pulse clearance; the filter has +87.994 mV and 12 ticks. This clearance is different from the selector decision budget. Independent edges fail. At +/-0.5 us none passes even the shared interlock.
- Calibration of three complex slot gains, receiver phase, scale and thresholds, settling, reference distribution, driver current, validity monitoring, idle draw and startup remain unmeasured. The 64-frame warm history represents other work, not a free cold start. A counter left on for a full 50 ms clocks 6.3 million ticks whether useful or not. Busy counts are lower bounds, not joules or a complete physical feasibility case.

**Decision:** stop optimizing this all-digital workload as a reason to build. The checker alone takes as many digit steps as the direct operation. Keep the causal failure as a regression example. To reopen this route require a concrete internal input or persistent state not already available as cheap bits, a matched electrical control, independent evidence of launch/reference/deadline validity and a paid, timed handoff. Do not tune a second modulus on update 84 and call it validation.

## Reproduction

From the research root with the original local captures and the prior committed result bundles. Use a fresh destination. The tests need no private captures. The inventory covers 48 source/input hashes and nine outputs, excluding itself. All 188 related tests passed.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=$(mktemp -d)
py=.venv/bin/python
"$py" -m analysis.cassette_checked_study --output "$base/streams"
"$py" -m analysis.cassette_checked_report --base "$base"
"$py" -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```