# R176-R182 | One excitation, how many decisions?

**Three independently controllable decisions came directly from three locations in one simulated mechanical network.** A nine-resonator example has one driven hub and five local pickups. Keep 85 kHz present, then add or remove 101, 91 and 72 kHz independently. Three pickups produced all eight binary patterns while the other two stayed high. These are actual predicates from the frozen model, but in this example each independently changing pickup detects one frequency. This is not an experiment on an uncut sheet of glass.

**The full service did not win on energy.** One burst can deliver a 31-bit model-exception word, but the primary layout took 33.43 pickup readings on average. At the reference prices the modeled cost was **55.61 nJ per correct word in 4.001 ms** versus **17.96 nJ in 1.001 ms** for electronics reusing one capture. Both meet 4.568 ms. The primary result assumes ideal gains up to 7,392x. Do not build this layout.

[Previous set query](CASSETTE_CHORD_RESULTS_20261215.md) | [Service definition](CASSETTE_SPATIAL_PROTOCOL.md) | [Inventory](../data/results/coupled_cassette/spatial_20261215/inventory.json) | [Diary](lab_diary_20261215_spatial.md)

![One driven nine-plate example with five local pickups, all eight independent combinations on three pickups, sensitivity to gain and noise, and cost per word as output width increases](../data/results/coupled_cassette/spatial_20261215/spatial.png)

Top: a selected illustration, not the general bank. The plate labels denote the intended frequencies, not measurements of a fabricated part. Each row on the right is **one burst**, not eight readings from a previous burst. Bottom left counts endings where every requested decision is certified, not the fraction of individual pickups that work. Bottom right charges the same burst schedule to all readers and varies the number of requested bit positions. All energy and time values are conditional prices and deadlines, not measured power or CPU performance.

## R176 | Define the useful output

The earlier chord study gave a fixed final symbol $b$, a run length $r$ and a set $S$ of 1-4 distinct possible predecessors $a\ne b$. Each alternative stands for a complete 32-ID input $a^{32-r}b^r$; exponents mean repetition. The R160 default is the most frequent first greedy ID across that row's 64 predecessors. A veto means some alternative would change that answer.

Now supply only the ending and **one** chord; request all 31 lengths together. Column $C_b(a)$ holds a bit for each length where the frozen answer differs from the default. The service returns

$$W_b(S)=\bigvee_{a\in S} C_b(a).$$

A zero licenses the default for that length for every member of the set. A one does not supply a replacement or establish a need for a transformer call. This is a model-specific set query, not 31 next tokens, not the R143 writer, and not a claim of actual LLM traffic or saved calls. A producer with a digital set already has a much simpler boundary than generating vibrations for this operation.

The columns were built from the [R160 masks](../data/results/coupled_cassette/run_gate_20261215/images.npz) and checked against the dense greedy answers, including all 19,884 set bits. There are 679,120 nonempty sets per ending and 44,142,800 ending/set inputs. Dynamic programming retained one witness per OR value and set size, never using a tone twice. An independent exhaustive enumeration of the sets reproduced the counts. This was a **logical** enumeration, not 44 million waveform simulations.

* Of 2,015 positions across the 65 endings, 814 are fixed clear and 1,201 are nonconstant. Removing duplicate questions within each ending leaves 914, a median of 14 per ending. There are 792 positions where one legal input pair changes only that bit. Being individually changeable is not joint independence.
* Counting separately for each public ending, 11,254 different words are reachable, a median of 50. For `T` (ID 32), 29 bits are individually changeable but only 1,957 words occur. The same word on two different endings counts twice. A completely clear word exists for 46 endings.
* The digital receiver needs only a single acquisition. On the exact grid its 5-bit spectrum identifies occupied bins under the R169 projection bound. OR at most four precomputed 31-bit columns. At full width the adaptive control instead reads selected 8-bit coefficients for IDs 8, 10 and 12; the other 62 use the FFT. Each uses only the public ending to choose before sampling.

