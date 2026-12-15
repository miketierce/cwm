# R121-R123 | One mechanical signal for an exception

**The model can combine three symbols before any electrical decision. It still needs a threshold, and the tested bank does not earn its cost.** The strongest design used 614 pickups for 892 exception keys. It reproduced all 274,625 addresses in the nominal model. A 1 um reduction in side length made 720 addresses wrong. No recommendation to build this design.

[R119-R120](CASSETTE_FIXED_ROM_RESULTS_20261214.md) | [R121 protocol](CASSETTE_JOINT_ROM_PROTOCOL.md) | [R122 pooling](CASSETTE_JOINT_POOL_PROTOCOL.md) | [R123 reference](CASSETTE_JOINT_REFERENCE_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/joint_rom_20261214/inventory.json)

## What changed

Previously, each exception needed three receivers and a digital AND. Here three uniform input buses drive the earlier square plate drawings. Their center patches connect by equal springs to one ideal massless junction per row. Its signed velocity is the mean of the attached patch velocities by force balance. The springs also load the plates. A single comparator observes that junction; there is no electrical decision for each character. The nonlinear step is **still electronic**.

For `he<space>`, inputs 46, 43 and 1 launch 118, 115 and 73 kHz on every row. The first drawing uses 2,112, 2,140 and 2,686 um squares. A single signed reading from rest is 0.9413; its strongest wrong input, `ie<space>`, gives 0.6436. Changing only the first side to 2,392 um selects `He<space>` instead. The output bits for `s` remain in fixed connections. The input never sees an exception lookup. One hit selects the wired value; no hit or a collision falls back to the base. The frozen target verifies every proposal.

**Model boundary.** This is an unbuilt, reduced fundamental-mode model, not a replay of a measured junction. It assumes identical contact geometry, unloaded observation, isolated rows and Q=300. R119's higher-mode bound does not carry over to this shorter read. Phase the real tones to crest at the center of the final 1 us of the 4 ms drive. The slot is 4.568 ms. Acquiring one such mean per row in parallel, with 0.02 normalized error, is not demonstrated on the bench.

The [solver](../simulations/cassette_joint_rom.py) uses the mean displacement of a centered half-side patch as the coordinate. Effective mass is one quarter of the substrate mass divided by the squared fundamental patch overlap. Each spring adds a restoring force proportional to that patch's departure from the common mean. In nominal reference units the added stiffness matrix is $0.10(I-\mathbf{1}\mathbf{1}^T/N)/300$. Integrate the driven poles over the aperture; bound old motion by the largest release per pole, the quiet decay and a geometric series. Keep the worst older commands, +/-10% gains and one receiver error. The results are conditional on this linear model and these uncertainties, not manufacturing tolerances.

## R121 | One row per key

[Two drawings](../data/results/coupled_cassette/joint_rom_20261214/pair.csv) | [Margins](../data/results/coupled_cassette/joint_rom_20261214/margins.csv) | [Controls](../data/results/coupled_cassette/joint_rom_20261214/controls.csv) | [Adverse commands](../data/results/coupled_cassette/joint_rom_20261214/adverse.csv)

| Dedicated rows | Weakest correct | Strongest rival | Rows clearing 0.80 |
| --- | ---: | ---: | ---: |
| Nominal, from rest | 0.89458 | 0.66515 | 892/892 |
| Gain, offset and older motion | 0.78084 | 0.75622 | 842/892 |
| Add +/-0.25 us source phase | 0.72231 | 0.76979 | 211/892 |

The last two rows are bounds. From rest, legal gains and phases give `cit` 0.72570 when it should fire and `mam` 0.76460 at a row that must reject it. **No common fixed threshold can classify both.** Lowering the threshold to 0.77 restored all rows without phase error, only 695 with it. Removing those fragile rules retained 79.66% agreement instead of 82.35% on known text.

Disconnect the pickup and all 892 corrections disappear. Rotate the first parts by one row in grouped drawing order: 620 addresses change. Swapping only the two original `h/H` parts leaves their combined map unchanged, as both carry the same output. An ideal electrical mean of independent responses also passed from rest. The model needs tuned selectivity and combination, not uniquely acoustic coupling.

## R122 | Why not one collector per answer?

A linear system fed independently encoded symbols gives one signed score $A(a)+B(b)+C(c)$ at a fixed read time. If `LF,e,r` and `LF,k,e` both trigger correction `e`, then swapping their last symbols produces `LF,e,e` and `LF,k,r` (LF = newline). The two scores still have the same sum, so at least one swapped input must also exceed the threshold. Neither is an exception. This obstruction remains even if the plates are strongly coupled.

Of 26,464 pairs with the same output, **23,081** have such a forbidden exchange. The [certificate](../data/results/coupled_cassette/joint_rom_20261214/pooling.csv) lists mutually incompatible keys within each output class. Summing those set sizes requires **at least 342 rows**, not just the 44 distinct corrections. This is a lower bound, not the optimum. It requires exact, disjoint exception detection, one signed threshold per row, independent symbol inputs and one fixed value per row. It does not cover nonlinear or multiple observations, tolerating false hits or deliberately coding with collisions.

**Use the failure as a rule:** share a pickup among alternatives that differ only in their first symbol and have the same correction. The first bus drives every alternative; the other two ports remain fixed. A large junction dilutes each signal. Grouping all alternatives at threshold 0.80 missed 659 keys. A paid reference of `2.4/N` for N attached plates fixed the cold result but did not provide robust separation.

