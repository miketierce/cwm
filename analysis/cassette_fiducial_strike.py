"""R406-R407. Read the four pitch positions preceding the strike that wakes the receiver."""

from itertools import product
from typing import NamedTuple

import numpy as np

from analysis import cassette_fiducial as fid
from analysis.cassette_cyclefold_running import ALLOWANCE
from simulations.cassette_cyclefold import PERIOD, STEPS
from simulations.cassette_fiducial import kernel, profile, truncation
from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


DURATION = np.pi * SLOT / 4
START = (SLOT - DURATION) / 2
RATIOS = (.95, 1., 1.05)
SPREADS = (0., .25, .5, 1., 2., 4., 8.)
WAITS = range(7, 12)
ORDER = np.r_[1:5, 0, 5:len(fid.HISTORY)]
CAPTURE_SPAN = fid.SPAN / min(RATIOS)


class Reader(NamedTuple):
    ticks: int
    picks: np.ndarray
    levels: np.ndarray

    @property
    def wake(self):
        return self.ticks / RATE


def shifts(spread):
    return (-spread, 0., spread) if spread else (0.,)


def waves(device=fid.GUIDE, cutoff=LOWPASS, steps=STEPS):
    guide = kernel(device, cutoff, steps)
    return {ratio: guide.impulse('half', DURATION * ratio) for ratio in RATIOS}


def charge(device, gain, wake, ratios, latest, spacing=PERIOD):
    energy = DURATION / (2 * min(ratios))
    last_end = latest + DURATION * max(ratios)
    return gain * (truncation(device, last_end, energy, spacing, wake) + ALLOWANCE)


def indexed(pulses):
    instants = SLOT / 2 - fid.AGES * PERIOD
    for centered, varying, spread in product((False, True), (False, True), SPREADS):
        ratios = RATIOS if varying else (1.,)
        matrices, peaks, starts = [], [], []
        for ratio, delay in product(ratios, shifts(spread)):
            duration = ratio * DURATION
            start = (SLOT - duration) / 2 if centered else START
            start += delay * 1e-6
            starts.append(start)
            matrices.append(fid.GAIN / ratio * pulses[ratio].sample(start - PERIOD * fid.HISTORY))
            coordinate = (SLOT - 2 * start) / duration - 1.
            peaks.append(float(profile('half', coordinate)) / (CAPTURE_SPAN * ratio))
        bank = np.stack(matrices)
        extra = charge(fid.GUIDE, fid.GAIN, WAKE, ratios, max(starts))
        base = dict(centered=int(centered), varying=int(varying), spread_us=spread)
        row, proof = fid.evaluate(bank, extra)
        yield dict(**base, reader='guide', extra=extra, **row), proof, bank
        levels = np.broadcast_to(np.asarray(peaks)[:, None], (len(peaks), 4))
        for tau in fid.HOLDS:
            row, proof = fid.direct(levels, instants, WAKE + SAMPLES[:4], tau)
            yield dict(**base, reader=f'direct{int(tau)}', extra=0., **row), proof, None


