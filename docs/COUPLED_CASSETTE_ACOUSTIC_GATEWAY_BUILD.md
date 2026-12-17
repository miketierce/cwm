# Coupled cassette and gated acoustic boundary — build and falsification worklist

**Prepared:** 2026-12-11. **Status:** PROPOSED, no bonded alternating single-PZT cassette measurements yet. **Priority:** controlled macro-scale demonstration first; MEMS and LLM cartridge claims are conditional research targets. **Companion diary:** [lab_diary_20261211_coupled_cassette.md](lab_diary_20261211_coupled_cassette.md).

## Evidence update — 2026-12-12

Read the [November closeout](CLOSEOUT_202611.md) and
[November 22 workload/device decision](WAVE_LOOKUP_DECISION_20261122.md) before
using the historical evidence pointers below. This build remains a conditional
proposal, not a reversal of those conclusions or a commitment to new apparatus.

The corrected [October 29 diary](lab_diary_20261029.md), sections 3, 7 and 14,
reports ring-down around 0.9–1.7 ms, Q roughly 136–635, median decay change of
+6.5% when both TX terminals were opened, and terminal capacitance of at least
about 4.1 nF. Deep driven receiver nulls left post-stop envelope ratios of 0.47
and 0.25; those are receiver statistics, not whole-plate energy fractions.
June 3's E9 98.9% cancellation was electrical summation of two generator pins
into one transducer, not an acoustic two-path erase or stored-memory write.
Older summaries and simulation priors do not override these corrections.

The June 30 RX board fault is historical. October records describe a working,
characterized receiver chain; establish the present hardware condition rather
than assuming that the old fault remains.

The [coherent-control frontier](CASSETTE_COHERENT_CONTROL_FRONTIER.md) and
[vacuum/cryogenic MEMS cartridge](VACUUM_CRYOGENIC_MEMS_CARTRIDGE.md) extend the
discussion with distinct classical and quantum claims, conditional tests and
full-system accounting. The [December 12 diary](lab_diary_20261212_coherent_control_and_cold_cartridge.md)
archives the owner's clarification that the cold-cartridge question includes
a purpose-built MEMS device, not just the slide prototype. No new bench result
is claimed. The original build outline follows as a dated proposal.

## Mission and claim boundary

Make a removable, repeatable, mechanically coupled "gum pack" of glass microscope slides. Each slide has **one** PZT and serves as a bidirectional acoustic port via electronically controlled TX, RX, electrical termination or isolation. Compare **aligned** and **alternating** PZT arrangements, including the rail and bonding geometry. Maintain a stable electrical reference, independently acquire the acoustic receiver outputs and boundary response, and test whether physical relations among them yield usable computations, stable patterns, or a controllable gateway. Preserve the original separately characterized hardware as controls.

The electrical track is the deterministic ruler; acoustic path is a state-dependent physical transform; intermediate boundary has another physical/electrical observation. A null/silence may represent destructive interference, antiresonance, a mismatch, or instrumentation failure. It is **not** a third independent wave or a proof of computation.

**MEASURED / SIMULATED / OPEN tags required for every claim.** No assertion of quantum effects, chaos, cryptographic randomness, autonomous error correction, nonreciprocal propagation, programmable model weights, or GPU superiority without tests.

## Historical evidence (do not silently extrapolate)

- `docs/lab_diary_20260605.md`: clean Plate I median loaded Q ~270; loaded small plate median Q ~57 in a different topology. Relay channels dominated by EMI when TX wire routed near the RX path. Changing a drive-wire configuration coincided with a ~260x increase in response (0.36 mV to 93.8 mV); pin/drive topology also changed, so this is **not proof of a universal cable-length law**.
- `docs/lab_diary_20260630.md`: RX board overheated/shorted; **DO NOT repower suspect hardware until inspected, repaired and current-limited verified**.
- `docs/ROADMAP_FULL_POTENTIAL.md`: previous temporal-reservoir/NARMA tests were negative with loaded acoustic lifetime ~1–4 ms and symbol intervals >=100 ms; old readout was rank ~2, so effective dimension—not the number of peaks or combinations—is an architectural bottleneck.
- `data/results/lab/25mm_plate/e3/e3_comparison_analysis.json`: 50 mg positional load on 25 mm plate produced different spectra, but stable subset 5/10 and separation-to-drift proxy ~1.8x. Does **not** establish reproducibly manufactured weights.
- `docs/DISTRIBUTED_MODE_HARDWARE_VALIDATION_WORKLIST.md`: impressive OFFLINE software feature masking is **not** demonstrated physical receiver fault tolerance.
- `docs/CWM_PHONONIC_PROCESSOR_ARCHITECTURE.md`: existing architecture assumptions/limits; this PR proposes a multiport coupled experiment rather than superseding prior results.

