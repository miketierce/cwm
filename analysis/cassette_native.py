"""R155. Receiver controls for a framed, already present 72-136 kHz waveform."""

import numpy as np

from simulations.cassette_delay_compare import HIGH, LEVEL, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, TONES, WINDOW
from simulations.cassette_lifetimes import TAP
from simulations.cassette_native import (
    EARLY, GRID, LATE, POINTS, RATE as COUNTER_RATE, Alternating, guard, norm, score,
)


RATE = 140000
SAMPLES = round(RATE * WINDOW)
BINS = np.rint((RATE - TONES) * WINDOW).astype(int)
LSB = 2 / 128
PHASES = 2 * np.pi * np.arange(32) / 32
ROOTS = np.exp(-2j * np.pi * np.arange(SAMPLES) / SAMPLES)
COEFFICIENTS = (np.rint(32767 * ROOTS.real) + 1j * np.rint(32767 * ROOTS.imag)) / 32767
PATHS = ('counter', 'fft', 'bin_fft', 'early_counter', 'early_fft', 'late_fft')
SEED = 20261215


def samples(frequency, gain=1., phase=0., start=0.):
    """Stimulus only. The receiver is given the real samples, not these arguments."""
    frequency, gain, phase = np.broadcast_arrays(frequency, gain, phase)
    time = start + np.arange(SAMPLES) / RATE
    return gain[..., None] * np.cos(2 * np.pi * frequency[..., None] * time + phase[..., None])


def spectrum(waves):
    if waves.shape[-1] != SAMPLES:
        raise ValueError('one complete aperture required')
    return 2 * abs(np.fft.rfft(waves, axis=-1)[..., BINS]) / SAMPLES


def count_edges(waves):
    size = waves.shape[-1]
    if size not in (SAMPLES, POINTS):
        raise ValueError('unknown one-millisecond grid')
    signs = waves >= 0
    count = np.count_nonzero(signs != np.roll(signs, 1, axis=-1), axis=-1)
    if size == SAMPLES:
        return BINS[0] - count // 2
    return count // 2 - round(TONES[0] * WINDOW)


def quantize(waves):
    return np.clip(np.rint(waves / LSB), -128, 127) * LSB


def decode(waves, method):
    if method == 'fft':
        values = spectrum(quantize(waves))
        return np.where(values.max(axis=-1) > .5, values.argmax(axis=-1), -1)
    if method == 'counter':
        ids = count_edges(waves)
        return np.where((ids >= 0) & (ids < len(TONES)), ids, -1)
    raise ValueError('unknown receiver')


def previous_bin(waves, previous):
    """Examine one spectral coefficient using only the last decoded ID."""
    if waves.shape[-1] != SAMPLES or np.any(previous < 0) or np.any(previous >= len(BINS)):
        raise ValueError('invalid previous-tone read')
    indices = BINS[previous][..., None] * np.arange(SAMPLES) % SAMPLES
    coefficient = (COEFFICIENTS[indices] * quantize(waves)).sum(axis=-1)
    return 2 * abs(coefficient) / SAMPLES > .5


def error_limits():
    """A sampled RMS bound controls every Fourier bin and each individual sign test."""
    spectral = ALLOWANCE + LSB / np.sqrt(2.)
    root_error = 2 * 2. / (np.sqrt(2.) * 32767)
    for rate in (RATE, COUNTER_RATE):
        size = round(rate * WINDOW)
        perturbation = ALLOWANCE * np.sqrt(size / 2)
        folded = np.minimum(TONES, rate - TONES)
        step = 2 * np.pi * folded / rate
        distance = np.minimum(step, np.pi - step)
        margin = LOW * np.sin(distance / 2) - perturbation
        yield dict(rate=rate, samples=size, point_error=perturbation, min_sign_margin=margin.min(),
                   certified_tones=(margin > 0).sum(), bin_error=spectral, true_lower=LOW - spectral,
                   single_bin_error=spectral + root_error,
                   peak_upper=HIGH + perturbation, clipping_free=HIGH + perturbation < 127 * LSB)


def sign_witness():
    """Flip a near-zero sign next to the highest folded bin, using only the error allowance."""
    symbol = 0
    angle = np.pi / 2 - 6 * np.pi / SAMPLES
    clean = samples(TONES[symbol], LOW, angle)
    altered = clean.copy()
    altered[0] = -.01
    return clean, altered


