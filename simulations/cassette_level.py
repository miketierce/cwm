"""R186. Phase-uniform intervals for signed scalar and delayed-reference readings."""

import numpy as np

from simulations.cassette_chord import GRID_STEPS, LIMIT, SCALE, power_history, power_terms
from simulations.cassette_delay_compare import HIGH, LOW, tails
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, TONES, WINDOW
from simulations.cassette_spatial import patch_model


def pickup(tile, tones, weights):
    """One signed local signal, with leaf and absolute tap normalization in the gain."""
    if len(tones) != len(weights) or len(set(tones)) != len(tones):
        raise ValueError('one weight per distinct tone required')
    if tile[1] * sum(abs(value) for value in weights) > 65 + 1e-10:
        raise ValueError('excessive pickup gain')
    free = sum(patch_model(tile, [tone], tile[1] * weight)[2] for tone, weight in zip(tones, weights))
    return tile[2], -free.sum(axis=0), free


def enclosure(model):
    """Diagonal, phase uncertainty, cross terms and independent prehistory by input tone."""
    return term_bounds(model, power_terms(model))


def lag_terms(model, delay):
    if delay < 0 or delay > DRIVE - WINDOW:
        raise ValueError('delayed reference must be inside the burst')
    _, forced, free = model
    _, _, plus, minus = power_terms(model)
    phase = np.exp(-2j * np.pi * TONES * delay)
    plus = phase[:, None] * plus
    minus = phase.conj()[:, None] * minus
    first = plus @ free
    second = minus @ free + np.diag(phase.conj() * forced)
    return (first + first.T) / 2, (second + second.T.conj()) / 2, plus, minus


def term_bounds(model, terms):
    symmetric, hermitian, _, _ = terms
    cross = abs(hermitian) + abs(symmetric)
    np.fill_diagonal(cross, 0.)
    return (hermitian.diagonal().real, abs(symmetric.diagonal()), cross, power_history(model, terms))


def contributions(model, legal, prior=None):
    """Per-tone extrema before meter error, valid in any allowed simultaneous set."""
    center, diagonal, cross, history = enclosure(model)
    if prior is not None:
        history = prior
    span = diagonal + np.sort(cross[:, legal], axis=1)[:, -(LIMIT - 1):].sum(axis=1)
    weak, strong = SCALE * LOW, SCALE * HIGH
    low = np.minimum(weak ** 2 * (center - span), strong ** 2 * (center - span)) - strong * history
    high = np.maximum(weak ** 2 * (center + span), strong ** 2 * (center + span)) + strong * history
    return np.stack((low, high))


def required_max(values, allowed, required):
    """The largest required member can replace any lesser one without decreasing a sum."""
    if required is None:
        return np.maximum(0., np.sort(values[allowed])[-LIMIT:]).sum()
    first = np.where(required, values, -np.inf).argmax()
    others = allowed.copy()
    others[first] = False
    return values[first] + np.maximum(0., np.sort(values[others])[-(LIMIT - 1):]).sum()


def class_ranges(bands, small, large, legal):
    if (small & large).any() or not small.any() or not large.any() or ((small | large) & ~legal).any():
        raise ValueError('require two nonempty disjoint groups within the legal support')
    classes = ((legal & ~(small | large), None), (legal & ~large, small), (legal, large))
    return np.array([[-required_max(-bands[0], allowed, need) - ALLOWANCE,
                      required_max(bands[1], allowed, need) + ALLOWANCE] for allowed, need in classes])


def extrema(bounds, required, optional=()):
    """Cover exact required membership plus up to four total, including nuisance tones."""
    required = np.asarray(required, dtype=int)
    optional = np.asarray(optional, dtype=int)
    count = len(required)
    ids = np.r_[required, optional] if count < LIMIT else required
    if count > LIMIT or not len(ids) or len(set(ids)) != len(ids):
        raise ValueError('need a possible nonempty support with distinct members')
    center, diagonal, cross, history = bounds
    uncertainty = diagonal[ids] + np.sort(cross[np.ix_(ids, ids)], axis=1)[:, -(LIMIT - 1):].sum(axis=1)
    weak, strong = SCALE * LOW, SCALE * HIGH
    minimum = center[ids] - uncertainty
    maximum = center[ids] + uncertainty
    low = np.minimum(weak ** 2 * minimum, strong ** 2 * minimum) - strong * history[ids]
    high = np.maximum(weak ** 2 * maximum, strong ** 2 * maximum) + strong * history[ids]
    lower, upper = low[:count].sum(), high[:count].sum()
    room = LIMIT - count
    if room:
        lower += np.minimum(np.sort(low[count:])[:room], 0.).sum()
        upper += np.maximum(np.sort(high[count:])[-room:], 0.).sum()
    return lower - ALLOWANCE, upper + ALLOWANCE


def noisy_taps(model):
    transient, history = tails(model)
    signal = np.linalg.norm(np.sort(abs(model[1]))[-LIMIT:]) + np.sort(transient)[-LIMIT:].sum()
    speed = SCALE * HIGH * signal + history * SCALE * LIMIT / 2
    return ALLOWANCE * (SCALE * HIGH * np.sqrt(LIMIT) + speed + ALLOWANCE)


def midpoint(first, second):
    return np.rint((first + second) * GRID_STEPS / 2) / GRID_STEPS


def quantized(values, bits):
    steps = 2 ** (bits - 1)
    return np.clip(np.rint(np.asarray(values) * (steps / 4)), -steps, steps - 1).astype(int)


def projected(model, ids, enabled, delay, normals):
    """Apply each real projection before enclosing responses of the same physical support."""
    direct, lag = power_terms(model), lag_terms(model, delay)
    blocks = np.ix_(ids, ids)
    first, second = normals.T[:, :, None, None]
    symmetric = first * direct[0][blocks] + second * lag[0][blocks]
    hermitian = first * direct[1][blocks] + second * lag[1][blocks]
    center = hermitian.diagonal(axis1=1, axis2=2).real
    uncertainty = abs(symmetric) + abs(hermitian)
    diagonal = np.arange(len(ids))
    uncertainty[:, diagonal, diagonal] = abs(symmetric[:, diagonal, diagonal])
    tilt = np.exp(-2j * np.pi * TONES[ids] * delay)
    history = abs(first[:, 0] + second[:, 0] * tilt) * power_history(model, direct)[ids]
    weak, strong = SCALE * LOW, SCALE * HIGH
    error = ALLOWANCE * abs(normals).sum(axis=1)
    regions = []
    for support in enabled:
        span = uncertainty[:, :, support].sum(axis=2)
        lower = np.minimum(weak ** 2 * (center - span), strong ** 2 * (center - span)) - strong * history
        upper = np.maximum(weak ** 2 * (center + span), strong ** 2 * (center + span)) + strong * history
        regions.append(np.column_stack((lower[:, support].sum(axis=1) - error,
                                        upper[:, support].sum(axis=1) + error)))
    return np.array(regions)