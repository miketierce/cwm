# Two chambers and a revolving boundary | 2026-12-12

**Keep investigating timed exchange. Do not release the motherboard for fabrication.** In this model the door can change **when** a wave is available at the receiving end. It did not provide a convincing increase over reading the permanently connected system at its best time. Two independent drives controlled the sustained levels. Relative phase could even reverse the direction of exchange with the same initial levels.

![Stored transfer, signed flow, residual coupling and the effect of reserving drive amplitude](../data/results/coupled_cassette/exchange_20261212/exchange.png)

A and B show one strong, matched example at the 90.6 kHz anchor, nominal links and no delay. Dots in A mark each policy's scored time, **not** a common deadline. C and D are the separate post-hoc test with a 200 microsecond delay. C uses 90% amplitude and counts joint delivery and independent control, not a benefit over leaving the door open. The horizontal categories in C and D are not evenly spaced percentages.

## What changed

The [previous study](CASSETTE_RELATIONAL_RESULTS_20261212.md) varied a termination on one slide. Here L and R have independent, phase-coherent sources on a shared clock. The intermediate mode B has no source. We test opening both mechanical links together or first admitting motion to B, then releasing it to R. A new assumption is that each link can actually be switched. **No measured switch, shunt or known PCB part has demonstrated that capability.** The old electrical termination is retained as a separate control.

