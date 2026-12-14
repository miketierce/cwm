# R109-R110 | What can the glass remove from the machine?

**Keep running parity on the wire-side register.** At one correct update every 4.567619 ms, the reconstructed packet can implement a controlled complement from either unknown state. It does not establish an energy saving. In one implementation, the electronic read address is already the answer. In the other, a direct register needs only the supplied flip bit. The interesting question is what electronics an internal wave lets us leave out.

[R108 handoff](lab_diary_20261214_return_stress.md) | [Job and metric](CASSETTE_COMPLEMENT_PROTOCOL.md) | [Energy assumptions](CASSETTE_PARITY_ENERGY_PROTOCOL.md) | [Run inventory](../data/results/coupled_cassette/complement_20261214/inventory.json)

## Same job

One valid `flip` from the wire, a retained bit `Q` inside the module, the same slot reference, presets, output load and deadline. Publish `Q XOR flip` after **each** input, not just the parity of a finished word. A wrong prefix, discarded command or extra slot fails. The sender cannot see Q. Both modules may use Q locally. Neither has to reproduce a waveform as an output.

The metric selected before scoring was **complete input energy per correct, on-time update**. The accuracy screen is positive signed separation for every bounded service transition and no wrong prefixes in the clipped or 0.25 us RMS replays. This is not a measured error probability. The 0.5 us RMS challenge and arbitrary entrance from another instruction set are separate, retained failures. Absolute circuit allowances were declared after the logic experiment, before the energy calculation.

## R109 | Controlled complement

At 105,087.572977 Hz, send 39 driven cycles, five quiet and another 39. The two signs are `(older,newer)`. Address 0 arms the four-cycle projection ending at cycle 207; address 1 arms the one ending at 267. Only that decision feeds back, including after mistakes. The packet spans 480 cycles, with three shared-switch ticks to spare, not independent edges. Allowing one late sample at 781,250 samples/s leaves **2.025601 ms** after the last read to decide and publish. This is time available, not measured electronics latency.

| Policy | Launch if hold / flip | Read address | Intended next bit |
| --- | --- | --- | --- |
| Plain control | `10` / `10` | Q | Q |
| Order only | `10` / `01` | Q | Q XOR flip |
| Address only | `10` / `10` | Q XOR flip | Q XOR flip |
| Paired control | `10` / `01` | Q XOR flip | Q |

For address only, **connect the select bit to the register instead**. For order only, the two transmitted labels are `NOT flip` and `flip`. A digital selector on Q gives the same answer. An even simpler implementation uses inverted feedback with `enable = flip`. The [direct calculation](../analysis/cassette_complement.py) agreed with parity of the integer prefix counts on 24,576 scheduled and opposite-preset updates. It knows no ideal answer, acoustic coefficient or carrier phase. For valid digital inputs it is exact in the logic model. Neither path has been qualified electrically.

### Which histories work?

Check the intended sign against the [full R106 matrix](../data/results/coupled_cassette/return_stress_20261214/joins/bounds.csv), never the magnitude of a negative margin. Keep +/-0.25 us hard phase, +/-10% gain, +/-1 sample, +/-2 degrees reference, three quiet RMS plus 2% level, shared +/-5 Hz post-release rotation, 1% complex disks on the two newest responses and older motion as in [R103](CASSETTE_RETURN_STRESS_PROTOCOL.md). Both incoming states at every join, including across electronic presets. From rest and during parity service only `10` and possibly `01` can immediately precede the current pair. Older packet signs remain unrestricted in the tail bound.

| Worst signed margin (mV) | Earlier plate | Later plate | Capped electronic modes |
| --- | ---: | ---: | ---: |
| Order only, 12 physical joins | +3.425 | +1.413 | +2.193 |
| Address only, four joins | +3.425 | +1.413 | +2.844 |
| After arbitrary CLEAR/SET, either policy | -1.505 | -3.170 | +2.114 |

