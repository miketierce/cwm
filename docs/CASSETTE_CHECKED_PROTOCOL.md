# R52-R54: can the pack check its own update? | 2026-12-14

Offline follow-up to [R49-R51](lab_diary_20261214_continuous.md). The previous retry used an external invalid bit. Test what can actually be inferred from the available signals, before looking at new stream scores. Reuse the archived response estimates. No new capture, physical validity detector, firmware or fabrication. This is a design screen on previously explored paths, not independent validation.

## Contract and baseline (R52)

Use a slow phase accumulator inside a sequencer, **not** the clock that drives the arithmetic itself. One digital unsigned 8-bit phase plus an 8-bit step and a 1-bit fine increment returns a new 8-bit phase and the wrap bit. The new phase is the next input. Each transaction must emit 9 exact bits or explicitly withhold the update. This is a proposed internal control workload, not evidence of deployment demand or a replacement for the [November lookup contract](WAVE_LOOKUP_DECISION_20261122.md). No persistent weights. No external sensing.

Test 20 updates/s (50 ms deadline per update, including retry). Use 32 independent blocks of 16 updates per seed, starting each block from a supplied phase. After an explicit rejection inhibit the rest of that block until its next supplied start; count lost updates. Do not restore a bad accepted phase from the scorer. Keep physical history across blocks, including rejected trials. Use three fresh seeds 20267514-516, uniform byte steps and independent equiprobable increments. Test an exact, bit-serial electronic full adder first, including all 131,072 operand triples. Give it the same input and output interface and count clock cycles, state and logic. This control is functional, not a timing or energy measurement.

## No oracle (R53)

Reuse the [continuous](CASSETTE_CONTINUOUS_PROTOCOL.md) centered periodic plate and electronic filter, rotating phases, all later rise/release and tail variants, both bands, +/-10% gain, archived quiet noise and Gaussian 0.25 and 0.5 us RMS phase scatter. Require the [switch bounds](CASSETTE_COMMUTATION_PROTOCOL.md) separately; Gaussian scores are not timing certificates. Compare four policies:

1. Blind acceptance, no retry.
2. Reject if any of eight signed readings is within one eighth of a level spacing of a decision boundary. Use the unmodified read axis and thresholds.
3. Reject if the 9-bit answer modulo 5 differs from the sum of the three input residues modulo 5. Do not compute the exact sum in the checker. Check all single wrong count substitutions and show at least one collision for multiple errors.
4. Reject on either indication.

Use exactly one immediate retry on rejection with the original bits; apply the same check again. Always finish all eight frames per attempt, feed back the actual carry and retain the evolving field. No detector gets a fault bit, the expected answer or the clean phase. Pair disturbances by block, update and attempt. Compare clean, missing pulse, 90-degree reference error, late dependent carry and a second occurrence of the same missing pulse on retry. One injected update per block, vary position and bit, cycle through all slots for a missing launch; never call external carry-in late. Record undetected injected operations **even if numerically right** separately from silent numerical errors and errors propagated to later updates. Keep a broken-path control.

## Cost and decision (R54)

Replay back-to-back work at maximum occupancy for the history test; charge actual service time, not an unmodeled 50 ms decay. The rate is a requested service budget, not assumed periodic gaps. Count attempts, withheld outputs, levels, waveform selections, clock ticks, read/compare and check work, storage, latency and acquisition/calibration assumptions on matching boundaries. Include the benefit available to a direct electronic solution with the bits already present. No conversion from activity to joules. Report results separately per path, band, scatter and fault. Retain all failed cases.

Require zero silent wrong updates, no invalid accepted attempt, >=99% exact outputs **of requested** updates in every stream and the per-update deadline. A numerical check is not proof of physical validity. Even clean arithmetic cannot justify hardware without a jointly supported timing, response, validity and cost advantage over the controls. Record the first failing mechanism and what measurement or architectural change could settle it.