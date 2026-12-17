# R347-R365 | Three ages at one pickup

**A single reflecting end can do the same subtraction twice.** In this simulation, two ordinary drives and one pickup gave four signed changes of slope from four late readings. Each result depended on three different input times. On 96 new guides with the stiffer range of supports, a simple fixed balance and one four-reading gain pilot met the error limit on every guide. With eight times the nominal compliance range it was 70/96. One ordinary drive and two pickups followed by a matched electrical difference gave the same results. No arbitrary convolution, multiplication, nonlinearity, learning, or hardware advantage follows.

The guide was not free at either end. A short guide with a second pin admitted another copy of the past. On 48 further stiffer assemblies a 362.52 mm implementation failed the range check on all 48; a 702.36 mm one passed on all 48. A continuously sampled 30-word direct buffer was earlier, smaller in required delay length and more accurate. The reason to consider a traveling wave here is a receiver that **cannot capture the history before the cue**, not faster arithmetic.

![Four paths through one pin, service by support, timing calibration and the cost of a remote pin](../data/results/coupled_cassette/stencil_20261217/stencil.png)

Simulation only, after [R328-R346](CASSETTE_RENDEZVOUS_RESULTS_20261216.md). No operation of the lab apparatus. The hypothetical tensioned filament is not Plate D. [Diary, reproduction, protocol and data map](lab_diary_20261217_stencil.md).

## The job

Let one slot be 83.333 us. With $L=13$ slots (1.08333 ms) the new request is

$$
q_j=\frac{(x_j-x_{j-L})-(x_{j-L}-x_{j-2L})}{4},\qquad j=0,1,2,3.
$$

Oldest to newest, $(0,0.25,0.5)$ gives zero. Change just the last value to 1 and the result is 0.125. A constant offset and a steady linear ramp cancel in the **target**. A signal leaving its trend need not. This is a normalized second difference, not acceleration in physical units. The apparatus approximates that function within a stated error, not exact rejection of every ramp. Many histories have the same result; recovering the twelve originals would be a different service.

All 76 amplitudes are independently in $[-1,1]$: slots 0..3, -64..-1, 4..11. Start mechanically quiet before this record. The cue is at tick 16, receiver wake at 18, deadline at 48 (1 ms), at 48000 ticks/s. Mechanical motion survives wake; analog receiver state does not. Use a fourth-order 12 kHz low-pass, independent additive error at most 0.0001 in normalized converter units, then signed 12-bit nearest-even conversion. At the requested readings and 29 guard positions require full-cube peak including noise below $1-2^{-12}$. This checks sampled headroom, not continuous-time saturation. Direct buffers are a separate pre-cue control. The result is conditional on a known pulse grid, the finite history and the specified errors, not arbitrary running audio or a population success rate.

For normalized response $H$, decoder $W$ and desired rows $P$, the sufficient error bound for row $i$ is

$$
B_i=\|(WH-P)_i\|_1+(10^{-4}+2^{-12})\|W_i\|_1.
$$

All four must be at most 0.05. Use the actual digitized gain pilot, not the hidden physical gain: take the reciprocal of the average decoded response to the sum of the signs of the target rows, expected to be four ones. Bound both reachable gain endpoints; the maximum of a convex function of gain occurs at an endpoint. For general decoders a missed bound is **not** by itself a failing input. [R360](CASSETTE_STENCIL_BIN_PROTOCOL.md) closes that gap for the four-scalar readers below.

## One pin, twice

In a lossless string the ideal pickup is 26 travel ticks from a pin, and both drives lie farther along the same side, at offsets 22 and 74 from that pickup. Every drive sends a direct arrival and a sign-reversed reflection that travels another 52 ticks. Give the two forces opposite half shares. At a common arrival:

| Path | Flight in ticks | Input age in slots | Ideal sign |
|---|---:|---:|---:|
| Near direct | 22 | 0 | + |
| Near reflected | 74 | 13 | - |
| Far direct | 74 | 13 | - |
| Far reflected | 126 | 26 | + |

The two middle terms carry **the same older input**. Their coincidence gives the coefficient -2. Reflection supplies one factor of the lag difference, port spacing and opposite signs supply the other. The double weight comes from path count, not an independently programmable tap. Normalize the sum by four including the half shares. A single isolated pair of paths only supplies the previous two-time job.

