"""R19-R21. Causal field coding, polarity-invariant distance and scalar readout."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from analysis.cassette_history_archive import READ_US, WIDTH_US
from analysis.cassette_word_challenge import signal
from simulations.cassette_history import HALF_HANN_US, WARMUP, sign_table
from simulations.cassette_relational import phasor_noise
from simulations.cassette_word import WORD


SEED = 20261213 + 1200000
BLOCK = 68
PERIOD_US = 250
BASE_US = (len(WORD) - 1) * PERIOD_US + WIDTH_US + READ_US + HALF_HANN_US
OFFSETS = (0, 90, 180)
GAPS = (0, 1000, 2500)
LEVELS = (1 - np.arange(5) / 4) ** 2
THRESHOLDS = (LEVELS[1:] + LEVELS[:-1]) / 2


def distance(signs):
    """Hamming distance to the closer of the target and its global complement."""
    return ((len(WORD) - abs(signs @ WORD)) / 2).astype(int)


def code_pair(name, length):
    index = np.arange(length)
    uniform = np.ones(length)
    if name == 'plain':
        return uniform, uniform
    if name == 'alternating':
        return uniform, (-1.) ** index
    if name != 'golay':
        raise ValueError('unknown frame code')
    first = second = np.ones(1)
    for _ in range(3):
        first, second = np.r_[first, second], np.r_[first, -second]
    return first[index % 8], second[index % 8]


def noise_factor(offsets=OFFSETS):
    """Overlap covariance for a white demodulated input, with a 400 us Hann window."""
    window = np.hanning(2 * HALF_HANN_US + 1)
    correlation = np.correlate(window, window, mode='full')[len(window) - 1:]
    separation = abs(np.subtract.outer(offsets, offsets))
    return np.linalg.cholesky(correlation[separation] / correlation[0])


@dataclass(frozen=True)
class Traffic:
    inputs: np.ndarray
    signs: np.ndarray
    pilots: np.ndarray
    unknown: np.ndarray
    noise: np.ndarray
    other_noise: np.ndarray


def frames(frequency, rms, seed, blocks=256, uniform=False):
    """The code and pilot calendar are blind to the unknown signs."""
    random = np.random.default_rng(seed)
    size = blocks * BLOCK
    if uniform:
        signs = random.choice([-1., 1.], (size, len(WORD)))
    else:
        words = sign_table(len(WORD))
        if size % len(words):
            raise ValueError('incomplete balanced sign dictionary')
        signs = random.permutation(np.tile(words, (size // len(words), 1)))
    positions = np.arange(size + blocks).reshape(blocks, BLOCK + 1)
    pilots = positions[:, 0]
    unknown = positions[:, 1:].ravel()
    symbols = np.empty((WARMUP + len(positions.ravel()), len(WORD)))
    symbols[:WARMUP] = random.choice([-1., 1.], (WARMUP, len(WORD)))
    symbols[WARMUP + pilots] = WORD
    symbols[WARMUP + unknown] = signs
    amplitude = random.uniform(.9, 1.1, symbols.shape)
    phase = np.pi * frequency * 1e-6 * random.standard_normal(symbols.shape)
    inputs = symbols * amplitude * np.exp(1j * phase)
    noise = noise_factor() @ phasor_noise(random, (len(OFFSETS), size + blocks), rms)
    return Traffic(inputs, signs, pilots, unknown, noise, phasor_noise(random, size + blocks, rms))


def taps(template, command, pole, gap, scale, offsets=(0,)):
    """Exact current-frame burst differences. Only earlier frames use extrapolation."""
    times = template['times']
    interval = BASE_US + gap + max(offsets)
    ages = (READ_US + np.array(offsets)[:, None, None] + PERIOD_US * np.arange(len(WORD))
            + interval * np.arange(WARMUP + 1)[:, None])
    if ages[:, 0].max() + WIDTH_US > times[-1]:
        raise ValueError('current burst outside the measurement window')

    def release(age):
        clipped = np.minimum(age, times[-1])
        values = template['test'][np.searchsorted(times, clipped), 0]
        return values * np.exp((age - clipped) * (pole.real / scale + 1j * pole.imag))

    return (release(ages) - release(ages + WIDTH_US)) * command


def lane(taps, traffic, code, noise):
    """Matched frame sign removed on reception; wake sees code[n] * code[n-age]."""
    wave = signal(taps, traffic.inputs * code[:, None], len(noise)) * code[WARMUP:]
    return wave, wave + noise * code[WARMUP:]


def paired(taps, second, traffic, name):
    """Split launch amplitude and coherent combiner each contribute 1/sqrt(2)."""
    first_code, second_code = code_pair(name, len(traffic.inputs))
    first_wave, first_rx = lane(taps / np.sqrt(2), traffic, first_code, traffic.noise[0])
    second_wave, second_rx = lane(second / np.sqrt(2), traffic, second_code, traffic.other_noise)
    wave = (first_wave + second_wave) / np.sqrt(2)
    coherent = abs((first_rx + second_rx) / np.sqrt(2)) ** 2
    powers = abs(first_rx) ** 2 + abs(second_rx) ** 2
    return wave, coherent, powers


def calibrated(intensity, traffic):
    """One known frame precedes each group. Never use a future or unknown frame."""
    pilots = np.maximum(intensity[..., traffic.pilots], np.finfo(float).tiny)
    return intensity[..., traffic.unknown] / np.repeat(pilots, BLOCK, axis=-1)


def projection_weights(template, command, pole):
    """Linear combination of three pilot-scaled apertures, using the early run only."""
    early = dict(template, test=template['train'])
    response = taps(early, command, pole, 0, 1., OFFSETS)[:, 0]
    words = sign_table(len(WORD))
    calibration = abs((words @ response.T) / (response @ WORD)) ** 2
    return np.linalg.lstsq(calibration, LEVELS[distance(words)], rcond=None)[0]


def rms(values):
    return np.sqrt(np.mean(abs(values) ** 2))


def db_ratio(numerator, denominator):
    return 20 * np.log10(max(numerator, 1e-12) / max(denominator, 1e-12))


def experiment(template, config, traffic, gap, scale, projection):
    command = config['command']
    pole = config['poles'][0]
    response = taps(template, command, pole, gap, scale)[0]
    count = len(traffic.other_noise)
    current = traffic.inputs[WARMUP:] @ response[0]
    full = signal(response, traffic.inputs, count)
    total = abs(full + traffic.noise[0]) ** 2
    observations = {'single': calibrated(total, traffic)}
    old = full - current
    echo = {}
    for condition in ('equal', 'mismatch'):
        other = response
        if condition == 'mismatch':
            other = taps(template, command, pole, gap, 2.5 - scale)[0] * (1.05 * np.exp(1j * np.deg2rad(5.)))
        prompt = traffic.inputs[WARMUP:] @ ((response[0] + other[0]) / 2)
        for code in ('plain', 'golay', 'alternating'):
            name = code + '_' + condition
            wave, coherent, powers = paired(response, other, traffic, code)
            observations[name] = calibrated(coherent, traffic)
            if code == 'alternating':
                observations['power_' + condition] = calibrated(powers, traffic)
            residue = rms((wave - prompt)[traffic.unknown])
            if code == 'plain':
                baseline = residue
            echo[name] = dict(old_mv=residue, suppression_db=db_ratio(baseline, residue),
                              prompt_db=db_ratio(rms(prompt), rms(current)))
    echo['single'] = dict(old_mv=rms(old[traffic.unknown]), suppression_db=0., prompt_db=0.)
    apertures = taps(template, command, pole, gap, scale, OFFSETS)
    slower = np.stack([signal(weights, traffic.inputs, count) for weights in apertures])
    levels = calibrated(abs(slower + traffic.noise) ** 2, traffic)
    observations['single_slow'] = levels[0]
    observations['three_taps'] = projection @ levels
    nominal = taps(dict(template, test=template['train']), command, pole, gap, 1.)[0]
    desired = abs(nominal[0] @ WORD)
    reference = traffic.inputs[WARMUP:] @ WORD * (desired / len(WORD))
    observations['accumulator'] = calibrated(abs(reference + traffic.noise[0]) ** 2, traffic)
    observations['absent'] = calibrated(abs(traffic.noise[0]) ** 2, traffic)
    newest = traffic.inputs[WARMUP:, 0] * response[0, 0]
    observations['newest'] = calibrated(abs(newest + traffic.noise[0]) ** 2, traffic)
    power = signal(abs(response) ** 2, abs(traffic.inputs) ** 2, count).real
    observations['incoherent'] = calibrated(abs(np.sqrt(power) + traffic.noise[0]) ** 2, traffic)
    return observations, echo


def decode(level, bits=None, offset=0.):
    if bits is not None:
        steps = (1 << bits) - 1
        level = np.rint(np.clip(level / 1.25, 0., 1.) * steps) * 1.25 / steps
    return np.searchsorted(-THRESHOLDS, -level + offset)


def score(truth, predicted):
    matrix = np.bincount(5 * truth + predicted, minlength=25).reshape(5, 5)
    totals = matrix.sum(axis=1)
    if np.any(totals == 0):
        raise ValueError('missing distance class')
    rates = matrix / totals[:, None]
    near = rates[:, :2].sum(axis=1)
    exact = rates[:, 0]
    exact_ba = .5 * (exact[0] + 1 - matrix[1:, 0].sum() / totals[1:].sum())
    near_precision = matrix[:2, :2].sum() / max(1, matrix[:, :2].sum())
    flag = (truth <= 1) == (predicted <= 1)
    return dict(exact_recall=exact[0], exact_worst_fp=max(exact[1:]), exact_ba=exact_ba,
                exact_ok=bool(exact[0] >= .95 and max(exact[1:]) <= .01),
                near0=near[0], near1=near[1], near_worst_fp=max(near[2:]), near_precision=near_precision,
                near_ok=bool(min(near[:2]) >= .95 and max(near[2:]) <= .01 and near_precision >= .95),
                near_ba=(flag[truth <= 1].mean() + flag[truth > 1].mean()) / 2,
                three_ok=bool(min(rates[0, 0], rates[1, 1], 1 - max(near[2:])) >= .95),
                five_ok=bool(min(rates.diagonal()) >= .95), macro=rates.diagonal().mean(),
                near_hits=int(matrix[:2, :2].sum()), near_false=int(matrix[2:, :2].sum()),
                near_misses=int(matrix[:2, 2:].sum()),
                **{f'd{actual}_as{guess}': int(count) for (actual, guess), count in np.ndenumerate(matrix)})