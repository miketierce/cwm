# R63-R65 | Can the receiver keep the instruction? | 2026-12-14

Offline follow-up to [R62](CASSETTE_DIFFERENCE_PROTOCOL.md). Freeze the upper-band center-periodic table, all three launches, all four turns, E at the drive end, L 32 cycles later, paid 224-cycle idle, no reset and the nominal one-third subtraction. UPDATE tests E, KEEP tests L minus one third of held E. The requested operation changes no excitation for a given triple. Keep the single-pole electrical comparator and the direct digital carry enable. No new measurements or hardware decision.

## R63 | Receiver budget

First reproduce the R62 nominal and both relative weight endpoints on every estimate. Retain independent 0.9-1.1 launch gain and hard +/-0.25 us launch phase, shared switching gate, 3 quiet RMS per projection, 2% level offset and the same older fields. The same launch error affects both reads. Charge both noises, including the held noise. Separately challenge:

- Common reference phase within +/-1 degree at E, plus relative slip within +/-1 degree at L. This rotates the receiver axes, not the launches. Include interiors, not just angle corners. Test +/-5 degrees as a stress.
- Hold survival exp(-time/tau), tau from 10 ms to infinity, plus up to 1 mV additive error at the stored E before subtraction. Include the existing +/-5% relative scalar error. Also test a 1 ms hold. Do not apply hold error to UPDATE.

## R64 | Finite aperture

Reproject the archived edge records at their actual sample times with the original four-cycle estimator. Move E and L independently by -1, 0 or +1 acquisition sample, retaining the original carrier reference. Check zero displacement against R62. Account for the last launch ending inside a late E window; do not label an unavailable step as measured. Keep older motion explicit as a model. Report aperture alone and the joint challenge with R63 primary errors. These are discrete window choices, not a bound on arbitrary analog sampling. Report the implied times and separate receiver phase from aperture placement.

## R65 | Decision

Require strictly positive joint margins on all 60 plate variants, all triples and turns, shared switch eligibility and no table or eight-stage closed-loop mistakes at 0.25 us RMS. Preserve inconclusive bounds separately from realized errors. Save and independently replay limiting launch histories at both reads. Compare the nominal and impaired receivers on identical fresh R60-style inputs, seeds 20268114-116, disturbances +10,000. Feed each path its own actual decision. Count intermediate and final errors separately, include 0.5 us RMS stress and the electronic controls. A random pass cannot cure a hard failure. Report costs and missing evidence, not a speed or material advantage. No retuning, external sensing, build or push.