# R90-R102 | The older sign returns after the newer one | 2026-12-14

After [R77-R89](CASSETTE_TOGGLE_RESULTS_20261214.md), local `d9bc4bb`. [Diary](lab_diary_20261214_state_path.md) | [Figure](../data/results/coupled_cassette/state_path_20261214/state_path.png) | [Inventory](../data/results/coupled_cassette/state_path_20261214/inventory.json)

**Two different answers to the memory question.** In the R89 phase writer the electronic registers carried the bit between 480-cycle slots. Exchanging the old waves alone never changed the bounded answer. In a separate two-pulse program, the remaining motion from the first pulse was necessary. A single signed projection read the **newer** sign at one time and the **older** sign at another, with no electronic first-sign input to the reader. The older sign could be read without having sampled the newer one.

The useful failure was a loss of sign clearance at 180-192 cycles after release. It was followed by a return of clearance at 212-256 cycles. We put the newer pulse's weak interval over the older pulse's return. The resulting time selection implements all four unary Boolean instructions with one previous-result latch. This is a post-hoc **offline model**, not a demonstration of physical two-bit storage, independent retention between instructions, or an efficiency advantage. Keep [fabrication on hold](WAVE_LOOKUP_DECISION_20261122.md).

![Electronic donor test, lost and recovered projection, two times and sign-specific controls](../data/results/coupled_cassette/state_path_20261214/state_path.png)

## Evidence and boundaries

Synthetic commands and a linear superposition of differences of long-drive step records, not measured 39-cycle pulses or observed logic. Use the prior 105,087.57 Hz carrier (1,199 ticks at 126 MHz), centered periodic command table, four-cycle least-squares projections and original axis. Each archive has 20 rise and 10 grounded release estimates; two assumed tail lifetimes give **60 correlated variants**, not independent hardware. Earlier run `F2_20261029_215522` and later `F2_20261029_221306` are from the same apparatus. R99-R101 replace the two newest step differences with those from each archive separately, retaining the calibrated drive, noise and older-tail model. The earlier archive informed previous studies. Neither is a fresh holdout.

