# R313-R327 | Can the decision to record come after the event?

2026-12-16. Offline simulation following [R302-R312](CASSETTE_SYNCHRONY_RESULTS_20261216.md), parent `d8c0373`. Nothing here is an acquisition, a measured material response or a proposed rating for the [November apparatus](CLOSEOUT_202611.md).

**The useful quantity is the time available per unit length.** A short, unbuffered, single-pass fast path can deliver the beginning of an event before a receiver knows it matters. A slow path can still contain that beginning when a later cue arrives. A fast signal can carry the decision to listen while the slow signal carries the evidence. In a traveling field, asking for two earlier times can become a choice of two places.

This is the established principle of analog delay lines and tapped filters, not an assertion of a new kind of causality. A faster medium can do the job with length, storage, recirculation or engineered delay. The restriction is **same length, no additional state, same late start**. An age $a$ occupies distance $x=va$ on an ideal nondispersive path. It is not a bit permanently written at $x$. The information passes and can be lost. Delay is also not the interval between accepted inputs: several successive slots can be in flight at once.

The main negative result is as important as the constructive example. **The prior 42 x 90 mm plate did not supply this moving record at the required accuracy.** A hypothetical low-dispersion guide with two observation sites did. No such guide has been demonstrated here. A 17-word electronic ring met the same task with less latency and less stored decoder state.

![At the cue, two earlier pieces of a moving waveform are upstream of two waiting taps. The lower plots compare echo timing and the independent challenge.](../data/results/coupled_cassette/flight_20261216/flight.png)

The top panel maps the first challenge history onto the **ideal** traveling path at the cue. Color identifies the requested slots, gray the other unknown slots. In the middle, the bars are unfiltered arrival intervals; the receiver and its filter start in the gap before arrival. Black marks are the actual retained sample times, including readings needed to separate filter tails. The lower-left panel is the recent group only, not the two-age challenge.

## The job and what passed

The [chosen resource](CASSETTE_FLIGHT_PROTOCOL.md) was continuously captured pre-cue samples, not fastest propagation. A train of native force lobes has a known slot grid and profile, with independent unknown signed amplitudes from -1 to 1. A separate cue marks the end of the latest four slots. Recover the four amplitudes and four earlier ones within 0.05 absolute error **each**. The cue does not give the values. Unknown inputs precede the target and can continue afterward. No re-excitation. The acquisition deadline is 1 ms from the start of the latest four, not 1 ms from the earliest event. Decoding time is extra and unmeasured.

- Slots are 83.333 us, four 48 kHz bins. Relative to the cue, the recent group spans -333.333 to 0 us; the earlier spans -1416.667 to -1083.333 us. There are 76 independent amplitudes (8 wanted and 68 nuisance). The lobe is a signed coefficient times a smooth sin-squared pulse, not arbitrary audio or arbitrary unknown contact times.
- In the final [two-tap comparison](CASSETTE_FLIGHT_TAPS_PROTOCOL.md) the 216 mm guide is **assumed** nearly nondispersive at 138.24 m/s. Nominal travel to the taps at 72 and 216 mm takes 520.833 and 1562.5 us. At the cue the two groups occupy 0-46.08 mm and 149.76-195.84 mm. Both have ended at the source; neither has yet reached its chosen pickup. The first requested arrivals are 187.5 and 145.833 us **after** the cue. This is how a later decision can recover earlier evidence.
- The 12 kHz fourth-order receiver filters start at zero 41.667 us after the cue. No earlier filter or digitizer state. There are 29 available midpoint readings per channel through cue +645.833 us. Eight per channel were selected by pivoted QR on the nominal response matrix, not chosen from actual inputs. A dense fixed linear map produces the eight outputs. The field provides the delays; electronic processing separates the measurements.
- [128 fresh paired stress draws](CASSETTE_FLIGHT_CHALLENGE_PROTOCOL.md) varied transit (+/-100 ppm), wake (+/-0.25 us), splitting into two rays (0-1 us half-width per 72 mm), return strength, channel gains, shared and per-lobe pulse asymmetry, and per-read jitter (+/-50 ns). The stray case added a weak delayed path at each tap, up to 1% amplitude. These are hypothetical bounded disturbances, not a fitted fabrication distribution.

