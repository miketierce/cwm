# Cassette and motherboard preflight | 2026-12-12

**Decision: hold fabrication.** The model often transmits a signal. The October-sized change in electrical termination never controls that signal strongly enough to meet the proposed gateway criterion. Those are different outcomes. Keep a three-slide model as the reference. Do not choose a placement, finalize a four-port PCB or extrapolate to MEMS from this study.

![Four panels comparing detectability, drive loss, resonant shunts and reduced boundary strength](../data/results/coupled_cassette/preflight_20261212/decision.png)

## What was measured

The [October record](lab_diary_20261029.md) concerns Plate D on its old mount, **not** any proposed cassette. Offline replay reproduced the saved decay results across 12 windows and termination results across six, including exclusions. Nine ringdown windows passed their historical cut: amplitude lifetime 0.937-1.721 ms (median 1.357 ms). Four termination windows passed: 73.74, 90.59, 105.09 and 116.40 kHz. Opening **both** transmitters shifted the modes by 20.9-39.7 Hz (0.077-0.176 linewidths) and changed lifetime by a median +6.5%. The terminal capacitance estimate, 4.12 nF, includes the old cable and is a lower bound there, not a specification for the proposed disc. The [October slide pickup run](lab_diary_20261021.md) clipped; its voltage gain was not used.

