# R34. Use the null as a number | 2026-12-14

Post-hoc application of the R33 balanced clock, not a new physical measurement. The objective is the **exact nine-bit result** of two eight-bit unsigned operands and one input carry. Do not use any external condition as a label. No geometry, time, threshold or drive search on this workload.

## Gate

One resonant path, used sequentially. A bit is a signed launch, 0 negative and 1 positive. Use R30's single-mode frame, R32's earlier grounded calibration and four-cycle read, and R33's fixed bounded phase/amplitude match. Independently test a fixed clock and one quarter turn per frame. A single clock-referenced projection $z$ and two thresholds $-T,+T$ distinguish two negatives, cancellation and two positives. The middle window is XOR, the upper window is AND, and the middle or upper window is OR. The projection adds contributions; the comparisons, one-bit latches, timing and routing are electronic. No label-derived drive, hidden digital add, sample-specific rescaling or reset between frames.

1. Combine the current bits of A and B. Latch middle as partial sum and high as first carry.
2. Combine incoming carry and partial sum. Emit middle as the result bit and latch high as second carry.
3. Combine the two carries. Latch not-low as the next carry. Use that predicted carry at the next bit even if wrong. Only the low bit gets the externally supplied carry. Return the last carry as the high result bit.

The first pulse of a frame cannot depend on the immediately preceding decision. Its second pulse can: the prior decision has the first slot plus gap to propagate. Charge three full frames per bit (24 per word), even though a digital OR would be cheaper. No extra clocks are claimed for parallel simulation. No inference of hardware energy or throughput beyond the modeled schedule.

## Challenge

- Freeze seeds 20264614-616. Each stream has 512 independent uniform byte pairs and random carry-ins, plus 64 warmup frames. Include every bit position, the eight true full-adder input patterns and all carry errors. Repeat the same operands, independent +/-10% launch gain and 0.5 us RMS phase uncertainty per pulse and estimated four-cycle quiet noise across arms. Use the later individual grounded releases and turn-ons separately with both fitted and 1.5x prior decay. They are response estimates on the same old apparatus, not independently fabricated logic units. Include explicit long carry and overflow cases in tests.
- Require >=99% exact sums per 512-word stream, and >=95% correct **both sum and outgoing carry** for each of the eight true bit triples in each case. Keep every timing and input fixed. Disable the earlier launch, remove the inter-bit carry or eliminate prior-frame residue as separate controls. Ignoring older history does not erase a current operand. Retain an equal-weaker-tap electronic single-exponential recurrence. No distinct acoustic advantage if a simpler circuit ties.
- Separately compute a conservative sufficient margin for **any sign sequence** under bounded +/-10% amplitude, +/-0.5 us timing and at most three quiet RMS of additive projected error. Bound later tap extremes over the whole interval, and sum the absolute projected bounds of all previous frames, including an analytic remainder. Positive slack means every ternary decision is separated in the assumed linear model; negative slack is inconclusive. This hard-bound test differs from Gaussian RMS trials and cannot bound unmeasured waveform or mounting error.