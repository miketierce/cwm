# Vacuum and cryogenic MEMS cartridge: architecture, feasibility and decision gates

**Recorded:** 2026-12-12, America/Chicago. **Status:** PROPOSED architecture / DERIVED illustrations; no CWM vacuum, cryogenic or MEMS device measurements. **Reviewed base:** `44dd5d474b0729c932103ff0f06a0fd5bba5ae38`.

The owner's question was what happens if the cartridge is sealed, evacuated, deeply cooled and connected to the motherboard. The owner explicitly clarified: **this includes the engineered MEMS cartridge, not just the microscope-slide prototype.** Here, “supercooled” means cryogenically cooled; it does not imply a metastable supercooled liquid or a superconducting material.

Companions: [coherent-control hypothesis and corrected evidence](CASSETTE_COHERENT_CONTROL_FRONTIER.md), [discussion diary](lab_diary_20261212_coherent_control_and_cold_cartridge.md), and [derived numerical examples](derived/cold_cartridge_thermal_examples_20261212.json).

The [November closeout](CLOSEOUT_202611.md) remains the current hardware conclusion. The [November 22 decision](WAVE_LOOKUP_DECISION_20261122.md) requires a workload-and-device feasibility contract before new apparatus investment. This archive supplies candidate mechanisms and conditional tests, not proof of a processor or an instruction to purchase cryogenic equipment.

## 1. Answer and alternatives

A vacuum-packaged MEMS resonator die connected to ordinary electronics is credible engineering. A cryogenic acoustic die connected to warm control electronics is also credible, but needs a maintained thermal environment and appropriate signal interfaces. For a deliberately engineered GHz device, cryogenic operation can make genuinely quantum acoustic protocols physically plausible. Cooling by itself neither prepares entanglement nor establishes a computing advantage.

| Cartridge regime | Intended benefit to test | Additional requirements | Current CWM status |
| --- | --- | --- | --- |
| Vacuum packaged, room temperature | Reduced gas loss and environmental variation | Hermetic cavity, feedthroughs, stable stress and vacuum retention | OPEN |
| Temperature stabilized near ambient | Reduced drift and recalibration | Thermometer, control loop, complete power accounting | OPEN; potentially lower overhead than cryogenics |
| Cryogenic classical MEMS | Different loss/noise regime, narrower modes or longer useful history | Cold stage, thermal isolation, qualified transduction and package | PROJECTED |
| Cryogenic quantum-acoustic module | Low occupation plus nonclassical preparation, transfer or sensing | Quantum interface, noise control, coherence and witness | Separate research architecture; OPEN |

These are alternative operating points, not a mandatory staircase. The best classical inference device may operate warm. A quantum-memory module may favor very different access, isolation and readout than a classical model cartridge.

## 2. MEMS is a design space, not a frequency guarantee

The scaled device need not reproduce glass slides, brass discs and glue. It could use lithographically patterned beams/membranes, a thickness-mode film bulk acoustic resonator, a surface-acoustic-wave structure, or a localized phononic-crystal defect mode. Its transduction could use an integrated piezoelectric film, a capacitive interface, or an optical/microwave subsystem chosen for the task.

The acoustic mode family and dimensions determine frequency. A MEMS flexural device can remain at kHz or MHz; GHz operation requires a suitable structure and transduction. A large number of resonators does not establish independent weights, addressability or useful throughput.

Before selecting a cold design, specify together: material stack and mode family; target frequency and usable bandwidth; geometry and modal mass; loaded and intrinsic loss; control coupling; persistent weight/state mechanism if memory is claimed; addressability; input/output precision; package; actual operating temperature; drive/readout heat; and the workload. An isolated best Q or highest frequency is not a complete design.

Fabrication-programmed ROM is a legitimate candidate only for a workload that accepts its update limitations. A live ring-down is a transient field, not the permanent key or weight. A cold device's transfer function must be compiled/calibrated at its operating temperature; warm geometry alone does not guarantee unchanged effective weights.

## 3. Two enclosures and two interfaces

### Resonator cavity versus thermal enclosure

A bonded cap can maintain low pressure around a MEMS resonator. Luo et al. [V2] demonstrate a silicon resonant sensor with a glass cap, getter and through-glass electrical connections. This establishes a realistic packaging pattern, not a CWM Q prediction.

That cap does not automatically thermally isolate the die. The substrate, die attach, package carrier, bond wires and pins remain solid heat paths. A cold cartridge therefore additionally needs insulation from the warm surroundings and a good thermal path to a cold stage. These functions may share an enclosure, but they must be designed and budgeted separately.

