# R404-R416 | The strike that arrives last

**A strike can start a question about its own past.** In this model a source-side detector notices an impact and sends an unsigned wake signal. The impact's mechanical wave takes about 833 us to reach a distant pickup by the direct path. During that delay the pickup reads three earlier opportunities for contact, including blanks. Then it reads the direction of the strike that woke it.

The four readings span **437.5 us**. The four source positions span **9.25 ms**. The short interval is the time between readings, not the time needed for the history to accumulate. A slow path made room for the receiver to wake and see the earlier returns first.

| Nominal time from onset (us) | Pickup reads | Code magnitude must exceed |
|---:|---|---:|
| 468.750 | Three positions back | 27 |
| 614.583 | Two positions back | 55 |
| 760.417 | Previous position | 111 |
| 906.250 | Waking strike | 0 |

On a fresh set of stiffer simulated guides, **96/96** certified all 54 possible words at base timing. With five times the period variation, **93/96**. Softer mounts dropped to **15/96** at either rate. An ordinary direct sign recorder passed every setting. This is a timing and memory result in a model, not a measured hardware, speed or energy advantage.

![Separate normalized responses from four contact ages, held-out word results and nominal phase margins](../data/results/coupled_cassette/fiducial_20261217/fiducial.png)

The top curves are responses to unit impulses of the reference shape one at a time. The calculations below include the simultaneous sum, older motion, errors and ADC limits. [Lab diary and reproduction](lab_diary_20261217_fiducial.md).

## What supplies time?

[R403](CASSETTE_THIRDLOOK_RESULTS_20261217.md) assumed a cue identifying the latest slot. The problem with taking this away is not just clock quality. Imagine a single pulse exactly one pitch before an asynchronous question. If the latest pitch mark fell 1 us ago, that pulse can be in the preceding slot, followed by a blank. If the next mark is 1 us away, the **same pulse** can be in the latest slot. Opposite one-microsecond launch offsets make the forces identical for all time. The answers in newest-first order are `0 + 0 0` and `+ 0 0 0`. No analysis of the force alone can always distinguish them. [Two histories](../data/results/coupled_cassette/fiducial_20261217/ambiguity.csv).

We changed the service. Ask only **when a hit happens**. The hit defines the current position, not the preceding ones. A nominal 3.08333 ms pitch and bounded variations still matter: the reader distinguishes a blank from a gap of two pitches. It has no earlier marker labels. With no new hit there is no new answer. This is a trigger and a local timing reference, not a self-generated clock.

## A source that fits

First keep the previous guide and index. R404 replayed all 384 moved-contact conditions. On the nominal guide an additional common early/on-time/late shift of 8 us still passed. At the same three choices **independently** per event a real age-3 hit could be misread as empty. Independent 4 us passed; 16 us exceeded sampled range. Direct peak capture and 100 ms holds passed through the 24 us test. These are discrete tests. [Timing](../data/results/coupled_cassette/fiducial_20261217/timing.csv).

At fixed peak and width, a half sine exceeded the gain range that worked for a sine squared. The two shapes have different areas. A mixture of three shapes at 95%, 100% or 105% of the original width also failed the range check. Adjusting the durations to give equal impulse while keeping the same peak allowed all three shapes to mix, with 6.99 codes of spare margin even at independent -2, 0 or +2 us offsets. That is a diagnostic, not permission to reshape a live signal. [Force profiles](../data/results/coupled_cassette/fiducial_20261217/shapes.csv).

One possible native input is a cyclic transport with empty pitches and impacts from either side. For an ideal mass striking a linear spring and rebounding, contact lasts $D=\pi\sqrt{m/k}$, the peak force magnitude is $\pi m|v|/D$, and the signed impulse is $2mv$. **Changing stiffness changes duration and peak together, while leaving the impulse alone** at given mass and approach velocity. That suggests reading signed momentum rather than a fixed peak. In normalized force units our assumed input is

$$
F(t)=\frac{q}{r}\sin\!\left(\frac{\pi t}{r D_0}\right),\quad 0\le t\le r D_0,\qquad D_0=\frac{\pi}{48000}\ \mathrm{s},\quad 0.95\le r\le1.05.
$$

