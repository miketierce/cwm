# CWM hardware atlas

Open the built [offline viewer](dist/index.html) in a WebGL 2 browser. To rebuild from this directory with Node 20.19+ and npm, run `npm ci` then `npm run build`. No server or network connection is needed to view the result. The build replaces `dist/`; keep any custom exports elsewhere.

Choose **Motherboard**, **Cartridge** or **MEMS stack**. Drag to orbit, scroll or pinch to zoom, and use the layers button or slider to separate parts. Select a group for its function, or toggle its eye to remove it. **Export model** writes the visible geometry and current separation as binary glTF. All geometry, colors, routings, counts of MEMS beams, and package proportions are illustrative, not dimensioned CAD, electrical schematics or fabrication data.

## Macro comparison

The [parts list](parts.csv) counts a shared motherboard, **one** passive cartridge, and shared bench equipment. Choose one quantity column. Channel counts are not chip counts.

| Configuration | Board population | Two comparison cartridges | Independent diagnostic outputs |
| --- | --- | --- | --- |
| Pilot | A, B, C; D unpopulated | 6 slides, 6 PZTs, 6 lead pairs, 4 spacer sets, 2 fixtures and 2 mating interposers | 3 RX + 1 reference |
| Later expansion | A, B, C, D | 8 slides, 8 PZTs, 8 lead pairs, 6 spacer sets, 2 fixtures and 2 mating interposers | 4 RX + 1 reference |

Compare A drive, B switchable boundary and C readout with matched spacing, supports and adhesive. Alternating mirrors every other disc's **position**, not its polarity. The viewer uses a flat two-rail fixture; treat the upright single-rail fixture as a separate experiment. The four-position PCB populated with three channels is a packaging choice combining two stages of the proposal. The PRs do not specify a finished PCB, pinout or approved purchasing list.

Measure slide dimensions, disc diameter, capacitance and peak voltage before selecting switches, protection or drivers. Verify receiver condition and offsets under current limiting with dummy loads. Default to isolated ports, use break-before-make switching and never connect drive directly to RX. Keep the raw receivers separate; a two-channel scope cannot capture all outputs simultaneously.

## Design basis

- [PR #18](https://github.com/miketierce/cwm/pull/18), revision `63649e48`: [pilot and fixture](https://github.com/miketierce/cwm/blob/63649e489f63c7cd6e2347654869bdaa62b3db04/docs/COUPLED_CASSETTE_ACOUSTIC_GATEWAY_BUILD.md), [four-port electronics and candidates](https://github.com/miketierce/cwm/blob/63649e489f63c7cd6e2347654869bdaa62b3db04/docs/lab_diary_20261211_coupled_cassette.md).
- [PR #19](https://github.com/miketierce/cwm/pull/19), revision `13ea158a`: [updated bench evidence](https://github.com/miketierce/cwm/blob/13ea158ade5b89e518328d6a94a5a9ab4fb867a2/docs/COUPLED_CASSETTE_ACOUSTIC_GATEWAY_BUILD.md), [vacuum and cryogenic architecture, sections 1-3](https://github.com/miketierce/cwm/blob/13ea158ade5b89e518328d6a94a5a9ab4fb867a2/docs/VACUUM_CRYOGENIC_MEMS_CARTRIDGE.md).

The MEMS cutaway combines one candidate patterned piezoelectric beam array with a sealed glass cap, a carrier and anchored leads, and a cold stage inside a sectioned outer shield. The side contacts represent warm signal access; the copper tongue represents a separate thermal dock to an external refrigerator. Vacuum sealing alone does not cool the device. A room-temperature vacuum package is an alternative. Neither proposal establishes measured performance, quantum operation or a validated cooling budget.