### Motherboard interface

The motherboard-facing connector can remain warm. Inside the thermal enclosure, characterized leads and thermal anchors connect to the cold die. A cold finger, cold plate or appropriate refrigerator maintains the required temperature. A pre-cooled sealed object instead has a finite hold time, which must be specified.

```mermaid
flowchart TD
    W["Warm motherboard and control"] --> F["Electrical feedthrough"]
    F --> A["Thermal anchors and signal conditioning"]
    A --> D["Cold MEMS acoustic die"]
    R["Refrigerator or cold reservoir"] --> S["Cold stage and thermometry"]
    S --> D
    D <--> Q["Optional quantum interface"]
```

Electrical arrows describe signal access; the refrigerator/stage path describes thermal support. Shielding and the outer insulating enclosure surround the cold components but are omitted from the diagram for readability. The quantum interface is optional for classical operation and cannot be replaced by the label “MEMS.”

The cartridge has **electrical docking and thermal docking**. A warm socket's thick conductive rail directly attached to the cold die defeats part of the thermal isolation. A standardized removable outer package is plausible; this note does not establish a self-contained millikelvin expansion card or hot-swap operation.

NASA's thermal budget separates insulation, supports and penetrations/feedthroughs [V3]. Lake Shore's measured example shows why stage temperature is insufficient: with unanchored probes and no radiation shield, a stage at 6.46 K corresponded to a device at 41.16 K [V4]. Those numbers are not predictions for CWM, but justify device thermometry under operating load.

A small die reduces its own thermal mass and can reduce cooldown energy. Steady heat from wiring, radiation, pumps/control and local dissipation does not necessarily shrink proportionally. The complete cooler and its power belong in the system boundary, even if the die itself is passive.

## 4. What evacuation changes

Vacuum can reduce gas drag and squeeze-film damping. It also changes gas-mediated spring forces and coupling between closely spaced moving surfaces. Gas damping has experimentally verified pressure and geometry dependence [V1]. Solid-borne propagation through tethers, bridges, supports or substrate remains.

For approximately independent weak loss mechanisms, an initial bookkeeping model is:

`1/Q_loaded = 1/Q_gas + 1/Q_support + 1/Q_material + 1/Q_bond_or_film + 1/Q_electrical + ...`.

This is not a fitted loss budget for the proposed cartridge. A pressure sweep must establish how much gas loss matters. If gas accounts for fraction r of the initial inverse-Q budget, eliminating only that term gives an ideal Q ratio `1/(1-r)`: 10% gas loss permits about 1.11x, 50% permits 2x, 90% permits 10x. These are derived examples, with all other terms held fixed.

If desired interlayer coupling uses gas, evacuation can weaken it. If a cavity is accidentally trapped between sealed layers, the external gauge may not measure its pressure. A conformal vacuum bag can mechanically clamp the device; pressure load should be borne by a qualified housing rather than changing the resonator fixture unintentionally.

A pumpable chamber is preferable for characterization because pressure can be varied. A final sealed package needs measured leak/outgassing behavior and a specified retention period. The pressure immediately after pumping is not automatically the operating pressure months later. Package stress, permeation and getter compatibility are device-specific.

**Evacuation does not refrigerate the cartridge.** In high vacuum, reduced gas heat exchange can make an insufficiently anchored driven device warmer. Solid conduction and radiation must still be managed.

## 5. What cooling changes

Cooling can lower thermal excitation and change material losses. It also changes elastic constants, dimensions, film stress, resonance frequencies, coupling and transducer impedance. The net Q, signal strength and drift must be measured; colder is not a universal monotonic improvement.

In the classical equilibrium limit, `mean(x²) = k_B*T/k_mode`. At fixed modal stiffness, cooling lowers integrated thermal displacement variance. Reducing damping alone does not: it narrows the resonance and may increase the peak displacement-noise density. Noise within the task's bandwidth, transduction gain and electronics noise determine useful SNR.

For the macro diagnostic assembly, do not assume its PZT ceramic, brass, solder, glue and glass joint are cryogenically qualified. PI documents temperature-dependent piezo gain and expansion [V5]; its actuator percentages are not a calibration for the unknown discs. Adhesive selection depends on the actual substrates, contraction mismatch, cure, cycle and outgassing [V6]. Some suitable joints exist; do not declare all cyanoacrylates impossible or assume all are suitable.

For MEMS, qualify the selected thin-film stack, electrodes, anchors and cap instead of importing brass-disc limitations. Fabrication damage, residual stress, dielectric loss and electrical loading can matter as much as the bulk material. A redesigned low-loss support may improve acoustic confinement but impede thermalization; evaluate both functions together.