[Wiring](../data/results/coupled_cassette/complement_20261214/logic/wiring.csv) | [Margins](../data/results/coupled_cassette/complement_20261214/logic/margins.csv) | [Entry challenges](../data/results/coupled_cassette/complement_20261214/logic/entries.csv)

All 60 variants of each archive passed ordinary service, including both identity controls. Only 57/60 earlier and 55/60 later cleared arbitrary entry. Each archive substitutes 20 rise and ten grounded-release estimates with two assumed older lifetimes. The archives concern the same apparatus. Linear sums of historical long-drive responses and modeled tails are not physical short-pulse trials or independent devices.

**Entry can actually be wrong.** Reproduced the 24 R104 hostile SET prefixes, plus mirrored CLEAR with opposite initial bit and guard. Checked every prefix result before entry; tried both commands on the actual result and on the opposite preset without clearing motion. With no new preset, order-only failed 20/24 SET-to-flip cases, address-only 20/24 CLEAR-to-flip. On later release 6, long tail, the first pair returned +2.700649 mV for a requested zero in order mode, -72.966441 mV in address mode. Mirroring gave +73.031128 and -2.658392 mV for a requested one. With an opposite preset after CLEAR, both policies also failed 20/24 holds. These are targeted cases, not prevalence. The paired identity control here is relative to HOLD, not the R108 protected instruction set.

### Actual feedback

All 256 eight-command words with both initial states, three shuffles, paired opposite presets, continuing motion across words. The [programs](../data/results/coupled_cassette/complement_20261214/logic/programs.csv) keep disturbances attached to physical positions, with slow joint drift and one shape realization per seed. Each policy, plate archive and jitter condition covers 1,474,560 prefix decisions, 184,320 word endings and 737,280 paired prefix comparisons. The two arms share disturbances. Count `lost_preset` once per pair, not once per arm.

**Zero primary errors**, local or inherited, including both identity controls. The [capped three-mode model](CASSETTE_MODAL_CONTROL_PROTOCOL.md) also passed, including its 24,576 decisions per policy at 0.5 us RMS. This electrical control addresses mechanism specificity, not the cheapest way to update parity.

| 0.5 us RMS only | Local mistakes | Inherited wrong prefixes | All wrong prefixes | Wrong finals | Lost preset pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier order | 439 | 1,493 | 1,932 | 439 | 1,932 |
| Earlier address | 470 | 1,552 | 2,020 | 466 | 1,960 |
| Later order | 533 | 1,864 | 2,397 | 533 | 2,397 |
| Later address | 552 | 1,875 | 2,423 | 544 | 2,387 |

[Summary](../data/results/coupled_cassette/complement_20261214/logic/summary.csv) | [Local error ledger](../data/results/coupled_cassette/complement_20261214/logic/local_errors.csv). A wrong bit persists through otherwise correct parity updates. A second local error can accidentally correct it. Do not count only word endings.

## R110 | Energy

**Decision rule independent of the illustrative electronics.** Let $D$ be the avoidable direct-only input energy, $H$ the extra hybrid support and $X$ the extra drive energy, all per request. Identical costs cancel in the difference, not in module totals. The hybrid saves energy only when $D-H>X$. Measure the actual difference in loads; the wire, register or output cannot be treated as removed when both designs still use them.

### Historical-load scenario

[Branch calculation](../simulations/cassette_parity_energy.py) | [Eight pulse trains](../data/results/coupled_cassette/complement_20261214/energy/branch.csv)

Use the actual centered C table: 78 HIGHs of 120 ticks per 575,520-tick packet, 126 MHz. Model one 3.3 V unipolar source through 220 ohm into 4.12 nF, grounded during LOW with no charge recovery. Capacitance is the [historical TX2 estimate including cable](CASSETTE_PREFLIGHT_RESULTS_20261212.md), not a new device specification. At each HIGH of duration $t$, $V_1=V_s-(V_s-V_0)\exp(-t/RC)$ and the supply pays $C V_s(V_1-V_0)$. Decay through the actual LOW before the next edge. Neither a sine approximation nor 78 full swings applies.