The [protocol](CASSETTE_EXCHANGE_PROTOCOL.md) preceded R9-R11. Four previously accepted [October windows](lab_diary_20261029.md#L430) supply frequency, decay, between-run drift and the size of the old termination effect. Their amplitude lifetimes are 1.062-1.409 ms. They are four scenarios from one plate, not four cassettes. The opening ratios, drive error, mismatch and independent links are assumed. All new results below are simulated. Case counts measure grid coverage; repeated directions, clocks, phases and seeds are not independent physical replicates.

## R9: Can a stored wave cross with both drives muted?

Start with unit activity at one end and zero elsewhere, then turn both drives off. Calibrate opening durations on the nominal model in 0.05-lifetime steps up to two lifetimes. Freeze those durations. Test both directions and read 0.2 lifetimes after closing. Require at least 10% of the **initial** total in the receiving chamber in both directions. Credit a scheduled gain only if each direction also beats the always-open response at that same time by at least five percentage points.

| Schedule | Delivered / 1,152 | Also gained 5 points at same time | Gained 5 points over calibrated open peak |
| --- | ---: | ---: | ---: |
| Both links together, then shut | 262 | 211 | 0 |
| L to B, then B to R, then shut | 179 | 171 | 0 |

Only four staged settings beat simultaneous opening by five points while delivering at least 10%. Those four were the same geometry at four anchor frequencies, with perfect closure and zero delay. Their two schedules had different calibrated durations. No staged setting cleared that margin at a nonzero delay. The largest staged improvement over the open peak was just **0.105 percentage points**. The original grid tested coupling/linewidth ratios 0.3, 1, 3 and 10; only 10 cleared delivery there. Intermediate strengths were tested later.

**Example:** at ratio 10, matched sites and ideal switches, the always-open path gave **44.1%** at 0.2 lifetimes. At 0.5 lifetimes (about 705 microseconds), it gave **9.2%** while the staged door retained **30.5%**. Delaying admission and handoff by 200 microseconds each reduced staged delivery to **17.3%** at its later readout. A timing benefit matters only if the application needs the wave at a specified later time and cannot simply sample earlier.

Ideal closed and wrong-order controls delivered effectively zero. In the wrong order, B can still be excited while R stays quiet. Reversing the packet and mirroring the schedule works in the other direction; this is not a one-way valve. The historical termination control reached at most 44.3% vs 44.1% always open across the grid, with each sampled at its own calibrated time.

## R10: Can the door reverse two maintained levels?

Fill L and R for eight lifetimes. Back off to 75% and 25% for eight more. Then request 25% and 75% for ten lifetimes. Full is the common isolated squared envelope achievable at the drive cap, not physical saturation. Both ends must be within five points at once for at least 90% of the last five lifetimes. Report readiness separately so a good endpoint cannot hide an invalid start.

| Command after the request | Both held / 1,152 | Prepared and held | Median paired early error reduction vs drive swap |
| --- | ---: | ---: | ---: |
| Unchanged, shut | 0 | 0 | Control |
| Old drives, open both links | 0 | 0 | Failed |
| Old drives, cycle L-B then B-R | 0 | 0 | Failed |
| Swap drive levels, stay shut | 768 | 720 | Reference |
| Swap and briefly open both | 765 | 720 | -7.4% |
| Swap and briefly stage | 765 | 720 | -1.6% |

Only 720/1,152 preparations passed: 576/576 at ideal closure and 144/576 with 10% residual coupling. Independent commands held every valid preparation. The two assisted swaps used the same command effort as drive swap, but missed the required 20% median reduction of first-two-lifetime error. The command effort is the integrated squared command, not physical power. Actual drive work in the envelope balance can change with phase even at fixed command effort.

**Why the humidity analogy has a limit:** unlike a scalar concentration, a coherent wave has phase. In panel B, changing only the phase of R from 90 to 270 degrees changed net integrated boundary-to-R flow from **-0.086 to +0.534** in normalized full-level units during a driven swap. These are signed integrated flows, not percentages of an initial packet. A 75/25 level difference alone does not tell a controller which way the wave will move.

## R11: Does a state measurement help choose the opening?

The controller picks once from drive-only, simultaneous assistance and staged assistance. It predicts two-lifetime tracking error from a frozen nominal model. The live method sees noisy end pickups and an upstream phase reference; it never reads B. Unknown initial R phase varies independently of the commanded phase without changing intensity. A separate trial set has no hidden phase change. This is a stress on initial conditions, not a claim that a physical switch rotates phase for free.

- In 36,864 perturbed trials, wire plus pickups reduced median paired early error by **8.45% vs never opening**, but **0% vs the strongest control per trial**. Holds fell to 20,331 vs 20,480 with no opening. Only 18,432 started from qualified levels. Results include all trials.
- Alternatives were the nominal command prediction, never opening, another trial's action at the same configuration, and using L as a phase reference instead of the wire. Under ideal isolation, the wire and self-reference selected the same action in 12,271/12,288 perturbed cases. Against never opening the median paired gain was 14.2% there. That is a use for a state observation, not proof the electrical reference uniquely provides it.
- Without a hidden disturbance there was no median benefit. The required 10% gain over the strongest control with no loss of holds was **not met**. This does not negate the earlier wire-assisted sensing result on a different task.

## Follow-up: can one design do both jobs?

**Post hoc.** Strong links moved a packet; poor isolation spoiled independent preparation. To test the conflict, use six coupling ratios (3, 4, 5, 6, 8, 10) and six residual fractions, with 200 microseconds before opening. Fill one end by driving it alone for eight lifetimes; preserve all residual motion at mute. Require at least 95% of initial activity in the donor, then at least 10% delivered each way. Separately require fill, preparation and the drive-only reversal at **all four** phases. A joint pass means both tasks work in separate trials on the same modeled geometry. It does not mean the gate improved regulation.

Calibrate a nominal two-input/two-output complex response with the links shut and invert it to correct the commands. Never fit to the test link errors. Limit each source to unit amplitude. Reserve 10% of available command amplitude by lowering the common full reference to **81% of the original intensity**. The transfer fraction is still measured relative to initial activity. This model does not charge the SNR penalty of a smaller field.

| Residual link | Uncorrected, 90% drive | Corrected, full drive | Corrected, 90% drive | Also passes small errors | Also gains from closure |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0% | 115 | 115 | 115 | 115 | 25 |
| 0.5% | 105 | 110 | 114 | 114 | 25 |
| 1% | 59 | 67 | 111 | 111 | 25 |
| 2% | 4 | 6 | 106 | 80 | 10 |
| 5% | 0 | 0 | 16 | 12 | 0 |
| 10% | 0 | 0 | 0 | 0 | 0 |

Each row is out of 216 settings. Residual is the fraction of the modeled open link coefficients left when shut, **not** a voltage, power or PCB isolation specification. A 20% amplitude reserve gave the same joint counts as 10% here. Lowering the reference without calibration did not improve the normalized result. Reserve helps by avoiding clipping of the inverse commands. The 90% follow-up used the same unit maximum per source, not the same absolute wave level as the full-drive test.

Small errors require every combination of opposing +/-1% amplitude and +/-2 degree errors on the two commands. None survived all +/-3%, +/-5 degree corners. Even on an isolated linear channel 3% amplitude error is about 6% intensity error, already outside the five-point full-level band. The last column requires a further five-point gain each way over **all three** matched-time controls: always shut, always open and opening after the same delay without closing. All 85 such settings also passed the small-error test. The error corners apply to the powered level test, not to extra switching jitter.

**Next lead: test a fixed readout deadline.** Matched chambers had the most joint passes at 90% amplitude (217/432) but zero closure gains. At one and three linewidths of end mismatch, joint counts fell to 180 and 65, while closure gains rose to 32 and 53. This may just mean that free beating placed a minimum at the chosen observation time. Freeze a workload-specific deadline, perturb it and the phases, and compare closing against earlier sampling plus electronic retention. Do not optimize mismatch on this grid or turn the residual percentages into a parts list. The missing evidence is an independently measured open/closed complex transfer, link loss, switch work and latency for a real boundary.

## Model and reproduction

Each chamber is one mode in the [R8 carrier frame](CASSETTE_RELATIONAL_PROTOCOL.md). A link with opening $a$ and gain $g$ adds $ag(-0.3+i k)(z_i-z_j)$ to site $i$ and the opposite term to site $j$, where $k$ is the coupling/linewidth ratio. Its contribution to total activity rate is $-0.6ag|z_i-z_j|^2$. Coupling redistributes activity; passive loss cannot create it. The accounting integrates forcing, site decay and link dissipation, assigning half the link loss to each end. The balance was checked per site and against an independent ODE solve. Largest absolute coast balance discrepancy in the saved trials was below $10^{-12}$. No energy cost for moving a switch, no transient charge injection, no multiband mode shapes and no physical saturation are modeled.

Test link gain pairs were (1,1), (0.8,1.2), (1.2,0.8). End frequencies were offset by +/-0, 1 or 3 linewidths. R9 and R11 tested lags of 0, 140, 200 and 330 microseconds before opening and again at staged handoff. These are stresses based on [old pin-release timing](lab_diary_20261029.md#L364), not measured mechanical delays. R10 is delay-free. R11 used perfect nominal closure or either asymmetric pair with 10% residual coupling, 16 paired draws per commanded phase, unit random common clock rotation, RMS 0.002 wire noise, 0.001 RX noise and known complex pickup. Observing both ends independently while driving is an instrumentation assumption, not established by a single switched PZT at each end. See the [model](../simulations/cassette_exchange.py) and [controls](../tests/test_cassette_exchange.py).

Run from the repository root with new destination paths. All inputs are local archived records. No bench, fabrication or purchasing operation is involved.

```sh
.venv/bin/python -m pytest tests/test_cassette_exchange.py tests/test_cassette_relational.py tests/test_cassette_preflight.py tests/test_coupled_cassette.py -q
.venv/bin/python -m analysis.cassette_exchange_study --output /tmp/cwm-exchange
.venv/bin/python -m analysis.cassette_exchange_window --output /tmp/cwm-window
.venv/bin/python -m analysis.cassette_exchange_report --study /tmp/cwm-exchange --window /tmp/cwm-window
```

Records: [inputs and thresholds](../data/results/coupled_cassette/exchange_20261212/manifest.json), [decision summary](../data/results/coupled_cassette/exchange_20261212/summary.json), [source-off accounting](../data/results/coupled_cassette/exchange_20261212/packets.csv), [paired directions](../data/results/coupled_cassette/exchange_20261212/pairs.csv), [powered cases](../data/results/coupled_cassette/exchange_20261212/powered.csv), [powered traces](../data/results/coupled_cassette/exchange_20261212/traces.csv), [observer choices](../data/results/coupled_cassette/exchange_20261212/decisions.csv.gz), [follow-up grid](../data/results/coupled_cassette/exchange_window_20261212/window.csv), [drive reserve](../data/results/coupled_cassette/exchange_window_20261212/headroom.csv).