## R123 | Measure the launch, split the weak pairs

On the worst R121 hit all launches were weak; on the strongest rival all were strong. Instead of guessing the correction, the wire reports just their average amplitude. Compare the junction mean against `0.77 * (3/N) * measured_mean`. The analysis subtracts each source's share of the threshold before taking gain extrema. No key labels or receiver feedback enter the reference. Assume +/-1% monitor bias, +/-2% additional unobserved amplitude error per bus per row, the previous phase, gain and offset limits, and arbitrary old motion. Parallel alternatives share their bus error.

| Grouping | Plates | Pickups | Keys in rows clearing bounds |
| --- | ---: | ---: | ---: |
| One per rule | 2,676 | 892 | 892 |
| All compatible first alternatives | 1,738 | 423 | 433 |
| Adjacent pairs | 2,070 | 589 | 766 |
| Spaced pairs | 2,070 | 589 | 842 |
| Split only failed spaced pairs | 2,120 | 614 | 892 |

Partial counts are row coverage, not certified bank accuracy. One unsafe row can corrupt another. The [post-hoc split drawing](../data/results/coupled_cassette/joint_rom_20261214/split_layout.csv) separates 25 unsafe pairs. The resulting 278 paired and 336 single rows need two references. All decisions clear the specified nominal bounds, but the minimum rejection margin is **0.00001559**. A small unmodeled term could exhaust it. This is not a robust fabrication result.

[Stress results](../data/results/coupled_cassette/joint_rom_20261214/reference.csv) | [Realizable examples](../data/results/coupled_cassette/joint_rom_20261214/reference_adverse.csv) | [All-address results](../data/results/coupled_cassette/joint_rom_20261214/addresses.csv). At 5% hidden error only 75 rows remain certified. From rest `cit` loses its correction (`y` becomes `h`); `nma` triggers a second row and loses its correction (`n` becomes `y`). These are wrong **drafts**. The verifier would still correct them. With unit launch levels, Q=150 or the separate rotary-inertia challenge lost all 892 corrections. A common -1 um side shift caused 720 wrong addresses, +1 um caused 345. Neither the reference nor the grouping rule removes dimensional sensitivity.

## System decision

[Replay](../data/results/coupled_cassette/joint_rom_20261214/replay.csv) | [Target work](../data/results/coupled_cassette/joint_rom_20261214/verification.csv) | [Direct costs](../data/results/coupled_cassette/joint_rom_20261214/direct.csv) | [Junction costs](../data/results/coupled_cassette/joint_rom_20261214/costs.csv) | [Headroom](../data/results/coupled_cassette/joint_rom_20261214/headroom.csv)

The split bank and digital equivalents agree on 28,521 of the same 34,632 R118 text drafts. The 72 reused prompts give 4,608 exact verified greedy IDs, 2,590 rounds and 5,064 evaluated windows including 456 discarded successors. The 695-key omission policy happened to have the same totals on these repetitive prompts, despite 1,533 changed proposals on text. No fresh validation or measured speedup. Cold replay is not evidence of continuous operation for banks without a positive bound.

| Illustrative input nJ per correct ID | Pair costs 1.5 singles | Pair costs 2 singles |
| --- | ---: | ---: |
| Serial | 1,003 | 1,003 |
| Digital dense / indexed / sparse | 838 / 840 / 848 | 1,106 / 1,109 / 1,116 |
| Electronic copy of split wiring | 840 | 1,109 |
| Split, pickups awake for 1 us | 853 | 1,121 |
| Split, pickups awake for 1 ms | 1,182 | 1,451 |

These are [sensitivity allowances](CASSETTE_JOINT_REFERENCE_PROTOCOL.md), including launches, arbitration, monitor and threshold work, conversion allowances, idle, verification and rejects. Even granting 1 us receiver power, charging 65 initial screening slots takes the cheaper split case from 852.88 to 853.33 nJ. At the cheaper paired price the bank has 4.35 nJ per query before support, or 7.08 pJ per pickup. Its modeled support alone already exceeds that budget. True loading, switching, registration, pickup bandwidth and rail energy are unknown. Sharing R119's 154 symbol channels was cheaper in channel count, but left the keys in electrical wiring. The 614 count is a reduction from 892 dedicated joint observations, not from 154.

**Do not build this bank.** It solves the nominal coincidence problem but remains additive. If considering a different mechanism, first require it to separate the two true and two crossed inputs above with a fixed encoder and one common readout, against a cheap electronic implementation. A signed linear sum cannot do so. That is a small falsifier before another full table search, not a reason to assume useful nonlinearity in glass.

## Reproduction

Local frozen data, CPU PyTorch 2.8.0 and NumPy 2.0.2. [Study](../analysis/cassette_joint_rom.py) | [Service](../analysis/cassette_joint_service.py) | [Tests](../tests/test_cassette_joint_rom.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_joint_rom --output "$out/joint"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

363 tests passed. Independently decoded the 892 keys from the split dimensions, checked the 2,786 incompatibility edges used by the lower bound, and integrated the four limiting split trajectories directly (maximum discrepancy below 2e-9 normalized). Reconciled 39 cost rows and nine input and 15 output hashes. Preserve previous runs.