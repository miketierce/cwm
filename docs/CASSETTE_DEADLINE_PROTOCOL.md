# Scheduled delivery and interference | 2026-12-13

Offline continuation of [R9-R11](CASSETTE_EXCHANGE_RESULTS_20261212.md). Freeze this exploratory contract before evaluating the new grid. One shared wire clock; the source phase sign under test is an unknown perturbation **after** the reference tap. If the controller already knows both signs, compare them directly and there is no sensing task. Keep the mechanical link switch explicitly hypothetical. No bench, procurement or fabrication steps.

## R12. Fixed tick, not the best time after the fact

At time zero prepare unit normalized activity at the donor end, mute both sources. Use the four accepted October anchors, coupling/linewidth ratios 1, 3, 6, 10; mismatch 0, 1, 3 linewidths; residual link fractions 0, 0.01, 0.05. Deadlines are **500, 750, 1000 and 1500 microseconds** from launch for every design. Compare both directions. Score squared receiver envelope relative to the initial total. Guard samples are 150 us before and after the tick, not additional opportunities to score.

Use the unshifted, symmetric model at each specified residual fraction for calibration only. Search 50 us increments for opening both links together or opening in sequence with equal exposures and a 200 us closed handoff. Earliest opening 200 us, last planned closure no later than the tick. Select once for the weaker direction at the tick. Separately select for the largest worst margin to the timed criteria below on the nominal model. No test-time search. Controls: always shut, always open, fixed historical B termination and an always-open receiver sampled at its nominal best time no later than the deadline and electronically retained. The last control retains a reading, not physical energy.

Freeze these policies. Test the measured between-run drift and paired gains (1,1), (0.8,1.2), (1.2,0.8). Perturb *switch edges*, not the clock: nominal, both edges 50 us early or late, each exposure widened or narrowed by 50 us per side (no negative durations). Treat these as stress corners, not measured jitter statistics. A trial passes only in **both directions** and at **every** corner. Report nominal separately.

- Delivery: >=10% of initial activity at the tick. Closure credit: additionally >=5 percentage points over always open at that tick. Report the same margin against early sample-and-hold separately.
- Selective delivery: require delivery and at least twice the larger neighboring guard intensity. A larger reading on a late tail is not a timed pulse. Report robustness to all three gain pairs; do not count repeated arms or directions as independent builds.

## R13. Back-to-back packets, no resets

Alternate L-to-R and R-to-L launches, one signed unit envelope kick per slot, period = deadline + 200 us. Do not clear any chamber or read a new drive before the deadline. The old field can return through subsequent openings. This is reciprocal recirculation on a chain, not a one-way ring. Include the matched single-packet case and quantify prior contributions separately. Use the frozen delivery schedules, always open, closed, historical load and early retention. Compare steady timing with independently drawn edge corners per slot. Include differential carrier/clock uncertainty separately from gate timing: locked vs 0.5 us RMS launch offset converted to carrier phase. Receiver noise 0.01 complex RMS, normalized to a unit kick. No shifting the sampled carrier by the full mechanical delay.

Recover the current sign with a single coherent sample phased on the nominal transfer. Hold calibration fixed. Use independent balanced symbol sequences, exclude warmup, include both directions and report class counts. Require >=95% held-sequence balanced accuracy and <=5 pp loss vs isolated delivery. Report the fraction of settings also meeting R12. Strong residuals may encode history, not just noise.

## R14. A decision at the destination

Can **one local intensity** at that same tick distinguish same vs opposite signs of the latest two packets? Calibrate an intensity threshold and polarity per direction on a separate nominal training train. Test unchanged on the continuous held-out stream, including all older packets. Include the first two contributions alone (diagnostic), an incoherent sum without phase cross terms, source clock alone, and electronic comparison of two successive stored sign estimates. Compare with the always-open earlier sample stored electronically. Use identical signs, noise budgets and train/test splits across arms. Keep all scoring causal; hidden labels are not controller inputs.

Require >=95% balanced accuracy in each direction, incoherent and clock controls within five points of chance, no test refit. Count separately any advantage of >=5 pp over the matched stored comparison. A relational pass is evidence within the model, not proof of a new logic primitive, a wire replacement, persistent storage or a cost advantage. Report negatives and any follow-up separately.