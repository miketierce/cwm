"""R150. Differential single-symbol pickup with both drives at one passive junction."""

import numpy as np

from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW, drawings
from simulations.cassette_joint_rom import OMEGA
from simulations.cassette_magnitude import modes


LEVEL = 1 / np.sqrt(2.)
LOW = .9 * .98
HIGH = 1.1 * 1.02


def average(rate):
    """Exact exponential mean over the last millisecond, including a zero beat."""
    scaled = rate * WINDOW
    integral = np.divide(np.expm1(scaled), scaled, out=np.ones_like(scaled), where=scaled != 0)
    return np.exp(rate * (DRIVE - WINDOW)) * integral


def solution(**conditions):
    """One uniform differential input; return the native mean-velocity transfer."""
    parts = drawings()
    poles, residues = modes(parts, (0,) * len(parts), (1,) * len(parts), **conditions)
    rates = OMEGA * poles[0]
    weights = residues[0, :, 0, None] / (2j * np.pi * TONES / OMEGA - poles[0, :, None])
    return rates, weights.sum(axis=0), -weights


def motion(model, times):
    rates, forced, free = model
    return forced[:, None] * np.exp(2j * np.pi * TONES[:, None] * times) + free.T @ np.exp(rates[:, None] * times)


def integrals(rates):
    spectrum = np.r_[2j * np.pi * TONES, rates]
    plus = average(spectrum[:, None] + spectrum)
    minus = average(spectrum[:, None] + spectrum.conj())
    return spectrum, plus, minus


def measured(model):
    """Integrate all real difference waveforms, including signed cross terms."""
    rates, forced, free = model
    spectrum, plus, minus = integrals(rates)
    coefficients = np.vstack((np.diag(forced), free))
    signed = (average(spectrum) @ coefficients).real
    gram = (coefficients.T @ (plus @ coefficients + minus @ coefficients.conj())).real
    power = gram.diagonal()
    difference = power[:, None] + power - gram - gram.T
    return abs(signed[:, None] - signed), np.sqrt(np.maximum(0., difference))


def tails(model):
    """Phase-uniform bound for each current transient and the two prior drive histories."""
    rates, _, free = model
    plus = average(rates[:, None] + rates)
    minus = average(rates[:, None] + rates.conj())
    power = (free * (minus @ free.conj())).sum(axis=0).real
    beat = (free * (plus @ free)).sum(axis=0)
    transient = np.sqrt(np.maximum(0., power + abs(beat)))
    release = abs(np.expm1(rates * DRIVE)) * np.exp(rates.real * (SLOT - WINDOW))
    peak = (release @ abs(free)).max()
    older = 2 * HIGH * np.sqrt(2.) * peak / -np.expm1(rates.real.max() * SLOT)
    return transient, older


def bounds(field, transient, older):
    """Upper bound for identical symbols and lower bound for distinct symbols."""
    if not all(np.allclose(TONES * length, np.rint(TONES * length), rtol=0, atol=1e-10) for length in (WINDOW, DRIVE)):
        raise ValueError('requires integer cycles over both read and drive')
    phase = 2 * np.pi * TONES * .25e-6
    separation = np.maximum(2 * HIGH * np.sin(phase),
                            np.sqrt((HIGH - LOW) ** 2 + 4 * HIGH * LOW * np.sin(phase) ** 2))
    equal = separation * (abs(field) + transient) + older + ALLOWANCE
    unequal = LOW * np.hypot(abs(field[:, None]), abs(field))
    unequal -= HIGH * (transient[:, None] + transient) + older + ALLOWANCE
    return equal, unequal


def waveform_score(model, left, right, first, second):
    """Independent real-drive quadrature of one fixed, from-rest pair."""
    nodes, weights = np.polynomial.legendre.leggauss(16)
    offsets = np.arange(128)[:, None] + (nodes + 1) / 2
    times = DRIVE - WINDOW + offsets.ravel() * (WINDOW / len(offsets))
    signals = motion(model, times)
    residual = (first * signals[left] - second * signals[right]).real
    return np.sqrt(np.mean(residual.reshape(offsets.shape) ** 2 @ weights))


