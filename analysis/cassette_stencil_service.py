"""R359. One fixed three-time request, independent live records and paid calibration."""

from collections import defaultdict
from typing import NamedTuple

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous import bound
from analysis.cassette_rendezvous_challenge import motion, physical
from analysis.cassette_rendezvous_return import MULTIPLIERS
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_stencil_echo import AGO, TARGET, WEIGHTS
from analysis.cassette_stencil_validation import LIMIT, STEPS
from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import waves
from simulations.cassette_stencil_rail import pickups, returns


PILOT = np.sign(TARGET).sum(axis=0)
RINGS = dict(ring=1.5, peak=2.)
POSITIONS = AGO.ravel() + 26


class Observation(NamedTuple):
    inverse: np.ndarray
    matrix: np.ndarray
    peak: float
    latest_us: float
    indices: np.ndarray


def direct(case, live, ticks):
    errors = case.errors(live)
    jitter = np.r_[errors.jitter_us, case.extra_us[0] if live else 0.]
    instants = np.arange(-26, 4) * SLOT + ticks / RATE + jitter * 1e-6
    starts = INDICES * SLOT + errors.input_us * 1e-6
    phase = np.clip((instants[:, None] - starts) / SLOT, 0., 1.)
    raw = np.sin(np.pi * phase) ** 2 * (1 + errors.gains[0]) * (1 + errors.gain) / SPAN
    inverse = np.kron(np.eye(4), WEIGHTS) * (SPAN / np.sin(np.pi * ticks / 4.) ** 2)
    return Observation(inverse, raw[POSITIONS], np.linalg.norm(raw, ord=np.inf) + NOISE,
                       instants[-1] * 1e6, POSITIONS)


def finite(case, level, live, segment):
    errors = case.errors(live)
    ports, _, ratio = physical(errors)
    inertia = np.array([ports.pickup_us, ports.line.mass_us[0]])
    drag = np.array([ports.pickup_drag, ports.line.drag[0]]) / .02
    line = ports.line._replace(mass_us=tuple(inertia * segment.line.mass_us), drag=tuple(drag * segment.line.drag))
    first, second = errors.position_um * 1e-6
    ends, losses = case.ends(level, live, segment.compliance_us)
    actual = segment._replace(line=line, left=segment.left + first, gap=segment.gap + second - first,
                              right=segment.right - second, compliance_us=tuple(ends / ratio),
                              end_drag=tuple(losses * ratio))
    return actual, ratio


def rail(case, level, live, nominal):
    errors = case.errors(live)
    ports, _, ratio = physical(errors)
    first, second = errors.position_um * 1e-6
    inner = case.inner_um * 1e-6
    ends, losses = case.ends(level, live)
    actual = nominal._replace(ports=ports._replace(opposed=False), end=nominal.end + inner,
                              near=nominal.near + first - inner, far=nominal.far + second - inner,
                              compliance_us=ends[0] / ratio, end_drag=losses[0] * ratio)
    return actual, ratio


def single(case, level, live, design, steps=STEPS):
    segment, span, _, fit = design
    actual, ratio = finite(case, level, live, segment)
    errors = case.errors(live)
    wave = next(waves(actual, ['ordinary'], LOWPASS * (1 + errors.cutoff), steps))
    wake = WAKE + errors.wake_us * 1e-6
    times = SAMPLES + errors.jitter_us * 1e-6
    starts = INDICES * SLOT + errors.input_us * 1e-6
    matrix = wave.sample(times, wake, starts)[0] * (ratio * (1 + errors.gains[0]) * (1 + errors.gain) / span)
    return Observation(fit.inverse, matrix, np.linalg.norm(matrix, ord=np.inf) + NOISE,
                       (wake + times[-1]) * 1e6, np.arange(len(times)))


def paired(case, live, plan, wave, ratio, electrical=False):
    errors = case.errors(live)
    times = plan.times() + errors.jitter_us[:len(plan.times())] * 1e-6
    standard = SAMPLES + errors.jitter_us * 1e-6
    if plan.inverse.shape[1] == 2 * len(SAMPLES):
        alternate = SAMPLES + (case.extra_us * 1e-6 if live else 0.)
        channels = motion(wave, np.r_[standard, alternate], errors, ratio)
        measured = plan.combine(np.stack((channels[0, :len(standard)], channels[1, len(standard):])))
        guard = measured
        times = np.r_[standard, alternate]
    else:
        channels = motion(wave, np.r_[times, standard], errors, ratio)
        if electrical:
            channels *= plan.weights[:, 0, None, None]
        guard = plan.combine(channels)
        measured = guard[:len(times)]
    end = (WAKE + times.max()) * 1e6 + errors.wake_us
    return Observation(plan.inverse, measured, np.linalg.norm(guard, ord=np.inf) + NOISE,
                       end, np.arange(len(measured)))


