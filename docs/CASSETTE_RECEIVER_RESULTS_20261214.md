# R63-R67 | A new carry meets an old field | 2026-12-14

Continuation of [R55-R62](CASSETTE_FIELD_CARRY_RESULTS_20261214.md), local `15ed061`. [Diary](lab_diary_20261214_receiver.md) | [Figure](../data/results/coupled_cassette/receiver_20261214/receiver.png) | [Inventory](../data/results/coupled_cassette/receiver_20261214/inventory.json)

**The unmodified KEEP receiver fails after an independent carry preset. All 40 transitions reachable from a correct preceding decision pass.** The difference matters because a preset changes the carry bit but does not clear the previous motion. Six of the other 24 joins failed, all ending in `011` or `100`. Actual two-word replays reproduced all six. A separate, post-hoc receiver rule avoided them without changing the three pulses for any given input: if A and B differ, their majority with C is already C. Read E in that case, even on KEEP.

This is an **offline simulation**, not a measured operation. Inputs are synthetic. The 60 plate variants are 20 archived rises and 10 grounded releases, each with two assumed tail lifetimes, not 60 independent devices. The same recordings informed earlier choices. The tests do not establish an advantage over electronic logic. [Fabrication stays on hold](WAVE_LOOKUP_DECISION_20261122.md).

![Window shifts, preset-only failures, bounded margins and high-scatter errors](../data/results/coupled_cassette/receiver_20261214/receiver.png)

## R63 | Phase and charge

[Fixed protocol](CASSETTE_RECEIVER_PROTOCOL.md). At 105,087.57 Hz, retain the centered periodic A, B, C pulses of 106, 35, 39 cycles separated by 22 quiet cycles each. Use a fixed starting turn (all four tested in bounds). UPDATE = majority, read the sign of E at the drive end. KEEP = C, read the sign of L minus one third of held E; L ends 32 cycles later. Both projections span four cycles. Pay another 224 idle cycles per stage. Never supply a correct carry to a receiver. All 186 R62 control records (62 models times three weights) matched at zero displacement.

The [receiver model](../simulations/cassette_receiver.py) rotates the E axis by a common angle and L by that angle plus a relative slip. For each bounded rotation the endpoints and the intersection of their tangents enclose the continuous arc. The result is affine in each complex rotation separately with the others fixed. Evaluate the enclosing vertices for a conservative bound; only actual unit rotations supply a replay. Combine the two complex contributions of each launch before imposing its independent 0.9-1.1 gain and hard +/-0.25 us phase error. The same disturbance reaches both reads. Preserve R62's 64 prior launches plus an infinite tail remainder. A negative bound alone is not an observed error.

Let w be the subtraction weight, r = exp(-hold/tau), q = 5.178151 mV the previous four-cycle quiet RMS and h the maximum additive error at the held value. UPDATE charges 3q; KEEP charges 3q(1 + w r) + w h. Both also charge 2% of the calibrated level. Early noise leaks with E, stored error is added after leakage and before subtraction. Test the independent endpoints for w and r; include no droop. Hard primary: +/-5% relative weight error, +/-1 degree common and +/-1 degree additional slip, tau >= 10 ms and h = 1 mV. These are stipulated stresses, not measured tolerances.

| Centered apertures, plate | Models passing | Worst signed margin (mV) |
|---|---:|---:|
| Nominal R62 | 60/60 | +13.569 |
| Weight tolerance only | 60/60 | +9.810 |
| Weight and common phase only | 60/60 | +6.019 |
| Weight and relative slip only | 60/60 | +5.866 |
| Weight and both phase errors | 60/60 | +2.039 |
| Weight and hold, tau >= 10 ms or >= 1 ms | 60/60 | +9.460 |
| Full primary, original windows | 60/60 | +1.689 |
| Weight and both phase errors at +/-5 degrees | 58/60 | -29.997 |

The minimum in the hold-only screen used **full retention**. On the limiting `011`, E points in the same direction as the desired C. Keeping more of it can hurt when subtracting. This does not imply that a leak always helps: on the two minority cases the subtraction is doing useful work. [Component results](../data/results/coupled_cassette/receiver_20261214/bounds/summary.csv) | [Individual trials](../data/results/coupled_cassette/receiver_20261214/bounds/cases.csv)

## R64-R65 | Shift the apertures