The [loaded rail](../simulations/cassette_stencil_rail.py) is a 10 um tensioned silica beam with long-wave speed 138.24 m/s, damping 30/s and bending parameter $\beta=(d/4)\sqrt{E/\rho}$. Each of the three sites has $m/(2Z)=1$ us (47.77 ng nominal) and drag $b/(2Z)=0.02$; $Z=\rho A v$. Direct and odd-image terms include the self-images and mutual returns, with zero bending moment and spring/damper compliance at the end. Point loads act together, via $(I+G D)^{-1}G$ in the normalized mobility. Even an undriven third port matters. Receivers use cold, causal propagation, not independent gains fitted to four copies.

The ordinary loaded winner moved the pickup-to-pin distance down by 0.125 tick to 74.52 mm. Outer ports were at 137.88 and 287.64 mm from that pin. Reflected delays are now 73.75 and 125.75 ticks, deliberately not exact string coincidence. The near drive is $+0.84270404/2$ and far drive $-1/2$, with ordinary sine-squared pulses. Use one coefficient after digitizing at ticks 26.125, 30.125, 34.125, 38.125. A **matched continuation** beyond the last port is assumed here, not a short physical endpoint. [Search](../data/results/coupled_cassette/stencil_20261217/drives.csv) and [assembled programs](../data/results/coupled_cassette/stencil_20261217/rails.csv).

## What survived

R359, [96 new paired assemblies](CASSETTE_STENCIL_VALIDATION_PROTOCOL.md), one known installation record, then independent gain, speed, damping, timing and end changes. Nominal support time $Z/k$ offset uniform 0..0.25 us at level 1 or 0..2 us at level 8 before impedance correction. Each end's compliance and drag change by up to 20% after calibration. Actual material, positions, loads, input timing, skew, jitter and filter cutoff also vary. A pass is a certificate over all allowed **amplitudes** and additive errors for the given realization of the other variables. No unknown drift or test label selects a program. Values below are sufficient counts /96 and largest row bounds. The ring has no support; its single control is shown once.

| Design | Live readings | Stiffer | Worst | Softer | Worst |
|---|---:|---:|---:|---:|---:|
| Two pins, light contacts | 29 | 8 | 0.120158 | 0 | 0.511810 |
| Equal ordinary drives | 4 | 0 | 0.092606 | 0 | 0.103234 |
| Balanced ordinary drives | 4 | 96 | 0.048044 | 70 | 0.064435 |
| Reciprocal electrical balance | 4 | 96 | 0.048044 | 70 | 0.064435 |
| One common shape | 4 | 52 | 0.058752 | 11 | 0.088706 |
| Independently shaped drives | 4 | 96 | 0.040916 | 49 | 0.077129 |
| Equal ordinary bridge, dense decoder | 29 | 96 | 0.047820 | 40 | 0.095916 |
| Two separate ordinary pickups | 58 | 96 | 0.037210 | 53 | 0.101387 |
| Continuous ordinary ring, peak | 12 words read | 96 | 0.004136 | n/a | n/a |

[Service rows](../data/results/coupled_cassette/stencil_20261217/service.csv), [summary](../data/results/coupled_cassette/stencil_20261217/services.csv), [bin witnesses](../data/results/coupled_cassette/stencil_20261217/bins.csv). Without a pilot the stiffer balanced and independent counts were 65 and 85; the 58-read and peak-ring controls still had 96. The peak ring's no-pilot bound was 0.010447. Giving the ordinary ring its own good sampling phase matters. At 1.5 instead of 2 ticks into a lobe its one-pilot bound was 0.010022.

The independent pulses minimize nominal error (0.025472 versus 0.038930 balanced) with five real envelope coefficients per port, terms through 36 kHz and finite-window tails. They use little converter range (nominal normalized guard 0.09461; balance 0.81567). They did **not** dominate after support changes. Ordinary balanced is the preferred next control: simpler input, no independent pulse shaping, and stronger under this support stress. One driven inner site with two pickups and the corresponding analog weights reproduced balanced drive because of reciprocity at matched loads and path delays. This is not a second independent discovery. Real receiver noise, coupling and timing need not be reciprocal. The 29-read equal bridge is a different comparator.

