# From a quiet receiver to an eight-symbol detector | 2026-12-13

**Decision: keep a calibrated analog correlation detector as a candidate; hold fabrication.** A useful question for one clock tick is not "what were all the signs?" but "did this ordered pattern occur?" In the model the eight launches can be weighted so the old plate's fading response adds coherently for one pattern or its global inversion. A known reference word through the same path tracks changes that a transmitter tap or a receiver-only gain pilot cannot see. An ideal electronic accumulator still did at least as well. No new glass computation, energy benefit, persistent storage or cartridge performance has been measured.

![Pair selection, history tail, receiver calibration and randomized false-alarm trials](../data/results/coupled_cassette/history_20261213/history.png)

A and B are a two-port **pair comparison** at 90.65 kHz. C and D are a separate **all-symbol detector** at 73.73 kHz, one transmitter, one receiver. D sorts the two sets separately. The 32 rows replay the same random word stream, not 32 independent measurements.

## Why this experiment

- [April's decoder ring](lab_diary_20260408.md#L166) suggested a matched filter. Use the measured impulse response to weight a sequence so that one output carries its correlation with a chosen code. The old recall headline is not evidence for this.
- [October's unexpected null](lab_diary_20261029.md#L213) suggested zero forcing: make the *contribution at the read time* of an unwanted packet small without necessarily stopping motion. The [October 27 mount changes](lab_diary_20261027.md#L53) suggested a calibration stress, not a universal drift law.
- [The racetrack and lava lamp](lab_diary_20261211_coupled_cassette.md#L9) give the wire a job: set the frame clock and supply reference information. The acoustics supply the evolving sum. A known pilot that traverses the entire system is different from observing the clock. The revolving door here is **timing and phase weighting**, not a claim of a working mechanical switch.
- [The deadline study](CASSETTE_DEADLINE_RESULTS_20261213.md) showed how two signs could interfere. The next question was whether a longer sequence can be addressed or recognized. The [November closeout](CLOSEOUT_202611.md) remains the evidence boundary: the observed plate is a linear damped filter. This is a front-end sensing study, not the [vector-search feasibility contract](WAVE_LOOKUP_DECISION_20261122.md).

## R15: measured inputs, not measured decisions

The offline replay verified historical hashes and reproduced the October 29 null ratios at both frequencies. The following are **measured or re-derived from actual long-drive stops**, not from a stream of eight symbols. S2 is TX2-only; N is simultaneous excitation at the archived null settings.

| Carrier | S2/N kept, cycles 0-4 | S2/N kept, cycles 5-9 | N/S2 driven amplitude | N/S2 free envelope RMS | Quiet RMS |
| --- | ---: | ---: | ---: | ---: | ---: |
| 58,523 Hz | 2/3 | 5/5 | 0.00657 | 0.4730 | 0.710 mV |
| 90,647 Hz | 4/4 | 5/5 | 0.000487 | 0.2491 | 0.807 mV |

The first carrier failed the predeclared three-per-condition minimum. No moving the split. At the second, infer TX1 as N minus S2 under superposition. The recorded TX1-alone stops had uncertain timing; they were not assigned the TX2 trigger. The pre-stop TX2 phase aligns the two paths. Quiet RMS uses ten contemporaneous captures and the original 400 us Hann envelope. The two halves are one run on one mount, not a new session.

**Everything below is synthetic input applied to measurement-derived response estimates.** A 200 us rectangular carrier burst is inferred by differencing long-drive releases at ages $t$ and $t+200$ us in a common rotating frame. This assumes linearity, steady-state prehistory, unchanged impedance and continuous phase. A 150 ms drive stopped once is not a measured short coherent burst. Trigger errors, harmonics, differencing noise and duty-dependent coupling can change the inferred taps. No extrapolation enters the primary 300-2,500 us analysis window.

## R16-R18: one selected relationship

At a known frame boundary the controller selects a question in advance: does the newest unknown sign equal the sign $k$ symbols earlier? Each input changes the phase by 0 or 180 degrees **after** the wire reference and before the fixed split. The controller must not know the answers. If it already has digital symbols, compare them directly. One decision per frame, **not** arbitrary recall after the frame. Launch weights depend on the calibration, desired lag and slot number only, never the incoming word.

For a complex response row $h_j$ at the read tick, choose a bounded complex launch vector $w_j$. Phase-conjugate and equalize the endpoints to the weaker response. For the intervening symbols, choose $w_j$ proportional to $(-h_{j,2},h_{j,1})$, so $h_jw_j=0$ in training. This is a communications equalizer applied to an acoustic path. On the second half at 250 us spacing, the first and last contributions were 41.7 and 41.4 mV; the middle six were 0.51-2.37 mV, suppressed 28-43 dB relative to each slot's attainable magnitude. That is a modeled pickup projection, not erased energy.

Worst balanced accuracy across three streams of 4,096 frames each, 2,048 same and 2,048 opposite. Independent +/-10% amplitude variation, 0.5 us RMS phase timing error and measured-scale synthetic complex noise. The best plain column conservatively reports the highest per-arm worst score among TX1, TX2 and equal sum, not a deployable test-time selector.

| Spacing | Symbols | Best plain | Shaped | Middle silent | Exact swapped order | Whole relative word, shaped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 250 us | 2 | 99.85% | 89.84% | 89.84% | n/a | 89.84% |
| 250 us | 3 | 62.48% | 85.03% | 87.28% | 85.57% | 42.14% |
| 250 us | 4 | 58.45% | 90.80% | 97.17% | 89.94% | 22.44% |
| 250 us | 5 | 65.87% | 98.32% | 98.44% | 98.18% | 12.04% |
| 250 us | 8 | 52.61% | 99.95% | 99.98% | 99.98% | 1.49% |
| 400 us | 2 | 98.00% | 87.96% | 87.96% | n/a | 87.96% |
| 400 us | 3 | 59.94% | 93.14% | 97.12% | 93.29% | 46.46% |
| 400 us | 4 | 70.65% | 93.21% | 93.14% | 92.38% | 22.83% |
| 400 us | 5 | 57.15% | 99.98% | 99.98% | 99.99% | 13.99% |

Check [class counts](../data/results/coupled_cassette/history_20261213/trials.csv) for full precision. For eight symbols, deleting the old endpoint gave 50%; incoherent power gave 49.2-51.1%. Opposite oldest symbols were swapped with suffix, global polarity, prior history, input gains and receiver noise held fixed between the permutations. A count-only detector cannot distinguish the two. A common fixed TX mix nulling just one age gave 55.49% on the endpoint question. A ninth symbol needed 2,550 us at 250 us spacing, outside the scorer grid. Seven- and eight-slot lags at 400 us were also outside. No long-lag result was imputed.

**The apparent gain with length is partly a window artifact.** Shorter frames include supported portions of the previous frame. At eight symbols no previous-frame tap is in the record. Terms beyond support were omitted, not proven absent. In the isolated eight-symbol truth table, 99.13% of intensity variance was in the selected endpoint product. The other six signs were intentionally rejected, not recovered. The best exact eight-symbol result among all tested one-reading arms was only 5.83% in the variable-input test. The shaped comparator also cost 7.15 squared-command units versus 1.15 when blanking the middle. No accuracy advantage over skipping or separately reading the endpoints was established.

### Why a single intensity is limited

For signs $s_j$ and fixed weighted responses $a_j$, the analog result before threshold is

$$
I=\left|\sum_j a_js_j\right|^2=\sum_j |a_j|^2+2\sum_{i<j}\operatorname{Re}(a_i a_j^*)s_i s_j.
$$

The complete Walsh tables agreed: global inversion changed nothing, and the largest nonconstant, non-pair coefficient was below $4\times10^{-12}$ in the simulated squared-mV units. This is the square-law **detector**, not a nonlinear material. A threshold can implement a different binary function, but it does not create independent storage. The ideal observer given the actual signs is exact. The matched linear convolution agreed with explicit field summation to within $5\times10^{-13}$ mV. A two-isolated-reading comparator is an optimistic extra-access control, not a simultaneous channel demonstrated on the bench.

## Post-hoc: the missing tail

Fit a complex exponential per drive to the first 0.3-1.5 ms of calibration. Against the held 1.5-2.5 ms segments, relative complex errors were **30.5% and 10.7%**. These are poor grounds for a precise forecast. To expose sensitivity, append a continuous exponential only past the measured window, using the fitted lifetime or 1.5 times it; include 16 previous frames. In the tail-only lag test, threshold bias includes the modeled mean history power. The current-frame taps do not change.

| Extra silence | Eight-symbol endpoint | Middle silent | Exact swapped order |
| --- | ---: | ---: | ---: |
| None | 89.62% | 94.34% | 89.44% |
| 1 ms | 96.58% | 99.68% | 96.56% |
| 2.5 ms | 99.54% | 99.93% | 99.49% |
| 5 ms | 99.83% | 99.95% | 99.85% |

These are minima over both tails, three new streams and error conditions including a +3%/+5 degree TX1 perturbation. Without added silence **none** of the nine coded lag settings passed the 95% screen in this challenge. A long run of stored interactions cannot be claimed from the isolated 99.95% result. A synthetic decaying electrical artifact based loosely on [October dummy pickup](lab_diary_20261027.md#L171) did not pass the lag detector even after separate threshold fitting. The dummy data were driven sweeps, not a matched disconnected burst measurement. Acoustic attribution remains open.

## Post-hoc: use every symbol

The [second contract](CASSETTE_WORD_PROTOCOL.md) asks for a polarity-invariant synchronization flag for `++-+---+` or its inverse. One known frame, eight unknown signs, 250 us spacing, fixed template. This is a matched correlator, not a decoder of eight independent bits. Weight each symbol by the reference sign and compensate its predicted phase and decay so that all eight contributions add at the tick. No input-dependent peak normalization. The **controller** contains the weights; the plate supplies the sum; the detector squares and thresholds it.

The ideal equalized truth table accepted the two intended words and rejected all 254 others. That includes 16 nearest neighbors and 68 other balanced permutations. The null-coded alternative confused eight words: a low reading can have multiple causes. The sign-only reference passed the isolated truth table but failed the stressed streaming requirements. An average accuracy would hide costly false positives when only 1/128 words is a target.

Each synthetic stress run covered 1,360 examples in each of four groups (target, one flip, other balanced permutations, remaining words). Require >=95% sensitivity, <=1% false accepts in each negative group and <=5% for the worst one-flip position. The 90.65 kHz two-TX pattern passed all six variable-input trials at 2.5 ms extra gap, **zero of six** at -8% receiver gain. TX2 alone did as well. A simulated 1% RMS receiver gain reference rescued 18/18 at this gap for both. Focusing the launch to reject the next echo instead passed only 12/18 with that pilot at 1 ms and 0/18 at 2.5 ms. No reliable shortcut to idle time emerged.

### A separate carrier check

Use the two [grounded O5 runs](lab_diary_20261029.md#L430) about 18 minutes apart, earlier for calibration, later for evaluation. These single-TX runs are not the excluded 58.5 kHz dual-drive split. Rank the four previously accepted windows by weakest training chip divided by quiet RMS. Choose **73,727 Hz** (6 calibration, 8 later traces; training and test quiet RMS 2.22 and 1.96 mV). At this carrier, the smallest requested command was 26.5% of the archived 10%-duty fundamental. Approximate steady PIO tick and duty rounding caused at most 0.006 absolute normalized complex weight error. This ignores the [extended first pulse](../tools/pico_nco/main.py#L108), switching recovery, harmonics and command timing. The firmware has not demonstrated this schedule.

Across 18 stresses per arm at a 2.5 ms gap, the selected band passed 12 without and 18 with the simulated RX pilot. The 90.58 kHz band passed 10 without a pilot and the two higher bands zero. A four-readout average passed 1; a four-pattern Hadamard reference ratio passed 0 and had a negative isolated separation margin. These bands were recorded separately. The virtual bank splits the peak command norm, shares symbol and timing errors, assumes independent receiver noise and neglects intermodulation and cross-band pickup. It is not a simultaneous hardware observation or a blanket rejection of frequency multiplexing.

### Individual traces and an end-to-end reference

The final challenge took **each** of the eight later response estimates as a different synthetic filter, not just their average. Use 3 streams, 2 tail assumptions and 3 receiver gains per trace: 144 cases per table cell. Add one known word every 68 unknowns, even for controls; count its residual. Compare a fixed threshold, a separate receiver pilot with 1% RMS gain error, and a threshold scaled by the response to the most recent known word. The latter needs a known input through the whole path, not merely a clock. Separately stress the later profiles with +141 ppm detuning, +8.1% effective lifetime and -7.4% amplitude together. These [diary-scale stresses](lab_diary_20261027.md#L54) were not measured as that joint change. The 73.7 kHz early decay fit's complex holdout error was 17.7%.

| 2.5 ms extra idle | Later profiles | With added drift | Drift: captures passing all 18 |
| --- | ---: | ---: | ---: |
| Clock, no gain correction | 93/144 | 51/144 | 0/8 |
| Receiver-only pilot | 144/144 | 0/144 | 0/8 |
| Known word through the path | 138/144 | 135/144 | 7/8 |
| Ideal electronic accumulator + RX pilot | 144/144 | 144/144 | 8/8 |

All nine word-pilot failures under drift came from one later capture and were **false accepts of one-symbol changes**. Without extra idle, no acoustic reference strategy passed. The electronic control signed and summed the same uncertain analog inputs at matched nominal target amplitude and with the same final noise. It has ideal access to those input phasors; that access is not free. It also passed without a gap. No system cost comparison was performed.

### What a trigger means in traffic

One new uniformly random stream, 34,816 unknown frames, 284 actual matches, 512 known pilots. Both the glass model and electronic control used their own response to the same pilot word, with unit receiver gain. Replay this **same stream** for 8 later traces, two tails and two drift conditions. Do not multiply the number of independent words by 32.

- Glass model: 282-284 hits of 284, 0-18 false triggers depending on case. All false alarms were one sign from a target. Worst precision 94.0%. The median count of one false alarm in 176.64 simulated seconds corresponds to about 20/hour if repeated; the worst count corresponds to about 367/hour. These are scale illustrations, not field rates.
- Ideal electronic accumulator: 284/284 with zero false alarms on that sequence. A finite zero count does not establish a zero error rate.
- At 2.5 ms extra silence the frame period is 5 ms: 1.75 ms between first and last launch starts, 0.2 ms last burst, 0.35 ms to the read center, 0.2 ms filter support, then the gap. With pilots, about 197 unknown frames/s. This is not a measured throughput. An intensity estimate from a 400 us lock-in window is not automatically one ADC conversion.

## Decision and next falsifier

Pursue the **one-bit analog template flag** only for a native analog input where the phases are not already available digitally and avoiding per-symbol conversion could pay for the clock, weights, pilot and idle time. Treat it as a candidate near-match screen, not an exact verifier. If verification needs the original sequence, a second read or a buffer must be counted. The simpler candidate is one carrier and one transmitter; no evidence here justifies an eight-slide bank, a switched mechanical link or MEMS.

The decisive missing observation is a real 200 us phase-coded burst response under independent clocked launches, including the first-cycle transient and old-frame tail. Before any new apparatus, require a workload that values this flag and compare the whole cost with an analog signed integrator. A later bench contract should interleave one-flip decoys, true targets, same-count permutations and pilot words, with matched disconnected, dummy and quiet controls. Reject acoustic attribution if the dummy gives equivalent separation; reject the proposed use if the false-alarm cost, guard time or simpler accumulator wins. The present scores are synthetic sensitivity checks, not guarantees.

## Reproduction

The archive requires local, hash-matched raw data. From the repository root use a fresh parent directory for the six output directories below; the scripts create their parents. The final plotting command reads the original saved tables and checks them against this separate replay. The [verification record](../data/results/coupled_cassette/history_20261213/verification.json) binds the current analysis to 18 byte-identical regenerated results. Three original source hashes predate the single-channel shape fix, retention of separate traces or addition of the traffic mode. Original manifests are preserved.

```sh
.venv/bin/python -m analysis.cassette_history_study --output /tmp/cwm-history/history_20261213
.venv/bin/python -m analysis.cassette_history_tail --output /tmp/cwm-history/history_challenge_20261213
.venv/bin/python -m analysis.cassette_word_study --output /tmp/cwm-history/word_20261213
.venv/bin/python -m analysis.cassette_word_challenge --output /tmp/cwm-history/word_challenge_20261213
.venv/bin/python -m analysis.cassette_word_carriers --output /tmp/cwm-history/word_carriers_20261213
.venv/bin/python -m analysis.cassette_word_replay --output /tmp/cwm-history/word_replay_20261213
.venv/bin/python -m analysis.cassette_word_replay --traffic-only --output /tmp/cwm-history/word_replay_20261213
.venv/bin/python -m analysis.cassette_history_report --verify-replay /tmp/cwm-history
.venv/bin/python -m pytest tests/test_cassette_history.py tests/test_cassette_deadline.py tests/test_cassette_exchange.py tests/test_cassette_relational.py tests/test_cassette_preflight.py tests/test_coupled_cassette.py -q
```

Records: [protocol](CASSETTE_HISTORY_PROTOCOL.md), [archive and exclusions](../data/results/coupled_cassette/history_20261213/manifest.json), [history summary](../data/results/coupled_cassette/history_20261213/summary.json), [launch weights](../data/results/coupled_cassette/history_20261213/launches.csv), [electrical stress](../data/results/coupled_cassette/history_20261213/electrical.csv), [tails](../data/results/coupled_cassette/history_challenge_20261213/tails.csv), [word trials](../data/results/coupled_cassette/word_20261213/scores.csv), [pilot challenge](../data/results/coupled_cassette/word_challenge_20261213/summary.json), [carrier comparison](../data/results/coupled_cassette/word_carriers_20261213/summary.csv), [single-trace challenges](../data/results/coupled_cassette/word_replay_20261213/summary.csv), [traffic](../data/results/coupled_cassette/word_replay_20261213/traffic.csv).