The hard screens use four fixed turns, independent launch gains 0.9-1.1, phase equivalent to +/-0.25 us, +/-1 recorded sample of placement (1.28 us), bounded reference rotations including interiors, three quiet RMS (5.178151 mV per RMS) and a 2% calibrated-level offset. The simple signed packet read allows +/-2 degrees of reference error. Magnitude thresholds also pay +/-5% scale error. The three-pulse operations retain [R71's G/E/L conditions](CASSETTE_GAP_RESULTS_20261214.md), including the held projection. Explicitly enumerate the preceding packet or triple plus startup. Bound the older prefix by a sum of absolute magnitudes to infinity. Each pulse has one disturbance shared by the reads. The most recent packet uses the actual displaced archived step endpoints. Older motion remains an extrapolation, including when an earlier response is substituted. A negative bound is not by itself a realized wrong sign.

The `bounded` replay clips Gaussian draws; it is not the hard proof. Unclipped 0.25 and 0.5 us RMS draws can exceed +/-0.25 us. Unless otherwise noted, random streams use turn zero. Cases share signs, disturbances, archive samples and often most of their histories. Do not pool them into a device error-rate estimate. The electronic controls include the earlier single-pole model, separate sum/difference with electronic hold, and direct digital references. A full electronic convolution can reproduce a linear model.

## R90-R91 | Where R89 kept its bit

[Protocol](CASSETTE_STATE_PATH_PROTOCOL.md) | [Knockout](../data/results/coupled_cassette/state_path_20261214/knockout/summary.csv) | [Donor experiment](../data/results/coupled_cassette/state_path_20261214/crossed/summary.csv)

Reproduced all 171 aggregate R89 checks. For each launch ask what the same actual A, B, C and both polarity decisions would do with only the current slot's response. Preserve drive, noise, placements and hold settings; recompute E from the changed field. The shadow does not feed back. Separately run an independent zero-history trajectory in which all later drives follow the decisions actually obtained. The analytical minimum at startup was +77.012 mV. The gates were designed to work without inter-slot motion.

| Plate regime | Changed branch / positive / negative decisions on identical drives | Intact wrong finals | Clear before every slot | Fixed / newly broken |
|---|---:|---:|---:|---:|
| Clipped | 0 / 0 / 0 | 0 | 0 | 0 / 0 |
| 0.25 us RMS | 5 / 1 / 6 | 3 | 4 | 0 / 1 |
| 0.5 us RMS | 7,880 / 5,597 / 5,635 | 10,759 | 10,612 | 1,204 / 1,057 |

Per regime: 2,627,100 slot replays and 46,080 transactions. In the [original low-Q examples](../data/results/coupled_cassette/state_path_20261214/knockout/probes.csv), removing older motion took -0.053 to -3.853 mV, +2.652 and +4.940 to +0.952 mV. None changed sign. The residual can perturb a marginal calculation without being its intended state variable.

Fork every computed write into two opposite requests on identical motion. At the end of the nine-command load, transplant the residual alone, the KXY registers alone, clear the field once, or give both waves the **same** `000` register. Drop the payload. Take the usual four- and twelve-transition reads using each arm's own feedback. Continue only the original arm between transactions.

* In all 46,080 clipped pairs the two fields differed and the electronic states differed only at Y immediately after loading (`000` or `001`). Exchanging the wave changed **zero** trajectories. Changing the registers on a fixed wave changed **46,080/46,080** final answers. Clamping both to `000` removed every distinction. This is why the fact that Y is zero at both *later* reads in R89 did not establish material storage.
* At 0.25 us RMS all forced loads were correct. Swapping the motion still changed no trajectory. Forcing a zero or one produced four and one wrong final answers respectively with either donor or a once-cleared field. Swapping the register changed 46,077 answers. These two counterfactual populations are not the original requested stream. At 0.5 us RMS 6,243 pairs included a bad load; common-clamp final outputs differed in just four pairs, only three in the requested direction. This is not a reliable wave-only channel.

## R92-R94 | Keep an operand, not a latch

[Protocol](CASSETTE_LAST_PAIR_PROTOCOL.md). A previous R89 state immediately before the final command is `110` or `100`. Both last A,B pairs are `10`. [The two C signs](../data/results/coupled_cassette/state_path_20261214/original/identity.csv) agree for a requested one and disagree for zero. Neither sign alone identifies the request across all starts. This identity describes the actual computed request, which can itself be wrong. In the original 480-cycle spacing, abs(real L) above one level made **22,269/46,080** errors at 0.25 us RMS despite zero encoding mismatches. [Both classes overlapped](../data/results/coupled_cassette/state_path_20261214/original/cases.csv); moving just that scalar threshold cannot separate the recorded replay scores.

Change the excitation program explicitly. Retain two identical C pulse shapes of 39 cycles each separated by 22 quiet cycles. Read the last four cycles of the second, once. No first projection, electronic sign input or retained digit in the receiver. At that instant the first pulse has been off for 61 cycles (580.468 us). Use the magnitude of the signed projection, not complex magnitude. Compare with 238.036 mV. A previous **packet** can leave motion; budget a 480-cycle repeat interval. Absolute older-history margins for equal/different signs were +18.084/+2.835 mV; startup +40.677 mV. [60/60 plate and 2/2 pole variants passed](../data/results/coupled_cassette/state_path_20261214/packet/cases.csv). A linear electronic filter can do this too.

For the [R94 streams](../data/results/coupled_cassette/state_path_20261214/streams/summary.csv), advance with one scheduled sign pair but evaluate all four from that exact prefix and identical disturbances. At 0.25 us RMS the scheduled 92,160 reads and all 368,640 counterfactuals were correct. At fixed second sign both answers were correct on 184,320/184,320 paired challenges. Removing the first contribution made those histories identical and caused exactly 184,320 errors. Removing the second likewise lost half the answers. Reversing just the first flipped all 368,640 decisions: a reliable XOR instruction in this screen. At 0.5 us RMS the intact packet missed 905 scheduled and 3,156 total signs at nominal threshold.

## R95-R97 | Connect it to an operation

[Mixed-command protocol](CASSETTE_RESIDUAL_LOAD_PROTOCOL.md) | [Hard results](../data/results/coupled_cassette/state_path_20261214/mixed/cases.csv) | [Actual streams](../data/results/coupled_cassette/state_path_20261214/load/summary.csv)

Four R77 slots compute `01` parity of two internal nibbles. Drive the first compact pulse with that actual result. After release, the independent symbol arrives. There is no first-label argument to the [second pulse and readout](../analysis/cassette_residual_load.py). A positive magnitude decision launches A=1, B=0 and loads the candidate via Q; otherwise A=B=0 retains C through D. All later C pulses use the actual register. Six 480-cycle slots (27.406 ms) per instruction. Align the two short pulse ends at 163 and 224 in slot five. Retain the surrounding full and compact tails on the same timeline. The separate electrical arm uses split producer and consumer channels with a dedicated pole for the two-symbol packet, not the plate's moving field.

**Logical equivalence did not guarantee equal margins.** The preceding full triple constrains the sign actually launched first. The bound enumerates allowed combinations under a correct producer, with all preceding triple and packet magnitudes charged for the older prefix. The ordinary logic itself remains separated. With that restriction agreement passed at +12.278 mV. Reversing the first pulse for XOR failed one plate variant at -4.051 mV. Reversing the **second** instead preserves exactly the allowed first signs of agreement and therefore its +12.278 mV bound. This [second version](CASSETTE_LATE_INVERT_PROTOCOL.md) is post-hoc, not a rescue of the first result.

* [Matched adverse replay](../data/results/coupled_cassette/state_path_20261214/replay/cases.csv): rise 13, long tail, turn 3, all-zero producer. Its older field contributed -44.591 mV. First inversion, pair `10`, gave -225.288 mV against a 221.373 mV magnitude threshold, margin **-3.914 mV**. Clearing just the pre-packet motion made it +40.677 mV. With the same physical error draws, second inversion, pair `01`, gave +104.532 mV, margin **+116.841 mV**. The two opposed candidate/register choices both failed before and both passed after. The replay covers all 120 adverse plate histories, not independent evidence for the new rule.
* For each code, three shuffled orders of all 256 nibble pairs with both symbols. Agreement at 0.25 us RMS gave 0/92,160 wrong enables and 0/92,160 wrong register outputs. Removing the first pulse gave 38,963 wrong enables and **28,250 wrong register outputs**. Removing the second gave 41,999 wrong outputs. Clearing all motion before the second pulse gave 32,078. The direct digital enable had zero primary errors.
* **XOR failed the full random criterion.** Nine wrong enables for early inversion, six for late, but zero wrong register values. All shared seed 20269616, index 245: first launch +1.052 us outside the hard envelope; register and candidate both one. [Changing only the candidate](../data/results/coupled_cassette/state_path_20261214/replay/masked.csv) exposed all 15 mistakes. At 0.5 us RMS the late-inverted version made 5,946 wrong register updates. Do not call a masked decision correct.

## R98 | A useful dip

[Protocol](CASSETTE_COAST_PROTOCOL.md) | [Delay scan](../data/results/coupled_cassette/state_path_20261214/coast/summary.csv) | [Realized corners](../data/results/coupled_cassette/state_path_20261214/coast/histories.csv)

A single C release, no other new pulse, one selected read. Use archived newest step differences at 72 supported ages. The inter-slot challenge ends 260 cycles after C release: four cycles past the next 480-cycle boundary. Only **54/60** passed, worst -9.421 mV and six actual finite-history failures. The pole passed both variants. The 256-cycle endpoint itself cleared only +0.471 mV. Do not infer arbitrary retention across the boundary.

Every plate variant lost guaranteed signed readout at **each** of 180, 184, 188 and 192 cycles. All regained it at all sampled ages 212 through 256. This was not just one different limiting model. There was no common reliable sign inversion. Loss of a projected sign does not mean the field went to zero and reappeared. The real contribution was weak enough at some ages that another pulse could dominate it. This supplied the next operation.

## R99-R101 | Read in reverse order

[Initial protocol](CASSETTE_RETURN_PROTOCOL.md). Launch signs A then B without reading A. At a four-cycle read ending 124 cycles after B release, require B. At 184 require A. The reader is a zero-threshold sign comparison on the same axis, no subtraction or early-sign input. The two readouts in a paired test see the same disturbed launches. Each must also work without the other.

With the initial 22-cycle gap the newer read passed 60/60 in each archive, but the older read reached only 46/60 earlier and 53/60 later. At the latter endpoint the worst margin was -11.626 mV with six actual [wrong replay signs](../data/results/coupled_cassette/state_path_20261214/return/histories.csv). No other tested four-cycle time rescued the older sign across the family at this spacing. Both [random streams](../data/results/coupled_cassette/state_path_20261214/two_reads/summary.csv) were perfect at 0.25 us RMS. Keep the failed hard test.

**[R101](CASSETTE_STAGGER_PROTOCOL.md) changed only the separation.** Leave five quiet cycles, not 22, between the same 39-cycle launches. Their releases are now 44 cycles apart. At the early window the newer and older ages are 124 and 168 cycles. At the late window the newer pulse is at 184, deep in its weak interval, and the older one is at 228, back in the reliable region. The older-bit read ends **2.170 ms after its own release**. There is no operation or measurement between pulses.

| Step records substituted | Newer at 124 | Older at 184 | Joint variants |
|---|---:|---:|---:|
| Earlier | +12.725 mV | +4.872 mV | 60/60 |
| Later | +10.621 mV | +3.203 mV | 60/60 |
| Matched single pole | -16.658 mV | -50.018 mV | 0/2 |

[Bounds and witnesses](../data/results/coupled_cassette/state_path_20261214/stagger/bounds.csv). The weakest later read was grounded release 6, long tail. The five-cycle gap retained three shared-switch spare ticks. Both archive substitutions gave **0/368,640** incorrect sign pairs each at 0.25 us RMS, including all four choices per prefix. Only 92,160 pairs in each are the scheduled trajectory. Directly summing only the late projection reproduced 380,928 voltages including both RMS stresses and the controls. No early capture is needed. At 0.5 us RMS, 318 and 362 bad pairs respectively. [Full stream ledger](../data/results/coupled_cassette/state_path_20261214/stagger/summary.csv).

| Later archive, 0.25 us RMS | Newer errors | Older errors |
|---|---:|---:|
| Intact | 0 | 0 |
| Delete first | 0 | 184,320 |
| Delete second | 184,320 | 0 |
| Reverse first | 0 | 368,640 |
| Reverse second | 368,640 | 0 |

The late sign is an actual temporal operand in this model: hold the present pulse, all earlier packets, the read schedule and disturbances fixed, and reversing only the released first sign reverses only the late decision. The matched single pole missed 6,133/12,288 older signs. That comparison does not exclude a better electrical network, two ordinary electronic bits or an electrical realization of the same response.

## R102 | Choose the time with the previous bit

[Protocol](CASSETTE_TIME_TABLE_PROTOCOL.md) | [Execution](../analysis/cassette_time_table.py) | [Results](../data/results/coupled_cassette/state_path_20261214/table/summary.csv) | [Error reconstructions](../data/results/coupled_cassette/state_path_20261214/table_errors.csv)

Write both signs regardless of the address. The actual previous output arms **one** four-cycle read. A zero chooses the newer bit B, a one the older bit A. No digital copy of an operand or the other read enters the sign decision. The two histories for opposite starting states share one field. The state latch can affect which time is sampled but cannot affect that waveform.

| A then B | Previous 0: read B | Previous 1: read A | Operation |
|---|---:|---:|---|
| `00` | 0 | 0 | CLEAR |
| `01` | 1 | 0 | TOGGLE |
| `10` | 0 | 1 | HOLD |
| `11` | 1 | 1 | SET |

All 256 four-instruction programs, both presets, three shuffled orders. At 0.25 us RMS the scheduled arm had **0/368,640** stage errors and **0/92,160** wrong finals; no errors on the opposite-preset twins either. Exactly the 16 programs with no CLEAR or SET preserve their initial difference to the end. Forcing early or late produced 92,160 wrong stages each. Removing the first pulse gave 105,742 wrong stages. The pole missed 3,056/12,288 stages. At 0.5 us RMS the plate had 29 wrong scheduled stages including 10 inherited, nine wrong finals; twins had 98 wrong stages. The independent 65-command reconstruction matched 1,523,712 chosen signs, including all 127 stressed wrong signs.

[Clock ledger](../data/results/coupled_cassette/state_path_20261214/table/timing.csv). Launch cycles 0-39 and 44-83 (end exclusive). Read ends 207 or 267. From the latest read to the next earliest aperture opening, allowing one sample at each end, there are 498,460 ticks (3,956.032 us). Per 480 cycles (4.568 ms): 78 driven cycles, two sign selections, one projection, one comparator, an address choice and a feedback latch. Independent edge timing is unproven. The diagnostic two-read test pays for both projections. Do not mistake the simulated absence of measurement back-action for physical independence. Known digital commands and a one-bit mux plus latch remain cheaper.

**Decision.** R89's inter-slot storage claim is rejected for this model. The later result is narrower: the same short-lived linear response carries two time-selectable signs **within** one packet. This does not prove long-term retention, a physical device or superiority to electronic memory. Next offline test: freeze 39/5/39 and both windows, perturb phase evolution and response shape independently of pulse gain, and compare with an electrical model capable of a dip and return. Check whether the weakest +3.203 mV survives. Do not tune the selected release as a holdout or turn the experiment into external sensing.

## Reproduction

Use local archives, the previous R89 tables and a fresh directory. R90-R92 reuse seeds 20269414-416. R94 uses 20269514-516, R96-R97 20269614-616, R100 20269714-716, R101 20269814-816, R102 20269914-916. Launch/receiver draws +10,000 with R89 conventions for the mixed readout; R100/R101 have a separate second-window generator seeded with `[seed + 10000, 100]`. The inventory contains hashes of the local captures, not the captures. [Nine synthetic regressions](../tests/test_cassette_state_path.py) added. 239 cassette/lookup tests passed. [Audit](../analysis/cassette_state_report.py) verified 124 input and 48 output hashes. Four prior inventories were checked unchanged.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_state_path --output "$out/knockout"
.venv/bin/python -m analysis.cassette_state_cross --output "$out/crossed"
.venv/bin/python -m analysis.cassette_last_pair --output "$out/original"
.venv/bin/python -m analysis.cassette_residual_study --output "$out/packet"
.venv/bin/python -m analysis.cassette_residual_programs --output "$out/streams"
.venv/bin/python -m analysis.cassette_mixed_bounds --output "$out/mixed"
.venv/bin/python -m analysis.cassette_residual_load --output "$out/load"
.venv/bin/python -m analysis.cassette_residual_replay --base "$out"
.venv/bin/python -m analysis.cassette_coast --output "$out/coast"
.venv/bin/python -m analysis.cassette_return --output "$out/return"
.venv/bin/python -m analysis.cassette_return_programs --output "$out/two_reads"
.venv/bin/python -m analysis.cassette_stagger --output "$out/stagger"
.venv/bin/python -m analysis.cassette_time_table --output "$out/table"
.venv/bin/python -m analysis.cassette_state_report --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```