All commands and clock turns cost **2.275744 uJ at the drive rail** in this RC model. Heat plus remaining storage equals supply energy. An independent geometric-series sum agreed within 1e-8 nJ. This is not a measurement, a universal lower bound or a full piezo model. The archived scope channel is the junction, not a complete rail-current record. A different load, supply or recovery scheme would require re-establishing the signal margins too.

At equal conversion efficiency that branch alone costs the equivalent of **150.980 uA at 3.3 V over the entire slot**. The direct implementation would have to remove more than that much average rail current, net of added support. This criterion does not require believing a particular XOR power estimate.

### Complete illustrative bills

[Assumptions](CASSETTE_PARITY_ENERGY_PROTOCOL.md) | [Activity](../data/results/coupled_cassette/complement_20261214/energy/activity.csv) | [Components](../data/results/coupled_cassette/complement_20261214/energy/components.csv) | [Totals](../data/results/coupled_cassette/complement_20261214/energy/modules.csv) | [Crossover](../data/results/coupled_cassette/complement_20261214/energy/crossover.csv)

These are **accounting allowances, not sourced part specifications**. Include 90% conversion and input idle, strobe and command loading, preset and retained output, charge transitions, startup and all quiet time. In the packet add the reference, phase and gate logic, sign or address control, driver, terminal branch, one 30-sample acquisition, projection and threshold, extra calibration. No base cost for a second read. No computer or software wave emulator charged to the direct alternative. Balanced service has 12,288 flips, 3,072 presets and 6,920 rising output transitions in 24,576 slots. The extremes change activity, not the service gate.

| Input nJ per correct update, conditional on service | Shared | Extra support | Terminal | Balanced total | All hold | All flip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing register enable | 83.64 | 1.68 | 0 | **85.32** | 85.23 | 85.36 |
| Separate enable with inverted feedback | 83.64 | 16.81 | 0 | 100.45 | 100.30 | 100.54 |
| XOR and register | 83.64 | 16.87 | 0 | 100.51 | 100.42 | 100.54 |
| Wire plus packet, either encoding | 83.64 | 183.92 | 2,528.60 | **2,796.16** | 2,796.07 | 2,796.19 |

The present allowances require more than **2.712523 uJ of avoidable input energy** per slot, equivalent to 161.962 uA at the 3.3 V rail. A deliberately expensive direct path consuming 100 uA plus 1 nF charged per request still leaves the packet 1,025.63 nJ behind. At 200 uA plus the same charge the packet would save 649.16 nJ against that path, but a register need not do that work. This is not a win against the cheaper implementation.

**Augmentation check, post hoc.** Even if a necessary upstream operation paid the entire terminal charge, the difference in the remaining balanced bills is 183.919 minus 1.681 = **182.239 nJ extra**. Sharing the fine clock, gate and driver as well would still leave sign/address control, acquisition, decision and calibration. This is a sensitivity test, not permission to give the module a free input. A fair comparison must give both alternatives the same upstream work and access to any available logic labels.

No whole-module rail traces, calibrated component currents, physical deadlines or measured short-write error rates exist here. The budget is a rejection screen for this job, not a measured energy ratio or a verdict about all uses of glass. Keep fabrication on hold.

## Reproduction

Use the local raw archives and unchanged [R108 inventory](../data/results/coupled_cassette/return_stress_20261214/inventory.json). From the repository root:

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_complement --output "$out/logic"
.venv/bin/python -m analysis.cassette_parity_energy --base "$out"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py
```

Seeds 20270314, 20270315, 20270316. Disturbances at seed + 10,000, shape angles from `[seed, 104]`. Checked all 133 R108 inputs and 32 outputs before replay. Explicit lag sums checked 35,684,352 selected voltages across both preset arms, all policies, regimes and paths. The audit may compute both possible samples; only one enters feedback. Checked the 72 summary rows against 216 seed rows, all 15 module totals from components, and 146 input and 14 output hashes. [Logic tests](../tests/test_cassette_complement.py) and [energy tests](../tests/test_cassette_parity_energy.py) included in 255 passing related tests. Do not overwrite archived runs.