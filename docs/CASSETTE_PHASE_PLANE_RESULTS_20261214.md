# R133-R135 | At what point in the motion is the exception visible?

**Read the earlier negative swing.** On the two rows that defeated a positive threshold clock, an earlier signed velocity average separated all four intended keys from all other addresses under the specified uncertainties. At the original midpoint even a perfect classifier of the two noisy coordinates and the reported launch level can be given identical observations requiring different answers.

**Do not build this bank.** The timing rule does not generalize well enough. More importantly, even perfect recognition cannot pay for the current three drives and reserved idle time at the inherited prices. These are offline results for the frozen reduced model, not measurements or a physical lower bound.

[Previous result](CASSETTE_CROSSING_RESULTS_20261214.md) | [Midpoint protocol](CASSETTE_PHASE_PLANE_PROTOCOL.md) | [Time search](CASSETTE_PHASE_WINDOW_PROTOCOL.md) | [Frozen bank trial](CASSETTE_EARLY_READ_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/phase_plane_20261214/inventory.json)

![Two trial pairs. Each has overlapping displacement and velocity errors at the center and separates under the earlier negative-velocity comparison.](../data/results/coupled_cassette/phase_plane_20261214/phase_plane.png)

Left: the dots are raw simulated means, the boxes are the allowed errors, and the cross is a common possible reading. Right: slide the averaging window on the **same** two launches with the same velocity errors. Green is wanted, red is not. The dotted line is the chosen time. The figure shows the negative-velocity branch only.

## R133 | Can direction resolve the collision?

Keep the R130 4 ms rising drives, final 9 us gate, phase origin and drawings. At the massless junction let `V = dx/dt` and `D = -Omega*x`, where `Omega = 2*pi*100000` per second. Both use the same normalized velocity scale. A velocity coefficient with complex rate `p` contributes `-Omega/p` times itself to D. This applies to the driven tones and the decaying modes, not just the steady response. D is positive near the center for a resonant positive port. Positive `D*V` means motion toward equilibrium. `hypot(D,V)` is an electronic readout, not the energy in the plates. These are two observations of one motion, not two independent memories.

* [Old adverse launches](../data/results/coupled_cassette/phase_plane_20261214/witnesses.csv): at the midpoint the radius divided by the reported drive is 0.42382 for `t-l` and 0.15473 for `u-t`. A 0.385 level fixes this particular failure. But `t?` and `u?` (each followed by a space) both cross their 0.5775 level. At their own positive velocity peaks `t-l` and `u-t` are both approaching equilibrium.
* [Old interval rivals](../data/results/coupled_cassette/phase_plane_20261214/intervals.csv): use the center of one representative dwell per R132 start bin, not a new continuous-time proof. Displacement readings have disjoint error bars in 121/125 cases on each row. With the saved velocity offsets, direction is reliably opposite in 59/125 and 23/125 cases. Allow either meter a fresh +/-0.02 error about the underlying signal and those counts are 58 and 21. Different readings do not by themselves supply a common decision rule.
* [Every nominal address](../data/results/coupled_cassette/phase_plane_20261214/midpoint.csv): at the midpoint absolute velocity misses both keys on each row. Absolute displacement and radius each incur 63 extras on row 252, none on 564. Radius does admit a separate threshold on each row: strongest wrong to weakest wanted is 0.62847 to 0.78472 on 252 and 0.33420 to 0.39194 on 564. No common level, even scaled by `3/N`: the first requires at least 0.83796 before scaling and the second less than 0.78389. An uncoupled electrical sum gives the same error counts.

### A stronger test than a failed bound

The [fixed launch records](../data/results/coupled_cassette/phase_plane_20261214/collisions.csv) give explicit pairs from rest. Both members report a mean launch level of **1.023**. The following are common meter readings **before** division by that level. Each pair requires different outputs and the nonmember has no other exception.