[Reproject the edges](../analysis/cassette_aperture.py) with the archived sine/cosine/DC fit and fixed drive reference at 781,250 samples/s. Shift E and L independently by -1, 0, +1 sample (1.28 us). This moves the window, not the carrier or the pulse. For the last slot at zero release age keep the R62 pre-edge anchor (zero on rise, steady estimate on release). A positive shift includes one post-edge sample: add the change in the straddling fit relative to the fit ending at the edge. A nonpositive age has no post-edge contribution. This is a step-superposition estimate, not a capture of the short three-pulse command. Zero shift reproduces both complex R62 readings. Use the R62 pole for the paid-idle history, including fractional age; the matched electronic filter uses its analytic envelope, clipped at zero age. Neither the older field nor an analog hold was measured here.

| All nine placements, plate | Models passing | Minimum (mV) |
|---|---:|---:|
| Shift only, exact one third | 59/60 | -2.531 |
| Shift and weight | 59/60 | -6.623 |
| Shift, phase and hold, exact one third | 59/60 | -11.064 |
| Full joint | 58/60 | -15.157 |

Both failing variants use rise 13 (zero-based), with 1x and 1.5x tail. UPDATE still cleared +51.380 mV. The hardest combination is E one sample early, L one late. Even common displacements failed the joint screen at both nonzero shifts. These are nine discrete cases, not continuous timing coverage. [Window map](../data/results/coupled_cassette/receiver_20261214/bounds/windows.csv) | [Launch histories](../data/results/coupled_cassette/receiver_20261214/bounds/witnesses.csv). Direct sums independently reconstructed the worst reachable settings in every case and all 84 saved histories of 65 launches each.

R65 [fresh programs](../data/results/coupled_cassette/receiver_20261214/programs/summary.csv): three seeds, 512 balanced triples per seed with both decisions, then 256 eight-stage words per seed. Each word supplies one preset and takes the actual selected output thereafter. The field continues across words. Use turn zero, independent window noise, random launch gains and Gaussian phase scatter, not the adverse three-RMS and offset corners. Each arm uses the same inputs, gain, noise and launch phase draws; moving windows draw independent sample shifts uniformly, common phase, slip and stored error draw independent endpoint signs. The joint arm uses nominal weight and tau = 10 ms. Also test +/-5% with this tau and full retention. At 0.25 us RMS every plate arm made 0/184,320 table errors, 0/368,640 stage errors and 0/46,080 final errors. At 0.5 us RMS the joint arm made 60 table, 52 stage and 1 final error. Random success does not overturn the hard result.

## R66 | Is the input reachable?

[Diagnostic protocol](CASSETTE_LINKED_PROTOCOL.md). Given a previous triple, a correct incoming C can be its majority (previous UPDATE) or its last bit (previous KEEP). Enumerate all 64 adjacent pairs, both instructions, all turns, all nine placements. Restrict **only** the immediately preceding triple. Bound every earlier launch by its full absolute magnitude summed to infinity, including the possibility of no prefix. Check startup without a preceding triple separately. The unrestricted signed calculation reproduced both R64 instruction minima on all 558 model/window combinations.

| Joint plate bound (mV) | From rest | Linked, 40 pairs | Independent preset, all 64 |
|---|---:|---:|---:|
| UPDATE | +96.312 | +51.268 | +51.268 |
| KEEP | +6.865 | +2.453 | -15.204 |

The absolute prefix is more conservative than the -15.157 mV signed witness. Startup plus a positive bound for each allowed successor proves the **conditional** linked result by induction, within this model. It says nothing about recovery after a fault or a new independent preset. The tightest allowed KEEP follows `001 -> 100` (previous UPDATE can supply zero). The [transition table](../data/results/coupled_cassette/receiver_20261214/linked/pairs.csv) has six unsafe joins: `000`, `010`, `100` into `011`, and their complements `111`, `101`, `011` into `100`.

In [two-word replays](../data/results/coupled_cassette/receiver_20261214/replay/words.csv) from rest, write eight `000` stages, then preset C = 1 and issue KEEP on `011` followed by seven KEEP commands on A = B = 0. Case 607, rise 13, long tail: with no motion reset, the first second-word decision went from +1.689 mV centered to **-15.157 mV** shifted. E was +229.062 mV and L +91.097 mV before noise; subtracting 0.35 times the retained noisy E plus stored error, with adverse late noise and offset, reversed the bit. The next pulse received zero. The whole second word stayed wrong. Even without additional phase, hold or coefficient errors, case 604 went from +13.569 to -2.531 mV. The last nine launches reuse the saved adverse drives, then seven nominal drives; only the boundary gets adverse read noise. We varied the preceding pair and complemented both words. The joint shifted arm reproduced all six joins; all centered controls passed. These are deliberately constructed examples, not frequencies of occurrence.

## R67 | Choose the read