def nominal(pulse):
    for ticks in WAITS:
        wake = ticks / RATE
        if wake + SAMPLES[-1] >= min(.001, fid.GUIDE.gap / fid.GUIDE.line.speed):
            raise ValueError('not a nominal pre-arrival query')
        matrix = fid.GAIN * pulse.sample(-PERIOD * fid.HISTORY[ORDER], SAMPLES, wake)
        extra = charge(fid.GUIDE, fid.GAIN, wake, (1.,), 0.)
        own = matrix[:, :4]
        empty = abs(matrix).sum(axis=1)[:, None] - abs(own) + extra + fid.NOISE
        floor = fid.MINIMUM * own - empty
        picks = np.where(own > 0., floor - empty, -np.inf).argmax(axis=0)
        endpoints = np.rint(np.stack((empty, floor))[:, picks, fid.AGES] * fid.CODES)
        limits = (endpoints.sum(axis=0) // 2).astype(int)
        reader = Reader(ticks, picks, limits)
        result, example = fid.evaluate(matrix[None], extra, picks=picks, limits=limits)
        ordered = np.all(np.diff(picks) < 0) and np.all(own[picks, fid.AGES] > 0.)
        result['passed'] = int(result['passed'] and ordered and result['margin_codes'] > 0.)
        row = dict(ticks=ticks, picks=' '.join(map(str, picks)), levels=' '.join(map(str, limits)),
                   ordered=int(ordered), latest_us=(wake + SAMPLES[picks].max()) * 1e6, extra=extra,
                   trigger=max(abs(matrix[picks, 4])), **result)
        yield row, reader, dict(matrix=matrix, **example)


def choose(entries):
    return min(entries, key=lambda entry: (-entry[0]['passed'], -entry[0]['margin_codes'],
                                           entry[0]['latest_us'], entry[0]['ticks']))[1]


def strike_bank(pulses, ratios, spread, offset, pickoff, wake, times=SAMPLES, gain=fid.GAIN,
                starts=-PERIOD * fid.HISTORY):
    """Condition on one shared reference before varying the preceding onsets."""
    matrices = []
    for ratio, delay in product(ratios, shifts(spread)):
        launch = starts + (delay - offset - pickoff) * 1e-6
        launch[0] = -pickoff * 1e-6
        matrices.append(gain / ratio * pulses[ratio].sample(launch[ORDER[:len(starts)]], times, wake))
    return np.stack(matrices)


def triggered(pulses, reader):
    for varying, spread, uncertainty in product((False, True), SPREADS, (0., 1.)):
        ratios = RATIOS if varying else (1.,)
        extra = charge(fid.GUIDE, fid.GAIN, reader.wake, ratios, (2 * spread + uncertainty) * 1e-6)
        for offset, pickoff in product(shifts(spread), shifts(uncertainty)):
            bank = strike_bank(pulses, ratios, spread, offset, pickoff, reader.wake)
            row, proof = fid.evaluate(bank, extra, picks=reader.picks, limits=reader.levels)
            trigger = abs(bank[:, reader.picks, 4]).max()
            yield dict(varying=int(varying), spread_us=spread, uncertainty_us=uncertainty,
                       offset_us=offset, pickoff_us=pickoff, extra=extra, trigger=trigger, **row), proof, bank


def worst(rows):
    for varying, spread, uncertainty in product((0, 1), SPREADS, (0., 1.)):
        group = [item for item in rows if (item['varying'], item['spread_us'], item['uncertainty_us'])
                 == (varying, spread, uncertainty)]
        if len(group) != len(shifts(spread)) * len(shifts(uncertainty)):
            raise ValueError('incomplete trigger comparison')
        limiting = min(group, key=lambda row: row['margin_codes'])
        yield dict(varying=varying, spread_us=spread, uncertainty_us=uncertainty, scenarios=len(group),
                   offset_us=limiting['offset_us'], pickoff_us=limiting['pickoff_us'],
                   margin_codes=limiting['margin_codes'], age=limiting['age'] + 1, present=limiting['present'],
                   peak=max(item['peak'] for item in group), trigger=max(item['trigger'] for item in group),
                   passed=min(item['passed'] for item in group), failed=max(item['failed'] for item in group),
                   overload=max(item['overload'] for item in group))


def gap_slack(shortest, longest, timing):
    """Time to the nearest rounding error, counting an elapsed gap of five or more as stale."""
    if not 0. < shortest <= longest or timing < 0.:
        raise ValueError('invalid event timer')
    lower = np.arange(1, 6) * (shortest - PERIOD) + PERIOD / 2
    upper = np.arange(1, 5) * (PERIOD - longest) + PERIOD / 2
    return min(lower.min(), upper.min()) - 2 * timing - 1 / RATE


def event_controls(reader, ratios, spread, uncertainty, gain=1., starts=-PERIOD * fid.HISTORY,
                   spacing=(PERIOD, PERIOD), wake_error=0., times=SAMPLES, jitter=0.):
    """Digitize a previous contact at its indicated peak or read its held voltage by age."""
    if jitter < 0.:
        raise ValueError('negative sample jitter')
    timing = (spread + uncertainty) * 1e-6
    slack = gap_slack(*spacing, timing)
    ages = -starts[1:5] + reader.wake + wake_error + times[:4] - DURATION / 2
    earliest, latest = ages - 2 * timing - jitter, ages + 2 * timing + jitter
    aperture = uncertainty * 1e-6 + jitter
    if min(earliest) <= 0. or aperture >= (min(ratios) - .5) * DURATION:
        raise ValueError('invalid event sampling phase')
    peak = gain / (CAPTURE_SPAN * min(ratios))
    weakest = min(gain * np.sin(np.pi * (.5 + sign * aperture / DURATION) / ratio) / (CAPTURE_SPAN * ratio)
                  for ratio, sign in product(ratios, (-1., 1.)))
    for tau in fid.HOLDS:
        if tau:
            low = (fid.MINIMUM * weakest - fid.NOISE) * np.exp(-latest * 1e3 / tau) - fid.NOISE - fid.OFFSET
            high = (peak + fid.NOISE) * np.exp(-earliest * 1e3 / tau) + fid.NOISE + fid.OFFSET
        else:
            low, high = np.full(4, fid.MINIMUM * weakest - fid.NOISE), np.full(4, peak + fid.NOISE)
        guard = max(peak + fid.NOISE, high.max())
        margin = (low * fid.CODES - fid.DIRECT - .5).min()
        yield dict(tau_ms=tau, gap_us=slack * 1e6, minimum=weakest, peak=guard,
                   margin_codes=margin, weakest_code=int(np.rint(low.min() * fid.CODES)),
                   passed=int(slack > 0. and guard < fid.RANGE and margin > 0.))


def benchmark(reader):
    for varying, spread, uncertainty in product((False, True), SPREADS, (0., 1.)):
        ratios = RATIOS if varying else (1.,)
        for result in event_controls(reader, ratios, spread, uncertainty):
            yield dict(varying=int(varying), spread_us=spread, uncertainty_us=uncertainty, **result)