# Lab diary | 2026-12-14 | What does the packet let us remove?

R109-R110 after [R103-R108](lab_diary_20261214_return_stress.md), local `321be3c`. [Results](CASSETTE_COMPLEMENT_RESULTS_20261214.md) | [Reproduction](CASSETTE_COMPLEMENT_RESULTS_20261214.md#reproduction) | [Inventory](../data/results/coupled_cassette/complement_20261214/inventory.json)

Mike's direction: **augment the wire**. Keep the wire as the clock and input path. Pick a job, accuracy, deadline and resource before scoring. Price the complete module against the best practical direct solution to the useful job. The competitor does not have to simulate the glass. The important question is which necessary work can disappear from the rest of the machine.

## R109 | Unknown stored bit

[Frozen contract](CASSETTE_COMPLEMENT_PROTOCOL.md): **energy per correct on-time update** of running parity. One valid flip bit, either initial state unknown to the sender, publish every prefix by the next 480-cycle boundary (4.567619 ms). Positive hard margins and zero clipped / 0.25 us RMS prefix errors. No retries. Same archived Plate D long-drive estimates plus simulated two-pulse commands and older tails; no measured short writes, hardware changes or external sensing.

Start from `10` HOLD. On a flip, exchanging just the signs or just the read address implements XOR. Both together and neither preserve the state. Use the actual prior result, never a corrected label. **Address-only already computes Q XOR flip in electronics.** Order-only sends `!flip, flip`; the direct alternative can use inverted feedback with an enable. Both still need the electronic register between slots.

* [Service](../data/results/coupled_cassette/complement_20261214/logic/margins.csv): from rest or after another parity packet, both encodings 60/60 earlier and later, +3.424790 and +1.412742 mV. Capped electronic control +2.193295 and +2.844033 mV. No primary errors in 1,474,560 prefixes per plate archive, policy and regime including twins. Valid in this model, not a measured error rate.
* [Entry](../data/results/coupled_cassette/complement_20261214/logic/entries.csv): after arbitrary SET/CLEAR, 57/60 earlier and 55/60 later. Of 24 selected SET-to-flip histories, 20 failed in order mode. Of 24 mirrored CLEAR-to-flip histories, 20 failed in address mode. Both missed 20 holds after CLEAR with an opposite preset. Do not generalize to the full instruction set.
* [Wider scatter](../data/results/coupled_cassette/complement_20261214/logic/summary.csv): 0.5 us RMS later order 533 local plus 1,864 inherited wrong prefixes, 533 wrong finals; address 552 plus 1,875, 544 finals. Keep these failures. Both electrical controls passed the primary logic task.

## R110 | The bill

[Declared circuit assumptions](CASSETTE_PARITY_ENERGY_PROTOCOL.md), not part data. Historical-scale 3.3 V, 220 ohm and 4.12 nF including cable, 78 HIGHs of 120 ticks each. Exact RC charge **2.275744 uJ per update at the terminal drive rail**, equivalent to 150.980 uA across the whole slot. A candidate must remove more than that after accounting for extra support under these assumptions. This is neither a measurement nor a universal lower bound.

[Illustrative whole modules](../data/results/coupled_cassette/complement_20261214/energy/modules.csv), balanced: 2,796.16 nJ per packet versus 85.32 nJ for an existing enabled register, 100.45 for separate enable, 100.51 for XOR. Include loading, quiet time, clock, resets, output, driver, receiver, threshold, calibration and conversion. Even crediting the full terminal charge as already paid leaves 182.24 nJ extra versus the integrated register. The 200 uA sensitivity case is not a fair baseline when cheaper direct paths suffice. No physical energy, timing or error qualification. **No energy win for this job. Keep parity digital; no build.**

## Handoff

Next offline question: is there a necessary internal operation that produces two transient signs **without already making their labels available digitally**? One candidate is a late choice of which sign to retain: a wire address arrives after both releases, before the first read. Compare one selected projection with a synchronous sign detector reused twice and a one-bit latch, not a numerical resonator. Also allow direct routing of any known source labels. Require an identifiable upstream purpose, timing including settling, paid reference and conversion, same observable at the input boundary and a reduction in the complete energy bill. If the pulses are manufactured just to hide supplied bits, reject the job before another sweep.

Run the [two modules](CASSETTE_COMPLEMENT_RESULTS_20261214.md#reproduction) in a fresh directory. Seeds 20270314-316, launch disturbances +10,000, shape `[seed, 104]`. 255 related tests passed. Verified the prior inventory, 35,684,352 independently reconstructed selected voltages, 72 program aggregates, the branch by a geometric sum, 15 module totals and 146/14 input/output hashes. Preserve local raw captures. Update the dated lab diary and commit locally at the end of each turn; no push.