[Post-hoc protocol](CASSETTE_SELECTOR_PROTOCOL.md). Use E when `UPDATE OR (A XOR B)`; otherwise use `L - E/3`. No C, waveform, eventual result or error tag enters the selector. The early majority equals C on mixed operands. Equal operands still need the delayed read on KEEP, notably `001` and `110`. Compare applying this rule only on the first command of each word with applying it at every stage. Nothing changes in the excitation table, spacing, weight or hard challenge.

| Receiver | Joint plate pass | Worst absolute-prefix margin | Adverse stages wrong | Adverse finals wrong | Second reads / 6,144 stages |
|---|---:|---:|---:|---:|---:|
| Original | 58/60 | -15.204 mV | 64 | 8 | 3,082 |
| Boundary only | 60/60 | +2.453 mV | 0 | 0 | 2,893 |
| Every stage | 60/60 | +51.268 mV | 0 | 0 | 1,515 |

The [every-stage bound](../data/results/coupled_cassette/receiver_20261214/selector/bounds.csv) does not rely on a linked predecessor: +77.012 mV from rest, +51.268 mV for UPDATE and at least +55.172 mV for the remaining delayed reads with arbitrary preceding triples. Case 607 on the [same shifted drives and noise](../data/results/coupled_cassette/receiver_20261214/selector/replay.csv) now reads +239.835 mV at the boundary. Forty pairs of words per policy, not independent trials.

[Fresh R67 runs](../data/results/coupled_cassette/receiver_20261214/selector/summary.csv) used new seeds and the R65 random assumptions. At 0.25 us RMS the original and both selectors again made zero plate errors across each of eight arms (184,320 table decisions and 368,640 feedback stages per arm). **Always early** made 23,040 table, 81,300 stage and 10,740 final errors in the joint arm. The single-pole control with every-stage selection failed both hard variants and made 768/6,144 table errors and 2,710/12,288 stage errors, including 358/1,536 wrong finals. A full electrical convolution can still reproduce the model.

| Fresh joint arm at 0.5 us RMS | Table errors | Stage errors | Words with any error | Wrong finals / 46,080 |
|---|---:|---:|---:|---:|
| Original | 29 | 393 | 119 | 95 |
| Boundary only | 5 | 253 | 99 | 95 |
| Every stage | 5 | 287 | 128 | 86 |

The every-stage selector improved the final count while **more words** had intermediate errors. The 0.5 us stress is outside the hard gate. Do not pool results from different seeds or treat the many correlated cases as an error-rate guarantee.

## Cost and decision

[R65 timing](../data/results/coupled_cassette/receiver_20261214/programs/costs.csv) | [R67 ledger](../data/results/coupled_cassette/receiver_20261214/selector/costs.csv). All policies pay 480 cycles = 575,520 ticks = 4.568 ms per stage, 36.541 ms per eight-stage word. The hold ranges from 301.948 to 307.068 us. At worst 3,890.712 us remain until the next C slot, distinct from only three shared-switch spare ticks. No claim for independent switching. R67's 768 unique words request 3,062 UPDATE and 3,082 KEEP. The every-stage selector routes 1,567 KEEP commands to E. Total projections go from 9,226 to 7,659; `early_reads` in the ledger counts early-only decisions. Still charge 18,432 pulse selections, a carry latch, and one operand XOR and selector gate per stage (per word for boundary-only, plus knowing position). No clock time saved. No measured energy, validity tags or comparison to a manufactured device.

**The simpler digital control is decisive for known bits:** on UPDATE with equal operands, load A; otherwise retain C. It needs the same equality information and a bit of state, not a wave. Keep this result as a robustness observation about internal feedback. Next ask whether the existing field before C can identify mixed versus equal pairs without giving the selector the digital operands. Charge the extra projection and compare with electronic summing. No hardware release.

## Reproduction

Use the repository environment and the local captures identified by SHA-256 in the manifests. No raw files are added. R65 input seeds 20268114-116, R67 20268214-216; drive and noise seed +10,000, receiver generator seeded with `[seed + 10000, 65]`. The replay depends on this campaign's saved R64 tables. Run in this order with a fresh output directory, not over the recorded bundle:

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_receiver_study --output "$out/bounds"
.venv/bin/python -m analysis.cassette_receiver_programs --output "$out/programs"
.venv/bin/python -m analysis.cassette_linked --base "$out"
.venv/bin/python -m analysis.cassette_receiver_replay --base "$out"
.venv/bin/python -m analysis.cassette_selector --base "$out"
.venv/bin/python -m analysis.cassette_receiver_report --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```

The [archive-free regression tests](../tests/test_cassette_receiver.py) cover phase enclosure, leakage and noise, the straddling read, link truth, true feedback after failure, identical disturbances and charged work. 209 related tests passed. The new inventory has 67 inputs and 21 outputs; R46-R51, R52-R54 and R55-R62 inventories were reverified unchanged.