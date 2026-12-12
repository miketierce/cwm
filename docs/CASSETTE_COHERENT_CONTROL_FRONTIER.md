# Coupled-cassette coherent control: a bounded quantum-inspired hypothesis

**Recorded:** 2026-12-12, America/Chicago. **Status:** discussion archive and conditional protocols; no new bench measurements or device simulations. **Repository reviewed:** `44dd5d474b0729c932103ff0f06a0fd5bba5ae38`.

Read [the November closeout](CLOSEOUT_202611.md) and [November 22 workload/device decision](WAVE_LOOKUP_DECISION_20261122.md) first. Their corrections govern older diaries and roadmaps. This note does not reinstate withdrawn memory, computing, PUF, MEMS-performance or quantum claims. It records the owner's December discussion and the evidence a new design would need. PR #18 supplies the [proposed cassette geometry](COUPLED_CASSETTE_ACOUSTIC_GATEWAY_BUILD.md), not a measured new device.

Companions: [vacuum and cryogenic MEMS cartridge](VACUUM_CRYOGENIC_MEMS_CARTRIDGE.md) and [reasoning diary](lab_diary_20261212_coherent_control_and_cold_cartridge.md).

## 1. Question and thesis

The motivating intuition was that harmonics could provide something like superposition and which-path erasure something like entanglement. Its constructive, testable version is:

> Can an engineered phononic network use controlled phase, coupling, loss and observation to implement a stable task-relevant transformation before a compact receiver?

This is a classical coherent-control question. A quantum continuation needs a specified nonclassical state or quantum subsystem, preparation/readout and an appropriate witness. Room temperature is not a categorical prohibition; a cold enclosure is not a witness.

The user clarified that the cartridge includes an engineered MEMS implementation, not only microscope slides. Macro experiments can constrain mechanisms and measurement methods; they cannot certify another material, mode family, fabrication process or quantum interface. The companion note makes the MEMS architecture central.

## 2. Correction to the preceding conversation

The preceding explanation repeated June 3 E9 as acoustic two-path cancellation with about 98.9% erase and 99.7% recovery. **That attribution was wrong under the later review.** The November closeout identifies two generator pins summed into one transducer: cancellation of drive voltage. E9 does not establish acoustic erasure, retained physical storage or two independent mechanical paths. Preserve the original file as history, with its old interpretation superseded.

Use October's separately characterized apparatus as the scoped experimental baseline:

| Observation | Evidence and limitation | Consequence |
| --- | --- | --- |
| Matched-frequency superposition error about 1.2–2.0% within session and 7–8% held to a later session | MEASURED / retrospective frequency correction; original FT-1 remains INCONCLUSIVE | A linear transfer model is appropriate; frozen stability still needs qualification |
| Ring-down about 0.9–1.7 ms; Q roughly 136–635; 9/10 usable linewidth comparisons within 20% | MEASURED on Plate D's October mount | Historical priors, not a cassette prediction; reject the older low-quality Q 2,000–2,760 fits |
| Receiver nulls about -44 and -66 dB leave post-stop response ratios about 0.47 and 0.25 | MEASURED envelope statistics relative to a single TX, not total energy fractions | A receiver null is not a modal null or an erased plate |
| Opening both TX terminals lengthens decay by median about 6.5%, range -1% to +15%; shifts frequency 21–40 Hz | MEASURED, confirmatory October 29 protocol | Electrical loading matters, but large gateway authority is unproved |
| TX terminal capacitance at least about 4.1 nF | MEASURED on that assembly, including small cable contribution | Remeasure ports; do not design from the older 1.2 nF assumption |
| No persistent memory or computing advantage in the archived apparatus; hardware NARMA-10 unsuccessful | Current closeout conclusion | A new configuration is a hypothesis, not a validated processor extension |
| June 21 three-path surface, reported R² about 0.922 | Historical descriptive fit with older measurement limitations | A research lead, not a later-session causal or quantum certificate |