Warm lines can deliver thermal conduction and electrical noise to a cold device. Filtering, attenuation, thermal anchoring and readout isolation must be designed for the chosen band and quantum/classical objective. They add loss, delay and dissipation. Moving an amplifier cold is an additional device and heat-budget decision, not a free fix. The warm controller may sequence experiments, while a GHz or quantum design needs the corresponding RF/quantum-control interface.

## 6. Longer lifetime trades against settling and access

For a single lightly damped mode:

`tau_amplitude = Q/(pi*f)`; `tau_energy = Q/(2*pi*f)`; `linewidth = f/Q`.

An independent evaluation requiring a 1% residual amplitude takes about `ln(100)*tau_amplitude` to settle. This is an illustrative single-mode criterion, not the latency of every possible continuous-time algorithm.

| Assumed f | Assumed Q | Amplitude lifetime | Linewidth | 1% amplitude settling |
| --- | --- | --- | --- | --- |
| 100 kHz | 300 | 0.955 ms | 333 Hz | 4.40 ms |
| 100 kHz | 3,000 | 9.55 ms | 33.3 Hz | 44.0 ms |

Q=3,000 is a scenario, not a predicted vacuum/cooling result. Increasing Q may help useful temporal history or resolve peaks while hurting reset, independent-query rate and drift tolerance. Carrier cycles are not automatically independent operations.

Read/write access also loads a mode: `1/Q_loaded = 1/Q_internal + 1/Q_external` in a suitable resonator model. Stronger useful access can shorten the loaded lifetime. Maximum isolation, maximum coupling and fastest readout cannot be assumed simultaneously. Switchable coupling is a design option with its own cost and noise.

Finally, long energy lifetime is not long quantum phase coherence. MacCabe et al. [V9] reported about 1.5 s phonon lifetime and about 130 microseconds coherence in engineered nanoscale cavities. This is a distinction to measure, not a performance number to transfer to CWM.

## 7. Thermal occupation: macro versus actual MEMS mode frequency

For an independent harmonic mode in thermal equilibrium:

`n_thermal = 1 / expm1(h*f/(k_B*T))`.

Constants: `h = 6.62607015e-34 J*s`, `k_B = 1.380649e-23 J/K`. The following are DERIVED illustrations at assumed **mode** temperatures, not device predictions. Frequency is held fixed for the arithmetic; a real resonator shifts with temperature.

| Mode temperature | 100 kHz | 10 MHz | 1 GHz | 6 GHz |
| --- | ---: | ---: | ---: | ---: |
| 300 K | 6.25e7 | 6.25e5 | 6.25e3 | 1.04e3 |
| 77 K | 1.60e7 | 1.60e5 | 1.60e3 | 267 |
| 4 K | 8.33e5 | 8.33e3 | 82.85 | 13.40 |
| 10 mK | 2,083 | 20.34 | 0.00830 | 3.12e-13 |

For a 100 kHz macro mode, even a 10 mK bath does not passively remove most thermal quanta. A purpose-built GHz mode changes the calculation substantially. A 1 GHz mode truly equilibrated at 10 mK has an expected thermal occupation below one hundredth. That supplies a low-entropy starting point; it does not by itself entangle two modes or certify a quantum gate.

Neither cold-head temperature nor die thermometer alone always certifies the effective mode occupation. Drive heating, radiation, transducer loss and noisy lines can populate a mode. Use calibrated noise thermometry or a suitable quantum thermometer when making that claim. Large equilibrium occupation is not a universal prohibition: active mode preparation/measurement can change the state, and room-temperature quantum optomechanics exists [V10].

The numerical JSON contains the formulas, assumptions and unrounded values. It is a calculation record, not a simulation of the proposed stack.

## 8. Real devices that make the MEMS question credible

These are external demonstrations, not CWM results or interchangeable component specifications.

| Work | What it demonstrates | CWM implication and limitation |
| --- | --- | --- |
| O'Connell et al., Nature 2010 [V7] | Piezoelectric AlN acoustic resonator around 6.175 GHz, cooled to about 25 mK and coupled to a superconducting qubit; ground-state and single-phonon control measurements | A fabricated piezoelectric acoustic device can participate in quantum operations. Cooling, quantum preparation and readout were all present |
| Hitchcock et al., Nature Nanotechnology, 16 October 2026 [V8] | Lithium-niobate phononic-crystal resonators around 3.6 GHz; inferred internal phonon lifetimes up to 21 ms and internal Q above 4e8 at millikelvin temperature; electrode spacing controls external loading | Fabrication and electrical access can be engineered together. Inferred internal lifetime is not loaded lifetime, coherence time, entanglement or computing throughput |
| MacCabe et al., Science 2020 [V9] | Bandgap-shielded nanoscale silicon cavity, exceptionally long phonon lifetime but much shorter phase coherence | Acoustic isolation is powerful, but lifetime and usable coherent storage are separate metrics |

