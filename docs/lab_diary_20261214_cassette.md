# Lab diary | 2026-12-14 | Computing with the missing wave

**Offline only.** Continue the [December 13 correction](lab_diary_20261213_cassette.md#L45): Mike wants an operation inside the pack. The operands are bits or complex amplitudes. No external condition is the answer. See the [R26-R35 report](CASSETTE_MIXER_RESULTS_20261214.md) for definitions, data, code, controls and reproduction.

## Changes of direction

1. Equal power at both middle ports hid phase parity. An identity connection also preserved it, so the cross-product readout deserved the credit. During free evolution three normalized schedules at four scales produced nominal sum/difference maps; all failed the joint analog challenge.
2. Putting two hypothetical modes on opposite sides of the clock improved available gain, not build robustness. Alternating end **and** face canceled the modeled sign change. Losing rank was useful: the two operands now met on one projection. A cancellation could encode an answer instead of a bad sample.
3. At a perfectly dark middle site a local load had no leverage. Mirror-breaking link changes released opposite phases to an independent port, but the historical-sized loads were too weak. The stronger simulated links are not known actuators. Set aside the mechanical switch.
4. Let the first operand keep ringing. Send the second after silence. The current two pulses must meet coherently, whereas earlier frames should contribute as little as possible. Rotating both pulses together by a quarter cycle each frame can put part of the previous response on the unused axis. It can also hurt, as at 116.45 kHz in the first adder replay.
5. The failed 116.45 kHz parity band gave us a calibration test. Its two contributions were about 38 degrees apart. Earlier-run-only phase matching rescued the decision; bounded attenuation centered the null. Reuse one calibrated path and two thresholds for XOR, AND and OR. The thresholds and retained carry are explicitly electronic. The first pulse's remaining motion is the transient operand.

## Handoff

The rotating eight-bit adder passed 702/702 response/seed/tail cases, not every word. An additional first-echo challenge passed 480/480 rotating versus 427/480 fixed. Only at 105.09 kHz did both earlier pulse differences fit in the extra recorded window. The archived source is long-drive data, not measured arithmetic. The simpler electronic exponential comparator remains competitive. The [figure](../data/results/coupled_cassette/mixer_20261214/arithmetic.png) and [inventory](../data/results/coupled_cassette/mixer_20261214/inventory.json) preserve the decision trail.

Next: challenge actual pulse/phase timing and error propagation at 73.73 and 105.09 kHz before a hardware decision. Preserve the distinction between a useful within-frame tail and unwanted previous frames. Count 24 clock frames per byte sum and include electronics and calibration. No hardware was accessed, ordered or changed. Fabrication stays on hold.