Pinned sources: [closeout](https://github.com/miketierce/cwm/blob/44dd5d474b0729c932103ff0f06a0fd5bba5ae38/docs/CLOSEOUT_202611.md), [October 29 diary, sections 3, 7 and 14](https://github.com/miketierce/cwm/blob/44dd5d474b0729c932103ff0f06a0fd5bba5ae38/docs/lab_diary_20261029.md), [June 3 historical result](https://github.com/miketierce/cwm/blob/44dd5d474b0729c932103ff0f06a0fd5bba5ae38/data/results/phase_cancellation/e9_phase_cancellation_20260603_195303.json), [June 21 historical result](https://github.com/miketierce/cwm/blob/44dd5d474b0729c932103ff0f06a0fd5bba5ae38/data/results/phase_interference/three_path_20260621_154927.json).

October raw captures are recorded as git-ignored, backed up elsewhere, with hashes in logs. This archive reviewed committed diaries/protocols/summaries; it did not rerun raw-data analysis. The old [FT-0 evidence note](PATH_SUM_FT0_EXISTING_DATA_NOTE.md) is explicitly among the closeout's known errata.

## 3. What carries across the classical–quantum analogy

### Superposition and where detection happens

For a qualified linear system with unchanged loading, common-frequency complex contributions add:

`z = h1*x1 + h2*x2`

`|z|² = |h1*x1|² + |h2*x2|² + 2 Re[(h1*x1)(h2*x2)*]`.

The cross-term depends on a relationship between inputs. Equal individual amplitudes can yield different combined responses as relative phase changes. This is real classical superposition.

Harmonics are optional components. Plate eigenmodes need not be integer harmonics, and different-frequency cross-terms generally average away during long integration. Frequency conversion, nonlinear mixing or phase-sensitive detection must be explicitly specified if needed. Separate source harmonics from device-generated frequencies.

Adding amplitudes before intensity detection differs from detecting intensities separately and adding the numbers. Retaining both complex signals in a common phase frame permits digital reconstruction of the sum, a fair comparator. Deleting path labels does not restore lost physical coherence.

### Nonseparability and erasure

A nonfactorizable spatial–spectral response is a classical field property in a declared partition. Normalized-matrix concurrence and optimized software CHSH-like scores do not establish entanglement; the closeout rejects the old CHSH headline.

In an entanglement-based quantum eraser, path information is correlated with another quantum degree of freedom, and an appropriate measurement accesses conditional interference. Merely omitting path records is not that protocol. Classical path monitoring can coexist with downstream interference; probe loading is an ordinary boundary change to characterize. Korolkova et al. [R1] analyze this distinction. Bienfait et al. [R2] demonstrate an actual acoustic quantum eraser using superconducting qubits and controlled surface-acoustic phonons.

### A model with identifiable controls

Start with `M*x'' + C*x' + K*x = B*u`, and observation `y = L*x + D*u + noise`. The direct term `D*u` represents electrical/background paths rather than forcing every signal into the mechanical model.

A near-resonance, slowly varying envelope reduction can be written `a' = (-i*Omega - Gamma/2)*a + B*u`. Frequencies/couplings enter `Omega`; decay enters `Gamma`. Such equations share mathematical structure with quantum amplitudes under stated assumptions [R3]. N classical amplitudes do not supply the general 2^N-amplitude state of N qubits.

| Control | Possible physical role | Missing proof |
| --- | --- | --- |
| Bridge, rail or MEMS tether geometry | Coupling, mode shape, leakage | Reproducibility across builds |
| PZT termination or MEMS loading electrode | Stiffness and electrical damping | Useful authority at acceptable loss/noise |
| Coherent drive | Select a collective response | Qualified phase and frozen prediction |
| Receiver choice/mixing | Select an observable | Task retained at lower total cost |
| Time-dependent coupling/loading | Dynamic transfer | Bandwidth, stability, parasitic excitation and cost |

## 4. Three bounded hypotheses

### H1: relational operation before reduced readout

A physical projection might preserve the answer to a task while discarding irrelevant detail. Phase equality is a qualification example: calibrated same/opposite phase produces high/low response. Acoustic phase logic already has prior art [R6].

The intended gain is lower conversion, data movement or processing at matched error and latency. Include sources, references, transduction, detector nonlinearity and calibration. For P phasors, an efficient digital baseline sums them and takes one magnitude square in O(P); expanded pairwise terms do not imply O(P²) necessary work or independent outputs.

### H2: a collective mode that avoids selected loss

An ideal symmetric three-mode chain can have outer amplitudes proportional to `(1, 0, -1)`, with little middle motion. If a selected loss channel overlaps the middle, that pattern could be less affected than a bright mode. A micromechanical precedent exists [R4].

This requires a mode-shape and loss-overlap demonstration. A quiet detector is insufficient. Direct outer coupling, detuning, rail motion, asymmetric bonds and independent material losses may defeat it. Reduced sensitivity to one loss channel is not general error correction, permanent storage or quantum protection. October's null-ring result is a direct reason to measure both spatial response and free decay.

### H3: controlled transfer between responses

Time-varying couplings could route excitation or implement a small dynamical transform. Classical acoustic adiabatic-passage experiments inspire this [R5], with their active coupling and gain circuits counted. A passive shunt alone is not equivalent to that implementation.

Linear passive modes provide fading history. Multiple persistent attractors need an identified nonlinearity, feedback or persistent physical variable. Geometry can define a fabrication-programmed transform, but useful compiled weights and memory capacity require separate evidence. The current memory claim remains withdrawn.

## 5. Conditional experiment contracts

November 22 requires a workload/device feasibility contract before apparatus investment. These are candidate decisive measurements for such a contract, not a declaration that hardware investment is already justified. Numerical thresholds below are proposed engineering gates, not measured capabilities or universal laws.

### C1 — Predict a combined response before measuring it

**Roles:** A and B drive; C receives. Measure each complex transfer with a qualified common phase reference. Keep the inactive driver's zero-signal impedance the same as during combined drive; unplugging it changes the system.

**Method:** freeze frequency, calibration, preprocessing, error tolerances and exclusions. Test 16 randomized relative phases with at least 20 acquisitions per phase, then a complete later session without fitting new gains from test RX data. A subsequent stability claim should include at least three sessions; remounting is a separate perturbation.

**Record:** raw signals, measured source phases/amplitudes, complex RX, defined squared-voltage statistic, noise, clipping, reference validity and residuals. Score coherent and incoherent models on the same observable. Use complex or magnitude residual near a true zero, where phase is ill-conditioned.

**Controls:** quiet, dummy load, electrical-only/background, loopback and changed/interrupted mechanical path with electrical loading preserved where possible. Control-specific decoders get their own training budget. Source-only decoding and analog/digital sums are workload baselines.

**Advance:** independently measured paths predict held-out response within frozen noise/drift tolerances. The existing phase-equality qualification target is at least 95% held-session balanced accuracy, with uncertainty and per-class counts. Novelty and whole-system advantage are separate gates.

### C2 — Change the boundary predictably

**Roles:** A drives, B has a characterized passive termination, C receives. B is not simultaneously an independently prescribed drive unless such a source is deliberately designed and qualified.

**Method:** randomize B's open, resistive and reactive states. Predict held-out transfer, resonances and phase from a trained model. Preserve controls and measure actual source delivery and termination impedance.

**Candidate advance:** PR #18's greater-than-three-times-drift/noise change plus 6 dB amplitude contrast or 30 degrees phase shift in a fixed band. This is ambitious relative to October's modest termination effect. Large contrast at one notch does not prove broad control.

**Failure:** negligible change rejects sufficient authority for this geometry; an equivalent change after mechanical interruption rejects acoustic attribution. Changed source or receiver loading requires model correction.

### C3 — Distinguish a dark receiver from a loss-selective mode

**Roles:** observe the intended outer and middle responses with extra pickups or a qualified phase-stable sequential method. Three PZTs used as two drives and one RX do not simultaneously give a full mode map. Two scope channels cannot record two RX signals plus an electrical reference simultaneously.

**Method:** identify mode shapes on training data, perturb one known loss channel, and predict distinct changes in bright/dark candidate decays. Use actual drive-stop markers and characterized switching/receiver recovery. Verify motion elsewhere while one region is quiet.

**Candidate advance:** repeatable, predicted low overlap with the loss region plus a useful lifetime contrast; a factor of two is a possible pilot target subject to the measured loss budget. Distinguish amplitude lifetime, energy lifetime and phase coherence.

**Failure:** a low detector voltage alone is a receiver null; longer ringing with worse settling or no task benefit is not acceleration. Continual refitting is a calibration cost, not protection.

## 6. Quantum continuation and decision

A quantum branch must specify state preparation or a quantum subsystem, actual mode temperature, coupling/decoherence, measurement efficiency, noise and a suitable witness. A calibrated entanglement witness can suffice; a loophole-free Bell test is not the sole option. A model mismatch alone is insufficient because unmodeled classical effects can cause it. Beating a dephased classical control is also insufficient.

The companion MEMS note distinguishes improved classical operation, quantum-compatible acoustic interfaces, and demonstrated nonclassical states. These are separate outcomes. The older [quantum roadmap](QUANTUM_TRANSITION_ROADMAP.md) remains exploratory and subject to the closeout.

Archive the idea and retain the workload/device gate. A positive C1/C2/C3 outcome establishes bounded behavior in the tested configuration. Publication value needs a specific contribution beyond known interference/dark-mode physics: reproducible control under stated disorder, an explanatory loss result or a measured acquisition/cost improvement. A negative result should close the specified mechanism.

Before committing to hardware, name one task, one jointly feasible device and the measurement that could change the decision. Do not assemble a MEMS specification from unrelated papers' best values.

## References

- **[R1]** Korolkova, Sánchez-Soto and Leuchs (2024), *An operational distinction between quantum entanglement and classical non-separability*, DOI [10.1098/rsta.2023.0342](https://doi.org/10.1098/rsta.2023.0342), [full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC11667580/). Interpretation framework, not CWM validation.
- **[R2]** Bienfait et al. (2020), *Quantum Erasure Using Entangled Surface Acoustic Phonons*, PRX 10, 021055, DOI [10.1103/PhysRevX.10.021055](https://doi.org/10.1103/PhysRevX.10.021055), [author PDF](https://clelandlab.uchicago.edu/pdf/bienfait_eraser_PhysRevX_2020.pdf). Quantum preparation and readout are essential parts of that experiment.
- **[R3]** Ivakhnenko, Shevchenko and Nori (2018), *Simulating quantum dynamical phenomena using classical oscillators*, DOI [10.1038/s41598-018-28993-8](https://doi.org/10.1038/s41598-018-28993-8), [full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC6093912/). Shared dynamical structure under assumptions.
- **[R4]** Okamoto et al. (2016), *A strongly coupled Lambda-type micromechanical system*, APL 108, 153105, [authors' account](https://www.rd.ntt/e/brl/result/activities/file/report16/report14E.html). Parametrically coupled beams, not a prediction for glued slides.
- **[R5]** Chen et al. (2024), *Robust temporal adiabatic passage with perfect frequency conversion between detuned acoustic cavities*, DOI [10.1038/s41467-024-45932-6](https://doi.org/10.1038/s41467-024-45932-6), [full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC10874448/). Active electronics and loss compensation count in resources.
- **[R6]** Wang et al. (2019), *Binary-phase acoustic passive logic gates*, DOI [10.1038/s41598-019-44769-0](https://doi.org/10.1038/s41598-019-44769-0), previously recorded in [the literature map](PHYSICAL_COMPUTING_LITERATURE_MAP.md). Establishes relevant prior art.

Protocol cross-references: [measurement gate](MEASUREMENT_AND_CLAIM_GATE.md), [path-sum fast track](PATH_SUM_INTERFERENCE_FAST_TRACK.md), [task-evidence retention](TASK_EVIDENCE_READOUT_RETENTION.md). Their safeguards remain useful; historical summaries require the November corrections.
