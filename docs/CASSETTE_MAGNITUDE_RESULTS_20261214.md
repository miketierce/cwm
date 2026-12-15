# R124-R127 | Which exceptions can share a magnitude detector?

**Use opposite polarities for disjoint keys, not for a shared prefix.** In the nominal mechanical model this lets 47 pairs that could not share a signed threshold share a pickup. The full 892-key drawing went from 614 to 567 pickups, but still needed 614 comparisons and 2,120 plates. The measured quantity is simulated velocity, not energy stored in glass. No build: no demonstrated process margin or complete energy advantage.

[R123 handoff](lab_diary_20261214_joint_rom.md) | [Four-input protocol](CASSETTE_MAGNITUDE_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/magnitude_20261214/inventory.json)

## R124 | The four inputs were not enough

The frozen target's sparse predictor should propose `e` on `LF,e,r` and `LF,k,e`, not on the two crossed inputs. LF means newline. The same three input tones drive every row. An assumed mirrored contact reverses the force in junction coordinates on the three plates for the second key. Springs, damping, clock and dimensions remain those of [R121](CASSETTE_JOINT_ROM_PROTOCOL.md). One electronics channel takes the magnitude of one signed 1 us aperture at the end of the 4 ms drive. At threshold 0.25:

| Input | Signed mean | Magnitude decision |
| --- | ---: | --- |
| `LF,e,r` | +0.31817 | accept |
| `LF,k,e` | -0.32036 | accept |
| `LF,e,e` | -0.00021 | reject |
| `LF,k,r` | -0.00198 | reject |

**But the two equal, opposing LF plates cancel.** This detector accepted both endings under all 65 prefixes: two intended hits plus 112 nonkeys, 13 keys with a different correction and three other keys with the same correction. An electronic LF equality gate repairs the nominal result by moving part of recognition back to the electronics.

This is more than an unlucky drawing. Let the signed sample be $A(a)+B(b)+C(c)$. If the two hits have the same sign, exchanging the endings preserves their total, forcing a crossed hit. If they have opposite signs, changing the common prefix translates both scores by the same amount. Two scores already farther apart than the rejection interval cannot both fit inside it. On 61 other prefixes neither ending is a valid `e` exception. **Any such two-sided scalar row must therefore make at least 61 unwanted detections** if it passes the four examples. This is a row-level limit, not a theorem about arbitrary multi-sample networks, conflict logic or precomputed joint inputs.

## R125-R126 | Keep the prefix in time

[One-window protocol](CASSETTE_SQUARE_PROTOCOL.md) | [Two-window protocol](CASSETTE_TWO_TAP_PROTOCOL.md) | [All-address outcomes](../data/results/coupled_cassette/magnitude_20261214/probes.csv) | [Reachable corners](../data/results/coupled_cassette/magnitude_20261214/corners.csv)

One LF plate now drives the junction alongside four opposed ending plates. Shift the entire first bus by a quarter cycle at the reference time and increase force by $\sqrt{3}$. No lookup decides the launch. The electronic readout is part of the proposed computation.

* **R125:** square the real motion before averaging over 5 us. The `LF,l,e` rival scored 0.28802 RMS, above 0.28513 for the weaker target. No threshold works. Squaring the average did not help either.
* **R126:** integrate two 1 us samples 8 us apart, then compare their mean square. On the RMS scale, the two hits were 0.47377 and 0.50184; the strongest other input was 0.38564. At the prescribed 0.46904 cutoff, exactly two of **274,625** fired. The absolute value of the two-sample average failed. The useful information was in how the two samples differed. Uncoupled electronic summation with the same dynamics also worked.
* With a mean launch-level reference, the selected six queries passed 48/48 gain-only corners from rest. Adding +/-0.25 us source phase produced **32 errors in 384**. For `LF,e,r`, gains `(0.9,1.1,1.1)` and timing `(+0.25,-0.25,+0.25)` us gave 0.45285 against 0.48468. Earlier queries did not generally rescue it. With 1 um smaller plates both hits disappeared. Do not promote this cold, key-informed timing to a full cartridge. Neither selected key appeared in the known text replay, so language agreement alone could not test this row.

## R127 | Compile around the failure

[Matching rule](CASSETTE_OPPOSED_PROTOCOL.md) | [Eligibility](../data/results/coupled_cassette/magnitude_20261214/matching.csv) | [Hybrid drawing](../data/results/coupled_cassette/magnitude_20261214/hybrid_layout.csv) | [Bounds](../data/results/coupled_cassette/magnitude_20261214/guarantees.csv)

Use the **single** aperture again. For same-output keys differing at all three positions, dedicate three positive and three negative plates. In the ideal limit only a complete triple earns three votes of one sign. No prefix is canceled. Test both signs individually against every rival; this is stronger than checking only whether their union is correct. With a common source monitor the six-part cutoff is 0.385 times reported level. Compare maximum-cardinality pairings, breaking ties by total margin, without language labels. No claim of a globally minimal circuit.

