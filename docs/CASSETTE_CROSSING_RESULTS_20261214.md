# R128-R132 | Can the motion set one flag?

**Yes from rest in the nominal model. No reliable full cartridge or energy win.** A positive comparator could replace two stored samples and their squared sum on the original two-key example. On the frozen 892-key layout it reduced the comparator count from 614 to 567, but added continuous monitoring and 567 resettable flags. Under the earlier error budget there are rows for which no preprogrammed threshold curve can guarantee the required pulse. Do not build this implementation.

[Previous result](CASSETTE_MAGNITUDE_RESULTS_20261214.md) | [Probe protocol](CASSETTE_CROSSING_PROTOCOL.md) | [Bank protocol](CASSETTE_EVENT_BANK_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/crossing_20261214/inventory.json)

![Simulated junction signals showing the two intended keys above the threshold at separate times, and one row where an incorrect signal can exceed the desired one](../data/results/coupled_cassette/crossing_20261214/trajectories.png)

## R128-R129 | Two times, one decision

Keep the R126 five-part junction and 4 ms drive. The comparator is armed for the last 9 us. The electronics keep **whether** the signal ever crossed, not when, its sign at a predetermined instant, or a numerical peak. The simulation computes extrema only to check that flag. A threshold applied throughout a window is not the single linear observation ruled out by R122. The glass model remains linear; thresholding and retaining the result are electronic.

The original phase at the old 0.46904 cutoff missed `LF,e,r` and caused 126 unwanted detections. Its strongest rival exceeded its weaker target, so changing only the cutoff could not repair it. Rotate all three drives by the same quarter turn: the prefix now crests near the center and the two opposed endings reinforce it at different times. The old cutoff still admitted 61 extras. The exploratory **0.535** cutoff admitted only the two intended queries across all 274,625 inputs. LF means newline.

| Desired input | Peak | Peak time relative to center | Time continuously above 0.535 |
| --- | ---: | ---: | ---: |
| `LF,k,e` | 0.64562 | -1.655 us | 1.870 us |
| `LF,e,r` | 0.57375 | +1.569 us | 1.111 us |

The highest rival `LF,l,e` stayed below 0.49510. The intervals did not overlap. No single sampling instant could have registered both at this cutoff. An uncoupled electronic sum also passed. Reversing one ending contact lost a hit and fired on a nonmember. The geometry and orientation matter; the result does not establish uniquely acoustic computation.

[Exhaustive results](../data/results/coupled_cassette/crossing_20261214/probes.csv) | [Intervals](../data/results/coupled_cassette/crossing_20261214/events.csv) | [Adverse cases](../data/results/coupled_cassette/crossing_20261214/corners.csv). Using the mean launch monitor, the same six probes passed all 48 cold gain corners. Add +/-0.25 us phase-equivalent source error and 19/384 cold decisions fail, versus 32/384 for the old two-tap read. Across rest and six preceding inputs the counts are 149/2,688; a desired peak can be below 0.511 while a rival reaches 0.565 after normalization. These are chosen corners, not error probabilities or a new validation set. The two keys do not occur in the known R118 text.

## R130-R131 | The full bank

Use the [unchanged R127 drawing](../data/results/coupled_cassette/magnitude_20261214/hybrid_layout.csv), **not** the special five-part probe. All unit-amplitude sources cross zero with positive slope at the gate center, independently of the desired key. The upper and lower orientations of a six-plate row can now give positive peaks at different times. One comparator sees each row's junction. Threshold `0.77 * 3/N` for N plates, scaled by mean reported drive. An exactly-one check returns the wired correction, otherwise the base. Both gates below were tested from rest on every address; neither had a miss, extra hit, collision or ambiguous threshold decision in that case.

| Complete rows certified out of 567 | Final 9 us | Final 5 us |
| --- | ---: | ---: |
| Nominal, from rest | 567 | 567 |
| Earlier motion, gain, phase, offset and perfect level monitor | 272 | 308 |
| Also 1% monitor bias and 2% downstream amplitude variation | 16 | 21 |
| Same bias and 5% downstream variation | 0 | 0 |

[Bounds](../data/results/coupled_cassette/crossing_20261214/bounds.csv) | [Short-gate protocol](CASSETTE_SHORT_GATE_PROTOCOL.md) | [Controls](../data/results/coupled_cassette/crossing_20261214/controls.csv) | [Witnesses](../data/results/coupled_cassette/crossing_20261214/witnesses.csv). Certification requires at least 0.25 us continuously high for each true key and no rival crossing. It is stricter than checking a few examples. A failed bound alone does not imply an actual error.

* Row 564 should select `e` for `t-l`. A legal adverse launch never exceeded 0.35081 against 0.37589. On another trial the same row fired for `u-t` with at least 0.41406 sustained against 0.39386. Even normalized, the wrong sustained signal exceeds the correct peak. Both cases changed the draft. A narrower gate still produced actual errors.
* A single center sample missed all 892 exceptions. Disabling the negative drives lost 47. Independent filters summed electrically passed the nominal event test. A common -1 um side error caused 57 wrong addresses, fewer than R127's 723, but adding rotary inertia caused 828 and 0.5% added mass lost all 892. Not fabrication evidence.

## R132 | Can a better clock fix it?

