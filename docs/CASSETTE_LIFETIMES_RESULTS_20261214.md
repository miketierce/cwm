# R151-R154 | Can one region remember while another forgets?

**One symbol back, yes in the reduced model. Nine symbols back, no with this receiver.** A freely decaying Q600 reference still carried the identity of the immediately preceding tone. Subtracting velocities was unreliable. Allowing for phase with two samples of the current waveform separated all 4,225 isolated symbol pairs at one-slot spacing, without replaying the old ID. The same test worked using the electrical drive instead of a Q150 current pickup.

**Do not build this selector.** The old contribution falls below the assumed receiver allowance by slot four. Neither a shared slow region nor ten rotating slow regions recovered any of the 72 required nine-step returns on time. Even on the adjacent job that did work, every useful repeat was a run of spaces or hyphens. Direct digital comparison was faster and cheaper. These are conditional calculations, not experiments on glass.

[Previous study](CASSETTE_TWO_CURSOR_RESULTS_20261214.md) | [Pair protocol](CASSETTE_LIFETIMES_PROTOCOL.md) | [Streaming protocol](CASSETTE_LIFETIME_STREAM_PROTOCOL.md) | [Phase diagnostic](CASSETTE_LIFETIME_PHASE_PROTOCOL.md) | [Read enable](CASSETTE_LIFETIME_GUARD_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/lifetimes_20261214/inventory.json)

![Old motion fades below the error allowance. Equal and unequal tones overlap when subtracted but separate when the phase difference is allowed.](../data/results/coupled_cassette/lifetimes_20261214/lifetimes.png)

Left: an upper bound, not an observed signal. Center and right: one isolated old burst followed by one current burst from rest, with 4.568 ms between starts. Green is an equal pair, orange spans all unequal choices for that old symbol. The two decision rules have opposite polarity.

## R151 | Two different failure mechanisms

Each region uses the R150 65 square drawings, one fundamental mode per plate and a common massless spring collector. No coupling between the two regions. Use the same unit 72-136 kHz tones, 4 ms integer-cycle burst and 4.568 ms slot. Drive the slow region once, remove the drive, and read its free motion during the last 1 ms of the new fast drive. For a start separation $D$, the reference has already coasted for $D-1$ ms at the beginning of that read (with $D$ in ms). This is not the R150 experiment that relaunched an electronically remembered old ID.

**Phase at one slot.** With ideal 65-fold gain before the receiver error, compare the square root of twice the mean squared difference with $1/\sqrt{2}$. At one slot the 65 equal pairs produced 39 false changes; 1,069 of 4,160 unequal pairs were missed. The largest equal score was 1.15247, the smallest unequal 0.66304. No common threshold works, even with reversed polarity. Equal-Q and swapped-lifetime controls also overlap. [All pairs and controls](../data/results/coupled_cassette/lifetimes_20261214/isolated.csv).

Changing the weight of one region cannot fix this subtraction. Let $C_{ij}$ be twice the mean product of old waveform $i$ and current waveform $j$. For a real old gain $g$ and squared difference scores $P$, swapping two labels cancels the self-powers:

$$P_{ij}+P_{ji}-P_{ii}-P_{jj}=2g(C_{ii}+C_{jj}-C_{ij}-C_{ji}).$$

If equality is always lower, the left side must be positive. But the bracket is -0.37780 on IDs 8 and 10 and +0.41537 on IDs 0 and 2. Neither sign of $g$ can satisfy both, and zero removes the old signal. The same obstruction applies with the opposite decision polarity. This covers one real weight on the same two traces, not a delayed tap or a different observable. [Swap witnesses](../data/results/coupled_cassette/lifetimes_20261214/swaps.csv).

**Amplitude at nine slots.** For each modal rate $p$, the release coefficient is the driven solution's free coefficient times $\exp(p\,T)-1$ for burst length $T$. Propagate to the new launch by $\exp(p(D-T))$. Bound the old waveform's scaled RMS by the sum of absolute modal contributions at the earliest read time, times $\sqrt{2}$ and the maximum gain 1.122. This upper bound decreases with time and covers all drive phases. The reverse triangle inequality bounds how much adding that old signal can alter the norm of the current one.

| Gap, no intervening target wait | Largest possible old contribution at 65x | Old tones entirely below 0.02 |
| --- | ---: | ---: |
| 1 slot / 4.568 ms | 0.89215 | 0 / 65 |
| 3 slots / 13.704 ms | 0.02464 | 59 / 65 |
| 4 slots / 18.272 ms | 0.004274 | 65 / 65 |
| 9 slots / 41.112 ms | 0.000000738 | 65 / 65 |

