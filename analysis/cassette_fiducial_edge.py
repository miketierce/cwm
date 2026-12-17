"""R409. Local force threshold, origin ambiguity and continuous arrival intervals."""

import numpy as np

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_strike as strike
from simulations.cassette_cyclefold import PERIOD, POLES, STEPS
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


ADVANCE_US = .8
THRESHOLD = .010
EDGE_ERROR = fid.OFFSET + fid.NOISE
APERTURE_US = .05
BLANK_US = 250.
NOMINEE = (.5, 180.)
READER = strike.Reader(10, np.array([26, 19, 12, 5]), np.array([111, 55, 27, 13]))


def ambiguity():
    """Identical absolute force, but a different most recent pitch at an asynchronous query."""
    for phase in (-1., 1.):
        pitch = phase * 1e-6 - PERIOD
        onset = pitch - phase * 1e-6
        latest = pitch + PERIOD * np.floor(-pitch / PERIOD)
        age = int(np.rint((latest - pitch) / PERIOD))
        yield dict(phase_us=phase, displacement_us=-phase, onset_us=onset * 1e6,
                   last_pitch_us=latest * 1e6, word=' '.join(map(str, (fid.AGES == age).astype(int))))


def crossing(level, ratio, strength, gain, disturbance):
    value = (level - disturbance) * strike.CAPTURE_SPAN * ratio / (strength * gain)
    if not 0. < value < 1.:
        raise ValueError('no guaranteed isolated rising edge')
    return 1e6 * strike.DURATION * ratio * np.arcsin(value) / np.pi


def edges():
    for level, advance in ((THRESHOLD, ADVANCE_US), (THRESHOLD, 0.), (.05, ADVANCE_US), (.005, ADVANCE_US)):
        false = level <= EDGE_ERROR
        row = dict(level=level, advance_us=advance, false_possible=int(false), earliest_us=None,
                   latest_us=None, residual_us=None, rearmed=0, passed=0)
        if not false:
            earliest = crossing(level, min(strike.RATIOS), 1., 1.02, EDGE_ERROR) - APERTURE_US
            latest = crossing(level, max(strike.RATIOS), fid.MINIMUM, .98, -EDGE_ERROR) + APERTURE_US
            residual = max(abs(earliest - advance), abs(latest - advance))
            rearmed = strike.DURATION * max(strike.RATIOS) * 1e6 < BLANK_US < PERIOD * 1e6 - 4. - latest
            row.update(earliest_us=earliest, latest_us=latest, residual_us=residual, rearmed=int(rearmed),
                       passed=int(rearmed and residual <= 1. and advance < loss.WAKE * 1e6))
        yield row


def curvature(wave, order, center, radius):
    """Bound |d^2/dt^2| by the convex hull of local quintic spline differences."""
    spacing = wave.spacing
    start = np.floor((center - radius) / spacing).astype(int) - 3
    count = int(np.ceil(2 * np.max(radius) / spacing)) + 8
    values = np.take(wave.spline[order], start[..., None] + np.arange(count), mode='wrap')
    shift = 2. / wave.period
    first = np.diff(values, axis=-1) / spacing
    second = np.diff(first, axis=-1) / spacing
    bound = (shift ** 2 * abs(values).max(axis=-1) + 2 * shift * abs(first).max(axis=-1)
             + abs(second).max(axis=-1))
    return np.exp(shift * (center + radius)) * bound


def interpolation(wave, ages, times, radius, step):
    if step <= 0. or np.min(ages - radius) <= 0. or (ages + radius).max() + max(times) >= wave.period:
        raise ValueError('outside continuous contact window')
    basis = np.vander(POLES, N=4, increasing=True)
    continuation = np.linalg.solve(basis, np.exp(np.outer(POLES, times * wave.omega))).real.T
    full = curvature(wave, 0, ages + times[:, None], radius)
    initial = np.stack([curvature(wave, order, ages, radius) for order in range(4)])
    return (full + abs(continuation) @ initial) * (step ** 2 / 8)


def continuous(pulses, wake=loss.WAKE, times=SAMPLES, gain=fid.GAIN, starts=-PERIOD * fid.HISTORY,
               subdivisions=1):
    if subdivisions < 1 or not isinstance(subdivisions, int):
        raise ValueError('need a positive integer subdivision')
    if not 5 <= len(starts) <= len(strike.ORDER):
        raise ValueError('need the strike and four prior opportunities')
    centers = starts[strike.ORDER[:len(starts)]]
    radius = np.full(len(centers), 5e-6)
    radius[4] = 1e-6
    step = 1e-6 / subdivisions
    offsets = np.arange(-5 * subdivisions, 5 * subdivisions + 1) * step
    grid = centers + np.clip(offsets[:, None], -radius, radius)
    matrices, bounds = [], []
    for ratio, pulse in pulses.items():
        samples = pulse.sample(grid.ravel(), times, wake).reshape(len(times), *grid.shape)
        matrices.append(samples.swapaxes(0, 1) * (gain / ratio))
        bounds.append(interpolation(pulse, wake - centers, times, radius, step) * (gain / ratio))
    return np.concatenate(matrices), np.maximum.reduce(bounds)


def certificate(bank, bounds, extra, reader=READER):
    edges, guard = fid.envelope(bank, reader.picks)
    pad = bounds.sum(axis=1)
    adjustment = pad[reader.picks] * np.array([[1.], [-1.]])
    raw = fid.grade(edges, guard, reader.levels, fid.NOISE + extra)
    result = fid.grade(edges + adjustment, guard + pad, reader.levels, fid.NOISE + extra)
    return dict(grid_margin=raw['margin_codes'], grid_peak=raw['peak'], interpolation=pad.max(),
                extra=extra, **result), dict(guard=guard, edges=edges, pad=pad)


def check_nominal(steps=STEPS):
    device = loss.device(*NOMINEE)
    pulses = strike.waves(device, LOWPASS, steps)
    extra = strike.charge(device, fid.GAIN, loss.WAKE, strike.RATIOS, 5e-6)
    for subdivisions in (1, 2, 4):
        bank, bounds = continuous(pulses, subdivisions=subdivisions)
        row, arrays = certificate(bank, bounds, extra)
        yield dict(steps=steps, subdivisions=subdivisions, **row), dict(bank=bank, bounds=bounds, **arrays)