## Mechanical architecture

1. Start with a **three-slide** A/B/C cassette for gateway tests (A drive, B programmable boundary, C read). Extend to four-slide factorial test, then 8+ only after gates pass. Standard microscope-slide dimension, thickness and glass composition must be **measured**, not assumed.
2. **One oversized PZT per slide**. Measure true disc diameter, mass, capacitance, electrode configuration and mounting orientation. Note: 1/2 inch is 12.7 mm; 20 mm is ~0.79 inch. Allow room for brass and solder joints.
3. Adjacent layers alternate one PZT orientation/position **as a hypothesis**. Compare aligned discs at fixed location, spacing, adhesive area and rail attachment. Consider mirroring slide ends, and explicitly photograph any rotation/inversion of electrode face relative to glass.
4. Control interlayer spacing with inert spacers at predefined locations, sufficient clearance to avoid ceramic-to-glass point loading. Add **small measured adhesive pads** in intentionally inactive edge-adjacent regions, not uncontrolled glue flood or glass edges. Record dot count, volume/mass, position, cure schedule, fixture pressure and ambient temperature. Compare bonded vs dry/loosely retained and at least one larger-pad topology.
5. Test **vertical `|___` single-rail** and **flat two-rail / 2–4 attachment** fixtures separately; rail is an acoustic boundary and therefore an independent experimental factor. Do not let pin headers carry mechanical load or force glass into strain. Externally compliant mount for whole cassette may reduce table sensitivity; document all support conditions.
6. Wiring routed along protected inactive rail/bond regions; secure **insulated wire** with strain relief, keep bare electrodes and conductive joints out of glue, avoid adhesive-wicked terminal stress. Avoid conductors trapped between moving glass faces.
7. Initial connector: keyed plug or soldered PCB interposer; male 2.54 mm pins may be used for basic fit but long-term precision RX measurement should avoid worn solderless breadboards. Prefer separately mounted BNC for bench debug and a compact board-to-board connector for repeated cassette insertion.
8. Record a cassette manifest (ID, topology, geometry, rail, port-to-pin map, calibration) and use identical motherboard + measurement scripts across physical variants.

## Electrical architecture (separate control, excitation, and readout)

- **Keep:** RP2040 Pico for shared timing/sequence; PicoScope for independently verifying high-bandwidth waveforms; existing good PZTs, resistors/caps, and inspected functioning op amps. **Optional remove:** redundant Arduino if Pico supports its responsibilities.
- **Replace as feasible:** slow relay mux with *rated* electronic switches; long high-impedance jumper/breadboard receive paths with short shielded routes and local buffers. Do not assume a specific analog switch is rated until PZT voltage swing, supply range, leakage, charge injection, on-resistance and bandwidth are confirmed.
- Per-PZT safe states: `ISOLATE`, `DRIVE`, `LISTEN`, `KNOWN_SHUNT`; `ACTIVE_FEEDBACK` is later and optional. An electrically open PZT may still mechanically couple; electrical isolation is not mechanical isolation.
- **Break-before-make** gating and RX input protection are hard requirements; transmit and receive preamp must never be directly connected during drive. Characterize PZT capacitance and drive peak before designing switch network; use current limiting. Default to high impedance at reset.
- Keep **all receiver outputs independent** through first characterization. Only mix after high-impedance buffering and gain/phase calibration. Avoid directly wiring PZT outputs together (changes impedance/phase and risks TX feedthrough). Record a raw electrical reference channel, internal port(s), boundary port(s), and synthetic electrically mixed controls.
- Compare legacy FFT/PicoScope readout vs **analog synchronous I/Q / lock-in, rectifier/envelope, comparator/null detector**, after sufficient bandwidth and sensitivity established. Digitization savings are prospective, not measured.
- Three-wave operation is a calibrated linear combination of reference, interior receiver and boundary receiver: `u_next = a*E + b*A + c*B` with explicit protection and feedback gain bound. Under a static linear plate this is still a linear mixed signal; digital/electrical filter baselines must match it. "Silence" comes from subtraction/interference; it must be discriminated from dead receiver.
- Preserve time-domain raw captures even if low-rate analog features prove useful.
- Current hardware safety: **June 30 RX-board overheating must be diagnosed before any re-energization**. Inspect power rails and offsets; dummy capacitive load test first; immediate stop for heat/smell/abnormal DC/short.