The nine-slot bound is about 27,100 times smaller than the meter allowance. With nine extra 1 ms target calls it falls to 0.0000000245. At native scale even the one-slot upper bound is only 0.01373. Favorable preamplification **before** the specified error is essential, not digital rescaling afterwards. For current ID 0, previous 0 versus 2 at nine slots can produce the same 0.84595632 reading with opposite offsets of only about 0.000000123. All 4,160 unequal cases overlap the corresponding equal reading's error range. [Decay](../data/results/coupled_cassette/lifetimes_20261214/decay.csv) | [Collisions](../data/results/coupled_cassette/lifetimes_20261214/collisions.csv).

## R152 | Intervening writes

Replay the actual R147 prefix through the correct first return. The fast region receives every symbol. A shared slow region also receives every symbol; it is a fading history, not a nine-step delay line. Alternatively, write rotating slow region `t mod 10` while reading `(t-9) mod 10`. Ten avoids overwriting at the read. No ideal reset: carry prior releases in each reused region. Only the clock selects a port. The first nine writes of every prompt still consume slots.

| Nominal design | Plates | False changes / 2,627 | Missed changes / 2,209 | Timely returns / 72 |
| --- | ---: | ---: | ---: | ---: |
| Shared Q600 and Q150 | 130 | 2,537 | 96 | 0 |
| Ten rotating Q600 and one Q150 | 715 | 2,555 | 353 | 0 |
| Fast only | 65 | 2,555 | 353 | 0 |
| Two identical co-driven Q150 | 130 | 0 | 2,209 | 0 |

The first three missed every return through the audited horizon. The identical regions canceled for every symbol, triggering **72 premature returns**, which would have produced 1,127 wrong IDs. None authorized any real copying. Both fixed opposed-error trials also failed. [Trials](../data/results/coupled_cassette/lifetimes_20261214/trials.csv) | [Summary](../data/results/coupled_cassette/lifetimes_20261214/streaming.csv).

There is a stronger obstruction than counting threshold errors. One synthetic 41-ID stream repeats IDs 0 through 8. In a second, change only its first ID from 0 to 2. Of the 32 required equalities, one is now false. Yet every metered comparison can be made identical across the two streams with offsets below 0.000000162 for the shared design and 0.000000123 for rotation. This allows independent errors per aperture and assumes no other record of the first nine inputs; it is a symbol-stream counterexample, not a new transformer prompt. [All 64 readings](../data/results/coupled_cassette/lifetimes_20261214/ambiguity.csv).

Even granting the failed designs all 1,428 desired copied IDs, 3,180 target calls and 4,836 comparisons, they need 5,484 slot writes. The shared design costs an illustrative 6.127 ms and 717.08 nJ per ID, rotation 6.127 ms and 719.46 nJ. The [R150 digital control](../data/results/coupled_cassette/two_cursor_20261214/change_costs.csv) costs 0.690 ms and 696.44 nJ. The new prices are favorable equal-work sensitivities, **not** verified service by a failed detector. [Ledger](../data/results/coupled_cassette/lifetimes_20261214/costs.csv).

## R153 | Let phase vary

After the failures above, test whether the one-slot reference is still informative. Let $s$ be its actual measured waveform, and let $A$ have columns $f(t)$ and $f(t-2.5\,\mu\mathrm{s})$ from the current pickup. Both are within the drive. With inner product twice the aperture mean, calculate

$$\rho^2=\frac{b^\mathsf{T}G^{-1}b}{\langle s,s\rangle},\qquad G=A^\mathsf{T}A,\quad b=A^\mathsf{T}s.$$

This is the fraction of the old waveform's squared magnitude captured by a linear combination of the two current traces. The second tap permits a phase shift; it is **not** a clock selected from the tone ID. The electronics perform six products and integrations, the score and the threshold test. A weak old reading or nearly singular tap pair returns no decision, not equality.

At 4.568 ms spacing the one-tap absolute correlation lost 35 of 65 matches. Two taps gave minimum equal score 0.94205 and maximum unequal 0.22023. **All 4,225 pairs** passed from rest at the fixed 0.70711 threshold. All also passed nominally at 5.568 ms. Direct taps on the current electrical drive in place of the Q150 region made the same decisions. All nine-slot tests abstained. [Phase controls](../data/results/coupled_cassette/lifetimes_20261214/phase.csv).

For the audit only, compute the principal angles between the two possible old launch quadratures and each ideal current-tone plane. Bound the tilt of the fast column space by the spectral norm of the perturbation divided by the ideal smallest singular value, capped at one for the sine of the angle. Include turn-on motion, older writes and independent waveform errors up to 0.02 in scaled RMS, plus +/-0.02 final score error. The bounds allow arbitrary launch phase, including the protocol's +/-0.25 us, and gains 0.882-1.122. They assume exact tap timing and nominal drawings.