All 96 random live histories passed even for the equal-drive design at both levels. Yet every one of those 192 assemblies has a specific failing input. For each scalar output the three desired coordinates lie in a cube; the other 73 signed coordinates fill an interval. Each ADC code cuts a strip through that cube. Test corners and intersections with all 12 edges, both reachable pilot extremes and signed noise. Shrink the strip by $10^{-9}$ and replay a real rounded value. All 960 one-pilot scalar cases were resolved. Softer fixture 53, output 3: code 880 gave error 0.06443388 with balance, code 113 gave 0.07710474 with independent drives. On stiffer ends the corresponding worst code bounds were 0.04804300 and 0.04090534. No example-only service credit.

## The second end

The tempting one-source solution was a 26-tick margin beyond **both** ports. With direct gap $g$ the four desired paths recur after $2(g+52)$ ticks. At $g=22$ that is 37 slots. In the undamped string, another perfectly valid signed history can then erase the answer even at all 29 readings. The minimax ambiguity is 1. At $g=23$ the repeat moves half a slot, and the ideal 29-read bound falls to 0.000887 at the R349 re-ranged span. But with 104 earlier slots instead of 64 even the instantaneous center samples meet the next full repeat. Omitting later paths would have invented an isolator. [Image controls](../data/results/coupled_cassette/stencil_20261217/images.csv).

The [finite beam](../simulations/cassette_stencil.py) retains both bending roots, multiple returns, loaded source and receiver, and zero end moment. For a spatial root $r$ and distances $a,g,b$ between the left end, ports and right end, the mutual spatial factor is

$$
e^{-rg}\frac{(1-e^{-2ra})(1-e^{-2rb})}{1-e^{-2r(a+g+b)}}.
$$

The denominator is the whole series. For nonrigid ends the two endpoint displacements are solved together before loading the ports. With ordinary drive and original contacts no [loaded layout](../data/results/coupled_cassette/stencil_20261217/layout.csv) passed: 0/357 four-time settings and 0/21 general 29-read decoders. Best bounds 0.214297 and 0.063473. Relocating ports and [shaping one source](../data/results/coupled_cassette/stencil_20261217/moved.csv) gave 0.117974 with four scalar readings, best 0.061662 at 29 on that family. Quarter mass and drag (11.94 ng, 0.005), otherwise unchanged, reached 0.035330 at 29 nominally. It certified only 8/96 on the new stiffer installations. The 96 random examples there still passed; 84 yielded a failing corner and four were inconclusive. Reducing coupling while preserving available signal and input noise is itself unproven. [Contact sweep](../data/results/coupled_cassette/stencil_20261217/contacts.csv).

R364 put a **real modeled pin beyond the far drive of the successful three-port design**. This is not the failed two-port device. Same balance, range, sample phase and level pilot. Separate 48 new stiffer installations. Length includes the extra propagation space. [Nominal scan](../data/results/coupled_cassette/stencil_20261217/continuation.csv) and [paired comparison](../data/results/coupled_cassette/stencil_20261217/remote_summary.csv).

| Right boundary | Pass /48 | Scheduled range risks | Any range risks | Largest in-range bound at scheduled times |
|---|---:|---:|---:|---:|
| Matched continuation | 48 | 0 | 0 | 0.046226 |
| Pin, 362.52 mm total | 0 | 48 | 48 | n/a |
| Pin, 610.20 mm total | 29 | 0 | 19 | 0.046253 |
| Pin, 702.36 mm total | 48 | 0 | 0 | 0.046226 |
| Direct peak ring | 48 | 0 | 0 | 0.004321 |

At 610.20 mm the string estimate puts the first far-end echo of the oldest input at tick 42, **after** the last requested tick 38.125 but within the guard window through tick 46.5. The wider guard disqualified 19 even though the four requested samples had margin. This is a sampled overload risk under some allowed input, not a measured clipping event. At 702.36 mm the estimate is tick 106. Neither confinement nor a hard front is assumed for the dispersive beam. This length is one tested solution, not a minimum, and only for this finite record. A longer guide moves earlier history into the interval for a continuously running source.

## Measuring the support

Two different questions, two different results:

