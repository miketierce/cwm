"""R350. Finite tensioned beam with zero end moment, two supports and two loaded ports."""

from typing import NamedTuple

import numpy as np
from scipy import signal
from scipy.interpolate import CubicSpline

from simulations.cassette_flight import RATE, SLOT
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import LAG, SPEED
from simulations.cassette_rendezvous_causal import HORIZON, PERIODS, STEPS, Trace, launch
from simulations.cassette_rendezvous_filament import Filament
from simulations.cassette_rendezvous_shape import coefficients


TICK = SPEED / RATE
LOADED = Filament(10., SPEED, 30., (1., 1.), (.02, .02))


class Segment(NamedTuple):
    line: Filament = LOADED
    left: float = 2 * LAG * TICK
    gap: float = 23 * TICK
    right: float = 2 * LAG * TICK
    compliance_us: tuple = (0., 0.)
    end_drag: tuple = (0., 0.)

    @property
    def length(self):
        return self.left + self.gap + self.right


def branches(line, rates):
    product = rates * (rates + 2 * line.damping)
    if not line.beta:
        root = np.sqrt(product)
        yield root / line.speed, rates / root, 1., root / rates
        return
    discriminant = np.sqrt(line.speed ** 4 - 4 * line.beta ** 2 * product)
    slow = np.sqrt(2 * product / (line.speed ** 2 + discriminant))
    fast = np.sqrt((line.speed ** 2 + discriminant) / (2 * line.beta ** 2))
    for root, other, sign in ((slow, fast, 1.), (fast, slow, -1.)):
        weight = sign * line.speed * rates / (discriminant * root)
        profile = other ** 2 / (other ** 2 - root ** 2)
        traction = root * (line.beta * other) ** 2 / (line.speed * rates)
        yield root, weight, profile, traction


def mobility(segment, rates):
    line, left, gap, right, compliance, losses = segment
    rates = np.asarray(rates, complex)
    if (not np.isfinite(rates).all() or np.any(rates.real <= 0.)
            or not np.isfinite([line.speed, line.diameter_um, line.damping, left, gap, right]).all()
            or min(line.speed, left, gap, right) <= 0. or min(line.diameter_um, line.damping) < 0.):
        raise ValueError('invalid guide or contour')
    for pair in (line.mass_us, line.drag, compliance, losses):
        if len(pair) != 2 or not np.isfinite(pair).all() or min(pair) < 0.:
            raise ValueError('expected two passive terminations or loads')
    pickup = source = mutual = 0.
    diagonal = coupling = 0.
    first_left = first_right = last_left = last_right = 0.
    for root, weight, profile, traction in branches(line, rates):
        def factor(distance):
            return -np.expm1(-2 * root * distance)

        denominator = factor(segment.length)
        near, far = factor(left), factor(right)
        other_left, other_right = factor(left + gap), factor(right + gap)
        pickup += weight * near * other_right / denominator
        source += weight * other_left * far / denominator
        mutual += weight * np.exp(-root * gap) * near * far / denominator
        if any(compliance):
            shape = profile / denominator
            first_left += shape * np.exp(-root * left) * other_right
            first_right += shape * np.exp(-root * (gap + right)) * near
            last_left += shape * np.exp(-root * (left + gap)) * far
            last_right += shape * np.exp(-root * right) * other_left
            diagonal += shape * traction * (2 - denominator)
            coupling -= 2 * shape * traction * np.exp(-root * segment.length)
    if any(compliance):
        time_left, time_right = (rates * duration * 1e-6 for duration in compliance)
        adm_left = time_left / (1 + time_left * (diagonal + losses[0]))
        adm_right = time_right / (1 + time_right * (diagonal + losses[1]))
        cross = -coupling * adm_left * adm_right
        multiplier = 2 / (1 + coupling * cross)

        def released(start, end, other_start, other_end):
            return multiplier * (adm_left * start * other_start + adm_right * end * other_end
                                 + cross * (start * other_end + end * other_start))

        pickup += released(first_left, first_right, first_left, first_right)
        source += released(last_left, last_right, last_left, last_right)
        mutual += released(first_left, first_right, last_left, last_right)
    first, last = (rates * duration * 1e-6 + loss for duration, loss in zip(line.mass_us, line.drag))
    minor = pickup * source - mutual ** 2
    determinant = 1 + first * pickup + last * source + minor * first * last
    values = np.empty(rates.shape + (2, 2), complex)
    values[..., 0, 0] = (pickup + last * minor) / determinant
    values[..., 1, 1] = (source + first * minor) / determinant
    values[..., 0, 1] = values[..., 1, 0] = mutual / determinant
    if not np.isfinite(values).all():
        raise ValueError('nonfinite finite-guide response')
    return values


def waves(segment, shapes, cutoff=LOWPASS, steps=STEPS, periods=PERIODS):
    def response(rates):
        return mobility(segment, rates)[None, ..., 0, 1]

    yield from transform(response, shapes, cutoff, steps, periods)


def transform(response, shapes, cutoff, steps, periods):
    if periods <= HORIZON or steps < 16 or cutoff <= 0.:
        raise ValueError('invalid transform grid')
    count, period = periods * steps, periods * SLOT
    shift = 24. / period
    rates = shift + 2j * np.pi * np.fft.rfftfreq(count, SLOT / steps)
    omega = 2 * np.pi * cutoff
    poles = signal.butter(4, 1., analog=True, output='zpk')[1]
    scaled = rates / omega
    kernel = response(rates) / np.polyval(np.poly(poles), scaled)
    time = np.arange(steps * HORIZON + 1) * (SLOT / steps)
    scale = np.exp(shift * time) * (count / period)
    for pulse in shapes:
        source = coefficients(pulse) if isinstance(pulse, str) else pulse
        if np.ndim(source) == 1:
            spectrum = launch(source, rates) * kernel
        elif np.ndim(source) == 2 and len(source) == len(kernel):
            spectrum = np.stack([launch(row, rates) for row in source]) * kernel
        else:
            raise ValueError('source must match the active ports')
        values = np.zeros((2, 4, len(time)))
        for order in range(4):
            signals = np.fft.irfft(spectrum * scaled ** order, n=count, axis=-1)
            values[:len(kernel), order] = signals[:, :len(time)] * scale
        yield Trace(CubicSpline(time, values, axis=-1, extrapolate=False), poles, omega)