The [protocol](CASSETTE_PREFLIGHT_PROTOCOL.md) was written before the first new sweep, using the [PR 18 proposal](COUPLED_CASSETTE_ACOUSTIC_GATEWAY_BUILD.md) and [PR 19 corrections](https://github.com/miketierce/cwm/pull/19). The passive-shunt and survivor challenges were **post hoc**. Counts are coverage of chosen grids. Repeated probes, seeds, noise budgets and electronics settings are not independent builds or success probabilities.

## Simulated cassette behavior

**G2: transmission is plausible, not established.** Drive A, change B, sense the last slide. Require the modeled mechanical component at least 10 dB above electrical pickup plus assumed noise in two or more windows, at the carrier and over a fixed one-linewidth band, in both states and after drift. Model access to the separate components makes this an optimistic screen. A real experiment needs matched broken-path controls.

| Slides | Fixed mount, 0.1% floor | Fixed mount, 1% | Handling stress, 1% | Fixed mount, 10% |
| --- | ---: | ---: | ---: | ---: |
| 3 | 128/160 | 94/160 | 89/160 | 0/160 |
| 4 | 112/160 | 75/160 | 59/160 | 0/160 |
| 8 | 68/160 | 32/160 | 16/160 | 0/160 |

The floor is relative to an isolated resonant response, not volts. Each 160-case grid combines eight spring couplings, four link losses and five linear frequency spreads. In the three-slide 1% fixed-mount slice, G2 falls from 27/32 with matched sites to 4/32 at +/-10 linewidths. The four- and eight-slide chains both reach 0/32 there. These are endpoint results, not a limit on how much information multiple internal pickups might carry. Eight is a scaling stress, not a supported motherboard population.

**G3: no placement winner.** Alternating sign alone preserves endpoint magnitude and singular values. Doubling assumed spring coupling raised carrier magnitude by at least 20% in 267/620 connected three-slide window cases. That calculation includes weak signals. It does not say alternating ends doubles coupling. Disc location changes overlap with real mode shapes, which this one-mode-per-slide model cannot resolve. Rail geometry, pad placement and contact pressure remain unknown.

**G4: reject ordinary termination as the basis for this gateway.** Require G2 and a consistent change of at least 6 dB in band magnitude or 30 degrees at the carrier, plus complex change greater than three times the largest modeled drift, noise or electrical-only change. The transferred October effect passed **0/2,880** cases (959 met G2), and **0/23,040** combined motherboard cases (7,672 met G2). In the 1% fixed-mount three-slide slice, maxima across G2-qualified configurations were only 0.80 dB and 14.1 degrees. No tuning to favorable notches.

Positive controls at the same 1% floor, three slides, fixed mount: half-linewidth detuning passed 0/160, one linewidth 63/160, three linewidths 72/160; doubling damping 0/160, multiplying it by 11 passed 60/160. One linewidth here is roughly 226-300 Hz. These are sensitivity points, not a minimum achievable shift or a component recommendation.

## Motherboard implications

**G0: do not freeze the analog design.** The screen uses 1.65 V peak sine drive, 1 dB allowed attenuation, 10 mA peak sinusoidal current and 5 degrees of timing error. They are trial budgets, not ratings. Of 315 TX, 720 RX and 54 skew conditions, 112, 572 and 23 respectively met their own budgets. Those separate counts are not a joint board qualification.

| Historical carrier | Loss at 220 ohm, 4.12 nF | Phase lag | Peak sine current |
| --- | ---: | ---: | ---: |
| 73.74 kHz | 0.71 dB | 22.8 deg | 2.90 mA |
| 90.59 kHz | 1.03 dB | 27.3 deg | 3.44 mA |
| 105.09 kHz | 1.33 dB | 30.9 deg | 3.85 mA |
| 116.40 kHz | 1.58 dB | 33.6 deg | 4.15 mA |

- A 220-ohm total source path crosses 1 dB near 89.3 kHz, rising to 4.93 dB at 255 kHz. Lower resistance trades attenuation for edge current: even 220 ohm gives a 15 mA ideal initial step for 3.3 V. No GPIO, driver or switch is cleared by the sine test. A dummy load is an electrical control, not evidence for an acoustic signal.
- At 116.4 kHz, a 5-degree timing allowance is about 119 ns. Deterministic drive lag is separate from inter-channel skew. Simultaneous timing, reference capture and per-channel phase calibration matter.
- A 2.5-fold change in assumed stray capacitance generated apparent >=6 dB contrast in all 270 such electrical-only trials, even without mechanics. This is a ratio, not necessarily a detectable signal. At assumed isolated gain 0.01 V/V, raising TX-to-RX coupling from 0.1 to 1 to 10 pF reduced G2 counts from 1,612 to 800 to 0 per 2,560 joint cases. The model assumes a 1 Mohm receiver, 100 pF extra loading and 10 microvolts per drive volt of noise. The gain and parasitics are **not** measurements.
- The board sweep is first-order circuit analysis, not SPICE or a routed layout. It does not settle motional impedance, slew, switch transients, charge injection, protection recovery, saturation, rail noise, thermal behavior or firmware timing. Candidate ICs remain unqualified.

## Resonant boundary follow-up

**Exploratory only.** A second grid varied site frequencies, bond strength by +/-40%, and direct A-to-last coupling to represent a rail bypass. It used 1,536 topologies (two sizes, four couplings, two link losses, four mismatch levels, three bypass levels and eight paired seeds). The transferred gate and unchanged controls each passed 0/1,536. Increasing bypass from zero to the strongest setting raised transferred G2 from 390/512 to 507/512 without a single G4 pass. A strong output can come from a path that avoids B.

The follow-up infers one piezo stiffness coefficient per window from the measured shift between 220 ohm and open, then compares open with 15 hypothetical loads. The ideal short, five resistors and three capacitors passed **0/13,824** combined. Inductance can resonate with the piezo capacitance and increase contrast. At 4.12 nF, 470 uH resonates near 114 kHz. The predicted strength depends on electrical loss and tune.

| Series shunt | Nominal G4 / 1,536 | G4 across nominal and +/-10% capacitance / 1,536 |
| --- | ---: | ---: |
| 470 uH + 22 ohm | 633 | 121 |
| 470 uH + 100 ohm | 25 | 12 |
| 680 uH + 22 ohm | 769 | 9 |
| 680 uH + 100 ohm | 32 | 11 |
| 1 mH + 22 ohm | 220 | 0 |
| 1 mH + 100 ohm | 10 | 0 |

**The shunt model fails an important cross-check.** At 116.4 kHz it predicts an open/grounded lifetime ratio of 1.204 against 0.990 measured, even getting the direction wrong. At 90.6 kHz it predicts 1.222 against 1.069. The transfer from two TXs on a plate to one disc on B is not identified. The capacitance corners vary the hypothetical B terminal at constant piezo force coefficient, not a confidence interval on the old measurement. Inductor parasitics and additional modes are absent.

**Attempt to falsify the best surviving candidate.** Select the 121 robust 470 uH / 22 ohm cases (81 three-slide and 40 four-slide). Add a two-node electrical null with direct A-to-RX and indirect A-to-B-to-RX capacitive pickup, using the same stray capacitance on each link. Sweep three assumed isolated voltage gains, three parasitics and four phases per topology. Veto electrical-only contrast. Test nominal, half and quarter boundary stiffness changes relative to grounded. This is a one-way superposition, not a fully reciprocal electromechanical network.

| Assumed strength | G4 per 4,356 trials | Settings passing all four phases / 1,089 |
| --- | ---: | ---: |
| Full | 2,002 | 406 |
| Half | 3 | 0 |
| Quarter | 0 | 0 |

Only the **mechanism** merits further modeling. Do not buy inductors from this result. The selected subset overstates generality, and even full-strength electrical loading is unverified.

## Short-term history and failures

**G5: reject a linear history advantage.** At 0.2, 1 and 5 amplitude lifetimes between impulses, median previous-bit accuracy was 74.6%, 98.1% and 50.0%. The matched electronic recurrence achieved exactly the same decoded accuracy in all 864 trials. A single oscillator scored 64.9%, 52.0% and 50.1% respectively. A useful transient is plausible; an advantage over the same electronic dynamics is not. Even the longest accepted historical free decay retains less than 6e-26 of initial amplitude at 100 ms under exponential decay.

The test uses unit velocity impulses on A, one displacement sample per interval from each other port, 128 taps, 2,048 scored symbols per session, independent binary sequences and noise, and fixed least-squares weights in a second simulated session with measured-scale frequency displacement. Three paired seeds and three additive noise levels are used. This is not a measured classifier, precision study or full task benchmark. The numerical comparator checks equivalence by construction, not hardware cost.

**G6: reject built-in fault tolerance.** At one lifetime, masking one receiver reduced median accuracy from 98.1% to 50.6% for three slides and from 98.3% to 68.5% for four. Masking two left 49.6% and 57.4%. The digital masking control tied in all 3,888 trials. A disconnected electrical readout can change mechanical loading, which a software mask cannot test.

## Decision and reproducibility

Keep the [November workload gate](WAVE_LOOKUP_DECISION_20261122.md). G1 reseating, real placement advantage, G7 compiled transformations and G8 full-system cost remain open. Before reconsidering fabrication, first require a jointly consistent model that predicts **both** held-out frequency and loss changes, then a robust G4 result across plausible single-port strengths and measured electrical backgrounds. A model matching only the shift is insufficient. A future experiment would need complex single-port impedance, cross-transfer and matched disconnected controls; those data are not in this archive. No hardware was accessed.

The first sweep uses 41 frequency points per band. It transfers each accepted October window to all sites in turn, not four simultaneous modes of a real slide. Same-mount drift shifts all sites by both signs of the observed between-run displacement. Handling adds both signs of the median selected June E3 drift fraction (about 0.177%, a different plate). The exact grids and hashes are in the run records.

- [First run manifest](../data/results/coupled_cassette/preflight_20261212/manifest.json), [summary](../data/results/coupled_cassette/preflight_20261212/summary.json), [cassette cases](../data/results/coupled_cassette/preflight_20261212/cassette.csv), [board plus cassette](../data/results/coupled_cassette/preflight_20261212/joint.csv), [TX](../data/results/coupled_cassette/preflight_20261212/tx.csv), [RX](../data/results/coupled_cassette/preflight_20261212/rx.csv), [timing](../data/results/coupled_cassette/preflight_20261212/skew.csv), [leakage](../data/results/coupled_cassette/preflight_20261212/leakage.csv), [placement](../data/results/coupled_cassette/preflight_20261212/placement.csv), [history](../data/results/coupled_cassette/preflight_20261212/history.csv), [dropout](../data/results/coupled_cassette/preflight_20261212/dropout.csv).
- [Shunt summary](../data/results/coupled_cassette/shunts_20261212/summary.json), [load cases](../data/results/coupled_cassette/shunts_20261212/shunts.csv), [challenge summary](../data/results/coupled_cassette/challenge_20261212/summary.json), [challenge cases](../data/results/coupled_cassette/challenge_20261212/challenge.csv).

From the repository root with the archived raw captures present, choose fresh output paths. The chart command reads the original dated directories.

```sh
.venv/bin/python -m pytest tests/test_coupled_cassette.py tests/test_cassette_preflight.py -q
.venv/bin/python -m simulations.cassette_preflight --output /tmp/cwm-preflight
.venv/bin/python -m simulations.cassette_shunts --output /tmp/cwm-shunts
.venv/bin/python -m simulations.cassette_challenge --source /tmp/cwm-shunts/shunts.csv --output /tmp/cwm-challenge
.venv/bin/python -m analysis.cassette_preflight_plot
```