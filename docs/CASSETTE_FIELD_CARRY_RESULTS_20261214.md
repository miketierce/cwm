# R55-R62 | When a wrong carry becomes an instruction

2026-12-14. [Previous decision](lab_diary_20261214_checked.md) | [Lab diary](lab_diary_20261214_field_carry.md) | [Inventory](../data/results/coupled_cassette/field_carry_20261214/inventory.json)

**One three-pulse program supports two conditional carry operations in the reconstructed 105.09 kHz model.** It can update the carry from two bits or keep the incoming carry. Timing alone failed. The working receiver uses the earlier signed projection to correct the later one. At the original 32-cycle separation with one additional idle frame, this changed the hard +/-0.25 us result from 14/60 to 60/60. It is a result about these archived response estimates and this receiver, not a physical logic demonstration.

![Short silence, the two complementary failures, the new decision boundary, and the cost of timing](../data/results/coupled_cassette/field_carry_20261214/carry.png)

## The operation

Three signs represent two operands A, B and the incoming carry C. Let $E$ be the signed projection over the last four cycles of the 224-cycle drive frame, and $L$ the four-cycle projection ending 32 cycles later. The drive uses no instruction bit. The electronic receiver selects the result:

$$
\text{UPDATE}=[E>0]=[A+B+C\ge 2],\qquad
\text{KEEP}=[L-E/3>0]=C.
$$

| ABC | UPDATE | KEEP |
|---|---:|---:|
| 000 | 0 | 0 |
| 001 | 0 | **1** |
| 010 | 0 | 0 |
| 011 | 1 | 1 |
| 100 | 0 | 0 |
| 101 | 1 | 1 |
| 110 | 1 | **0** |
| 111 | 1 | 1 |

The sign of the **same** early response that gives the wrong answer for KEEP on `001` and `110` tells us which way to move the late decision. For `001` it is negative, so subtracting a third adds evidence for 1. For `110` it is positive, so subtraction helps 0. We retained the analog value, not just the sign. The other six triples must survive the same subtraction. The new worst cases are no longer the two that suggested the rule.

In eight-stage programs the selected result actually sets the next C pulse. No circuit outside the model supplies the correct carry. The pack is driven by program operands; no outside quantity is a target or an input. An ideal electronic register with enable already solves this job cheaply. The question is whether a reproducible internal wave operation exists, not whether it is the cheapest implementation.

## Evidence boundary

- [R46-R51](CASSETTE_CONTINUOUS_RESULTS_20261214.md) supplied the pulse tables, two October captures and the delay model. For the 73,727.33 and 105,087.57 Hz programs, the later run supplies 20 rises per band, 8 and 10 grounded releases, each with two assumed old lifetimes (1x and 1.5x). Thus 56 and 60 correlated estimates, not different machines. The two filter estimates per band use the matched normalized single pole.
- The step differences reconstruct finite launches with integer phase and width settings. There are no recorded three-pulse programs. All displaced last-write endpoints used in the short code are present. Where the extended release records cover more of the **first older** launch than the old frame-truncated reader, the new calculation uses those differences. The later releases add one or two slots at the lower band and two at the higher band at a one-frame lag. The earlier R48 support label is retained separately. Missing older slots and the longer history use the prior continuation, not zeros. The paid idle arm extrapolates past the recording for earlier writes.
- Hard bounds: independent 0.9-1.1 gains, phase-equivalent timing on each drive, three quiet RMS projected noise per read and 2% of the old level scale in comparator offset. Both signs, four turns, every input triple. Timed bounds include 64 prior launches with independently chosen signs plus the infinite remainder. One fixed turn throughout each history. The actual two-window calculation applies the same gain and phase error to a pulse in both reads. RMS streams use Gaussian phase scatter and quiet noise, not the worst-case offset. Different models, controls and tasks reuse stimuli. Report counts, not confidence intervals for new devices.
- Earlier stages informed later ones. The rule and weights are post-selection. New seeds are independent of earlier stream seeds, **not** independent response validation. No tuning on the validation seed outcomes. [R50](CASSETTE_COMMUTATION_PROTOCOL.md) digital shared interlock remains a separate requirement. Launch phase error is not uncertainty in the projection endpoint.

## R55-R57. Store the last decisive sign