Each row in the table uses the same 128 settings and one independent signed history per setting. `Guaranteed` counts settings where the fixed reader's upper bound meets 0.05 for **every** permitted signed amplitude vector and bounded read error at that setting, without clipping or exceeding the acquisition deadline. `Example pass` is the much weaker observed count on one random history per setting. `Proven fail` counts an actual adversarial or realized error for that fixed reader; any remainder is unresolved, not an automatic failure. `Worst bound` is an error upper bound, not a measured error. No clipping in the challenge.

| Design | Values used | Guaranteed | Example pass | Proven fail | Worst bound |
|---|---:|---:|---:|---:|---:|
| Short echo | 29 | 11 | 90 | 112 | 0.243911 |
| Short echo, timing sensitivity penalty | 29 | 0 | 118 | 126 | 0.162374 |
| Short echo, combined penalty | 29 | 0 | 118 | 126 | 0.164680 |
| Tap sum | 29 | 128 | 128 | 0 | 0.045405 |
| Tap sum with stray paths | 29 | 120 | 128 | 8 | 0.062979 |
| Peak reads with stray paths | 8 | 0 | 74 | 128 | 0.097439 |
| Selected reads with stray paths | 16 | 128 | 128 | 0 | 0.028585 |
| Full pair with stray paths | 58 | 128 | 128 | 0 | 0.028585 |
| Synchronized digital ring | 8 | 128 | 128 | 0 | 0.015034 |

For the ring, eight stored words are **used**, not eight late conversions. It has been capturing continuously. The nominal 16- and 58-read linear solutions each used 12 numerically nonzero input columns at threshold 1e-10; the table charges the original schedules, not a new claim for a pruned reader. One sample at each filtered peak failed even for the perfect guide: a sample can contain the neighboring slot's tail. [All 12 designs](../data/results/coupled_cassette/flight_20261216/services.csv) and [individual trials](../data/results/coupled_cassette/flight_20261216/challenge.csv).

## Where slowness mattered

**R313-R315.** A bending wave on the original thin plate is not a sound pulse in bulk glass. With $\omega=\beta k^2$, $\beta=\sqrt{D/(\rho h)}$, group speed is $2\sqrt{\beta\omega}$, twice phase speed. The model gives 112.41 m/s at 3 kHz. A 72 mm packet scale is 640.52 us there, but 320.26 us at 12 kHz. Across the same 72 mm an ordinary $2\times10^8$ m/s electrical signal takes 0.36 ns. Matching the 3 kHz transit by straight propagation alone would take about 128 km of such line. This is **not** the practical electronic baseline. Dispersion means no claim about a sharp first arrival or a delayed copy of a broadband signal. [Scales](../data/results/coupled_cassette/flight_20261216/scales.csv).

The initial [four-input trial](CASSETTE_FLIGHT_WAKE_PROTOCOL.md) from rest passed with even a nearby 6 mm plate receiver. Ringing alone could explain that. The [open-medium control](CASSETTE_FLIGHT_OPEN_PROTOCOL.md) removed the reflecting boundaries and used the infinite-plate point Green function with Q=300. At the mathematical source point it preserves area, not order: after force ends the four columns are equal. At a distance, the dispersive waveform can retain order. Open point and finite averaged contacts are not a controlled amplitude comparison.

**R316-R317.** Change the open-medium group speed at fixed 72 mm by changing $\beta$; hold timing, forcing, Q and receiver fixed. These isolated four-lobe rows use 30 reads, no quantization and 1e-4 independent bounded error **after** common gain normalization to unit peak over all inputs. `Lower` is a demonstrated ambiguity, `Upper` a sufficient bound using the linear pseudoinverse. At 4x, even a perfect nonlinear decoder cannot guarantee 0.05 on those measurements. Slower is not monotonically better.

| Group speed factor | Lower | Upper |
|---:|---:|---:|
| 0.5 | 0.004319 | 0.005832 |
| 1 | 0.000830 | 0.001220 |
| 2 | 0.000769 | 0.001034 |
| 4 | 0.182127 | 0.253614 |