def observations(case, level, live, segments, plans, steps=STEPS):
    if not level:
        return {name: direct(case, live, ticks) for name, ticks in RINGS.items()}
    measurements = {name: single(case, level, live, design, steps) for name, design in segments.items()}
    groups = defaultdict(list)
    for name, plan in plans.items():
        groups[plan.rail].append(name)
    cutoff = LOWPASS * (1 + case.errors(live).cutoff)
    for nominal, names in groups.items():
        device, ratio = rail(case, level, live, nominal)
        forces = [name for name in names if name not in ('separate', 'bridge')]
        signals = returns(device, [plans[name].pulses() for name in forces], cutoff, steps)
        for name in forces:
            measurements[name] = paired(case, live, plans[name], next(signals), ratio)
        if set(names).intersection(('separate', 'bridge', 'balance')):
            received = pickups(device, cutoff, steps)
            for name in names:
                if name in ('separate', 'bridge'):
                    measurements[name] = paired(case, live, plans[name], received, ratio)
                if name == 'balance':
                    second = paired(case, live, plans[name], received, ratio, electrical=True)
                    np.testing.assert_allclose(measurements[name].matrix, second.matrix, atol=1e-9, rtol=0.)
                    measurements['electrical'] = second
    return measurements


def factors(inverse, install):
    weights = inverse.mean(axis=0)
    signed = NOISE * np.sign(weights)
    signals = install @ PILOT
    codes = adc(signals + np.array([1., 0., -1.])[:, None] * signed)
    levels = codes @ weights
    if levels.min() <= 0. or np.any(np.diff(levels) > 1e-12):
        raise ValueError('invalid calibration interval')
    return 1. / levels, codes


def assess(inverse, matrix, scales, capture, history):
    weights = scales[:, None, None] * inverse
    limits = np.array([bound(matrix, decoder, TARGET).max() for decoder in weights])
    upper = limits[::2].max()
    answer = weights[1] @ capture
    realized = abs(answer - TARGET @ history).max()
    inputs = np.sign(weights @ matrix - TARGET)
    samples = adc(inputs @ matrix.T + NOISE * np.sign(weights))
    adverse = abs(samples @ weights.swapaxes(1, 2) - inputs @ TARGET.T)
    endpoint, direction, output = np.unravel_index(adverse.argmax(), adverse.shape)
    corner = adverse.max()
    if max(realized, corner, limits[1]) > upper + 1e-8:
        raise ValueError('uncertainty interval missed a rounded answer')
    row = dict(minimum=scales[0], factor=scales[1], maximum=scales[2], upper=upper,
               lower_gain_bound=limits[0], upper_gain_bound=limits[2], realized=realized, corner=corner,
               endpoint=endpoint, direction=direction, output=output, correct=int(realized <= TOLERANCE),
               served=int(upper <= TOLERANCE), failed=int(max(realized, corner) > TOLERANCE))
    return row, answer


def service(cases, segments, plans, steps=STEPS):
    records, raw = [], defaultdict(list)
    for case in cases:
        for level in (0, *MULTIPLIERS):
            install, current = (observations(case, level, live, segments, plans, steps) for live in (False, True))
            for name, observed in current.items():
                inverse, matrix, guard, end, indices = observed
                peak = max(guard, install[name].peak)
                overload = int(peak >= LIMIT)
                reference = install[name].matrix
                scales, pilots = factors(inverse, reference)
                capture = adc(matrix @ case.history + case.noise[indices])
                key = f'{name}_{level}_'
                for label, value in dict(install=reference, matrix=matrix, pilot=pilots, capture=capture).items():
                    raw[key + label].append(value)
                if not raw[key + 'inverse']:
                    raw[key + 'inverse'].append(inverse)
                    raw[key + 'indices'].append(indices)
                for count in (0, 1):
                    result, answer = assess(inverse, matrix, scales if count else np.ones(3), capture, case.history)
                    if overload or end > 1000.:
                        result['served'] = 0
                    raw[key + f'answer{count}'].append(answer)
                    records.append(dict(plan=name, fixture=case.index, level=level, pilots=count, reads=len(matrix),
                                        latest_us=end, peak=peak, overload=overload, **result))
        if (case.index + 1) % 24 == 0:
            print('held-out curvature', case.index + 1, flush=True)
    return records, {name: np.stack(values) for name, values in raw.items()}