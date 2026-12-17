> **Archived, November 2026.** The project concluded that the glass plate is a stable, linear acoustic filter that does not store information or compute. Headline figures below (80/80 classification, 4,096 states, CHSH S = 2.73 to 2.83, 16.5M cycles at 0.22%, zero feedthrough, 767 modes, the rod prototype's 98.5 dB and Q = 10,000) do not mean what they say; see [docs/CLOSEOUT_202611.md](docs/CLOSEOUT_202611.md) for what the data show. Earlier text is kept unchanged as a record.

# CWM Repository Index

**Simulation-only follow-up, 22 November 2026:** see the
[review and direction](docs/WAVE_LOOKUP_DECISION_20261122.md) for the new numerical
studies, unresolved gates and next decision. This does not reinstate the archived
hardware claims. The earlier index text below is retained as historical context.

## December 2026 discussion archive

The following records preserve proposed directions; they do not supersede the
[November closeout](docs/CLOSEOUT_202611.md) or the
[workload/device feasibility decision](docs/WAVE_LOOKUP_DECISION_20261122.md).
No new vacuum, cryogenic or MEMS hardware result is reported.

- [Coherent control, path information and the quantum boundary](docs/CASSETTE_COHERENT_CONTROL_FRONTIER.md): corrected evidence, three classical hypotheses, conditional experiments and falsifiers.
- [Vacuum and cryogenic MEMS cartridge](docs/VACUUM_CRYOGENIC_MEMS_CARTRIDGE.md): engineered MEMS architectures, electrical/thermal docking, derived occupation examples, source-backed limits and decision gates.
- [December 12 discussion diary](docs/lab_diary_20261212_coherent_control_and_cold_cartridge.md): reasoning, explicit MEMS clarification and correction of the earlier E9 attribution.
- [Coupled cassette build outline](docs/COUPLED_CASSETTE_ACOUSTIC_GATEWAY_BUILD.md): original December 11 proposal with a December 12 evidence advisory.

### Historical index text

This repository is the public research apparatus for Coherent Wave Memory (CWM): papers, lab records, bench tools, simulations, data products, hardware notes, and replication material.

The shortest honest summary is this: the current bench proves a strong acoustic spectral-fingerprinting primitive in fused silica. The full processor architecture is a staged research program whose next gates are perturbation writing, cross-session stability, higher-rank readout, and MEMS-scale timing.

## Start Here

| Reader goal                            | First file                                                                                                     | Why                                                                                     |
| -------------------------------------- | -------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Current measured science               | [paper/v19r.md](paper/v19r.md)                                                                                 | Current measurement-scoped paper, post peer-review downscope                            |
| Claim-by-claim status                  | [paper/CLAIMS_STATUS.md](paper/CLAIMS_STATUS.md)                                                               | Maps claims to evidence, gaps, risks, and reframes                                      |
| Full public roadmap                    | [docs/PUBLIC_ARCHITECTURE_PACKAGE.md](docs/PUBLIC_ARCHITECTURE_PACKAGE.md)                                     | Public-facing synthesis across papers, diaries, data, site, and book                    |
| Frontier ceiling + ladder              | [docs/FRONTIER_CEILING.md](docs/FRONTIER_CEILING.md)                                                           | Maximum defensible capability ceiling and the experiments that unlock it                |
| Desk demonstrator presentation         | [docs/DESK_DEMONSTRATOR_PRESENTATION.md](docs/DESK_DEMONSTRATOR_PRESENTATION.md)                               | Slide deck: projected desk capabilities mapped to PFUs and frontier rungs               |
| Desk / briefcase demonstrator          | [docs/DESK_DEMONSTRATOR.md](docs/DESK_DEMONSTRATOR.md)                                                         | No-fab phononic plate-array build that demonstrates the MEMS principles                 |
| Desk demonstrator bench protocol       | [docs/DESK_DEMONSTRATOR_PROTOCOL.md](docs/DESK_DEMONSTRATOR_PROTOCOL.md)                                       | Step-by-step repeatable procedures for every build phase (DD-P0–DD-P10)                 |
| Desk demonstrator scrappy path         | [docs/DESK_DEMONSTRATOR_SCRAPPY.md](docs/DESK_DEMONSTRATOR_SCRAPPY.md)                                         | Reuse-first / buy-nothing path to prove and iterate on owned + salvaged gear            |
| DOOM demo (first-person maze on glass) | [docs/DESK_DEMONSTRATOR_DOOM.md](docs/DESK_DEMONSTRATOR_DOOM.md)                                               | 32-plate kernel-rendered maze — Level 3 showcase, ~$68 beyond Phase 4A                  |
| Full-potential experiment plan         | [docs/ROADMAP_FULL_POTENTIAL.md](docs/ROADMAP_FULL_POTENTIAL.md)                                               | Phased roadmap with bottlenecks, use cases, and kill criteria                           |
| Outcome-first quantum transition       | [docs/QUANTUM_TRANSITION_ROADMAP.md](docs/QUANTUM_TRANSITION_ROADMAP.md)                                       | Conditional room-temperature paths with experiments, data, and kill gates               |
| Wheel-of-Fortune exploration           | [docs/WHEEL_OF_FORTUNE_EXPLORATION.md](docs/WHEEL_OF_FORTUNE_EXPLORATION.md)                                   | PR synthesis, offline surrogate results, and physical completion experiment             |
| Physically written template bank       | [docs/PHYSICALLY_WRITTEN_TEMPLATE_BANK_WORKLIST.md](docs/PHYSICALLY_WRITTEN_TEMPLATE_BANK_WORKLIST.md)         | Mass-site write, match, pattern-swap, Wheel, endurance, and MEMS execution gates        |
| Template-bank simulation results       | [data/results/template_bank_simulation/report.md](data/results/template_bank_simulation/report.md)             | E3-calibrated match robustness, rewrite envelope, site priors, and sample sizing        |
| Bench execution details                | [docs/FULL_POTENTIAL_WORKLIST.md](docs/FULL_POTENTIAL_WORKLIST.md)                                             | Copy-paste lab prompts, procedures, success criteria, BOM                               |
| Next distributed-mode hardware session | [docs/DISTRIBUTED_MODE_HARDWARE_VALIDATION_WORKLIST.md](docs/DISTRIBUTED_MODE_HARDWARE_VALIDATION_WORKLIST.md) | Preregistered cross-session, physical RX-dropout, attenuation, and query-omission tests |
| Academic paper plan                    | [paper/BUILD_AND_EXPERIMENT_PLAN.md](paper/BUILD_AND_EXPERIMENT_PLAN.md)                                       | E1-E8 validation experiments for the paper path                                         |
| Lab history                            | [docs/LAB_DIARY.md](docs/LAB_DIARY.md) and [docs/](docs/)                                                      | Chronological bench record and daily diaries                                            |
| Hardware state                         | [HARDWARE.md](HARDWARE.md)                                                                                     | Bench wiring, equipment, and troubleshooting notes                                      |
| Replication/public guide               | [companion/experiment_guide.md](companion/experiment_guide.md)                                                 | Companion build and experiment material                                                 |

## Claim Maturity Legend

| Label     | Meaning                                                      |
| --------- | ------------------------------------------------------------ |
| MEASURED  | Direct instrument result on built hardware                   |
| DERIVED   | Calculation from measured data or first-principles equations |
| SIMULATED | Tested in code, not yet shown on bench hardware              |
| PROJECTED | Extrapolated to an unbuilt configuration such as MEMS        |
| OPEN      | Important claim-gating experiment not yet completed          |
| KILLED    | Tested and rejected, preserved for transparency              |

Every public-facing statement should carry one of these labels explicitly or be phrased so the maturity level is obvious.

## Repository Map

| Path                         | Role                                                                    |
| ---------------------------- | ----------------------------------------------------------------------- |
| [paper/](paper/)             | Current paper, architecture companion papers, reviewer-driven worklists |
| [docs/](docs/)               | Roadmaps, daily lab diaries, protocols, representation hypotheses       |
| [data/](data/)               | Raw and processed experiment outputs where committed                    |
| [experiments/](experiments/) | Standalone simulation experiments                                       |
| [simulations/](simulations/) | Physics, capacity, scaling, and speculative analogy modules             |
| [tests/](tests/)             | Automated simulation/regression tests                                   |
| [tools/](tools/)             | Bench drivers, analysis scripts, Pico NCO, PicoScope, relay tooling     |
| [analysis/](analysis/)       | Plotting, comparison, and export helpers                                |
| [companion/](companion/)     | Replication guides, wiring guides, public-facing companion docs         |
| [patent/](patent/)           | Provisional patent material and index                                   |
| [archive/](archive/)         | Prior paper versions, original corpus, killed or superseded material    |

## Historical Material

Do not delete old claims or failed paths. The project is strongest when the record remains visible: ferrofluid, audio capture, phase-channel encoding, bench temporal reservoir computing, Boolean-compute framing, and several speculative analogies were either killed or reframed by later evidence.

When updating public material, prefer this hierarchy:

1. Lead with [paper/v19r.md](paper/v19r.md) for measured claims.
2. Use [paper/CLAIMS_STATUS.md](paper/CLAIMS_STATUS.md) to decide maturity labels.
3. Use [docs/PUBLIC_ARCHITECTURE_PACKAGE.md](docs/PUBLIC_ARCHITECTURE_PACKAGE.md) for roadmap and public narrative.
4. Keep [paper/v18.md](paper/v18.md) frozen as the patent anchor.
5. Treat older paper versions in [archive/paper_versions/](archive/paper_versions/) as provenance, not current claims.