1. **After adding the waves, can the residual null choose a better time?** For the old two-age request, the 17-phase live oracle took R344 from 95/27 to 96/36 on the original 96 stiffer/softer pairs. Fixture 83 was recoverable at +0.25 us (0.049257) or -0.5 us (0.049529). A real three-phase null-plus-level selector chose -0.5 us there. But on fresh guides the [R358 selector](../data/results/coupled_cassette/stencil_20261217/timing_summary.csv) took 95/29 to 89/30, at 24 rather than four calibration conversions. Trying all 17 phases cost 136 and gave 74/18. Pilot rounding allows several phase choices and a low common signal need not mean low leakage from other slots. Retain fixed phase. These are sufficient counts, not exact failure rates.
2. **Before adding, can two arrivals measure the end?** In R362 the two middle paths are nearly equal in length, but one first touches the pin and the other travels directly. Isolate each with a known pulse in slot -13. Sample each at ticks 25 and 27, change sign for the inverted arrival, and subtract the two $(late-early)/(late+early)$ values. Common gain cancels before digitization. Three [nominal settings](../data/results/coupled_cassette/stencil_20261217/presets.csv) at 0/1/2 us give distinguishable scores -0.24087, -0.14947, -0.05725. Pick nearest before live operation. Two isolated records plus the winning four-reading level pilot cost **eight** conversions and path switching. No true support label is supplied.

On another 96 paired [R363 installations](../data/results/coupled_cassette/stencil_20261217/trim_summary.csv) the softer installed $Z/k$ estimate had RMS error 0.06191 us, rising to 0.14732 us against the later support. Four fixtures had ambiguous preset decisions; count the worst reachable one, with independent gain uncertainty. Result: 96/96 stiffer and 69/96 softer versus fixed original 96 and 66 on **these** draws. Nine gains, six losses; [165 versus 162](../data/results/coupled_cassette/stencil_20261217/adoption.csv) meets the predeclared count rule, but two-sided paired sign $p=0.6072$ is weak evidence. Do not replace fixed balance based on three net cases. The more interesting observation is a measurable differential reference, and how quickly its estimate goes stale. It is not a direct measurement of stiffness or an absolute clock.

## What it costs

Four independent target coordinates require at least four predetermined scalar linear observations. On $x=\operatorname{sign}(P)^T z$ the output is $z$ and the inputs stay in range for $\|z\|_\infty\le1$. Three measurements have a null direction. Normalizing it gives opposite full-scale answers with identical readings. [1,536 explicit omissions](../data/results/coupled_cassette/stencil_20261217/missing.csv) confirmed this. It is not a lower bound on adaptive or nonlinear encodings.

- Balanced: two synchronized ordinary drives, three loaded sites total, one cold receiver, one pin and a matched continuation or the additional finite length above. Four late 12-bit readings (six bytes), four installation readings in a separate quiet record, four multiplies, one common folded gain. Nominal last sample cue +460.938 us, 205.729 us left before the acquisition deadline. A receiver running through that window has 21 timing bins. Independent shapes need ten launch terms, last sample +447.917 us. An electrical balance has one drive, two pickups and a weighted combiner before the same cold filter. The continuous source paths, trigger, timing references, initialization, installation and range control have not disappeared.
- Direct: a 30-word 12-bit ring (45 packed bytes), one continuous 12000/s stream, twelve word accesses and four each of addition, doubling, subtraction and scaling. Samples available at the cue. Already digital inputs can use a 26-place delay and a four-output queue without an input ADC. A switched analog store with direct differencing is also a serious unmeasured alternative. The guide was not compared to a digital simulation of all the waves.
- At 100 isolated queries/s, four gated conversions per query are 400/s versus 12000/s continuous. This excludes calibration, assumes quiet starts and does not establish the reset time, conversion duty cycle of the whole module, or power. A 76-slot record spans 6.333 ms. The remaining 3.667 ms per query is not a demonstrated mechanical reset. [All 91 cost records](../data/results/coupled_cassette/stencil_20261217/cost.csv). No established whole-module energy, latency, area or ML advantage.

## Next question

The short cavity did not select just one change of slope. In the ideal aligned 37-slot case the first two packets instead give a term proportional to $q_j+q_{j-37}$. Could a repeated process **want that sum**? Compare a cue-gated, phase-locked average of curvature across cycles with a direct running accumulator. Include cycle jitter, sign reversals, a strong one-off lookalike, and indefinite earlier motion. A sum alone cannot distinguish a single double-amplitude event from two equal events. Make that ambiguity part of the job definition before testing. This is a hypothesis, not another pass on the three-age task.