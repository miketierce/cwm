"""Temporal phase comparison with causal, precomputed two-port launch weights."""

from __future__ import annotations

from itertools import product

import numpy as np

from analysis.cassette_history_archive import READ_US, WIDTH_US, burst_response
from simulations.cassette_deadline import balanced
from simulations.cassette_relational import phasor_noise


LAGS = (1, 2, 3, 4, 7, 8)
PERIODS = (250, 400)
HALF_HANN_US = 200
SEED = 20261214
REPEATS = 3
WARMUP = 16
SAMPLES = 4096
PLAIN = ('TX1', 'TX2', 'sum')
SCENARIOS = ('quiet', 'variable', 'tx_error')


def age_grid(template, period, lag):
    """Column zero is newest. Don't let next frame overlap the read filter."""
    if period < WIDTH_US or lag < 1:
        raise ValueError('invalid spacing or lag')
    frame = lag * period + WIDTH_US + READ_US + HALF_HANN_US
    ages = READ_US + np.arange(lag + 1) * period
    last = int(template['times'][-1]) - WIDTH_US
    if ages[-1] > last:
        return None
    grid = ages[None, :] + np.arange((last - READ_US) // frame + 1)[:, None] * frame
    return frame, grid


def coefficients(template, period, lag):
    frame, grid = age_grid(template, period, lag)
    measured = grid + WIDTH_US <= template['times'][-1]
    response = {}
    for name in ('train', 'test'):
        taps = np.zeros((*grid.shape, template[name].shape[1]), complex)
        taps[measured] = burst_response(template, name, grid[measured])
        response[name] = taps
    return frame, grid, measured, response


def schedules(train):
    """Phase-conjugate the endpoints and use a transmit null on unwanted slots."""
    norms = np.linalg.norm(train, axis=1)
    if len(norms) < 2 or np.min(norms) < 1e-10:
        raise ValueError('at least two observable slots are required')
    nulls = np.column_stack([-train[:, 1], train[:, 0]]) / norms[:, None]
    desired = min(norms[0], norms[-1])
    coded = nulls.copy()
    coded[[0, -1]] = (train.conj() * (desired / norms ** 2)[:, None])[[0, -1]]
    blank = coded.copy()
    blank[1:-1] = 0
    table = {name: np.tile(probe, (len(train), 1)).astype(complex) for name, probe in
             zip(PLAIN, ([1., 0.], [0., 1.], np.ones(2) / np.sqrt(2)))}
    if len(train) > 2:
        table['common_null'] = np.tile(nulls[1], (len(train), 1))
    table.update(coded=coded, blank=blank)
    return table


def project(taps, weights, error=False):
    channels = np.array([1.03 * np.exp(1j * np.deg2rad(5.)) if error else 1., 1.])
    return np.sum(taps * weights * channels, axis=-1)


def sign_table(length):
    if length < 2 or length > 12:
        raise ValueError('enumerate only short frames')
    return np.array(list(product((-1., 1.), repeat=length)))


def spectrum(taps):
    """Exact Walsh expansion by an in-place fast Hadamard transform of the sign table."""
    signs = sign_table(len(taps))
    intensity = abs(signs @ taps) ** 2
    values = intensity.copy()
    for step in range(len(taps)):
        blocks = values.reshape(-1, 2, 2 ** step)
        left, right = blocks[:, 0].copy(), blocks[:, 1].copy()
        blocks[:, 0] = left + right
        blocks[:, 1] = right - left
    values /= len(values)
    order = np.array([bin(index).count('1') for index in range(len(values))])
    wanted = values[(1 << (len(taps) - 1)) + 1]
    variance = np.sum(values[1:] ** 2)
    equal = signs[:, 0] == signs[:, -1]
    threshold = (intensity[equal].mean() + intensity[~equal].mean()) / 2
    fraction = wanted ** 2 / variance if variance > 1e-20 else 0.
    return dict(bias=values[0], contrast=wanted, desired_share=fraction,
                other_order_max=np.max(abs(values[(order != 0) & (order != 2)])),
                inversion_delta=np.max(abs(intensity - intensity[::-1])),
                isolated_ba=balanced((intensity > threshold) == (wanted > 0), equal))


def stream_signs(length, seed):
    """Balance target classes and global polarity, randomize independent nuisance symbols."""
    random = np.random.default_rng(seed)
    signs = random.choice([-1., 1.], size=(SAMPLES + WARMUP, length))
    endpoints = np.tile(sign_table(2), (SAMPLES // 4, 1))
    signs[WARMUP:, 0], signs[WARMUP:, -1] = random.permutation(endpoints).T
    return signs


def observations(taps, inputs):
    """Carry every supported contribution forward, including partially observed prior frames."""
    if len(taps) > WARMUP + 1:
        raise ValueError('inadequate warmup for this filter')
    terms = np.stack([inputs[WARMUP - age:len(inputs) - age] * row for age, row in enumerate(taps)])
    return terms


def nearest(values, levels):
    order = np.argsort(levels, kind='stable')
    midpoints = (levels[order][1:] + levels[order][:-1]) * .5
    return order[np.searchsorted(midpoints, values)]


def swap_test(terms, signs, noise, nominal):
    """Opposite oldest symbols, both permutations, identical suffix, history and read noise."""
    if terms.shape[-1] < 3:
        return None
    current = terms[0]
    rest = terms.sum(axis=(0, 2)) - current[:, -2:].sum(axis=1)
    oldest = signs[:, -1] * current[:, -1] - signs[:, -2] * current[:, -2]
    aligned = signs[:, 0] * oldest
    positive = abs(rest + aligned + noise) ** 2
    negative = abs(rest - aligned + noise) ** 2
    same = (nominal[0, -1] - nominal[0, -2]) * nominal[0, 0].conj()
    threshold = np.sum(abs(nominal) ** 2) - 2 * (nominal[0, -1] * nominal[0, -2].conj()).real
    return .5 * (np.mean((positive > threshold) == (same.real > 0))
                 + np.mean((negative > threshold) != (same.real > 0)))


def study_case(training, testing, weights, frequency, noise_mv, seed, scenario):
    length = len(weights)
    truth = stream_signs(length, seed)
    random = np.random.default_rng(seed + 5000)
    amplitude = random.uniform(.9, 1.1, truth.shape)
    phase = random.standard_normal(truth.shape) * (2 * np.pi * frequency * .5e-6)
    inputs = truth if scenario == 'quiet' else truth * amplitude * np.exp(1j * phase)
    noise = phasor_noise(random, SAMPLES, noise_mv)
    taps = project(testing, weights, error=scenario == 'tx_error')
    nominal = project(training, weights)
    threshold = np.sum(abs(nominal) ** 2)
    polarity = (nominal[0, 0] * nominal[0, -1].conj()).real > 0
    terms = observations(taps, inputs)
    noiseless = terms.sum(axis=(0, 2))
    intensity = abs(noiseless + noise) ** 2
    predicted = (intensity > threshold) == polarity
    labels = truth[WARMUP:, 0] == truth[WARMUP:, -1]
    without = abs(noiseless - terms[0, :, -1] + noise) ** 2
    incoherent = abs(np.sqrt(np.sum(abs(terms) ** 2, axis=(0, 2))) + noise) ** 2
    bank = sign_table(length)
    canonical = bank[bank[:, 0] > 0]
    levels = abs(canonical @ nominal[0]) ** 2 + np.sum(abs(nominal[1:]) ** 2)
    reconstructed = canonical[nearest(intensity, levels)]
    word = np.mean(np.all(reconstructed == truth[WARMUP:] * truth[WARMUP:, :1], axis=1))
    electronic = sum(np.convolve(inputs[:, index], nominal[:, index])[WARMUP:len(inputs)]
                     for index in range(length))
    matched = sum(np.convolve(inputs[:, index], taps[:, index])[WARMUP:len(inputs)]
                  for index in range(length))
    match_error = np.max(abs(matched - noiseless))
    if match_error > 1e-8:
        raise ValueError('convolution and explicit propagation disagree')
    isolated = terms[0][:, [0, -1]] + phasor_noise(random, (SAMPLES, 2), noise_mv)
    signs = (isolated * nominal[0, [0, -1]].conj()).real >= 0
    stored = balanced(signs[:, 0] == signs[:, 1], labels)
    order_ba = swap_test(terms, truth[WARMUP:], noise, nominal)
    return dict(accuracy=balanced(predicted, labels), correct_same=int(predicted[labels].sum()),
                correct_opposite=int((~predicted[~labels]).sum()),
                missing=balanced((without > threshold) == polarity, labels),
                incoherent=balanced((incoherent > threshold) == polarity, labels),
                stored_isolated=stored, matched_error=match_error,
                nominal_fir=balanced((abs(electronic + noise) ** 2 > threshold) == polarity, labels),
                order_ba=order_ba, word=word, threshold_mv2=threshold,
                past_rms_mv=np.sqrt(np.mean(abs(noiseless - terms[0].sum(axis=1)) ** 2)))