In a carry-only reduction from low bit to high bit, `00` clears the carry, `11` sets it, and a mixed pair must keep it. For unsigned comparison, take the carry of `A + ~B + 1`. The electronic controls matched all 131,072 byte-addition triples and 65,536 ordered comparisons.

**R55, [paired writes](CASSETTE_FIELD_CARRY_PROTOCOL.md).** Omit the carry pulse. Try three slot pairs and four phase steps. Even the best lower-band program at hard 0.25 us had only 68.091 mV of decisive motion against 92.875 mV of opposing-pair error, 29.899 mV of older motion and 18.719 mV of receiver allowance. The bound was -73.401 mV; a legal byte from rest reached -73.398 mV. No fixed schedule supported one propagation across the family. Every one of the 144 scheduled challenges produced an actual model error. Removing history or current inputs failed at least 8 of 32 one-step transitions per control. [Schedule results](../data/results/coupled_cassette/field_carry_20261214/pairs/summary.csv) | [Bytes](../data/results/coupled_cassette/field_carry_20261214/pairs/bytes.csv) | [Ablations](../data/results/coupled_cassette/field_carry_20261214/ablations.csv)

**R56, [make a mixed pair quiet](CASSETTE_QUIET_CARRY_PROTOCOL.md).** The local equality decoder knows only the present pair. It sends two equal signed slot launches on a decisive pair, none on a tie. Supply one initial sign by a paid preset. Read once at the end. Do not latch a carry in between. Both bands guaranteed one propagation with full-frame pauses, but neither guaranteed two. Four-cycle pauses guarantee all eight in the model, including the challenged older-write envelope.

| Hard 0.25 us | Full-frame byte | Four-cycle byte | Worst short margin | Filter short margin |
|---|---:|---:|---:|---:|
| 73.73 kHz, slots 0 and 1 | 0/56 | 56/56 | +273.750 mV | +233.396 mV |
| 105.09 kHz, slots 1 and 2 | 0/60 | 60/60 | +188.874 mV | +231.370 mV |

**R57, [continuous streams](../data/results/coupled_cassette/field_carry_20261214/programs/summary.csv).** At 0.25 us RMS the short code had zero wrong outputs in 516,096 lower-band and 552,960 higher-band modeled requests over additions, comparisons, LSB-only differences, equality, opposite presets and alternating overwrites. Full-frame random comparisons made 4,309/86,016 and 3,995/92,160 errors. Removing prior motion made 170,520 / 182,700 short-code errors. Removing the current write made 128,576 / 137,759. Losing one slot on final writes made none at 0.25 us RMS, but 151 higher-band errors at 0.5 us RMS. Losing the whole final write let an old sign through. A quiet command and a failed launch are not interchangeable: elapsed time and validity matter.

Random comparisons averaged 12.891 / 10.803 ms with four-cycle pauses. Each command still needs equality logic and timing selection. A preset and eight decisions cost 1-9 write frames, 2-18 selected trains and one final comparison. Time exposes how many pairs matched. A direct binary enable and a bit of state replace this reduction. [Bounds](../data/results/coupled_cassette/field_carry_20261214/quiet/summary.csv) | [Activity](../data/results/coupled_cassette/field_carry_20261214/programs/costs.csv)

## R58. Store a computation instead

[Replace the preset](CASSETTE_UNREAD_PROTOCOL.md) by the actual three-input sum at bit zero. Do not read it. Process the upper eight pairs as before. With $w$ decisive higher pairs the two-slot program costs $1+w$ active frames, $4(8-w)$ quiet cycles, $3+2w$ selections, eight pair decodes and one projection; the single-slot alternatives cost $3+w$ selections. The paid idle adds a full frame. The digital reference passed all 524,288 nine-bit triples.

This **failed** as nine-bit arithmetic. At hard 0.25 us no plate family retained the unread majority. In the higher-band tied case, individual slot strengths in one rise estimate changed from about 245 / 241 / 221 mV to 202 / 61 / 386 mV. The relative contributions changed; applying a common decay factor to all three would hide it. With an idle, paired overwrites retained +149.094 mV at the higher band, but first-only and second-only bounds were -154.804 and -55.967 mV. The failed last-write test in R57 did not license dropping one launch everywhere.

