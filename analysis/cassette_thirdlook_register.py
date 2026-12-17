"""R397. Four strengths from a frozen matrix or one recirculating pilot pulse."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold_control import Observation
from analysis.cassette_cyclefold_reader import HISTORY, RANGE
from analysis.cassette_cyclefold_running import ALLOWANCE, score
from analysis.cassette_cyclefold_validation import pickup
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import ERROR, adc
from analysis.cassette_stencil_service import finite
from analysis.cassette_thirdlook_depth import STRENGTHS
from analysis.cassette_thirdlook_design import Design
from analysis.cassette_thirdlook_walk import AGES, compile_windows, impulse, layout
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, decay, response
from simulations.cassette_flight import SLOT


NOMINEE = (7, 17, 240.)
SCHEDULE = np.array([2, 10, 17, 24])
QUIET = 64
SEEDS = tuple(range(20261307, 20261314))


class Decoder(NamedTuple):
    picks: np.ndarray
    inverse: np.ndarray
    radius: np.ndarray


def nominated():
    device = layout(*NOMINEE)
    matrix, span, extra = impulse(device, full=True)
    _, _, presence = compile_windows(matrix, span, extra)
    return Design(device, presence), matrix, extra


def fixed(matrix, extra, picks):
    _, fit = score(matrix[picks], STRENGTHS, extra, 0.)
    return Decoder(picks, fit.inverse, np.zeros((4, 4)))


def pilot(signal, picks=SCHEDULE):
    if len(picks) != len(AGES) or signal.peak >= RANGE:
        raise ValueError('pilot unavailable')
    channels = signal.matrix[picks]
    voltage = channels[:, :4]
    after = np.column_stack([abs(channels[:, QUIET + 1 + age:]).sum(axis=1) for age in AGES])
    uncertainty = after + signal.uncert + NOISE
    codes = adc(voltage)
    low, high = adc(voltage - uncertainty), adc(voltage + uncertainty)
    radius = np.maximum(codes - low, high - codes)
    inverse = np.linalg.inv(codes)
    return Decoder(picks, inverse, radius), np.stack((codes, low, high))


def enclosure(inverse, radius, matrix, extra):
    feedback = abs(inverse) @ radius if radius.any() else np.zeros((4, 4))
    spectral = max(abs(np.linalg.eigvals(feedback)))
    if not spectral < 1.:
        raise ValueError('uncertified pilot inverse')
    residual = inverse @ matrix - STRENGTHS
    ordinary = abs(residual).sum(axis=1) + (ERROR + extra) * abs(inverse).sum(axis=1)
    interval = np.linalg.solve(np.eye(4) - feedback, ordinary + feedback.sum(axis=1))
    return interval, ordinary, residual, spectral


def evaluate(decoder, signal, record):
    picks, inverse, radius = decoder
    end = 1e6 * (signal.wake + signal.times[picks].max())
    outcome = dict(reads=len(picks), peak=signal.peak, latest_us=end, extra=signal.uncert,
                   overload=int(signal.peak >= RANGE), passed=0, failed=0, realized=None, corner=None,
                   correct=None, upper=None, center=None, spectral=None, worst=None, recent=None, old=None,
                   electronics=None, pilot_cost=None)
    if outcome['overload']:
        return outcome, None
    matrix = signal.matrix[picks]
    limits, ordinary, residual, spectral = enclosure(inverse, radius, matrix, signal.uncert)
    upper = limits.max()
    index = int(limits.argmax())
    history = np.sign(residual)
    noise = NOISE * np.sign(inverse)
    codes = adc(history @ matrix.T + noise)
    errors = abs(codes @ inverse.T - history[:, :4])
    selected = int(np.unravel_index(errors.argmax(), errors.shape)[0])
    sample = adc(matrix @ record.strengths + record.fixture.noise[picks])
    answer = inverse @ sample
    actual = abs(answer - record.strengths[:4]).max()
    if max(actual, errors.max()) > upper + 1e-9:
        raise ValueError('unbounded register response')
    outcome.update(passed=int(upper <= TOLERANCE and end <= 1000.), failed=int(max(errors.max(), actual) > TOLERANCE),
                   realized=actual, corner=errors.max(), correct=int(actual <= TOLERANCE), upper=upper,
                   center=ordinary.max(), spectral=spectral, worst=index, recent=abs(residual[index, :4]).sum(),
                   old=abs(residual[index, 4:]).sum(), electronics=(ERROR + signal.uncert) * abs(inverse[index]).sum(),
                   pilot_cost=upper - ordinary[index])
    return outcome, dict(history=history[selected], noise=noise[selected], adverse=codes[selected], sample=sample,
                         answer=answer)


def installation(record, level, design, steps=STEPS):
    device, program = design
    as_built, ratio = finite(record.fixture, level, False, device)
    errors = record.fixture.errors(False)
    actual = as_built._replace(line=as_built.line._replace(damping=device.line.damping * (1 + errors.damping)))
    gain, cutoff, wake, times = pickup(record, False)
    wave = response(actual, cutoff, steps)
    factor = gain * ratio / program.span
    proof = decay(actual)
    for phase in ('stationary', 'wander'):
        varying = phase == 'wander'
        spacing = record.interval(1) - .25e-6 if varying else PERIOD
        shift = .25e-6 if varying else 0.
        offsets = record.starts(1) if varying else -HISTORY * PERIOD
        timing = times + record.fixture.initial.jitter_us * 1e-6 if varying else times
        prior = proof.tail(wake + LAPS * spacing - SLOT - shift, spacing)
        uncertainty = (prior + proof.alias(wave.period, shift, LAPS, wake) + ALLOWANCE) * factor
        yield phase, Observation(wave.sample(offsets, timing, wake) * factor, uncertainty, wake, timing)