From rest at 4.568 ms the worst guaranteed equal and unequal limits were 0.81918 and 0.47728, respectively. With reused stores the sufficient bounds certify only 52 equal and 4,158 unequal pairs at 4.568 ms; with a 1 ms model wait these counts fall to 38 and 3,600. Failing the bound does not demonstrate a false match. [Bounds](../data/results/coupled_cassette/lifetimes_20261214/guards.csv).

## R154 | Read only when strong enough

Adjacent service alternates **two slow stores** so the older one coasts while the current symbol is written to the other. A third collector supplies the fast trace, or the source itself supplies it. No previous-ID lookup in the reader. For each possible clock spacing, let $E$ bound the old waveform's history and measurement disturbance, and let $\alpha$ be the smallest wrong-tone angle after the worst fast-plane tilt. At measured old magnitude $R>E$, the old direction can deviate by at most $\arcsin(E/R)$. Thus a sufficient enable requires

$$R>\frac{E}{\sin(\alpha-\arccos(1/\sqrt{2}-0.02))}.$$

Use the worse of both spacings, add another 0.02 for the strength read and round up on a 1/2048 grid. The two-region threshold is 0.121582 and the bypass threshold 0.116211. The highest permitted wrong scores are 0.70596 and 0.70591, below 0.70711. This is a one-sided rule: incomplete evidence breaks the run. It cannot justify copying from a low signal. Only IDs 0 through 7 have guaranteed **true** acceptance at both spacings. [Cutoffs](../data/results/coupled_cassette/lifetimes_20261214/thresholds.csv) | [Coverage](../data/results/coupled_cassette/lifetimes_20261214/coverage.csv).

On the known R149 writer stream, compare every adjacent symbol and require 32 consecutive matches before reusing just the previous suggestion. On a miss wait for one 1 ms target call. The controls choose their own waits; the archived target ID is used to audit, not choose a match. Nominal and opposed launches used 36,792 comparisons each. With the strength gate the nominal mechanical path abstained 21,994 times, yet approved all 360 eligible reuses with no erroneous authorization. The electrical-reference version abstained 21,773 times and also recovered all 360. All 34,632 answers agree with the archived target. **An adjacent equal 32-ID state requires 33 identical symbols**: 284 opportunities were spaces, 76 were hyphens, in just 11 blocks. These two symbols were inside the guaranteed subset. This is not general phrase recognition. [Per-block replay](../data/results/coupled_cassette/lifetimes_20261214/writer.csv).

| Adjacent answer service | Forced slots | Target calls | Modeled ms/answer | Modeled nJ/answer |
| --- | ---: | ---: | ---: | ---: |
| Fresh target | 0 | 34,632 | 1.000 | 1,003.03 |
| R149 direct full-state comparison | 0 | 34,272 | 0.990 | 994.86 |
| Digital adjacent symbols + counter | 0 | 34,272 | 0.990 | 995.77 |
| Two slow stores + electrical reference, gated | 36,864 | 34,272 | 5.852 | 1,011.37 |
| Two slow stores + fast region, gated | 36,864 | 34,272 | 5.852 | 1,017.82 |

[Writer bills](../data/results/coupled_cassette/lifetimes_20261214/writer_costs.csv) | [Prior direct controls](../data/results/coupled_cassette/two_cursor_20261214/costs.csv). Charge all 512 symbol slots per block including initial writes, switch controls, active waveforms and taps, two-byte cutoff, integrated products, target work, startup and standby. The gated price uses only hits guaranteed under either spacing. The 4 ms burst fits a 4.568 ms assumed slot, but the serial warmup and many slots dominate total response time. There is no demonstrated accuracy of the 65x front end, taps, loading, dimensional tolerance or read noise on a device. No acoustic nine-slot memory or measured module advantage.

**Keep the distinction:** a decaying reference can still identify a frequency after its instantaneous phase stops being useful. A fresh electrical reference is sufficient for that comparison. A further physical proposal needs a reason that the earlier signal cannot simply be retained as the digital ID already available here.

## Reproduction

[Mechanical calculation](../simulations/cassette_lifetimes.py) | [Phase and writer audit](../analysis/cassette_lifetime_phase.py) | [Runner](../analysis/cassette_lifetimes.py) | [Tests](../tests/test_cassette_lifetimes.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_lifetimes --output "$out/lifetimes"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

The runner checks the predecessor chain and rejects existing destinations. Two runs produced 15 byte-identical outputs. Independent real spring propagation and time-domain least squares tested the modal and projection calculations. Checked 864 lag trials, 576 writer block records, all nine bills and strength thresholds. 546 offline regression tests passed. No new data, training, firmware, network or powered work.