It is zero outside that contact. The area is $q/24000$ s for every duration. Present impulses have either sign and magnitude 0.25 to 1. Duration can vary independently between **62.18 and 68.72 us**. The model prescribes this force. It does not show that a coupled impactor will deliver it unchanged when the guide itself moves. With the old indexed reader, varying duration and independent 2 us offsets already violated the guard at fixed onset, even though fixed-center pulses passed. [Indexed cases](../data/results/coupled_cassette/fiducial_20261217/indexed.csv).

## The fourth prior slot

The [previous design](CASSETTE_THIRDLOOK_RESULTS_20261217.md) returns in 141 travel ticks while the source repeats every 148. For age $n$ the ideal direct return arrives near $40-7n$ ticks after the new hit. For ages 4, 3, 2, 1 the times are 12, 19, 26, 33. The new direct wave follows at tick 40. The filters, dispersion, mass and other reflections change the observed peaks. We kept **the triggering force in the calculation** even before its nominal arrival.

R407 tried to read **four preceding** positions. Even at nominal timing the best tested wake missed: a true oldest event gave 27 against threshold 28. Age 8 was the strongest nuisance at that reading. At the original 1.08 mm offset and loss 120/s, changing the schedule and thresholds alone passed none of the nine shared-origin scenarios. Optimizing loss at the same offset passed eight. Keeping loss fixed and moving the ports passed none. [Wake trials](../data/results/coupled_cassette/fiducial_20261217/wakes.csv), [shared timing](../data/results/coupled_cassette/fiducial_20261217/joint.csv).

Only eight of 150 nominal configurations passed the conservative R408 screen. The best used **180/s distributed damping and a 1.44 mm shift of both contacts from symmetry**, to 45.36 and 160.56 mm on the same 203.04 mm guide. At the fourth-prior reading the weakest desired coefficient fell from 0.09292 to 0.05087, but total worst unrelated magnitude fell from 0.01962 to 0.00399. The age-8 contribution fell from 0.00757 to 0.00077. The new choice passed all nine scenarios. More forgetting is not always better: the best screened margin fell from 4.15 codes at 180/s to 2.25 at 240/s. [Grid](../data/results/coupled_cassette/fiducial_20261217/grid.csv), [frozen controls](../data/results/coupled_cassette/fiducial_20261217/plans.csv).

After including continuous timing and width variation, the nominal fourth-prior empty ceiling was 8.574 codes, the present floor 17.402 and the integer level 13. The spare margin was 3.902 codes. [Continuous bounds](../data/results/coupled_cassette/fiducial_20261217/widths.csv).

| Four before the hit, R411 | All 81 words /96 | Witnessed errors | Unresolved |
|---|---:|---:|---:|
| Stiffer, base | 76 | 6 | 14 |
| Stiffer, 5x | 60 | 28 | 8 |
| Softer, base | 5 | 85 | 6 |
| Softer, 5x | 8 | 87 | 1 |

R412 rechecked the 29 unresolved cases with the common timing error kept together. Sixteen more certified, three produced real misses and ten remained open. This did not change the decoder or the initial comparison. In the stiffer base column that puts the same four-prior answer at **84 certified, seven witnessed errors, five unresolved**. Its first three positions alone had cleared all 96 even under the original bound. [Initial results](../data/results/coupled_cassette/fiducial_20261217/live_summary.csv), [refinement](../data/results/coupled_cassette/fiducial_20261217/split.csv), [history depth](../data/results/coupled_cassette/fiducial_20261217/depths.csv).

## Three prior, one current

R413-R414 froze the same three earlier readings. Instead of trying to reach one slot further into the past, **listen one seven-tick interval longer**. The same pickup then reads the current sign. Each prior position is zero, positive or negative, while the initiating hit cannot be absent: $3^3\times2=54$. A fourth prior slot is unrestricted nuisance. No new gain, training, calibration, or fitted time per assembly.

| Fresh R414 assemblies | Early three /96 | Early witnessed | Early unresolved | Late range denials | All 54 words /96 |
|---|---:|---:|---:|---:|---:|
| Stiffer, base | 96 | 0 | 0 | 0 | 96 |
| Stiffer, 5x | 93 | 1 | 2 | 0 | 93 |
| Softer, base | 15 | 75 | 6 | 6 | 15 |
| Softer, 5x | 15 | 77 | 4 | 6 | 15 |

