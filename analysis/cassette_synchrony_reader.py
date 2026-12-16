"""R303. Suppress the component of the mirror difference due to relative time."""

from typing import NamedTuple

import numpy as np
from scipy.linalg import block_diag

from analysis.cassette_innovation import correction
from analysis.cassette_innovation_drift import quantized
from analysis.cassette_innovation_null import complement
from analysis.cassette_presignal import POST, prefix
from analysis.cassette_presignal_aperture import FIELDS, banks
from analysis.cassette_presignal_clock import LAYOUTS
from analysis.cassette_presignal_forecast import cycles, decision, real_gain
from analysis.cassette_presignal_mirror import PAIRS, pair_model, phase_read
from analysis.cassette_synchrony import CLOCKS, PRIOR, directions, estimate, rate_weights, weights
from simulations.cassette_frame_null import FREQUENCY, unit


METHODS = ('bridge', 'stacked', 'late_null', 'carrier', 'span12', 'span6', 'span48', 'oracle')
CHANGES = dict(stable=('second', 'second'), onset=('zero', 'second'),
               removed=('second', 'zero'), swapped=('first', 'second'))
SCALAR = ('bridge', 'stacked', 'late_null', 'scalar', 'span12', 'oracle')
AFFINE = ('affine12', 'affine48', 'known_rate')


class Model(NamedTuple):
    blank: np.ndarray
    slope: np.ndarray
    growth: np.ndarray
    maps: dict
    taps: dict
    samples_per_cycle: int = 4


def scalar_null(values, slope):
    direction = unit(slope)
    odd = values[..., 1:]
    projected = values.copy()
    projected[..., 1:] -= (odd @ direction.conj()).real[..., None] * direction
    return projected


def geometry(bank, slope, growth, taps, samples_per_cycle):
    blank, bridge, rays = pair_model(bank, 'bridge9', PAIRS['bridge9'])
    reject = block_diag(np.ones((1, 1)), complement(slope[:, None]))
    maps = dict(bridge=(bridge, rays), late_null=(reject @ bridge, rays @ reject.T),
                scalar=(bridge, scalar_null(rays, slope)),
                stacked=pair_model(bank, 'stacked', PAIRS['stacked'])[1:])
    return Model(blank, slope, growth, maps, taps, samples_per_cycle)


def models(offsets=range(4)):
    with np.load(PRIOR / 'model.npz', allow_pickle=False) as archive:
        raw = archive['nominal'], archive['derivatives']
    _, velocity, rate = directions(POST)
    taps = {layout: weights(LAYOUTS[layout]) for layout in ('span6', 'span12', 'span48')}
    taps.update(affine12=rate_weights(LAYOUTS['span12']), affine48=rate_weights(LAYOUTS['span48']))
    result = {}
    for offset in offsets:
        bank = banks(raw, 4, offset)[0]
        slope = cycles(velocity[offset::4], stride=4, offset=offset)
        growth = cycles(rate[offset::4], stride=4, offset=offset)
        result[offset] = geometry(bank, slope, growth, taps, 4)
    return result


def signals(records, offset, bits=12):
    converted, clipped = quantized(records[..., offset::4], bits)
    return cycles(converted, stride=4, offset=offset), clipped


def pickup(pair, channel_indices):
    left, right = channel_indices
    return np.stack((pair[:, 0, left], pair[:, 1, right]), axis=1)


def early_read(installed, live, layout, taps, bits=12):
    ticks = LAYOUTS[layout.replace('affine', 'span')]
    reference, clipped = quantized(prefix(installed, ticks), bits)
    readings, overloaded = quantized(prefix(live, ticks), bits)
    if taps.ndim == 2:
        return taps @ ((readings - reference)[1] - (readings - reference)[0]), clipped + overloaded
    return estimate(reference, readings, taps), clipped + overloaded


def decoder(model, calibration, method):
    kind = method if method in model.maps else 'bridge'
    encoder, rays = model.maps[kind]
    mapping = encoder @ block_diag(*(correction(model.blank, record) for record in calibration))
    slope = model.slope
    if method == 'carrier':
        slope = 2j * np.pi * FREQUENCY * 1e-6 * model.blank
    elif method in AFFINE:
        slope = np.column_stack((slope, model.growth))
    delta = mapping @ np.r_[slope, -slope] / 2
    layout = 'span12' if method == 'carrier' else method
    early_gain = 0.
    if layout in model.taps:
        operator = delta.reshape(len(delta), -1) @ np.atleast_2d(model.taps[layout])
        early_gain = 2 * np.sqrt(24.) * real_gain(operator)
    gain = np.sqrt(96. / max(2, model.samples_per_cycle)) * np.linalg.norm(mapping, ord=2) + early_gain
    return mapping, rays, delta, gain, early_gain


def read(model, calibration, observed, method, delay):
    mapping, rays, delta, gain, early_gain = decoder(model, calibration, method)
    addition = delta @ delay if method in AFFINE else delay * delta
    values = np.column_stack(observed) @ mapping.T + addition
    if method == 'scalar':
        values = scalar_null(values, model.slope)
    if method == 'stacked':
        record = decision(rays, values, gain)
    else:
        record = phase_read(values, rays, gain)
    return dict(early_gain=early_gain, **{key: record[key] for key in FIELDS if key != 'fixture'})


def evaluate(pair, models_by_offset, actual, methods=METHODS, bits=12):
    if not set(methods).issubset((*METHODS, 'scalar', *AFFINE)):
        raise ValueError('unknown reader')
    for index in range(len(pair.observed)):
        corrections = {}
        truth = np.atleast_1d(actual[index])
        rate = truth[1] if len(truth) == 2 else 0.
        for offset, model in models_by_offset.items():
            calibration, installed_clips = signals(pair.calibration[index], offset, bits)
            observed, query_clips = signals(pair.observed[index], offset, bits)
            for method in methods:
                layout = 'span12' if method == 'carrier' else method
                delay, extra, count = 0., 0, 0
                if layout in model.taps:
                    if layout not in corrections:
                        corrections[layout] = early_read(pair.installed[index], pair.early[index], layout,
                                                         model.taps[layout], bits)
                    delay, extra = corrections[layout]
                    count = 2 * model.taps[layout].shape[-1]
                elif method == 'oracle':
                    delay = truth[0]
                elif method == 'known_rate':
                    delay = np.array([truth[0], rate])
                result = read(model, calibration, observed, method, delay)
                yield dict(fixture=index, offset=offset, method=method, bits=bits, samples=72 + count,
                           clipped=installed_clips + query_clips + extra, actual_us=truth[0], actual_ppm=rate * 1000.,
                           estimate_us=np.atleast_1d(delay)[0],
                           estimate_ppm=delay[1] * 1000. if method in AFFINE else 0., **result)


def replay_readers(pair, delays, models_by_offset):
    for clock, indices in CLOCKS.items():
        chosen = pair._replace(early=pickup(pair.early, indices), observed=pickup(pair.observed, indices))
        actual = (indices[1] - indices[0]) * delays
        for row in evaluate(chosen, models_by_offset, actual):
            yield dict(clock=clock, **row)


def switch(pair, delays, models_by_offset):
    for change, (first, last) in CHANGES.items():
        early, late = CLOCKS[first], CLOCKS[last]
        chosen = pair._replace(early=pickup(pair.early, early), observed=pickup(pair.observed, late))
        actual = (late[1] - late[0]) * delays
        for row in evaluate(chosen, models_by_offset, actual, SCALAR):
            yield dict(change=change, **row)