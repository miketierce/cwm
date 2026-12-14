# R28. From a failed matrix to an internal logic gate | 2026-12-14

This is a new computational task motivated by [R27](CASSETTE_GEOMETRY_PROTOCOL.md), not a relaxation of the 10% matrix screen. No acquisition, sensing labels or fabrication. All inputs below are operands. The shared clock knows symbol boundaries, not which output to select.

## Function and candidates

Input two independently signed carrier amplitudes. Output their product: +1 if both signs agree, -1 otherwise. A constant threshold is the only nonlinear step. No digitized reconstruction of the inputs, test-time calibration or host decision. Assess the **next physical operation** separately. One isolated readout is not a cascade.

- Use each R27 nominee frozen. With alternating ends and a fixed 90 degree delay convention on the second drive, compare the two received powers. No absolute output phase reference or fitted subtraction coefficient. Positive iff the first exceeds the second. A common complex gain should cancel in the decision in the absence of additive noise.
- With alternating ends **and** faces, remove the quarter-cycle offset. Equal mode overlaps should make opposite operands cancel. Use one receiver, B, and half of its nominal steady constructive power as the threshold. This arm needs an absolute scale and must handle unequal drives. Keep the same support, position, loss and bond settings. In this basis the aligned arm is identical by construction.
- Controls: reset the field every symbol; remove all mechanical transfer but retain the electrical copy and noise; remove the cross-term by summing the separate two drive powers, including their individual histories; compare an ideal electrical sum/difference and one-output summer with the same uncertain input and additive noise, unit gain. No claim that this elementary gate beats logic on digital bits.

## Clock and held-out sequences

Use the full second-order real equations on a continuous, phase-locked carrier. Apply each operand pair for 0.5, 1, 1.5, 2, 3 or 5 amplitude lifetimes rounded **up** to a whole number of cycles. Integrate the last four carrier cycles coherently. No guard or reset except the named control. Use 64 warmup symbols, then 4,096 symbols per stream; all ordered pairs of two-bit symbols occur equally often in the nonoverlapping pairs before shuffling the pairs as units. Score every symbol including intervening transitions. Use seeds 20261214 + 2800 through +2802, not the matrix challenge sequence. Unit nominal total squared amplitude; uniform independent +/-10% amplitude errors and 0.5 us RMS relative-to-clock timing error per drive expressed as phase. Do not normalize away these errors.

Primary carrier: first R27 anchor. Repeat on the other three as scale sensitivities. Use nominal geometry and 16 new build draws per support. For joint stress combine independent modal shifts +/-0.1 linewidth, bond strengths +/-5%, patch displacements +/-0.02, common +/-141 ppm drift, opposing port gain/phase (+/-1%, +/-2 degrees), 0.01 straight or crossed pickup in quadrature steps and +/-8% common output gain. Include complex RMS 0.01 read noise in both nominal and joint cases. Keep control draws paired. A shared phase rotation of both received phasors should not change power ordering. A differential phase error need not cancel.

## Gate

Report balanced accuracy for sign product, weakest recall of all 16 previous/current combinations and counts, not just mean success. A schedule clears accuracy only if balanced accuracy is >=99% and every transition recall >=95% on **each** repeat and build. Electrical-only pickup and incoherent controls must stay within 5 points of chance. Report the shortest qualifying schedule by layout, with frame time and conversion assumptions. Favor the simpler fixed support for follow-up if it qualifies. If none pass, retain the misses; any alternative is post hoc. Computational decisions depend on the operands, not on which perturbation was applied.