[Protocol and accounting](CASSETTE_CLOCK_ENVELOPE_PROTOCOL.md) | [Clock levels](../data/results/coupled_cassette/crossing_20261214/clocks.csv) | [Row limits](../data/results/coupled_cassette/crossing_20261214/clock_rows.csv)

At each of 129 times, find the highest possible wrong response divided by the same launch monitor, including error and prior motion. Take the maximum over all rows of each width. Interpolate between those guarded levels. Full-precision shared curves certified **433 rows / 681 keys**. A separate curve per row certified 475 rows / 751 keys. Only the shared version was priced. Rounding all levels upward on a 12-bit grid left **430 rows / 675 keys**. Remove the other rows at compilation; no electronic exception lookup rescues them. This is a partial predictor, not an 892-key pass. Exact interpolation, scaling and comparator bandwidth are assumptions.

**Stronger than a failed margin:** for one legal wanted trajectory in each of rows 252 (`t?` followed by a space) and 564 (`t-l`), divide all possible starts of a 0.25 us high interval into 125 bins. For every bin there is an actual wrong launch whose monitored signal stays above the desired one throughout every interval starting there. The rival can vary by bin, but never changes ID, gain, phase or receiver setting mid-trial. Any preprogrammed curve admitting the wanted interval also admits one such wrong interval. The minimum normalized gaps, including interpolation error, were +0.04137 and +0.00626. Row 456 covered only 119/125 bins: inconclusive.

This rules out a guarantee for those specific rows, signals and independent trial uncertainties, even with a row-specific time curve multiplied by the same scalar monitor. It does **not** rule out different physical encoding, measuring more of the launch state, multiple observations, or using non-monotone logic. It assumes each row must reject nonmembers without help from another row. [Coverage](../data/results/coupled_cassette/crossing_20261214/blocking.csv) | [All 375 intervals](../data/results/coupled_cassette/crossing_20261214/intervals.csv). Use the matching `rising` miss in the witness table for each desired launch; rivals use +0.02 offset and 0.99 monitor factor.

## Work and energy

[Known replay](../data/results/coupled_cassette/crossing_20261214/replay.csv) | [Verification](../data/results/coupled_cassette/crossing_20261214/verification.csv) | [Bills](../data/results/coupled_cassette/crossing_20261214/costs.csv) | [Wired equivalents](../data/results/coupled_cassette/crossing_20261214/wired.csv) | [Direct](../data/results/coupled_cassette/crossing_20261214/direct.csv)

The 675-key subset gave 79.87% agreement over 34,632 known draft requests (79.35% by distinct context), versus 82.35% full and 72.34% base. All policies returned the same 4,608 IDs after greedy verification on the 72 old prompts. Partial: 2,607 target rounds and 5,097 evaluated windows; full: 2,590 and 5,064. The simulator caches the exhaustively checked event maps to replay those calls. The proposed encoder has no lookup of the desired decision. The two constant-gate full maps are from-rest comparisons only; they do not qualify for continuous service under stress.

| Illustrative supply nJ per verified ID, warm | Paired call costs 1.5 singles | Costs 2 singles |
| --- | ---: | ---: |
| Serial | 1,003.22 | 1,003.22 |
| Dense lookup | 837.63 | 1,106.08 |
| Previous R127 hybrid | 853.38 | 1,121.82 |
| One flag per row, 9 us / 5 us | 857.45 / 856.23 | 1,125.89 / 1,124.67 |
| 675-key partial with shared clock | 1,278.13 | 1,548.31 |
| Same partial without time-curve overhead | 861.49 | 1,131.67 |
| Same partial wired directly | 845.13 | 1,115.31 |

Versus the [previous bill](../data/results/coupled_cassette/magnitude_20261214/costs.csv), 47 fewer comparisons did not pay for arming, reset, latching and longer active time. At 1 pJ per decision the 9 us gate adds 7.58 nJ per request. Varying only that common comparator price, it would take over 162 pJ per comparison to pass R127, **not** to beat direct lookup. The three interpolated references cost 387 word reads and 387 updates per slot at the stated prices. No complete rail measurements, demonstrated 0.25 us flag, or buildable timing guarantee.

**Decision: keep the phase-to-time rule, close the single positive event as a robust full-bank solution on these drawings.** A useful next falsifier is whether a second independent observation can reject the actual `u-t` trajectory without suppressing `t-l`, with fewer resources than the digital predicate. Merely reshaping the same threshold has a concrete obstruction.

## Reproduction

The [motion solver](../simulations/cassette_crossing.py) uses the previous mechanical modes. Piecewise-linear interpolation error is bounded by the sum of absolute driven and decaying second derivatives times the squared time step divided by eight. At each instant, a highest-scoring nonmember of a two-key row needs at most the top three contributions on each bus. Check each row output independently of the key labels. [Study](../analysis/cassette_crossing.py) | [Bank](../analysis/cassette_event_bank.py) | [Clock proof](../analysis/cassette_clock_envelope.py) | [Service](../analysis/cassette_event_service.py) | [Tests](../tests/test_cassette_crossing.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_crossing --output "$out/crossing"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

385 tests passed. Independent real-force integration reproduced four complete trajectories within 2.3e-9 normalized units. Checked all 375 saved intervals, 27 bills, 11 input and 18 output hashes and the frozen predecessor inventories. The tests assess the simulation, not a physical implementation.