# R71-R73 | Read the direction of failed cancellation | 2026-12-14

Post-hoc after [R68-R69](CASSETTE_GAP_READ_PROTOCOL.md) and [R70](CASSETTE_GAP_OVERLAP_PROTOCOL.md). The cycle-20 opposing launches did not give zero. On the other quadrature, the observed *model* sign looks like A on mixed pairs across the diagnostic gap scan. Test it as an internal order operation. This is a reuse of the same archive, not a holdout. No external quantity enters. No new drives, operand inversions, time changes or per-record coefficients.

## R71 | Fixed decoder

Same four-cycle gap window ending at 183. Let I and Q be its real and imaginary projections on the inherited axes, E the normal end projection, D = L - held(E)/3. At the original one-level threshold R68 missed mixed pairs but had at least 146 mV to spare on equal ones. The indicated interval is about 270-384 mV. Use a fixed **4/3 of one level** (reuse the one-third ratio) to decide M = abs(I) below threshold. Stress this new threshold independently by +/-5% plus the existing 2% level offset. Preserve the one-level failures. No reference bit, operands or nominal carry in the decoder. G never sees current C. Charge both I and Q on order operations, same aperture, 3 quiet RMS each, +/-1 degree extra quadrature skew for Q beyond common and relative reference error. Require both orientations and arbitrary histories including new presets. Charge the full R64 E/L primary, hard launch phase, gain, switch and aperture bounds. Require strict positive margins at all placements, all turns, all 60 plate variants and all 64 joins plus startup.

| Requested | Mixed (M) | Equal (not M) | Digital target |
|---|---|---|---|
| UPDATE | E | E | majority(A,B,C) |
| KEEP | E | D | C |
| GREATER | Q | D | majority(A,not B,C) |
| LESS | -Q | D | majority(not A,B,C) |

Read the sign only. Compare the matched single-pole bank, a single equal-weight electrical sum, a two-axis electrical sum and difference with the same input disturbances, and ordinary digital comparison. A two-axis electrical decoder can use a latch on equality; report that explicitly. Evaluate the saved and new adverse word pairs and all R68 branch witnesses. Include Q removed and reversed and incorrect threshold controls. The new level is a receiver change, not proof of success for the old XOR.

## R72-R73 | Use it

Check all byte pairs and both presets digitally. Digit zero first. A mixed pair overwrites the relation; an equal pair must preserve the earlier result. Preset zero for strict and one for inclusive comparison. Use fresh seeds 20268414-416, drive/noise +10,000, turn zero for streams. Keep the R65 and R69 joint draws and independent Q skew. Test the balanced table on one trajectory for all four outputs, random comparisons both ways, an LSB-only difference followed by seven ties, equal bytes and repeated overwrites, plus random mixed instructions. On each stream pay the complete 480-cycle clock and feed only the selected sign back to C. Count wrong branch, local sign, inherited, intermediate and final errors separately. Use the actual path, not a software copy of C on equal pairs. No wave reset. Require zero primary errors in the scheduled operations at 0.25 us RMS and positive hard gates. Keep 0.5 us RMS failures. Compare adverse examples with both threshold endpoints as well as original.

Charge the extra quadrature and thresholds, any latches, projections and remaining time. This is an internal data path, not a speed, hardware, storage or material-advantage claim. Post-hoc changes do not erase the earlier tests.