# R103-R108 | Two vulnerable joins, one reversible change of order

2026-12-14. After [R90-R102](CASSETTE_STATE_PATH_RESULTS_20261214.md), local `0a75937`. [Diary](lab_diary_20261214_return_stress.md) | [Inventory](../data/results/coupled_cassette/return_stress_20261214/inventory.json) | [Reproduction](#reproduction)

**Use the failure pattern to choose the encoding.** The older bit lost its bound on exactly two transitions: SET then TOGGLE, and CLEAR then HOLD with a new preset of one. On these joins only, exchange the two launch signs **and** reverse which read time the stored bit selects. The new program preserved the requested truth table, passed the joint hard screen in all 60 variants of each archive, and removed 20 errors from 24 adverse endings. It still takes 480 cycles and one read. This is a post-hoc response to a failed test, not a pass for the original program. The rule needs electronic control logic.

**A three-mode electronic filter passed the same hard screen without the rule**, even after limiting its single-command peak. Neither path was reliable at higher scatter. These are offline linear simulations of computation inside a closed pack, not hardware measurements, new short bursts, passive inter-slot memory or evidence for a material advantage.

![Two weak joins, a terminal counterexample, bounded margin recovery and the higher-scatter tradeoff](../data/results/coupled_cassette/return_stress_20261214/return_stress.png)

## Fixed experiment

[R103-R104 protocol](CASSETTE_RETURN_STRESS_PROTOCOL.md). The plate models use four-cycle differences of archived long-drive steps from `F2_20261029_215522` and `F2_20261029_221306`. Per substitution, 20 rises and ten grounded releases, each with nominal and 1.5x older-tail lifetime. These are 60 correlated variants, not independent devices. The earlier and later substitutions are from the same apparatus, not holdouts. Release 6 is a known weakness. Prior motion after the newest packet uses the fitted continuation, not a measured train of short responses.

At 105,087.572977 Hz, launch 39 cycles, wait five, launch another 39. Release at cycles 39 and 83. Select one four-cycle signed real projection ending at 207 or 267. The ages of the older/newer contributions are 168/124 and 228/184 cycles respectively. Ordinarily a stored zero selects the early (newer) sign and a one the late (older) sign. With signs supplied older first, `00` CLEAR, `01` TOGGLE, `10` HOLD, `11` SET. A bit is one only for a positive read. The actual result, not the expected answer, feeds the next read selection. Only the electronic bit is preset between words; the wave continues.

The [clock ledger](../data/results/coupled_cassette/state_path_20261214/table/timing.csv) is unchanged: two launches, 78 driven cycles, one read, one comparator and one electronic feedback bit in 4.567619 ms. There are 498,460 ticks (3,956.032 us) from the latest read to the earliest following aperture with the sample allowances. Shared switching has **three** spare ticks, not a guarantee for independently moving pulse edges. Launch sign routing and read-control delays are not measured.

## R103 | Hard margins

[All settings and witnesses](../data/results/coupled_cassette/return_stress_20261214/stress/cases.csv) | [Summary](../data/results/coupled_cassette/return_stress_20261214/stress/summary.csv) | [Implementation](../simulations/cassette_return_stress.py)

The zero-additional-error calculation matched 244 R101 rows (minimum, startup and finite witness within 1e-8 mV). Retain the four turns, -1/0/+1 sample placements at 781,250 Hz, independent 0.9-1.1 launch gain and +/-0.25 us equivalent phase, +/-2 degrees common reference, three quiet RMS plus 2% level offset. Quiet is 5.178151 mV, level 238.035683 mV, combined guard 20.295168 mV. Consider all signs, rest, the immediately prior commands and a geometric absolute bound on all older motion. A second enumeration allows only a prior command capable of producing the selected address, plus rest.

The extra uncertainties are **assumptions**. Rotate each contribution by `exp(2*pi*i*drift*age_seconds)`, including sample displacement, another 480 cycles on the previous packet and the same increment on each earlier recurrence. At 5 Hz the central four contributions rotate by 2.878/2.124 and 3.905/3.152 degrees. This is a shared post-release phase error, not a new drive, mechanical model or frequency sweep. Add a complex disk independently to each newest unit response before launch gain, 1% = 2.380357 mV. Do not add this disk to the older model. In replays a given age has one fixed complex change in the nominal local signed response frame, shared over placements, turns and polarities.

For a fixed reference and drift minimize each signed launch projection over its phase interval, subtract disk radius times reference magnitude, then minimize over gain. Bound the reference arc by its endpoints, center and enclosing tangent intersection; the last is not a realizable witness. Across a drift grid interval of width `h` Hz the interpolation allowance per term is at most `1.1 * abs(axis * response) * (2*pi*age_seconds)^2 * h^2 / 8`. Apply to the newest and explicit previous terms, with the remaining motion bounded absolutely. The disk support is independent of drift. This covers the interior for any fixed allowed settings, hence also their minimum. At 0.5 Hz grid spacing the largest plate allowance was 0.0014453 mV. A nonpositive bound alone does not establish a wrong decision.

| Additional challenge | Later newer minimum mV | Later older minimum mV | Older passing / 60 | Wrong two-packet witnesses |
|---|---:|---:|---:|---:|
| None | +10.621 | +3.203 | 60 | 0 |
| +/-1 Hz | +10.112 | +2.904 | 60 | 0 |
| +/-5 Hz | +8.326 | +1.591 | 60 | 0 |
| +/-10 Hz | +6.621 | -0.195 | 58 | 0 |
| 0.25% disk | +9.431 | +2.013 | 60 | 0 |
| 0.5% disk | +8.240 | +0.822 | 60 | 0 |
| 1% disk | +5.860 | -1.558 | 57 | 3 |
| +/-5 Hz and 1% | +3.565 | -3.170 | 55 | 3 |

Earlier joint: +5.630 mV newer and -1.505 mV older, 60/60 and 57/60 respectively, three wrong two-packet witnesses. Restricting the predecessor to a possible feedback result does not restore either older bound. Even the worst joint older startup is positive (+3.046 mV later). History matters.

[Loss-of-certificate brackets](../data/results/coupled_cassette/return_stress_20261214/stress/limits.csv), varying one error at a time, 14 bisections and at most 0.25 Hz drift spacing: later 1.601046 to 1.602499 mV or 9.42444 to 9.42627 Hz; earlier 2.434984 to 2.436437 mV or 10.07446 to 10.07629 Hz. The lower endpoints passed, the upper ones did not. These are not physical failure thresholds. Across edge types and ages, [unpaired complex mean differences](../data/results/coupled_cassette/return_stress_20261214/stress/variation.csv) are 1.273-5.426 mV; median distances of later responses from the earlier mean are 7.052-10.050 mV. Each capture enters once. This neither validates the 1% assumption nor estimates independent uncertainty.

## R104 | Actual failures

[Linked histories](../data/results/coupled_cassette/return_stress_20261214/programs/histories.csv) | [Random programs](../data/results/coupled_cassette/return_stress_20261214/programs/summary.csv)

From rest, SET once, three or seven times then TOGGLE. SET supplies the real one that arms the late read. TOGGLE should end at zero, with no later overwrite. Reuse the previous drive, actual turn, axis, shape, placement and -5 Hz throughout each example; charge the adverse guard at the end. All eight uncertified variants have the 1.5x older tail. Positive entries below are wrong terminal ones.

| Archive / edge and index | 2 packets mV | 4 packets mV | 8 packets mV |
|---|---:|---:|---:|
| Earlier rise 2 | +0.080673 | +0.647616 | +0.648819 |
| Earlier rise 7 | +0.536536 | +1.239142 | +1.241036 |
| Earlier release 0 | +1.054392 | +1.487684 | +1.489203 |
| Later rise 3 | -0.223534 | +0.589327 | +0.591834 |
| Later rise 9 | -0.761247 | -0.072311 | -0.070538 |
| Later rise 10 | +2.439841 | +3.051803 | +3.053470 |
| Later rise 11 | +1.922766 | +2.514120 | +2.515314 |
| Later release 6 | +2.700649 | +3.099255 | +3.100652 |

Seven of eight have a realized wrong sign, 20/24 endings. Rise 9 remains unresolved: neither a positive hard bound nor an observed counterexample in these histories. An unrestricted late read after CLEAR is a different example: it requires an intervening preset of one in a correct chain.

Random runs use all 256 four-command words, each preset, three shuffled orders, a twin with opposite presets on identical waves, gain and read displacement draws, and turn zero. Clipped phase and noise respect the hard limits; RMS runs use unbounded Gaussian timing and noise. No extra constant comparator offset is drawn. Shape trials use fixed 1% radial changes with random angles for the four ages per seed. These are not exhaustive hard tests. No clipped or 0.25 us RMS mistakes on either archive, either preset arm, any of six conditions (368,640 stages and 92,160 finals per plate arm and condition). The counterexamples still stand.

Later scheduled errors / wrong finals at 0.5 us RMS: frozen 74/20, -5 Hz 127/33, +5 Hz 35/9, shape alone 101/30, slow plus shape 169/43, fast plus shape 46/12. Earlier frozen 54/16 and slow plus shape 149/39. Opposite presets, slow plus shape: earlier 198/19, later 244/26. Larger scatter is a separate failure mechanism; HOLD accounts for 100 of 169 later scheduled wrong stages, including propagated errors. The direction of drift changes the risk.

## R105 | Electronic comparison

[Declared design](CASSETTE_MODAL_CONTROL_PROTOCOL.md) | [Calibrations](../data/results/coupled_cassette/return_stress_20261214/electrical/circuits.csv) | [Poles and residues](../data/results/coupled_cassette/return_stress_20261214/electrical/modes.csv) | [Bounds](../data/results/coupled_cassette/return_stress_20261214/electrical/summary.csv) | [Programs](../data/results/coupled_cassette/return_stress_20261214/electrical/trials.csv)

Three stable envelope modes (center and +/-875.729775 Hz) beat four times per packet. Nominal amplitude lifetime 118.514550 cycles, packet decay 0.017420. Constant input residues account for rectangular drive and the trailing four-cycle projection. The projected decay after the aperture clears release is proportional to `exp(-age/lifetime) * (1 - cos(2*pi*(age-176)/120))`. Unlike a one-pole decay it can suppress ages 168 and 184 while retaining 124 and 228. No operand labels, delayed copies, per-read fit or switching of poles. Numeric integration of the three driven states and output integral, including displaced ages and a previous packet, agreed within 8.2e-9 mV. The inherited long-tail pole changes older motion, not the newest response; the stretched modal control changes all pole lifetimes with fixed residues.

| Electronic path | Single-input peak bound mV | Frozen older mV | Joint newer mV | Joint older mV |
|---|---:|---:|---:|---:|
| Inherited nominal pole | n/a | -47.199 | -18.538 | -52.518 |
| Inherited 1.5x tail | n/a | -50.018 | -22.018 | -55.293 |
| Three modes | 241.369 | +7.769 | +45.189 | +2.494 |
| Peak capped | 238.036 | +7.381 | +44.219 | +2.114 |
| 1.5x lifetime, unchanged residues | 253.556 | +31.400 | +70.857 | +25.626 |
| Sidebands disconnected | 124.042 | -34.501 | -21.372 | -39.529 |

The original normalization is at release, not at peak. The capped path instead releases at 234.749 mV and peaks near 237.995 mV. The peak bound spans a **single unit launch** from drive onset through a complete beat after the aperture clears, with a derivative allowance; later beats shrink. It is not a bound for a whole train with gain error. Nominal and capped sums of absolute input residues: 8.304 and 8.190 mV per cycle per unit command. Matching this projection or peak does not match energy, component tolerances, dynamic range, bandwidth or physical noise. All three full banks made zero mistakes in the R105 draws (6,144 stages per condition and arm for each bank), including 0.5 us RMS. See the new R108 failure below. An ordinary digital mux selects the supplied second bit for zero, first for one, with one latch. It implements the same truth exactly without any wave or tuned modes.

## R106-R107 | One paid slot

[Post-hoc protocol](CASSETTE_JOIN_PROTOCOL.md) | [Per-join bounds](../data/results/coupled_cassette/return_stress_20261214/joins/bounds.csv) | [Histories](../data/results/coupled_cassette/return_stress_20261214/joins/histories.csv) | [Slot ledger](../data/results/coupled_cassette/return_stress_20261214/joins/costs.csv) | [Program counts](../data/results/coupled_cassette/return_stress_20261214/joins/summary.csv)

Only late `11 -> 01` and late `00 -> 10` have any nonpositive joint entry. Insert an actual HOLD before the endangered command, **before** a word preset. At `00 -> 10` that added HOLD must see zero, hence the safe early read. A correct CLEAR has zero for either incoming state. The resulting `10 -> 10` is safe for either preset. At `11 -> 01`, SET supplies one, `11 -> 10` is safe, then `10 -> 01` is safe. This establishes the induction from startup, not immunity to an already corrupted bit. One packet of silence instead advances older motion by one decay factor without a read, launch or reset. It is not rest. Both policies cover every join with earlier minimum +2.672 and later +1.413 mV. [Placing HOLD after the endangered command](../data/results/coupled_cassette/return_stress_20261214/joins/margins.csv) leaves the original negative bounds.

For 24 matched endings the before-HOLD and silent policies each gave zero wrong reads, including all 24 added HOLD decisions. After-HOLD kept all 20 wrong terminals and added 20 wrong HOLDs. Release 6, two useful slots: +2.701 mV original, -3.820 mV with HOLD, -2.671 mV with silence. For 2,048 useful commands pay 259, 258 or 257 additional slots (67, 66 or 65 before presets). Throughput falls from 218.93 to 194.35-194.52 useful commands/s. Silence avoids two launches and a read per guard compared with HOLD. Both require recognizing the join.

Fresh clipped and 0.25 us runs: no useful or added-read mistakes. At 0.5 us RMS later scheduled slow plus shape, original 172 stage errors / 45 finals, HOLD 243/50 plus 61 wrong extra reads, silence 181/46, after-HOLD 183/56 plus 74 wrong extra reads (59 wrong returned states after trailing holds). Opposite preset original 151/58, silence 141/59. A paid interval is not a general solution to scatter.

## R108 | Exchange without waiting

[Post-hoc protocol](CASSETTE_JOIN_SWAP_PROTOCOL.md) | [Wiring](../data/results/coupled_cassette/return_stress_20261214/swaps/wiring.csv) | [Margins](../data/results/coupled_cassette/return_stress_20261214/swaps/margins.csv) | [Replay](../data/results/coupled_cassette/return_stress_20261214/swaps/histories.csv) | [Fresh programs](../data/results/coupled_cassette/return_stress_20261214/swaps/summary.csv)

For the same two vulnerable command joins, exchange `01` and `10` **on this instruction only** and select `incoming XOR exchange` as the read address. No decision, predicted state or error flag enters the exchange trigger. For a pair `(a,b)` and incoming state `s`, the usual output is `s ? a : b`. The exchanged pair with complemented address gives `!s ? b : a`, identical for both inputs. Either change alone complements the answer on a mixed pair. A new preset changes only `s`; even an actual wrong bit is used as supplied. The original physical position keeps its own gain, timing and noise draws.

Only a mixed command changes, so the previous physical command is CLEAR or SET exactly when the previous logical command was. The trigger is valid even following an exchange. With arbitrary incoming states the two routed forms remove four physical command/read combinations, leaving 28 active joins plus eight rest cases. All successors, including consecutive mixed pairs, remain accounted for. The new worst later join is late TOGGLE then TOGGLE (tied with HOLD then HOLD). Earlier minimum +2.672185 mV; later **+1.412742 mV**, 60/60 in each. Capped filter +2.193295 mV. Order alone has the same physical separation but computes the wrong truth. Add electronic predecessor recognition or a precomputed flag, sign routing and read-enable XOR. No added clock slot, projection, comparator or second stored result. A mux plus latch remains simpler for already digital inputs.

| Adverse SET then TOGGLE | Wrong endings / 24 | Release 6, two slots mV |
|---|---:|---:|
| Original | 20 | +2.701 |
| Order only | 24 | +49.425 |
| Address only | 24 | +129.723 |
| Both | 0 | -72.966 |

All original prefixes reproduced. The paired finals ranged from -82.071 to -58.022 mV; those particular realizations are not worst-case margins. After matching 108 R107 baseline rows, R108 used fresh shuffles with 258, 259 and 252 marks per 2,048 instructions. On bounded draws and 0.25 us RMS, frozen and slow joint, both arms and both archives, **0/368,640 wrong stages and 0/92,160 wrong finals per plate condition and arm** with either paired or original. Each single change inverted exactly 46,140/46,140 marked local decisions per such group. In the scheduled arm this gave 69,480 wrong stages and 21,060 wrong finals. A local inversion and an error propagated from a previous bit are different counts.

| Slow joint, 0.5 us RMS | Original stages / finals | Paired stages / finals | New / corrected stages |
|---|---:|---:|---:|
| Earlier scheduled | 280 / 90 | 247 / 42 | 87 / 120 |
| Earlier opposite | 281 / 88 | 300 / 38 | 127 / 108 |
| Later scheduled | 323 / 99 | 284 / 54 | 90 / 129 |
| Later opposite | 294 / 93 | 343 / 51 | 152 / 103 |

The later paired local errors actually rose from 230 to 243 scheduled and 231 to 274 opposite. Lower final error counts can hide earlier mistakes. On fresh R108 draws the capped filter also failed at 0.5 us RMS (three scheduled errors, one final out of 1,536 programs, both original and paired; no opposite errors). Seed 20270215, zero-based program 414, preset one, TOGGLE CLEAR TOGGLE TOGGLE. CLEAR's second launch has +2.567 us equivalent phase. Its early read gave +7.699 mV instead of a zero under slow joint stress. Two subsequent toggles preserved the error. No join in this example was routed. [Independently rebuilt slow-joint errors](../data/results/coupled_cassette/return_stress_20261214/swap_errors.csv) include these failures.

**Decision:** use the predictable weak transition as a command-encoding rule within the declared model. Do not treat the wrong sign itself as a dependable instruction. No fabrication or external sensing. Next internal question: can the two opposite single-change errors serve as a deliberate, controlled complement on an unknown incoming bit? Compare both ways to invert, retain the paired identity and include digital XOR, timing and sign-routing costs. Freeze R108 before any further stress. Require complete prefix truth and hard margins, not merely improved finals.

## Reproduction

Use the local archives and unchanged R101/R102 results. R104/R105 seeds 20270014-016, R107 20270114-116, R108 20270214-216. Disturbances `seed + 10000`, independent added-HOLD draws `seed + 20000`, shape angles from `[seed, 104]`. Each stage refuses to overwrite saved results. Run from the repository root into a fresh directory:

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_return_stress --output "$out/stress"
.venv/bin/python -m analysis.cassette_return_programs_stress --base "$out"
.venv/bin/python -m analysis.cassette_modal_control --base "$out"
.venv/bin/python -m analysis.cassette_join_study --base "$out"
.venv/bin/python -m analysis.cassette_join_swap --base "$out"
.venv/bin/python -m analysis.cassette_return_stress_report --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```

[Ten synthetic tests](../tests/test_cassette_return_stress.py), 249 related tests passed. [Audit](../analysis/cassette_return_stress_report.py): 133 input and 32 output hashes, 5,808 join cells, 576 aggregate rows, 2,520 attainable grid projections, 1,056 adverse selected reads. Direct summation of 64 past commands plus current, omitted bound below 2e-74 mV, reproduced R108 slow joint counts across 17,842,176 selected signs, with 2,358 errors listed for the two truth-preserving policies together. Each arm reuses draws; these are not independent trials. Five preceding inventories reverified unchanged. Raw capture files remain local.