| Row | Key vs rival | Required IDs | Read | D | V | Largest error needed on either meter |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 252 | `t?` vs `u?`, then space | 58 vs 61 | Instant | 0.723578 | -0.020566 | 0.019935 |
| 252 | same | 58 vs 61 | 0.25 us mean | 0.723011 | -0.020582 | 0.019838 |
| 564 | `t-l` vs `s-l` | 43 vs 39 | Instant | 0.394115 | 0.061511 | 0.016716 |
| 564 | same | 43 vs 39 | 0.25 us mean | 0.393678 | 0.061399 | 0.016672 |

A bounded search minimized the larger coordinate difference subject to overlapping possible monitor levels. The calculation replays rounded feasible launches, not a claim about optimizer convergence. Gains are within 0.9 to 1.1, phase errors within +/-0.25 us, per-bus hidden transfer within 2%, monitor bias within 1%. Set each meter's offset to half the difference toward the other trial. Independent evolution of the real coupled spring equations with three sine generators and two integrating meters agrees within 1e-9; the tightest offset still has 0.00006488 spare.

This rules out a guaranteed **single midpoint** decision on those observations, including nonlinear rules. It allows nuisance settings to differ between trials, not during a trial. The point and mean examples use the same drives but separately chosen offsets. It does not cover perfectly calibrated common errors, knowing individual launches, using other rows or reading at another time.

## R134 | Move the observation

[Search results](../data/results/coupled_cassette/phase_plane_20261214/windows.csv). Average the two coordinates separately over 0.25 us. Test 129 legal window centers, 256 projection directions, and the two axes. For a radius, lower-bound each desired response by its strongest guaranteed projection. Bound every nonmember direction by the largest projected upper bound divided by `cos(pi/256)`. Use the R132 gain-ratio calculation, separate meter errors and decayed prior-slot bounds. The two orientations of row 564 must share one time but can use separate signed levels. Positive maximum gaps below are sufficient; negative bounds do not prove an error.

| Best guarded gap over the grid | D alone | V alone | Two-coordinate projection | Radius |
| --- | ---: | ---: | ---: | ---: |
| 252, including history | -0.04718 | +0.02502 | +0.02891 | -0.01407 |
| 564, including history | -0.02120 | +0.00539 | +0.00539 | -0.01183 |

Adding displacement widens the best margin on 252 but is unnecessary on either row. On 564 the best projections are exactly the two signs of velocity. The uncoupled sum also has positive velocity gaps (+0.03238 and +0.01188). Both rows have solutions, so there is no all-times impossibility claim.

## R135 | Freeze one earlier read

Take the 0.25 us mean centered **2.1875 us before gate center** (3993.3125 us from launch). Compare negative velocity to the monitor times `1577/2048`, `1194/2048` or `783/2048` for three, four or six plates. Six-plate rows also accept positive velocity above `838/2048` times that monitor. This is one analog measurement with two comparison branches on 47 rows. R132 allowed only a positive crossing sustained for a continuous dwell. Here both the polarity and the operation (average then compare) have changed.

[All 258 trial decisions](../data/results/coupled_cassette/phase_plane_20261214/trials.csv) pass on their own row: four R130 launches, 250 R132 interval rivals and the four R133 averaged collisions. These are repeated challenges, not independent samples. Exhaustive checking on each row selects only `t?` and `g?` followed by space on 252, only `t-l` and `uat` on 564. [Worst branch margins](../data/results/coupled_cassette/phase_plane_20261214/bounds.csv) under prior motion and the full error budget: +0.001986 on 252, +0.002258 and +0.010536 on 564. Adding a separate +/-15.625 ns sample-placement uncertainty costs 252 its guarantee (-0.000423). This is not evidence of a reachable error.

* [All 567 rows, 274,625 addresses](../data/results/coupled_cassette/phase_plane_20261214/controls.csv): from rest the frozen levels missed 25675 (comma, apostrophe, newline) and 88725 (`I`, newline, newline), no false hits or conflicts. The old symmetric levels at this new time and the uncoupled sum with the new levels each reproduce the nominal map. Removing the second comparison misses 49. A common -1 um change costs 703 outputs; rotary inertia costs 880; adding 0.5% mass loses all 892. No evidence for fabrication tolerance or a uniquely mechanical advantage.
* [Complete-row guarantees](../data/results/coupled_cassette/phase_plane_20261214/coverage.csv): 129 rows / 185 keys at the exact clock, 117 / 165 with placement uncertainty, 1 / 1 at 5% hidden transfer instead of 2%. The 185 overlap the 675 rounded-clock keys in 155. Thirty are new to the guaranteed set, 520 are lost, and neither covers 187. No combining policies. The two diagnostic rows were used to choose these settings; the rest were not retuned.

