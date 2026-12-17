# Lab diary — 2026-12-12 — Coherent control and a cold MEMS cartridge

**Entry type:** discussion/research archive, America/Chicago calendar date. No hardware was operated and no new CWM device simulation was run. Thermal-occupation, Q/settling and ideal gas-loss examples were calculated from stated equations and labeled DERIVED, not MEASURED.

**Repository baseline:** `44dd5d474b0729c932103ff0f06a0fd5bba5ae38`, which merges PR #18. Main documents: [coherent-control frontier](CASSETTE_COHERENT_CONTROL_FRONTIER.md) and [vacuum/cryogenic MEMS cartridge](VACUUM_CRYOGENIC_MEMS_CARTRIDGE.md).

## Why this discussion happened

After the [December 11 cassette discussion](lab_diary_20261211_coupled_cassette.md), Mike returned to an original source of interest: a bridge between classical waves and quantum information. Harmonics suggested superposition; loss of which-path identity suggested something like entanglement. The requested standard was optimism with a grounded, executable path.

The discussion identified a narrower thesis: controlled phase, coupling, loss and observation might expose a useful relationship before a small receiver. Superposition is a real classical wave property. Classical nonseparability, conditional quantum interference and quantum entanglement remain different claims. Hiding path labels does not turn one into another.

The most concrete follow-on was a three-resonator collective pattern with low motion at a selected lossy boundary. In an ideal symmetric model the outer amplitudes oppose while the middle is quiet. This suggests a loss-overlap experiment, not an inference from one receiver null or a claim of arbitrary error correction or permanent memory.

## Correction during archival review

The preceding assistant answer used an older path-sum summary and described June 3's 98.9% erase as acoustic two-path evidence. Reading the current INDEX, [November closeout](CLOSEOUT_202611.md), claims-status header and [November 22 decision](WAVE_LOOKUP_DECISION_20261122.md) revealed that this conflicted with the controlling review.

The closeout identifies E9 as two electrical generator outputs combined into one transducer: electrical drive cancellation. The assistant explicitly corrected the attribution in the conversation and this archive. Original records remain unchanged; their old label is not repeated as a live result.

The corrected October baseline is more informative: ring-down around 0.9–1.7 ms, Q roughly 136–635, a quiet receiver followed by substantial free response, and modest decay change when TX terminals are opened. The [October 29 diary](lab_diary_20261029.md), sections 3, 7 and 14, records the definitions and results. Post-stop ratios 0.47 and 0.25 are receiver-envelope statistics, not whole-plate energy fractions. Terminal capacitance was at least about 4.1 nF, not the earlier 1.2 nF assumption.

The project had already tested part of the silence-versus-motion question. A new experiment should predict distributed motion and response to specified loss, rather than rediscover that a quiet detector can miss ongoing motion. Withdrawn quantum and computing claims remain withdrawn. This archive did not rerun the externally backed-up raw captures.

## Cold-cartridge question and MEMS clarification

Mike asked for a PR preserving the reasoning and asked what happens if the cartridge is sealed, evacuated, deeply cooled and plugged into the motherboard. He then clarified: **“Not just our prototype but the MEMS cartridge.”** The documents make an engineered MEMS/nanophononic die central; the slide stack is a possible diagnostic predecessor.

Etched shapes, lithographic transducers, designed supports, phononic shielding and wafer-level sealing can replace the macro assembly. They do not set the frequency by themselves: a flexural MEMS mode and a GHz bulk/surface/localized mode are different choices.

Packaging has two functions. A low-pressure cavity controls gas interaction around resonators. A thermal enclosure and cold stage keep the die cold despite the warm motherboard. A sealed vacuum cap leaves substrate, die-attach and lead heat paths. Sustained cryogenic operation therefore needs an electrical interface and a thermal interface. The outer connector may remain warm while conditioned, thermally anchored lines reach the cold die.

Vacuum may improve Q if gas loss matters; it cannot remove support, film or electrical losses and may remove useful gas coupling. Cooling can reduce thermal excitation while changing stress, resonance, transduction and calibration. Less die mass may ease initial cooldown without proportionally reducing cable, radiation or refrigerator loads.

## What external work adds

The companion documents record primary references and their limits. Wafer-level vacuum sealing with electrical vias is demonstrated packaging engineering. O'Connell et al.'s GHz piezoelectric acoustic device demonstrated cryogenic single-phonon control with a superconducting-qubit interface. Hitchcock et al.'s October 2026 lithium-niobate work shows long inferred internal phonon lifetimes and electrode loading as a design variable. MacCabe et al. show very long phonon lifetime can coexist with much shorter coherence.

These examples make a deliberately engineered cold MEMS quantum-acoustic module physically credible. They do not validate CWM or allow combining unrelated best parameters into one specification.

The derived equilibrium examples explain why mode frequency matters: at 10 mK, 100 kHz still gives about 2,083 thermal quanta, 10 MHz about 20, and 1 GHz about 0.0083. These assume actual mode temperature and equilibrium; low occupation is a starting point, not entanglement.

## Decisions and expectations

1. Preserve the classical-control thesis and distinguish quantum state preparation, quantum interfacing and useful task advantage.
2. Preserve November's closeout and workload/device contract. This requested archive does not reverse measured conclusions or instruct hardware purchases.
3. Archive three coherent-control candidates: frozen path prediction, boundary-controlled transfer and spatially verified loss-selective modes.
4. For gas-damping questions, vary pressure first, then temperature, with fixed mounting, measured device temperature, references and return cycles. MEMS films/anchors/caps require their own qualification; macro glue coupons do not certify them.
5. Compare room-temperature vacuum packaging and temperature stabilization with cryogenic alternatives. These are operating-point choices, not a required staircase to millikelvin.
6. Count source, readout, calibration, settling, startup, refrigeration and output costs; disclose any allocation of shared infrastructure.
7. A quantum branch needs a jointly feasible mode/interface/noise/coupling budget and a suitable witness. It does not follow automatically from a larger classical correlation score.

## Review and continuation

An independent draft review recomputed thermal and Q arithmetic and checked the distinctions between classical coherence, quantum coherence and packaging. It identified an overly rigid gate: vacuum could be needed for thermal isolation or an already sealed MEMS device even if further pumping does not improve task accuracy. The protocol was corrected to scope pressure-benefit gates to their intended rationale and allow justified device/package requirements.

The workload, persistent state if needed, MEMS material/mode family, temperature, transduction and complete thermal budget remain open. The next useful deliverable is a feasible contract for at most two devices and the smallest measurement that could change its decision.

Stop a specific route if it cannot meet required signal, stability, latency, quantum-rate or full-system cost constraints. Negligible gas loss ends further pumping for that purpose; it does not prohibit vacuum for thermal insulation. A negative result for this apparatus is not a universal theorem against phononics, and external successes do not certify our implementation.

**Work performed:** repository and primary-source review, documentation, analytical arithmetic and consistency checks. No new physical result, finite-element model, quantum-state preparation or performance benchmark is claimed.