In the separate **pure delay** model, the whole unfiltered event lies inside the listening window when $375\,\mu s\le L/v\le666.667\,\mu s$. At 72 mm this is 108-192 m/s. Faster can lose the start, slower can miss the deadline. A partially visible lobe can still suffice when its shape is known. One short fast wire gave a zero record. A long wire with the required delay gave the same response as the ideal slow line. Two modeled passive electrical resonances at 1.5 and 4.5 kHz could also hold the four amplitudes from rest; one mode could not. Slow propagation is one implementation of temporary state, not the only one. [Limits and explicit witnesses](../data/results/coupled_cassette/flight_20261216/limits.csv).

## Forgetting is part of the function

**R318-R319.** With no subsequent inputs, add arbitrary preceding lobes and keep the same cold 30-reading observer. The fixed gain for each path now allows all 64 older lobes with 5% headroom. From here onward use 12-bit signed conversion over [-1,1), independent analog error up to 1e-4 of positive full scale, and optimized worst-case linear readers. This is stricter than the from-rest test. The numbers below are maximum coefficient errors bounded from above for the four newest amplitudes; corresponding verified lower bounds are within 1e-6.

| Path | None earlier | 4 earlier | 16 earlier | 64 earlier |
|---|---:|---:|---:|---:|
| Finite plate, 72 mm displacement | 0.14650 | 0.18439 | 1.00000 | 1.00000 |
| Finite plate, 72 mm velocity | 0.01878 | 0.02687 | 0.33516 | 1.00000 |
| Open plate, 72 mm displacement | 0.13785 | 0.17828 | 0.61501 | 0.63583 |
| Open plate, 72 mm velocity | 0.00720 | 0.00882 | 0.03070 | 0.05250 |
| Two electrical modes, Q=10 | 0.00675 | 0.94982 | 1.00000 | 1.00000 |
| Matched single-pass delay | 0.00039 | 0.00039 | 0.00039 | 0.00039 |
| Direct four-word ring | 0.00036 | 0.00036 | 0.00036 | 0.00036 |

Earlier vibration occupies converter range and can imitate a newer event. Matching the gain to the shorter known history helps a from-rest input but does not cure the mix with many older inputs. A velocity-sensitive receiver removes part of the long displacement tail **before** the cold filter; it is not a derivative of an earlier stored displacement trace. The open velocity result narrowly fails with 64 predecessors. A matched traveling path lets unwanted old information leave. [Displacement](../data/results/coupled_cassette/flight_20261216/history.csv), [velocity](../data/results/coupled_cassette/flight_20261216/velocity.csv) and [optimistic gain control](../data/results/coupled_cassette/flight_20261216/ranged.csv).

**R326.** Give the original bounded plate the advantage of no continuing inputs, then ask for both ages. Even three displacement plus three velocity streams, 174 late readings, gave a verified ambiguity of 0.694 at 336 modes and 0.694 at 756 modes. Both matrices had rank 68 for 68 inputs. Full rank did not mean usable precision. This rules out the tested geometry and scales, not every plate. [Bounded controls](../data/results/coupled_cassette/flight_20261216/bounded.csv).

## When an echo helps

**R320-R323.** In the short idealized line, the direct arrival takes $\tau$ and the first echo $3\tau$. The lag is $2\tau$. With four ticks per lobe, a 24-tick one-way transit puts the return exactly 12 slots behind the direct wave. A different unknown from 12 slots ago can impersonate part of a current one. At 25 ticks the return is 12.5 slots behind. The two sets of pulse centers interleave. The next return is again on a slot, 25 places behind, but its relative amplitude is $r^2$ instead of $r$.

For a 20% round-trip amplitude, the all-return error bound on the recent four fell from 0.250448 at 24 ticks to 0.042293 at 25. Asking for both ages at 25 ticks gave 0.045103. At 24 and 26 ticks the older group could be completely ambiguous. The same echo that corrupts a current reading can serve as a second address when it lands at a different phase. No multiplication or nonlinear collision is assumed. It is superposition plus an electronic linear readout.