[Reachable words](../data/results/coupled_cassette/spatial_20261215/domain.csv) | [Prefix widths](../data/results/coupled_cassette/spatial_20261215/prefixes.csv) | [One-bit witnesses](../data/results/coupled_cassette/spatial_20261215/pivots.csv)

## R177 | One force, not many launches

Select one tile for the public ending. Every resonator on it is spring-coupled to the **same** massless hub. Give the hub a single total force proportional to the incoming voltage. With $N$ leaves the force on each is $1/N$ of the total plus the coupling term from the mean displacement. Driving each plate at unit force would silently increase the source budget. No feedback from readout, no individual timing per location and no resets between adjacent uses. The solver assumes nominal 100 um rounded square drawings, one fundamental per leaf, Q300 and the R121 spring. It does not establish source compliance, support loss, pickup loading or a realizable gain.

Equal leaves start in the same state and remain equal. In the symmetric coordinates their multiplicities $n_i$ give a normalized hub vector $h_i=\sqrt{n_i/N}$ and coupling proportional to $I-hh^T$. The solver retains one driven modal state per tile and projects that state onto multiple locations. Arbitrary independent fabrication errors break this symmetry. Common shifts do not. Direct integration of all eight leaves of a separate test network agreed with the reduced response to within $2.2\times10^{-10}$. [Hub protocol](CASSETTE_SPATIAL_HUB_PROTOCOL.md) | [Unreduced check](../data/results/coupled_cassette/spatial_20261215/integration.csv)

Each pickup measures twice the mean product of the common drive and a local mean velocity during [3,4] ms. Use the previous in-phase bound including turn-on, real-signal cross terms and older releases. Charge +/-0.02 independent final meter error and round the midpoint cutoff to 1/2048. For a mean over $m$ leaves, an ideal gain $N m$ before read error restores the sum of the unit-force responses. It does **not** restore information already buried in noise. The noisy-tap column adds 0.02 scaled RMS error at each multiplier input at that gain.

| Layout | Native | Fixed 65x | Restored | Restored, noisy taps |
| --- | ---: | ---: | ---: | ---: |
| One patch per distinct question | 1 | 3 | 9 | 1 |
| Up to four groups per question | 1 | 5 | 65 | 2 |
| Group equal columns | 1 | 6 | 50 | 3 |
| Universal 65-site hub | 0 | 65 | 65 | 65 |

Counts are complete endings out of 65. The primary four-group layout partitions each predicate's resonators by original ID modulo four. Coalesce equal groups within a tile. A local positive reading asserts its output wires; combine contributions by OR. Repeated frequencies in different patches cost distinct loaded leaves. It takes 13,802 leaves across 65 tiles and 2,173 pickups, with up to 79 active on one tile. Median restored gain is 1,520x. The universal hub instead senses individual frequencies and looks up columns electronically: a useful control, **not** spatial evaluation of all the masks.

**A concrete ambiguity, not just a failed bound.** With `T` as the ending, ID 25 alone and IDs 5 and 25 together require words 2146435198 and 2146435199. Only the first bit differs. At the former 65x gain, all 79 readings can be identical: moving each side to its midpoint requires at most 0.002564 per pickup, well within 0.02. No decoder of those readings can guarantee the word under that error model. The restored-gain path separates the same inputs. [Observations and offsets](../data/results/coupled_cassette/spatial_20261215/collision.csv) | [All patch cutoffs](../data/results/coupled_cassette/spatial_20261215/pickups.csv) | [Coverage](../data/results/coupled_cassette/spatial_20261215/coverage.csv)

## R178-R179 | Split only uncertain pickups

Group predecessor IDs with identical nonzero columns. This needs only one leaf per contributing ID. At gain 65x, preserve each certified group and split only failed groups into individual site pickups with the same output wires. No change to force or plate count. All 65 endings now passed, but only **264 of 2,976** pickups pooled multiple tones. Requiring the additional tap errors during compilation kept just **5 of 3,305**. The simpler 65-site universal device also passes the extra-error bound. More robust recognition here nearly reduces to decoding individual input frequencies.