The defensible optimistic statement is that **an intentionally designed cryogenic MEMS/nanophononic cartridge can enter the operating domain of real quantum acoustics**. The current CWM measurements do not specify that device. Its eventual contribution must be identified against these existing architectures.

A plausible quantum module would combine acoustic modes with a superconducting qubit, spin or optical/microwave interface appropriate to the chosen protocol. Warm classical electronics can command it through controlled lines. Ordinary digital serialization of a signal is not transport of an unknown quantum state; final measurement is the intended classical interface.

## 9. Conditional execution plan

### V0 — Workload/device contract

Select one task and quantitative benefit: lower task error at fixed time, lower calibration burden, longer usable history, or lower complete energy at matched quality. Specify precision, query rate, update limits, input domain and output interface. Define the competing room-temperature package and electronic/digital baseline first. Keep classical performance and quantum preparation as separate programs.

**Advance:** one operating point jointly satisfies the declared geometry, loss, noise, coupling, thermal and cost constraints, or identifies one decisive missing measurement. Otherwise retain this archive without new apparatus expenditure. This follows the existing November 22 decision rather than creating a new approval requirement.

### V1 — Pressure dependence at fixed temperature

Use the same device, fixture, feedthroughs and harness inside a pumpable qualified enclosure. First measure at ordinary pressure, then at at least four qualified pressure setpoints spanning the suspected damping transition, then reverse the sequence. Actual pressure values depend on geometry and equipment; do not copy another device's vacuum requirement. Hold measured device temperature and electrical terminations fixed.

Record complex H, mode frequencies, linewidth, source-marked free decay, noise, source delivery, electrical nulls and the frozen task. Repeat pressure cycles and report session-level uncertainty. Compare with the same enclosure at ambient pressure to separate pressure from mounting changes.

**Optional classical pilot gate:** at least 20% repeatable improvement in a preselected task-relevant metric, with a 95% interval excluding no improvement, plus warm/ambient return within the baseline drift envelope. The chosen workload can justify a different frozen requirement. A Q gain alone is diagnostic, not a processor pass. A plateau ends further pumping for gas-loss improvement; it does not reject vacuum needed for thermal insulation, cleanliness or a quantum-device operating environment.

### V2 — Temperature dependence and return

After component/joint qualification, hold pressure fixed and characterize at least three feasible temperature setpoints with measured die temperature and stable dwell criteria. Include downward/upward sweeps and at least three complete cycles in a reproducibility claim. A macro coupon screens its own bonds; MEMS test structures screen the actual film/anchor/package stack. Neither substitutes for the other.

Remeasure transducer impedance, delivered drive, H, Q, noise, drift and the same task at every temperature. Report both the original frozen warm calibration applied cold and a separately trained cold calibration, including its cost. A temperature-indexed calibration policy is allowed only if frozen beforehand.

**Candidate gate:** the same declared task benefit survives cycles and held-out evaluation; warm-return features remain within predeclared drift bounds, or repeatable hysteresis is explicitly modeled and costed. Irreversible changes, inadequate signal, or an unclosed thermal budget reject that package/temperature combination.

### V3 — Sealed MEMS package qualification

Specify the required pressure from V1 or from a justified resonator, thermal-environment or existing-package requirement. An already sealed die need not be destructively opened to repeat V1. Define the cap, stress, vias/feedthroughs, leak/outgassing limits and required hold time, then measure operating stability after sealing, thermal cycling and connector use. Compare capped and reference structures from the same fabrication run where feasible. Use multiple independently packaged dies before claiming a scalable package; three dies are a pilot minimum, not a yield study. The outer cryostat's insulating vacuum has a separate heat-load requirement.

**Advance:** pressure-sensitive metrics and the frozen task stay inside declared bounds for the specified hold period and cycles. An initial low pressure or one working die is insufficient.

### V4 — Quantum entry, if that is the declared task

Measure actual occupation/noise, loaded lifetime, phase coherence, control/readout coupling and systematic uncertainty. Predeclare state preparation and a suitable nonclassical/entanglement witness, including loss, postselection and detector calibration. Compare to applicable classical stochastic-wave explanations. A low occupation, classical interference curve, avoided crossing or coherent-versus-dephased advantage alone is not entanglement.