The late denials overlap early nonpasses. They are not additional failures to subtract. At stiffer base the triggering impulse's own contribution to any early read was bounded below 0.054 ADC code at unit strength. At the late read its normalized coefficient was at least 0.844, and the worst current-sign margin exceeded 387 codes even for a weak hit. The **early** signs were harder, with a minimum 4.566 codes of clearance. The latest sampled time bound was 907.65 us after true onset. That leaves about 92 us to the 1 ms deadline for any further work, not a measured decoding time. [Held-out results](../data/results/coupled_cassette/fiducial_20261217/return_summary.csv), [full-history checks](../data/results/coupled_cassette/fiducial_20261217/return_fine.csv).

Each cohort has 96 independent simulated installations. The four columns of conditions reuse those installations. Stiffer nominal support compliance times are 0..0.25 us at each end, softer are eightfold. Include changing end loads, construction, impedance, port position, gain, loss, cutoff, receiver delay and aperture errors. The base pitch draw is +/-100 ppm; 5x multiplies only that draw. Each interval has another +/-0.25 us of wander. Within each draw the guarantee covers continuous onset offsets up to 2 us, the duration family, all legal symbols and strengths, all earlier signed impulses up to unity, noise and nearest-even 12-bit conversion. Headroom is checked at 29 early or 34 extended samples, not continuously. The numerical allowance was checked by refinement. These are not yields for a real population.

## The clock is a cost

Two local polarity comparators can combine into an unsigned edge. At threshold 0.010 with normalized offset and noise up to 0.0051, gain 0.98..1.02 and timing uncertainty 0.05 us, the crossing lies 0.050..1.616 us after onset. Shortening the subsequent ten-tick wait by 0.8 us leaves at most 0.816 us of residual error. A 0.05 threshold misses the timing requirement; at 0.005 silence itself may trigger. The detector, its bandwidth, a 250 us blanking period and a phase reference all have to exist. [Edge limits](../data/results/coupled_cassette/fiducial_20261217/edges.csv).

The held-out results assume a receiver started from that edge. R415 tested a **different, nominal-only** condition. Simply waiting for the next 48 kHz edge can delay the read by nearly 20.83 us. At a 20.8125 us wait a positive previous hit produced code **77 instead of exceeding 111**. Centering the wait still had an error at 48 kHz. Centering with a 96 kHz master while keeping the ADC at 48 kHz cleared the nominal interval with 5.976 codes to spare. Centering means shortening the scheduled delay by half a master period; implementing that offset and the 0.8 us correction still needs an accurate timer. This is neither a minimum clock rate nor a field result at 96 kHz. [Clock bounds](../data/results/coupled_cassette/fiducial_20261217/phase.csv), [examples](../data/results/coupled_cassette/fiducial_20261217/offsets.csv).

## Which would we use?

The guide avoids retaining pre-query signs electronically. It needs a continuing mechanical source, the local detector, a triggered clock, two contacts and supports, a controlled-loss guide, cold filter and one receiver. At ten selected queries/s the delayed word needs 40 gated conversions/s. Keeping the initiating polarity instead needs only 30. At a query on every occupied pitch of a full train these become about 1,297 and 973/s. The low-duty case requires a query selector.

**The trigger is also the strongest competitor.** Its polarity already gives the new sign. A direct recorder can keep three ternary entries in six bits and count elapsed ticks with a saturating 10-bit counter. Missing pitches follow from the gap. No multibit ADC is necessary. For four previous positions use eight history bits. This direct control passed both cohorts. Four or five switched holds including a scratch cell also worked under the assumed noise and decay. [Timer cases](../data/results/coupled_cassette/fiducial_20261217/timer.csv), [resource comparison](../data/results/coupled_cassette/fiducial_20261217/cost.csv).

For an accessible electronic sign, use the direct recorder. The physical result is that the initiating event can supply **when to listen** now and **which direction it came from** later. A useful next test is a source with a naturally unsigned wake signal, such as a shared contact closure, where obtaining earlier signed measurements requires an additional sensing path. The challenge is to show that removing that path pays for the guide, its supports and timing. No such system advantage has been demonstrated.