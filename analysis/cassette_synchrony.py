"""R302. A relative time reference from two pre-contact receiver records."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_innovation import SENSORS
from analysis.cassette_innovation_drift import quantized
from analysis.cassette_presignal import BOUND, EARLY, POST, prefix, times
from analysis.cassette_presignal_challenge import specimen
from analysis.cassette_presignal_clock import LAYOUTS
from analysis.cassette_presignal_mirror import mirror
from analysis.cassette_presignal_study import OUTPUT as PRIOR
from analysis.cassette_presignal_validation import CLOCK_SEED, COUNT, MIRROR_SEED, PRIMARY_SEED
from simulations.cassette_frame_null import basis
from simulations.cassette_presignal import coast


CLOCKS = dict(zero=(0, 0), shared=(1, 1), first=(1, 0), second=(0, 1))
APERTURES = ('span12', 'span6', 'span24', 'span48', 'tail48')


class Pair(NamedTuple):
    installed: np.ndarray
    early: np.ndarray
    calibration: np.ndarray
    observed: np.ndarray


def replay(count=COUNT):
    if not 1 <= count <= COUNT:
        raise ValueError('outside the R299 cohort')
    primary = np.random.default_rng(PRIMARY_SEED)
    secondary = np.random.default_rng(MIRROR_SEED)
    delays = np.random.default_rng(CLOCK_SEED).uniform(-1., 1., count)
    with np.load(PRIOR / 'heldout.npz', allow_pickle=False) as data:
        np.testing.assert_array_equal(data['early_ticks'], EARLY)
        np.testing.assert_array_equal(data['late_ticks'], POST)
        calibration = np.stack((data['calibration'][:count, 0], data['second_calibration'][:count]), axis=1)
        observed = np.stack((data['observed'][:count, :, 0], data['second_observed'][:count]), axis=1)
        first_install, first_live = data['installed'][:count], data['early'][:count]
    seconds = times(np.r_[EARLY, POST])
    checks, installed, early = [], [], []
    for index, delay in enumerate(delays):
        field, setup, changed = specimen(primary)
        other, settings = mirror(field, secondary)
        for channel, (receiver, gains) in enumerate(((field, setup), (other, settings))):
            baseline = (coast(receiver, seconds) * gains['installed']).real
            clocks = np.r_[seconds, seconds + delay * 1e-6]
            live = (coast(receiver, clocks, changed['quality'], changed['ppm']) * gains['gain']).real.reshape(2, -1)
            original, current = baseline[:len(EARLY)], live[:, :len(EARLY)]
            error = max(abs(baseline[len(EARLY):] - calibration[index, channel]).max(),
                        abs(live[:, len(EARLY):] - observed[index, channel, :, 0]).max())
            if channel == 0:
                error = max(error, abs(original - first_install[index]).max(), abs(current - first_live[index]).max())
                original, current = first_install[index], first_live[index]
            if not np.isfinite(error) or error >= 1e-7:
                raise ValueError('inconsistent R299 continuation')
            checks.append(dict(fixture=index, channel=channel, delay_us=delay, peak=error))
            installed.append(original)
            early.append(current)
    records = Pair(np.stack(installed).reshape(count, 2, -1), np.stack(early).reshape(count, 2, 2, -1),
                   calibration, observed)
    return records, delays, checks


def directions(ticks):
    seconds = times(ticks)
    field = basis(sources=SENSORS)
    nominal = coast(field, seconds).real
    slope = (coast(field, seconds + 1e-7) - coast(field, seconds - 1e-7)).real / .2
    return nominal, slope, slope * (seconds * 1000. - 2.5)


def rate_weights(ticks):
    design = np.column_stack(directions(ticks))
    if np.linalg.matrix_rank(design) < 3:
        raise ValueError('unobservable clock rate')
    return np.linalg.pinv(design)[1:]


def weights(ticks):
    nominal, slope, _ = directions(ticks)
    residual = slope - nominal * ((nominal @ slope) / (nominal @ nominal))
    scale = residual @ residual
    if not np.isfinite(scale) or scale < 1e-18:
        raise ValueError('unobservable relative time')
    return residual / scale


def estimate(installed, early, taps, method='difference'):
    if early.shape[-2:] != (2, len(taps)) or installed.shape != early.shape:
        raise ValueError('expected a matched pair of early records')
    if method == 'zero':
        return np.zeros(early.shape[:-2])
    if method == 'raw':
        changes = early
    elif method == 'difference':
        changes = early - installed
    else:
        raise ValueError('unknown timing estimate')
    return (changes[..., 1, :] - changes[..., 0, :]) @ taps


def timing(pair, delays):
    for layout in APERTURES:
        ticks = LAYOUTS[layout]
        taps = weights(ticks)
        for bits in (0, 12):
            installed, clipped = quantized(prefix(pair.installed, ticks), bits)
            for clock, (left, right) in CLOCKS.items():
                readings = np.stack((pair.early[:, 0, left], pair.early[:, 1, right]), axis=1)
                live, overloaded = quantized(prefix(readings, ticks), bits)
                for method in ('zero', 'raw', 'difference'):
                    prediction = estimate(installed, live, taps, method)
                    errors = prediction - (right - left) * delays
                    yield dict(layout=layout, bits=bits, clock=clock, method=method, fixtures=len(delays),
                               samples=0 if method == 'zero' else 2 * len(taps),
                               clipped=overloaded + (clipped if method == 'difference' else 0) if method != 'zero' else 0,
                               bias_us=errors.mean(), rms_us=np.sqrt(np.mean(errors ** 2)),
                               p95_us=np.percentile(abs(errors), 95), peak_us=abs(errors).max(),
                               noise_us=0. if method == 'zero' else 2 * BOUND * np.linalg.norm(taps))