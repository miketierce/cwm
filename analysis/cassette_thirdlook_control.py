"""R391. Four independent leaks and four-marker direct sign or voltage controls."""

import numpy as np

from analysis.cassette_cyclefold_age import THROUGH
from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_repeat import leak
from analysis.cassette_cyclefold_validation import pickup
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_thirdlook import TRAIN
from analysis.cassette_thirdlook_clock import counterexample
from simulations.cassette_cyclefold import LAPS
from simulations.cassette_flight import SLOT


RATIOS = ((.01, .15, .4, .7), (.01, .25, .6, THROUGH), (.05, .25, .5, .8), (.1, .4, .7, .9))
WEAK = TRAIN.center[0] - TRAIN.radius[0]
DEAD_ZONE = .05
OFFSET = .005


def parallel():
    for ratios in RATIOS:
        states, spans = zip(*(leak(ratio) for ratio in ratios))
        matrix = np.stack(states)
        extra = max(ratios) ** LAPS
        if np.linalg.norm(matrix, ord=np.inf) + NOISE + extra >= RANGE:
            raise ValueError('electrical control out of range')
        result, example = counterexample(matrix, extra)
        yield dict(model='parallel', settings=' '.join(map(str, ratios)), extension=0, reads=4,
                   extra=extra, **result), matrix, example, np.asarray(spans)


def direct(record, scale, tau_ms):
    gain, _, wake, times = pickup(record, True)
    timing = (record.sample_us[:4] - record.launch_us[:4]) * 1e-6
    amplitude = gain / SPAN * np.cos(np.pi * timing / SLOT) ** 2
    instants = record.starts(scale)[:4] + timing + SLOT / 2
    ages = wake + times[:4] - instants
    if min(ages) <= 0. or max(abs(timing)) >= SLOT / 2:
        raise ValueError('invalid marker capture')
    if tau_ms:
        retain = np.exp(-1e3 * ages / tau_ms)
        levels = amplitude * retain
        uncertainty = NOISE * (1 + retain) + OFFSET
        end = wake + times[3]
    else:
        levels = amplitude
        uncertainty = np.full(4, NOISE)
        end = instants[0]
    peak = max(max(amplitude) + NOISE, max(levels + uncertainty))
    if peak >= RANGE:
        raise ValueError('direct headroom')
    low = adc(WEAK * levels - uncertainty)
    high = adc(uncertainty)
    margin = min((low - DEAD_ZONE).min(), (DEAD_ZONE - high).min())
    return dict(fixture=record.fixture.index, scale=scale, tau_ms=tau_ms, peak=peak, low=low.min(), high=high.max(),
                margin=margin, latest_us=end * 1e6, passed=int(margin > 0. and end <= .001)), np.stack(
                    (levels, uncertainty, low, high, ages))