**Advance:** a validated state-specific quantum claim with reproducibility. Quantum-state transfer and practical advantage require their own fidelity and resource comparisons. Preserve the earlier roadmap's separation of these claims while applying the November evidence corrections.

## 10. System cost, stopping rules and next work

Account for source/encoder, drive, references, acoustic loss, conversion, detector, decoder, output selection, reset, calibration, idle power, startup, thermal settling, refrigeration and any running vacuum pump. For shared cryogenic infrastructure, disclose allocation and also report the complete system; sharing is not free refrigeration. Include pump/cryocooler vibration where it affects the task.

Stop further pumping for gas-loss improvement if that loss is negligible. Stop or reframe a specific device/operating point if cold transduction loses required SNR, thermal cycling changes the operator unpredictably, longer lifetime violates latency, quantum rates/noise cannot close, or total overhead eliminates the workload benefit. Vacuum may still be required for a separate thermal or package function. A scientifically informative cold measurement can still fail a commercial accelerator comparison.

**Next three planning outputs:** (1) choose the classical or quantum workload and reference implementation; (2) choose at most two coherent MEMS mode/material/interface designs with complete thermal/noise/coupling budgets; (3) identify the smallest pressure, temperature or interface measurement that could reverse the feasibility decision. No performance advantage is inferred from sealing, temperature, resonator count or material names.

## Sources and limits

- **[V1]** *Gas Damping in Capacitive MEMS Transducers in the Free Molecular Flow Regime* (2021), [primary article](https://pmc.ncbi.nlm.nih.gov/articles/PMC8038799/). Pressure/geometry-dependent gas damping and a non-gaseous Q plateau; numbers are specific to that device.
- **[V2]** Luo et al. (2014), *A High-Q Resonant Pressure Microsensor with Through-Glass Electrical Interconnections Based on Wafer-Level MEMS Vacuum Packaging*, DOI [10.3390/s141224244](https://doi.org/10.3390/s141224244). Vacuum cap, getter and electrical vias; not a cryostat or CWM implementation.
- **[V3]** Fesmire and Swanger, NASA (2019), [Advanced Cryogenic Insulation Systems](https://ntrs.nasa.gov/citations/20190030314). Heat-load categories and insulation engineering.
- **[V4]** Lake Shore, [The accuracy of your sample temperature is key](https://www.lakeshore.com/products/product-detail/cryogenic-probe-stations/the-accuracy-of-your-sample-temperature-is-key). Manufacturer's measured thermal-anchoring comparison, not an independent CWM test.
- **[V5]** PI, [Temperature Effects](https://www.pi-usa.us/en/products/piezo-flexure-nanopositioners/piezo-motion-control-tutorial/tutorial-4-36). Manufacturer guidance; qualify the actual transducer instead of copying generic gain figures.
- **[V6]** Master Bond, [Selecting an Adhesive for Cryogenic Environments](https://www.masterbond.com/de/q-and-a/selecting-adhesive-cryogenic-environments). Qualification variables, not a selected adhesive or validated acoustic joint.
- **[V7]** O'Connell et al. (2010), *Quantum ground state and single-phonon control of a mechanical resonator*, Nature 464, 697–703, DOI [10.1038/nature08967](https://doi.org/10.1038/nature08967), [author manuscript](https://web.physics.ucsb.edu/~martinisgroup/papers/OConnell2010.pdf). Distinguishes classical spectroscopy from quantum-state measurements.
- **[V8]** Hitchcock et al. (2026), *Millisecond phonon lifetimes in piezoelectric nanomechanical resonators*, DOI [10.1038/s41565-026-02289-9](https://doi.org/10.1038/s41565-026-02289-9). Published 16 October 2026; publisher abstract and publication metadata checked. Inferred internal lifetime and external coupling, not a CWM loaded-lifetime specification or entanglement result.
- **[V9]** MacCabe et al. (2020), *Nano-acoustic resonator with ultralong phonon lifetime*, Science 370, 840–843, DOI [10.1126/science.abc7312](https://doi.org/10.1126/science.abc7312), [author record](https://authors.library.caltech.edu/records/p9nxt-5qh06). Energy lifetime and coherence differ markedly.
- **[V10]** Huang et al. (2024), *Room-temperature quantum optomechanics using an ultralow noise cavity*, Nature 626, 512–516, DOI [10.1038/s41586-023-06997-3](https://doi.org/10.1038/s41586-023-06997-3), [full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC10866701/). Demonstrates that refrigeration is not a universal prerequisite; its optical preparation/readout and engineered resonator are distinct resources.