| Round-trip amplitude | Recent four | Earlier four |
|---:|---:|---:|
| 0 | 0.000418 | 1.000000 |
| 0.01 | 0.000731 | 0.063875 |
| 0.05 | 0.003146 | 0.015439 |
| 0.10 | 0.010754 | 0.016708 |
| 0.20 | 0.042293 | 0.045103 |
| 0.25 | 0.067126 | 0.069314 |
| 0.40 | 0.186432 | 0.187702 |

Too little reflection loses the earlier group to noise. Too much brings still older inputs back. The apparently useful 20% nominal setting had a failing signed example with just 50 ns of transit change. A nominal 10% design and two uncertainty-penalized alternatives were frozen for the fresh combined stress above. Only 11 of 128 setups cleared the original 10% nominal reader's bound; 112 had concrete failures and five were unresolved. The short echo is a **fragile explanatory result**, not the recommended implementation. See [recent-only sweep](../data/results/coupled_cassette/flight_20261216/echo.csv), [two ages](../data/results/coupled_cassette/flight_20261216/two.csv), [one-change tests](../data/results/coupled_cassette/flight_20261216/tolerance.csv) and [fixed alternatives](../data/results/coupled_cassette/flight_20261216/fixed.csv).

## Confidence and limits

For normalized sample matrix $H$, target selector $P$, fixed reader $W$, and $e=10^{-4}+1/4096$, a sufficient componentwise bound is

$$E_j=\|(WH-P)_{j,:}\|_1+e\|W_{j,:}\|_1.$$

Check overload separately. Independently solve for the largest target coefficient on $\|x\|_\infty\le1$, $\|Hx\|_\infty\le e$. Opposite signed histories $x,-x$ can give the identical all-zero ADC record after admissible analog error and rounding. They put a lower bound on **any** reconstruction using that record. The solver's dual multipliers provide linear weights whose sufficient errors are checked separately. Only use that lower-bound claim with the actual forward matrix, not the R323 design surrogate. A fixed reader's large upper bound under drift alone is not a proof of failure. [Formal limit](CASSETTE_FLIGHT_LIMIT_PROTOCOL.md) and [history and rounding protocol](CASSETTE_FLIGHT_HISTORY_PROTOCOL.md).

## What to build on

At 100 isolated cues per second, the selected two-tap schedule asks for **1600 late conversions/s** versus **12000 continuous conversions/s** for an efficient synchronized ring. If both filters require all 29 bins digitized, the total is 5800/s. The sparse arithmetic crossover is 750 cues/s, not a measured power or throughput crossover. The line occupies 216 mm, needs two simultaneous pickups and two cold filters, 24 bytes of packed event data, a 1048-byte illustrative deployed array layout and 128 dense products. The ideal digital alternative needs 17 retained 12-bit words (26 bytes packed), a known grid and eight direct rescalings. It can answer at the cue rather than waiting another 646 us. A switched analog ring can likewise defer digitization while continuously updating analog holds. [Bills](../data/results/coupled_cassette/flight_20261216/budget.csv) and [rates](../data/results/coupled_cassette/flight_20261216/rates.csv).

**No pre-cue electronic recording does not mean no physical state.** The source must already be coupled; the trigger, reference grid, transmission loss, readout loading, gain, termination, transducer bandwidth, calibration, settling, reset and actual noise all have costs. Neither storage for arbitrary waveforms nor an energy, fabrication, latency or LLM advantage follows. A piezoelectric quartz crystal in an oscillator has a sustaining circuit. The prior simulated silica plate is not a self-running clock. The proposed service uses a time-of-flight scale and an externally supplied cue.

**Next question:** can an actual dispersive, lossy path preserve the ordering that the ideal guide assumes? First test causal, frequency-dependent propagation and loading between the two pickups, including the distortion from the first tap. Hold the pulse grid and cue fixed, compare the analog and digital 17-slot alternatives, and test a source with natural timing variation. The 3-12 kHz packet times of the unmodified plate differ by about 320 us over just 72 mm; the challenge's small two-ray spread is not a substitute for that physics. A system that cannot keep the ages separable should be rejected before discussing a hardware win.

[Runner](../analysis/cassette_flight_study.py) | [Numerical inventory](../data/results/coupled_cassette/flight_20261216/inventory.json) | [Lab diary and reproduction](lab_diary_20261216_flight.md).