## Pre-registered experiments and outcomes

| Gate | Experiment and control | Minimum progress threshold | Hard stop or interpretation |
| --- | --- | --- | --- |
| G0 Electrical sanity | Unplugged PZT, dummy capacitor, decoupled/lifted PZT, no-drive, receive input short/reference, known current limit; compare TX and RX routing | Noise/signal chain characterized and safe, no unknown EMI masquerading as cross-port acoustic signal | **STOP** for damaged RX board, heating, excessive DC, saturated/unsafe preamp, intermittent short |
| G1 Connector/fixture | Same single slide repeatedly inserted/removed; controlled standardized bump with fixed drive | 10/10 reconnections electrically pass; stable diagnostic mode features after re-seat | Rebuild connector/strain relief before introducing coupling |
| G2 Physical coupling | 3-port and 4-port aligned vs alternating; dry/small/large glue at matched geometry; reverse drive/read `H_ij(f)` vs `H_ji(f)` | Stable cross-plate transfer >=10 dB above matched electrical null in >=2 predefined frequency bands; topologies replicated independently | If null dominates or coupling appears only during electrical contact change, no physical coupling claim |
| G3 Alignment advantage | Geometry factorial with >=3 independent assemblies per key topology if feasible; session-held-out tests | >=20% improvement in prechosen robust figure (e.g. noise-normalized effective rank, stability, held-out decode) with uncertainty and replication | A single better frequency/slide is not a scaling law |
| G4 Gateway / airlock | A->B->C; B open, shorted **only after TX isolated**, calibrated resistive/reactive shunt; dummy-capacitor and electrical-only nulls | A->C change >3x session drift/noise and >=6 dB in specified band **or** reproducible phase change >=30 degrees | No controlled gateway if differences fail when mechanical path broken; reciprocity assumed until disproved |
| G5 Temporal memory | Inject bursts with `T/tau` 0.2, 1, 5; aligned vs rotating ports; no feedback/feedback; time-locked raw captures | Held-out history decode >=10 percentage points above best matched single-port/static/electronic state-space baseline across sessions | No reservoir-compute claim if same as a digital filter |
| G6 Redundancy | Freeze full-cassette enrollment; disable one and then two RX ports at interface without moving glass; compare independent/matched digital redundancy | Retain useful fixed-template performance *without re-enrolling* and beat equivalent electronic baseline | If re-enrollment required -> adaptation, **not** self-correcting physics |
| G7 Physical compilation | Predeclare small target 2x2 complex transform; engineer geometry/bridge pattern; test unseen inputs, build replicates | Repeatable function approximates target within declared precision and error across independent builds | A unique fingerprint is **not** compiled weight |
| G8 System advantage | Full electronics+amplifier+ADC+gating power, latency, accuracy, precision vs best matched electronic filter/recurrent/inference circuit | Measured end-to-end advantage on a task important enough to justify MEMS | No accelerator claim if never competitive; keep sensing/security research if merited |

**Gates are initial thresholds, not empirically validated magic numbers.** Lock analysis metrics and measurement noise floor from pilot data before declaring an advance.

## Model now; honest expected behavior

