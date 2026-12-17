"""R410. Enclose continuous elastic contact duration and displacement together."""

from math import factorial

import numpy as np
from scipy.fft import dct

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_strike as strike
from simulations.cassette_cyclefold import PERIOD, POLES, STEPS
from simulations.cassette_fiducial import kernel
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


PROBES = (.95, .964, .981, 1., 1.012, 1.043, 1.05)


def nodes(count):
    return 1 + .05 * np.cos(np.pi * (np.arange(count) + .5) / count)


def hull(samples):
    coeff = dct(samples, type=2, axis=0) / len(samples)
    center = coeff[0] / 2
    radius = abs(coeff[1:]).sum(axis=0)
    return center - radius, center + radius


def spectral(guide, count, gain, wake, times, starts):
    width = strike.DURATION
    frequency = abs(guide.rates)
    coefficient = (width * np.pi * 2. ** (1 - count) / float(factorial(count + 2)))
    source = coefficient * (frequency * .05 * width) ** count
    terms = 2 * gain * source * abs(guide.transfer) / guide.period
    orders = np.array([10 * (terms * (frequency / guide.omega) ** order).sum() for order in range(4)])
    basis = np.vander(POLES, N=4, increasing=True)
    continuation = np.linalg.solve(basis, np.exp(np.outer(POLES, times * guide.omega))).real.T
    stretch = np.exp(2 * (wake - starts.min() + 5e-6 + max(times)) / guide.period)
    return orders, stretch * (orders[0] + abs(continuation) @ orders)


def timing_hulls(guide, count, divisions, gain, wake, times, clocks):
    ratios = nodes(count)
    pad = np.zeros((len(clocks), len(times), len(clocks[0])))
    samples = np.empty((len(clocks), count, 10 * divisions + 1, *pad.shape[1:]))
    for index, ratio in enumerate(ratios):
        pulse = guide.impulse('half', strike.DURATION * ratio)
        for setting, starts in enumerate(clocks):
            samples[setting, index], error = edge.continuous({ratio: pulse}, wake, times, gain, starts, divisions)
            np.maximum(pad[setting], error, out=pad[setting])
    for setting, starts in enumerate(clocks):
        orders, residual = spectral(guide, count, gain, wake, times, starts)
        lower, upper = hull(samples[setting])
        timing = np.sqrt(2 * count - 1) * pad[setting]
        radius = timing + residual[:, None]
        yield dict(ratios=ratios, orders=orders, spectral=residual, timing=timing,
                   lower=lower - radius, upper=upper + radius)


def paired(guide, count, divisions, gain, wake, times, clocks):
    for grid in timing_hulls(guide, count, divisions, gain, wake, times, clocks):
        yield dict(grid, lower=grid['lower'].min(axis=0), upper=grid['upper'].max(axis=0))


def certify(intervals, extra, reader=edge.READER):
    smallest, largest = intervals['lower'], intervals['upper']
    maximum = np.maximum(abs(smallest), abs(largest))
    guard = maximum.sum(axis=1)
    own = smallest[reader.picks, fid.AGES]
    other = guard[reader.picks] - maximum[reader.picks, fid.AGES]
    limits = np.stack((other, np.minimum(own * fid.MINIMUM, own) - other))
    result = fid.grade(limits, guard, reader.levels, fid.NOISE + extra)
    return dict(spectral=intervals['spectral'].max() * smallest.shape[1],
                timing=intervals['timing'].sum(axis=1).max(), extra=extra, **result)


def challenge(steps=STEPS, device=None, cutoff=LOWPASS, wake=loss.WAKE, times=SAMPLES,
              gain=fid.GAIN, starts=-PERIOD * fid.HISTORY, spacing=PERIOD, divisions=(1, 2)):
    if device is None:
        device = loss.device(*edge.NOMINEE)
    count = {STEPS: 32, 2 * STEPS: 48}[steps]
    guide = kernel(device, cutoff, steps)
    extra = strike.charge(device, gain, wake, strike.RATIOS, 5e-6, spacing)
    probes = []
    for index, ratio in enumerate(PROBES):
        pulse = guide.impulse('half', ratio * strike.DURATION)
        displacement = 5e-6 * np.cos((fid.HISTORY + 1) * (index + .5))
        displacement[0] /= 5.
        probes.append(gain / ratio * pulse.sample((starts + displacement)[strike.ORDER], times, wake))
    probes = np.stack(probes)
    for pieces in divisions:
        intervals, = paired(guide, count, pieces, gain, wake, times, (starts,))
        slack = min((probes - intervals['lower']).min(), (intervals['upper'] - probes).min())
        if slack < -1e-11:
            raise ValueError('direct non-node duration escaped interpolation')
        result = certify(intervals, extra)
        yield dict(steps=steps, nodes=count, divisions=pieces, slack=slack, **result), intervals