## What the job costs

[Resources](../data/results/coupled_cassette/phase_plane_20261214/resources.csv) | [Known text](../data/results/coupled_cassette/phase_plane_20261214/replay.csv) | [Verified calls](../data/results/coupled_cassette/phase_plane_20261214/verification.csv) | [Reader bills](../data/results/coupled_cassette/phase_plane_20261214/costs.csv) | [Wired predicates](../data/results/coupled_cassette/phase_plane_20261214/wired.csv) | [Direct alternatives](../data/results/coupled_cassette/phase_plane_20261214/direct.csv)

Use only those 129 rows (447 plates, 131 comparisons), with the base for omitted entries. Over the 34,632 known requests the 185-key predictor rescued 760 and spoiled 130: **74.16%** agreement (73.49% by distinct context), versus base 72.34%, R132 partial 79.87%, full 82.35%. Cached physical firings matched a direct implementation of those exact rules at every address. No exception lookup in the source. All 4,608 generated IDs matched serial after greedy verification. The new subset took 2,633 rounds / 5,156 windows, versus 2,637 / 5,164 base and 2,590 / 5,064 full.

| Warm supply nJ per verified ID, illustrative | Pair costs 1.5 singles | Pair costs 2 singles |
| --- | ---: | ---: |
| Serial | 1003.22 | 1003.22 |
| Base | 851.32 | 1125.52 |
| Dense full lookup | 837.63 | 1106.08 |
| Indexed full lookup | 840.20 | 1108.64 |
| Full sparse search | 847.66 | 1116.11 |
| Same 185 rules wired directly | 852.87 | 1126.63 |
| Early 185, aperture only | 866.94 | 1140.71 |
| Early 185, awake for 1 ms | 937.56 | 1211.32 |
| Two-meter radius, **hypothetical** full work only | 854.93 | 1123.38 |

The partial predictor's **target alone** is `(110*1000 + 2523*1500)/4608 = 845.16` nJ per ID. Making its reader free cannot beat dense. Even granting the failed radius the full schedule does not help. The bills include controller work, startup, standby, drive, routing, powered receivers, comparisons and arithmetic, with a separate 65-slot qualification sensitivity. No measured rail prices or demonstrated aperture timing.

**A limit on the schedule, not on the material.** Matching the full lookup would mean 116 singles and 2,474 paired calls, so the target work cancels. Dense spends 32,802.98 nJ on *all* remaining work, or **13.259 nJ per proposal** including apportioned fixed costs. At the inherited prices three 1 uW drives for 4 ms cost 12 nJ. A 1 uW common standby during the nonoverlapped 4.568 ms slot adds 4.568 nJ. That is already **16.568 nJ**, before any pickup, logic or startup. Reducing comparator count alone cannot close this gap. Reopen only with a changed work or supply budget, for example multiple useful decisions per launch, a shorter paid slot or a different verified workload. Keep the earlier signed read as a diagnostic.

## Reproduction

[Motion](../simulations/cassette_phase_plane.py) | [Pairs](../analysis/cassette_phase_plane.py) | [Window search](../analysis/cassette_phase_window.py) | [Bank](../analysis/cassette_early_read.py) | [Study and service](../analysis/cassette_phase_plane_study.py) | [Tests](../tests/test_cassette_phase_plane.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_phase_plane_study --output "$out/phase_plane"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

The runner refuses existing destinations and checks predecessor inventories. 394 related tests passed. Independent checks covered all 614 branch minima, 15 bills and 11 input / 16 output hashes. No new training, data acquisition, firmware or hardware.