At 0.25 us RMS with one idle, higher-band random additions happened to make no mistakes. Random comparisons made 60. With tied upper bytes the model was wrong **23,040/92,160** times: every `001` and `110` (11,520 each), never another triple. That is the complete truth table of C. Removing the triple instead gave 46,200 wrong. Lower-band tied errors were 18,301/86,016, concentrated on `010` and `101`, not a reliable B. The filter made zero tied majority errors in both bands. [Bounds](../data/results/coupled_cassette/field_carry_20261214/unread/bounds.csv) | [Streams](../data/results/coupled_cassette/field_carry_20261214/cascade/summary.csv) | [Examples](../data/results/coupled_cassette/field_carry_20261214/cascade/examples.csv)

## R59-R61. Timing alone fails

[R59-R60](CASSETTE_TIMED_LOGIC_PROTOCOL.md) kept one waveform for both instructions. With one full idle and a 32-cycle delay, the higher-band UPDATE cleared +60.923 mV but KEEP fell to -37.874 mV, only 14/60 joint passes. The 46 failures were replayed, not inferred from loose bounds. Lower band: 0/56. The higher-band balanced table made zero errors in 184,320 decisions at 0.25 us RMS, but the feedback program missed 79 stages and 39 final bits. [Timing sweep](../data/results/coupled_cassette/field_carry_20261214/timing/curves.csv) | [Histories](../data/results/coupled_cassette/field_carry_20261214/timing/witnesses.csv) | [First programs](../data/results/coupled_cassette/field_carry_20261214/instructions/summary.csv)

[R61](CASSETTE_WINDOW_LOGIC_PROTOCOL.md) used the earlier `215522` archive alone to choose a KEEP center and its neighbors from 16 candidates. The [selection](../data/results/coupled_cassette/field_carry_20261214/nomination/ranking.csv) was 40 cycles with 23.092 mV minimum isolated signal, **before** noise and history. At 36 / 40 / 44 cycles with a fixed 492-cycle spacing the later `221306` run passed 54 / 29 / 57 of 60. Release 6 with the slower modeled tail fell to -93.920 mV at 40. The nominated center made 214 stage and 41 final errors on new 0.25 us RMS inputs. Do not pick its best neighbor retrospectively. [Window bounds](../data/results/coupled_cassette/field_carry_20261214/window/bounds.csv) | [Window programs](../data/results/coupled_cassette/field_carry_20261214/window/summary.csv)

## R62. Use the failure

[Fixed difference protocol](CASSETTE_DIFFERENCE_PROTOCOL.md). Compute the complex response to $L-kE$ for each slot before applying its shared disturbance. Bound the two noise terms by $3\sigma(1+|k|)$ and charge the offset once. The worst noise allowance increases from 15.534 to 20.713 mV at $k=1/3$. The decision is affine in the held weight for fixed inputs and disturbances, so both endpoints cover the full scalar interval. Every limiting history was checked by independently summing the two sets of delayed projections. The streaming executor instead keeps a rolling complex state.

| 105.09 kHz, paid idle, hard 0.25 us | Joint passes | Worst signed margin |
|---|---:|---:|
| Unchanged late read | 14/60 | -37.874 mV |
| Add a third instead | 0/60 | -158.844 mV |
| Subtract a third | 60/60 | +13.569 mV |
| Weight -5% relative | 60/60 | +17.327 mV |
| Weight +5% relative | 60/60 | +9.810 mV |
| Same receiver, single-pole filter | 0/2 | -173.206 mV |

The more conservative absolute-history margin at the high weight is +8.648 mV. In the worst earlier `001` challenge, rise 14 with 1.5x tail, the old noisy late decision was -37.874 mV. The early projection before noise was -347.376 mV. Subtraction, even with adverse early noise, moved this case to **+72.740 mV**. The [same 60 histories](../data/results/coupled_cassette/field_carry_20261214/rescued.csv) changed from 46 wrong to none. Re-optimizing the adverse inputs against the new receiver found the tighter +9.810 mV limit on `011`, rise 13, 1.5x tail, high weight. [All corners](../data/results/coupled_cassette/field_carry_20261214/difference/summary.csv) | [Drives](../data/results/coupled_cassette/field_carry_20261214/difference/witnesses.csv)

| Same program inputs, plain to corrected | Stage errors / 368,640 | Final errors / 46,080 |
|---|---:|---:|
| R60 replay, 0.25 us RMS | 79 to 0 | 39 to 0 |
| Fresh R62, 0.25 us RMS | 0 to 0 | 0 to 0 |
| R60 replay, 0.5 us RMS | 2,064 to 215 | 385 to 60 |
| Fresh R62, 0.5 us RMS | 1,171 to 614 | 155 to 168 |

