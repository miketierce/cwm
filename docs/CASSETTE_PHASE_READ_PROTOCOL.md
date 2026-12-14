# R85-R86 | Decode the loop and use a slip to select a subcycle | 2026-12-14

Post-hoc after [R82-R84](CASSETTE_PHASE_RING_PROTOCOL.md). The second-slot dual reversal has an odd phase shift for every starting position. A digital search tested 8^4 fixed A, B, C, polarity connections per phase bit from K,X,Y, their complements, zero and one. The three binary digits of the selected cycle can each be read in one R71 slot, without a lookup table in the receiver. Record the search. Use the simplest uncomplemented wires below. No step count, digital arithmetic or expected answer in the execution path.

| Position bit | A | B | C | Select +Q when |
|---|---|---|---|---|
| 2 | Y | X | K | K |
| 1 | 0 | Y | K | X |
| 0 | X | K | Y | Y |

## R85 | Read the actual position

Read high, middle, low on the same retained state; do not reset accumulated motion. Then take the usual two-slot transition. Count five full slots per observed position, the three result bits, retained state, decisions and inter-slot dependencies. Confirm that the decoded number increases by one modulo eight from every possible start. Score separately against the actual state (read errors) and the ideal trajectory (state errors). Keep a control interpreting raw KXY as binary. Prepare only at the beginning of each run by three actual decisions.

## R86 | Odd-position command

Feed the preceding low read directly to both second-slot inversions. Zero leaves the two wires alone and one complements both. Ordinary transitions change position parity. With the intervention an odd initial position stays odd, so every start should reach an odd position in one transition and then follow the same cyclic order, not necessarily the same absolute phase. Test that prediction, plus always on, always off, opposite low and selector-only controls. Charge the low read even where a fixed route would not need it. Require that a forced parity error has a predicted effect: invert the low control once after eight transitions, check if the next transition re-enters the odd set, and separately whether the original absolute phase returns. Do not call subset recovery full phase correction.

Use three new seeds 20269214-216 with the established +10,000 joint probes, 32 transitions per start plus one final read, all eight starts, plate, single pole and separate electrical paths. Match draws and starting motion across interventions and compare with a digital counter. Retain bounded and 0.25/0.5 us RMS cases and R71 hard errors. Require correct preparations, branches, state and all phase digits in the primary run. Keep failures. This is clocked internal feedback using electronic registers, not autonomous motion or an advantage claim.