The matched electrical bank switches 65 series RLC branches using the ending, sums currents for identical columns, and can subdivide its own uncertified groups. Each branch has its own earlier excitation history and coasts while disconnected. All 65 endings passed nominally with 1,968 active group settings across endings. This is not 1,968 installed electrical resonators. [Split protocol](CASSETTE_SPATIAL_SPLIT_PROTOCOL.md) | [Groups](../data/results/coupled_cassette/spatial_20261215/divided.csv) | [Loaded elements and live meters](../data/results/coupled_cassette/spatial_20261215/hardware.csv)

**Replay:** one pre-existing real electrical burst of 1-4 distinct 72-136 kHz integer-grid tones, amplitude 0.441-0.561 each. Same exact grid, band isolation and known frame timing as R164. Use 4 ms on every 4.568 ms. Both the nominal and stressed schedules consist of 16,640 balanced cases, 11,254 representative reachable words and 1,584 sides of the pivot tests. The latter two sections are diagnostics, not used to price the workload. The plant solver uses exact in-band interpolation from unlabeled voltage samples, not a physical ADC or a list of winning tones. Keep each tile's motion through inactive slots. Check both signs of final read error, every local margin and every final bit.

Seven implementations returned **58,956 correct on-grid words each**: FFT, adaptive electrical, four-group plates, two split variants, individual sites and electrical resonators. This does not generalize to arbitrary analog inputs. At +600 Hz common offset the FFT made 8,143 word errors on the 16,640 balanced probes. No off-grid claim for the interpolated modal solver. [Replay protocol](CASSETTE_SPATIAL_REPLAY_PROTOCOL.md) | [Schedules, errors and margins](../data/results/coupled_cassette/spatial_20261215/replay.csv)

## R180 | What actually scales?

Primary resource: supply nJ per correct on-time word. Same 16,640 balanced arrivals for every width. One 1,000 nJ startup, 1 uW idle and 1 pW per retained bit for the entire schedule, 1 nJ per controller command, 1 pJ per local event. One shared 1 uW drive per active resonant tile, not per plate, one reference tap and 1 uW per meter during the last 1 ms. Grant parallel configuration and ideal amplification within those prices. Sampled electronics pay for a single 140-sample acquisition, workspace, enabled frequencies, conversion and output routing. Neither side pays to generate the assumed common voltage. No manufacturing costs or measured power data.

| Requested positions | Four-group plates, nJ/word | Best sampled, nJ/word |
| ---: | ---: | ---: |
| 1 | 22.91 | 15.89 |
| 2 | 26.75 | 15.96 |
| 4 | 32.93 | 16.09 |
| 8 | 41.37 | 16.35 |
| 16 | 50.39 | 17.53 |
| 31 | 55.61 | 17.96 |

The plate drive is amortized. The readers are not. Going from 1 to 31 bits costs an additional 32.69 nJ on the same full tile, versus 2.06 nJ for the best sampled options. At full width electrical resonators cost 52.76, fixed-gain split 69.01, strict split 74.57 and individual sites 73.62 nJ/word. Even waiving the incremental mechanical drive leaves 51.61 nJ on the primary layout. No plate route beat the best qualified direct control at any of the four sampled ADC prices (1, 10, 100, 1,000 pJ) with drive paid or waived symmetrically. At the highest ADC price the summed-current alternative matters. A pre-existing digital occupancy word would cost 10.56 nJ on a different boundary.

**A floor for fixed binary readouts.** For a known ending with $B$ possible words, $k$ binary observations can distinguish at most $2^k$ outcomes. Thus at least $\lceil\log_2 B\rceil$ readings are needed if the number of binary readings is fixed before the input is known and they are the sole source of input information. The per-ending minima sum to 392, or 6.03 per balanced burst. Keeping only the common frame charges, startup, baseline idle and those ideal 1 nJ meters gives **18.706 nJ/word**, already above 17.957 nJ for the sampled implementation. This is conditional on the meter price and common charges, not a universal law. It does not constrain multilevel outputs, adaptive average depth or a request for fewer decisions. [Ledger protocol](CASSETTE_SPATIAL_LEDGER_PROTOCOL.md) | [110 bills](../data/results/coupled_cassette/spatial_20261215/costs.csv) | [Matched comparisons and meter budget](../data/results/coupled_cassette/spatial_20261215/matched.csv)