The [paired replay](../data/results/coupled_cassette/field_carry_20261214/paired.csv) first matched every original plain stage. The fresh 0.25 us RMS controls made 10,867 stage errors for opposite sign, 157,020 for lost early, 185,520 disconnected, 77,640 fixed early, 127,080 fixed late and 117,660 with carry feedback disabled. Both weight endpoints were clean. The filter lost 2,588/12,288 stages. The two instructions disagreed exactly 23,040 times on 92,160 fresh balanced triples. **Fewer stage errors did not always mean fewer final errors** at the higher scatter. [All controls](../data/results/coupled_cassette/field_carry_20261214/feedback/summary.csv)

## Limits and decision

- One idle is not optional in the present bound: only 13/60 passed without it. The alternative spacing with ends at 36 / 40 / 44 cycles passed only 57 / 44 / 11 with subtraction. At hard 0.5 us only 58/60 arithmetic cases separated and none cleared the shared switch. At 0.25 us there are just three ticks of shared interlock clearance, not independent edge qualification. The result does not establish a broad timing window.
- Every stage pays 224 drive-frame cycles (106 / 35 / 39 active, two 22-cycle gaps), 32 LOW cycles and an additional 224 LOW cycles. **480 cycles, 575,520 counter ticks, 4.568 ms per stage, 36.541 ms per eight-stage program.** Three selections, one carry latch and comparator per stage. UPDATE uses one projection. KEEP needs two four-cycle projections, a held analog value for 304.508 us, subtraction, scale control and one selected sign. Late read to the next C slot is 3,891.992 us versus an assumed 200 us local allowance. Across the three fresh seeds, before duplicating response models, 6,144 stages cost 18,432 selections, 9,177 projections and 3,033 subtractions. [Ledger](../data/results/coupled_cassette/field_carry_20261214/feedback/costs.csv) mixes per-stage clock and timing columns with per-seed totals for stages, projections, comparisons and pulse selections. No calibration, hold drift, settling, feedthrough, energy or start-up measurement exists.
- The difference from a single-pole filter is the change in relative slot weights, not a general advantage over electronics. An electronic convolution with the same taps gives the same answers. The digital reference needs only an enabled carry gate and one state bit. KEEP in particular is cheaper digitally, and R62 **does** use electronic feedback between stages. R56's transient within-byte storage is a different result. Neither is a persistent memory.
- Keep the 32-cycle experiment as an internal logic reference only. Next test whether the two-window operation survives independent evidence about the read aperture, phase and hold error, and whether a simpler internal electrical implementation reproduces it with less work. Do not use outside signals as the task. The [November decision](WAVE_LOOKUP_DECISION_20261122.md) stands. No hardware, deployment, acquisition or order.

## Reproduction

From the research root with prior tables and the original local captures. Fresh destinations required. R57 uses 20267614-616, R58 20267714-716, R60 20267814-816, R61 20267914-916, R62 20268014-816. Each series uses three consecutive seeds and +10,000 for disturbances. The [new tests](../tests/test_cassette_field_carry.py) require no recordings. 201 cassette/lookup tests passed. Eleven stage manifests, 34 CSVs and the chart are covered by the inventory. Source hashes establish identity, not preregistration timestamps or independent experiments.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
base=$(mktemp -d)
py=.venv/bin/python
"$py" -m analysis.cassette_field_carry --output "$base/pairs"
"$py" -m analysis.cassette_quiet_study --output "$base/quiet"
"$py" -m analysis.cassette_quiet_programs --output "$base/programs"
"$py" -m analysis.cassette_unread --output "$base/unread"
"$py" -m analysis.cassette_unread_programs --output "$base/cascade"
"$py" -m analysis.cassette_timed_study --output "$base/timing"
"$py" -m analysis.cassette_timed_programs --output "$base/instructions"
"$py" -m analysis.cassette_window_logic --output "$base/nomination"
"$py" -m analysis.cassette_window_test --base "$base"
"$py" -m analysis.cassette_difference --base "$base"
"$py" -m analysis.cassette_difference_programs --output "$base/feedback"
"$py" -m analysis.cassette_field_report --base "$base"
"$py" -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```