Use an explicitly labeled three-oscillator linear state-space prototype with `M*x'' + C*x' + K*x = B*u`, output `y = L*x + E*u`. Fit `f_i,Q_i` from trustworthy historic single-slide mode measurements where applicable; `k_AB, k_BC, coupling loss, adhesive influence and gate mechanical tuning remain UNKNOWN`. Sweep dimensionless coupling/damping ratio, frequency mismatch, input/output coupling and shunt impedance. Null term `E*u` is essential for observed EMI.

Predictions grounded only conditionally:
- `tau_amp = Q/(pi*f)`. If f=100 kHz, Q=57 then tau~0.181 ms; Q=270 then tau~0.859 ms; Q=743 then tau~2.365 ms. A prior picture of a 15–200 ms saw wave does not describe measured historic modes. At intervals `T/tau=0.2,1,5`, a single *free* exponential amplitude survives as ~81.9%, 36.8%, 0.67%; coherent re-drive can reinforce or cancel.
- Coupling allows energy to leave one plate and excite another, but **does not abolish losses**, and small/strong bridges may increase local dissipation and reduce rank.
- `N(N-1)` directed TX/RX pairs are test configurations, *not* independently available channels. Rank is bounded by independent ports/observables and by material coupling.
- Analog summing changes observability, not automatically computational dimension; storing/losslessly recovering all channel signals from one scalar output requires extra interrogation assumptions.
- MEMS scaling depends on dimensions, normalized coupling, Q, film stress, process spread, contact losses, crosstalk, electrical overhead, anchor damping and readout SNR. **No scaling from macro kHz directly to 1 GHz or from resonator count to trillions of model weights without measured manufacturing constraints.**
- Previously discussed `262,144`-resonator / `13.4 POPS` / `~67M coefficients` SuperCard is **a mathematical sensitivity scenario only**. It assumed 512 independent channels per 1024-resonator stack, a dense linear transform, 256 fully parallel stacks and one useful evaluation every ten 1-GHz carrier cycles, all unmeasured. *Do not label this GPU-comparable throughput or a physical implementation of a seven-billion-parameter LLM.*
- A fixed-model cartridge and combined SuperCard are **long-range product analogies** (Taalas-like physical model), not a confirmed design. The macro cassette tests whether weight compilation, useful rank, controlled transitions, precision, repeatability, energy advantage and effective model capacity are remotely plausible.

## Build and dataset contract for continuity

Each sample should include `build_id`, `date`, `topology: aligned|alternating`, `slide_count`, `PZT_OD_mm`, `PZT_capacitance`, `mounts`, `glue_mass_or_volume`, `gap_mm`, `wire_length`, `rail`, `electronic_ref`, `gain`, `gate_config`, `drive_tone`, `drive_phase`, `temperature`, `raw_signal_location`, `null_type`, `measurement_status`.
Output `H_ij(f)` complex spectral matrix, `Q`, `tau`, SNR, noise floor, singular spectrum/effective rank, frequency-band gate contrast, stability and recovery, total energy, and full raw temporal capture.

Suggested data layout: `data/results/coupled_cassette/<cassette_id>/<session_date>/` with `manifest.json`, `measurements.npz`, `nulls.json`, `analysis.json`, `decision.json`. Keep training / test separated by independent sessions and cassette builds. Photograph the assembly and rail at each iteration; record negative and unsafe runs.

## Handoff order

1. Inspect old receiver board fault; do electrical null verification on dummy PZT loads.
2. Inventory microscope slide dimensions, spare PZT physical/electrical dimensions, known healthy electronics; measure before connector CAD.
3. Prepare one common PCB/interposer pinout and repeatable mechanical fixture; prefer one Pico for timing and PicoScope for diagnostic readout, no need to buy a new FPGA yet.
4. Build isolated reference plus 3-slide A/B/C gateway with independently wired ports.
5. Measure before bonding, then after fixed adhesive; aligned versus alternating and coupling tests with matched controls.
6. Only after passive gateway signal persists through null controls: shunts, controlled active boundary, clocked echo, analog mixing.
7. Calibrate small coupled model and decide on etched bridges/films/shape parameters. Pass measurement and system gates before MEMS fabrication pitches.

See [2026-12-11 lab diary](lab_diary_20261211_coupled_cassette.md) for exact analogy chain and why each hypothesis was proposed.