def sequence(model, matrices, symbols, lag, width, first, second):
    """RMS with real history: warm up from the prompt, then one 1 ms target call between slots."""
    rates, forced, free = model
    _, plus, minus = matrices
    if not 0 < lag < width <= len(symbols):
        raise ValueError('invalid delay')
    basis = np.zeros((len(symbols) - lag, len(TONES) + len(rates)), complex)
    state = np.zeros(len(rates), complex)
    driven = np.exp(rates * DRIVE)
    coast = np.exp(rates * (SLOT - DRIVE))
    wait = np.exp(rates * .001)
    for end, (current, previous) in enumerate(zip(symbols[lag:], symbols), lag):
        row = basis[end - lag]
        row[current] += first[current] * forced[current]
        row[previous] -= second[previous] * forced[previous]
        transient = first[current] * free[:, current] - second[previous] * free[:, previous]
        row[len(TONES):] = state + transient
        state = ((state + transient) * driven - transient) * coast
        if end + 1 >= width:
            state *= wait
    power = (basis * (basis @ plus.T + basis.conj() @ minus.T)).sum(axis=1).real
    return np.sqrt(np.maximum(power, 0.))


def witnesses(model):
    other = ~np.eye(len(TONES), dtype=bool)
    radius = measured(model)[1]
    left, right = np.unravel_index(np.where(other, radius, np.inf).argmin(), radius.shape)
    raw = waveform_score(model, left, right, 1., 1.)
    np.testing.assert_allclose(raw, radius[left, right], atol=1e-10, rtol=0)
    common = max(0., raw - ALLOWANCE)
    if common > ALLOWANCE or common > LEVEL / len(TONES):
        raise ValueError('no native low collision')
    for symbol, clean in ((left, 0.), (right, raw)):
        yield dict(test='native', left=left, right=symbol, gain=1, first=1., second=1., delay_us=0.,
                   clean=clean, offset=common - clean, measured=common, threshold=LEVEL / len(TONES))
    symbol = len(TONES) - 1
    phase = np.exp(2j * np.pi * TONES[symbol] * .25e-6)
    residual = waveform_score(model, symbol, symbol, LOW * phase, HIGH * phase.conjugate()) * len(TONES)
    yield dict(test='opposed_errors', left=symbol, right=symbol, gain=len(TONES), first=LOW, second=HIGH,
               delay_us=.25, clean=residual, offset=0., measured=residual, threshold=LEVEL)
    yield dict(test='both_disconnected', left=left, right=right, gain=len(TONES), first=0., second=0.,
               delay_us=0., clean=0., offset=0., measured=0., threshold=LEVEL)


def screen(name, model=None):
    count = len(TONES)
    other = ~np.eye(count, dtype=bool)
    if model is None:
        signed = np.zeros((count, count))
        radius = np.sqrt(2.) * other
        field = np.ones(count)
        transient, older = np.zeros(count), 0.
        gains = (1,)
    else:
        signed, radius = measured(model)
        field = model[1]
        transient, older = tails(model)
        gains = (1, count)
    for gain in gains:
        threshold = LEVEL if model is None else LEVEL * gain / count
        high, low = bounds(field * gain, transient * gain, older * gain)
        yield dict(condition=name, gain=gain, threshold=threshold, signed_max=signed.max() * gain,
                   signed_missed=(signed[other] * gain <= threshold).sum(), radius_min=radius[other].min() * gain,
                   radius_max=radius.max() * gain, missed=(radius[other] * gain <= threshold).sum(),
                   false=(radius.diagonal() * gain > threshold).sum(), equal_upper=high.max(),
                   different_lower=low[other].min(), safe_equals=(high < threshold).sum(),
                   safe_changes=(low[other] > threshold).sum(), prior=older * gain, tail=transient.max() * gain)