def challenges():
    """Counts on known-grid and deliberately violated inputs, not noise probabilities."""
    for label, delta in (('grid', 0.), ('minus_100', -100.), ('plus_100', 100.), ('plus_500', 500.),
                         ('plus_600', 600.), ('dropout', 0.), ('image', 0.)):
        tone = RATE - TONES if label == 'image' else TONES + delta
        for rate, method in ((RATE, 'counter'), (RATE, 'fft'), (COUNTER_RATE, 'counter')):
            time = np.arange(round(rate * WINDOW)) / rate
            phase = PHASES[:, None, None]
            signal = np.cos(2 * np.pi * tone[:, None] * time + phase)
            values = np.stack((LOW * signal, HIGH * signal))
            if label == 'dropout':
                values.fill(0.)
            result = decode(values, method)
            expected = np.arange(len(TONES)) if label not in ('dropout', 'image') else -1
            yield dict(test=label, offset_hz=delta, rate=rate, method=method, cases=result.size,
                       invalid=(result < 0).sum(), wrong=((result >= 0) & (result != expected)).sum(),
                       correct=(result == expected).sum())


class Frames:
    """Stimulus generator. A receiver may request a voltage interval, never its label."""

    def __init__(self, symbols, stressed):
        self.shape = symbols.shape
        self.frequency = TONES[symbols]
        rng = np.random.default_rng(SEED)
        self.gain = rng.uniform(LOW, HIGH, self.shape) if stressed else np.ones(self.shape)
        self.phase = rng.uniform(-np.pi, np.pi, self.shape) if stressed else np.zeros(self.shape)
        self.error = ALLOWANCE if stressed else 0.

    def read(self, tick, time, active):
        frequency = self.frequency[active, tick, None]
        phase = self.phase[active, tick, None]
        return self.gain[active, tick, None] * np.cos(2 * np.pi * frequency * time + phase)

    def electrical(self, tick, method, start, active):
        time = np.arange(SAMPLES) / RATE if method == 'fft' else GRID
        waves = self.read(tick, time + start, active)
        waves[:, 0] -= self.error * np.sqrt(len(time) / 2)
        return waves


def receive(source, path, model=None):
    if path not in PATHS:
        raise ValueError('unknown receiver path')
    batch, length = source.shape
    method = 'counter' if path.endswith('counter') else 'fft'
    mechanical = path.startswith(('early_', 'late_'))
    if mechanical:
        start = EARLY if path.startswith('early_') else LATE
        threshold = guard(model, start)[0]['gate']
        plant = Alternating(model, start, batch)
    ids = np.full(source.shape, -1, dtype=int)
    reuse = np.zeros_like(ids, bool)
    acquired = np.zeros_like(ids, bool)
    weak = np.zeros_like(ids, bool)
    all_blocks = np.arange(batch)
    for tick in range(length):
        buffer = None
        if path in ('bin_fft', 'late_fft'):
            buffer = source.electrical(tick, method, 0., all_blocks)
            acquired[:, tick] = True
        if tick and path == 'bin_fft':
            reuse[:, tick] = previous_bin(buffer, ids[:, tick - 1])
        if mechanical and tick:
            old = plant.read()
            taps = source.read(tick, start + np.r_[-TAP, GRID], all_blocks)
            agreement = score(old, taps)
            weak[:, tick] = (norm(old) + source.error <= threshold) | ~np.isfinite(agreement)
            reuse[:, tick] = ~weak[:, tick] & (agreement + source.error > LEVEL)
        if tick:
            same = reuse[:, tick]
            ids[same, tick] = ids[same, tick - 1]
        need = np.flatnonzero(~reuse[:, tick])
        if len(need):
            if buffer is None:
                opening = EARLY + WINDOW if mechanical and tick else 0.
                values = source.electrical(tick, method, opening, need)
                acquired[need, tick] = True
            else:
                values = buffer[need]
            ids[need, tick] = decode(values, method)
        if (ids[:, tick] < 0).any():
            raise ValueError('invalid frame on the declared service')
        if mechanical:
            plant.write(source.read(tick, GRID, all_blocks))
    return ids, reuse, acquired, weak