## R181 | Tolerance witnesses

Hold the four-group layout's nominal gains and thresholds fixed. Test all 4,160 legal singleton inputs from rest at both amplitude endpoints with zero and +/-0.02 meter offsets. Count an input once if any setting gives an incorrect **final word**, not every disturbed component. The bounds still cover all allowed chords where certified.

| Common change | Endings certified | Endings with a wrong singleton | Wrong inputs | Wrong even at zero offset |
| --- | ---: | ---: | ---: | ---: |
| Nominal | 65 | 0 | 0 | 0 |
| +1 um side | 2 | 61 | 273 | 9 |
| -1 um side | 2 | 63 | 1,002 | 213 |
| +0.1% mass | 65 | 0 | 0 | 0 |

For example, under -1 um, ending 0 and predecessor 41 at amplitude 0.441 gave word 0 instead of 6 without meter offset. A lost bound is not a witnessed error; neither is a production yield estimate. [Stress protocol](CASSETTE_SPATIAL_STRESS_PROTOCOL.md) | [By pickup](../data/results/coupled_cassette/spatial_20261215/shifted.csv) | [Full-word witnesses](../data/results/coupled_cassette/spatial_20261215/stress_words.csv) | [Totals](../data/results/coupled_cassette/spatial_20261215/stress_summary.csv)

## R182 | Three decisions you can switch independently

Select the `?` tile (ending 12) after the screen. It has the most direct predicates of the three endings that also passed at a fixed 65x gain. Use its original nine leaves, five locations, and restored 9x or 27x gains. No inter-pickup OR is needed for these decisions. The 31 positions reduce to five distinct nonempty predicates and three fixed-clear positions (2, 3, 31).

| Pickup | Tuned frequencies, kHz | Vetoes for final run lengths |
| --- | --- | --- |
| P1 | 101 | 1 |
| P2 | 91 | 4 through 13 |
| P3 | 85, 91, 101 | 14 through 28 |
| P4 | 72, 85, 91 | 29 |
| P5 | 72 | 30 |

There are 11 possible five-pickup patterns. Three locations can realize all eight combinations holding the other two fixed; four would require at least 16 patterns. Replay one representative of each pattern. Then, as an illustrative follow-up, keep 85 kHz (predecessor `A`) and independently add 101 (`Q`), 91 (`G`) and 72 (newline). P3 and P4 stay high. P1, P2 and P5 follow the three added components exactly on both schedules. Minimum observed margin after final read allowance on those anchored trials: 0.06446. This is independent **control**, not a statistical claim. In particular it is not five independent computations, nor a claim that physical recognition of three tones is cheaper than direct detection. [Example protocol](CASSETTE_SPATIAL_FACE_PROTOCOL.md) | [All five readings and thresholds](../data/results/coupled_cassette/spatial_20261215/example.csv)

**Keep the spatial result.** One shared force can support multiple model-specific decisions in this reduced network. The next economic question is whether a smaller number of reliable multilevel readings can distinguish the useful words, after charging for precision and comparing with the same sampled source. More binary pickups at these prices will not resolve the deficit.

## Reproduction

[Shared plant](../simulations/cassette_spatial.py) | [Logic and layout](../analysis/cassette_spatial.py) | [Replay](../analysis/cassette_spatial_replay.py) | [Prices](../analysis/cassette_spatial_cost.py) | [Runner](../analysis/cassette_spatial_study.py) | [Tests](../tests/test_cassette_spatial.py)

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
.venv/bin/python -m analysis.cassette_spatial_study --output "$out/spatial"
.venv/bin/python -m pytest -q tests/test_*cassette*.py tests/test_vector_lookup_baseline.py tests/test_chladni_plates.py
```

Seed 20261217. The runner verifies the R175 chain and refuses existing folders. Two final archives were byte-identical, including the figure and inventory. Independent enumeration and cost reconstruction verified the logical counts and bills. 652 offline tests passed. No new measurements, training, model enlargement or apparatus.