Of 18,995 candidate pairs, all separated from rest; only 1,500 cleared the R123 gain, phase, older-motion, 1% monitor bias, 2% hidden transfer and 0.02 receiver allowances. Of those, 1,498 have a forbidden exchange under the earlier one-sided rule. Hidden transfer is shared by same-bus alternatives in a row; independent errors on each mirrored contact are not covered.

| Design | Opposed pairs | Pickups | Comparisons | Keys in rows clearing bounds |
| --- | ---: | ---: | ---: | ---: |
| From-rest pairing | 381 | 511 | 892 | 332 |
| Guarded pairing | 212 | 680 | 892 | 892 |
| Previous R123 grouping | 0 | 614 | 614 | 892 |
| Retain R123 groups; pair remaining singles | 47 | **567** | 614 | 892 |

Example, hybrid row 520: `'me` and `alo` select `n`, giving +0.47253 and -0.46060. Exchanging first letters gives `ame` and `'lo`, only +0.15217 and -0.14024. Each of the 47 new pairs breaks a signed-only conflict. Removing the negative gate or disconnecting the negative drives loses 47 keys. No contradiction with R122's 342-row lower bound: magnitude implements two thresholds on one channel, not a single signed threshold.

All three designs reproduced every nominal address. The hybrid's weakest guaranteed margin is just 0.00001559. At 5% hidden error only 47 keys remain in passing rows. An actual negative-side miss on `rut` returned space instead of `e`. Reducing all sides by 1 um gave 723 wrong addresses from rest; the rotary-inertia and 0.5% load challenges each lost all 892. See [stress counts](../data/results/coupled_cassette/magnitude_20261214/stresses.csv) and [adverse trajectories](../data/results/coupled_cassette/magnitude_20261214/witnesses.csv). A failed bound is not itself an observed error.

## System result

The plate model supplies selective signed superposition. The magnitude, reference, arbitration, corrections, default table and verifier remain electronic. The uncoupled electronic control matched all cold addresses too. [Known text](../data/results/coupled_cassette/magnitude_20261214/replay.csv): 28,521/34,632 agreement, identical to direct sparse. [Greedy replay](../data/results/coupled_cassette/magnitude_20261214/verification.csv): 4,608 verified IDs, 2,590 rounds and 5,064 windows including 456 discarded successors. This is the frozen character proxy, not fresh language testing or measured inference speed.

| Illustrative nJ per verified ID, warm | Paired call costs 1.5 singles | Costs 2 singles |
| --- | ---: | ---: |
| Serial target | 1,003.22 | 1,003.22 |
| Dense / indexed / sorted sparse | 837.63 / 840.20 / 847.66 | 1,106.08 / 1,108.64 / 1,116.11 |
| Hybrid electronic copy | 840.40 | 1,108.85 |
| R123 split, 1 us powered | 852.88 | 1,121.33 |
| Hybrid, 1 us powered | 853.38 | 1,121.82 |
| Hybrid, 1 ms powered | 1,157.49 | 1,425.94 |

[Direct bills](../data/results/coupled_cassette/magnitude_20261214/direct.csv) | [Readout bills](../data/results/coupled_cassette/magnitude_20261214/costs.csv) | [Previous bills](../data/results/coupled_cassette/joint_rom_20261214/costs.csv). The hybrid saves 47 channels but needs a third width reference, reversed connections and joins. At 1 pJ per active pickup its support costs 0.926 nJ more per request than R123. Holding other prices fixed, the crossover is **20.70 pJ per pickup** versus R123 alone. At 1 ms awake the hybrid beats R123's 1,182.20 nJ but still loses to direct lookup. The separate two-key trial costs 870.37 versus 853.52 for its digital equivalent in the cheaper case. These are sensitivity allowances on the same 4.568 ms slot, not a statement that any receiver meets the noise, power or bandwidth assumptions.

**Decision: keep the pairing rule, no fabrication.** For a shared prefix the extra time observation accomplished something absolute value alone could not. To justify another design, require it to keep that information without paying for a separate high-bandwidth detector for each group. Test the prefix changes and nearest rivals first.

## Reproduction

Use the existing offline inputs and CPU environment: NumPy 2.0.2, SciPy 1.13.1, NetworkX 3.2.1 and PyTorch 2.8.0. [Dynamics](../simulations/cassette_magnitude.py) | [Compiler](../analysis/cassette_opposed.py) | [Study](../analysis/cassette_magnitude.py) | [Tests](../tests/test_cassette_magnitude.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_magnitude --output "$out/magnitude"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

374 tests passed. Independent real time integration checked the limiting 5 us scores and a two-slot adverse case. Recovered all 892 keys from each saved drawing and directly checked all hybrid addresses. Reconciled 30 bills and nine input and 14 output hashes. Do not overwrite earlier runs.