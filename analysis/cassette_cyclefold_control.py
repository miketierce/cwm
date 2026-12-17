"""R374. Strong controls for the same pulse train, not digital emulation of the cavity."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold_age import THROUGH
from analysis.cassette_cyclefold_reader import HISTORY, LEVEL, MISSING, RANGE, Reader
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR, adc
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_stencil_layout import MARGIN
from simulations.cassette_cyclefold import LAPS, PERIOD, POLES, RESIDUES
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


LAMBDA = -np.log(THROUGH) / PERIOD
ADDRESS = 5
PRECISION = 2 ** 15
RATIO_CODE = int(np.rint(THROUGH * PRECISION))
RATIO = RATIO_CODE / PRECISION
EVENTS = 64


class Observation(NamedTuple):
    matrix: np.ndarray
    uncert: float
    wake: float
    times: np.ndarray

    @property
    def peak(self):
        return np.linalg.norm(self.matrix, ord=np.inf) + self.uncert + NOISE


def pulse_area(rate):
    frequency = 2 * np.pi / SLOT
    return .5 * np.expm1(rate * SLOT) * frequency ** 2 / (rate ** 2 + frequency ** 2)


def settling(rate, times, cutoff):
    poles = POLES * 2 * np.pi * cutoff
    residues = RESIDUES * 2 * np.pi * cutoff
    impulse = np.exp(np.outer(times, poles)) - np.exp(-rate * times)[:, None]
    return (impulse @ (residues / (poles + rate))).real


def leaky_reader():
    profile = settling(LAMBDA, SAMPLES, LOWPASS)
    output = pulse_area(LAMBDA) * np.exp(-LAMBDA * WAKE) * profile / (1 - THROUGH)
    span = MARGIN * abs(output).max()
    return Reader(np.array([ADDRESS]), np.array([span / output[ADDRESS]]), span)


def leaky(starts, rate=LAMBDA, gain=1., cutoff=LOWPASS, wake=WAKE, times=SAMPLES, earliest_spacing=PERIOD):
    if (rate <= 0. or earliest_spacing <= 0. or len(starts) != LAPS or not np.isfinite(starts).all()
            or np.max(starts) + SLOT >= wake or np.any(np.diff(starts) > -earliest_spacing + 1e-12)):
        raise ValueError('expected a completed pulse and ordered earlier turns')
    scale = gain / leaky_reader().span
    voltage = scale * pulse_area(rate) * settling(rate, times, cutoff)
    state = np.exp(rate * (starts - wake))
    previous = state[-1] / np.expm1(rate * earliest_spacing)
    return Observation(np.outer(voltage, state), abs(voltage).max() * previous, wake, times)


def streaming(samples):
    words = np.rint(samples * 2 ** (BITS - 1)).astype(np.int64)
    if words.min() < -2048 or words.max() >= 2048:
        raise ValueError('invalid direct input words')
    state = 0
    for word in words[::-1]:
        current = int(word) * 16
        state = current + round((state - current) * RATIO_CODE / PRECISION)
    return SPAN * state / PRECISION


def digital(pulse_us, jitter_us, gain, history, noise):
    phase = .5 + (jitter_us - pulse_us) * (1e-6 / SLOT)
    if np.max(abs(phase - .5)) >= .5:
        raise ValueError('pulse outside phase marker')
    response = (gain / SPAN) * np.sin(np.pi * phase) ** 2
    headroom = abs(response).max() + NOISE
    if headroom >= RANGE:
        raise ValueError('direct overload')
    impulse = SPAN * (1 - RATIO) * RATIO ** HISTORY
    signal_error = abs(impulse * response - LEVEL).sum()
    capture_error = abs(impulse).sum() * ERROR
    rounding = SPAN * .5 / (PRECISION * (1 - RATIO))
    earlier = SPAN * RATIO ** LAPS + MISSING
    upper = signal_error + capture_error + rounding + earlier
    codes = adc(response * history + noise)
    answer = streaming(codes)
    realized = abs(answer - LEVEL @ history)
    if realized > upper + 1e-10:
        raise ValueError('fixed point bound')
    return dict(peak=headroom, mismatch=signal_error, conversion=capture_error, rounding=rounding, earlier=earlier,
                upper=upper, answer=answer, realized=realized, passed=int(upper <= TOLERANCE)), codes


def calibration(reader, reference, turns=EVENTS):
    inverse = reader.inverse
    if turns == 0:
        return np.ones(3), np.zeros((3, len(inverse)))
    if not 0 < turns <= LAPS or reference.peak >= RANGE:
        raise ValueError('unavailable calibration')
    matrix = reference.matrix[reader.indices]
    center = matrix[:, :turns].sum(axis=1)
    radius = abs(matrix[:, turns:]).sum(axis=1) + reference.uncert + NOISE
    codes = adc(center + np.array([1., 0., -1.])[:, None] * np.sign(inverse) * radius)
    measured = codes @ inverse
    if measured.min() <= 0. or np.any(np.diff(measured) > 1e-12):
        raise ValueError('nonpositive calibration interval')
    return 1. / measured, codes


def service(reader, reference, live, history, noise, turns=EVENTS):
    peak = max(live.peak, reference.peak if turns else 0.)
    end = (live.wake + live.times[reader.indices].max()) * 1e6
    result = dict(pilot_turns=turns, reads=len(reader.indices), peak=peak, latest_us=end, overload=int(peak >= RANGE),
                  minimum=None, factor=None, maximum=None, upper=None, mismatch=None, electronics=None,
                  omitted=None, answer=None, realized=None, corner=None, failed=0, passed=0)
    if peak >= RANGE:
        return result, None
    scales, pilot = calibration(reader, reference, turns)
    matrix = live.matrix[reader.indices]
    decoders = scales[:, None] * reader.inverse
    residual = decoders @ matrix - LEVEL
    mismatch = abs(residual).sum(axis=1)
    amplification = abs(decoders).sum(axis=1)
    limits = mismatch + (live.uncert + ERROR) * amplification + MISSING
    index = 2 * int(limits[2] > limits[0])
    upper = limits[index]
    capture = adc(matrix @ history + noise[reader.indices])
    answer = decoders[1] @ capture
    realized = abs(answer - LEVEL @ history)
    bad_history = np.sign(residual[1])
    bad_noise = NOISE * np.sign(decoders[1])
    bad_capture = adc(matrix @ bad_history + bad_noise)
    corner = abs(decoders[1] @ bad_capture - LEVEL @ bad_history)
    if max(limits[1], realized, corner) > upper + 1e-8:
        raise ValueError('pilot level did not bound live result')
    result.update(minimum=scales[0], factor=scales[1], maximum=scales[2], upper=upper, mismatch=mismatch[index],
                  electronics=ERROR * amplification[index], omitted=live.uncert * amplification[index] + MISSING,
                  answer=answer, realized=realized, corner=corner, failed=int(max(realized, corner) > TOLERANCE),
                  passed=int(upper <= TOLERANCE and end <= 1000.))
    return result, dict(pilot=pilot, capture=capture, corner=bad_history, noise=bad_noise, adverse=bad_capture)