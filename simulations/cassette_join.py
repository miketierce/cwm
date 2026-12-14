"""Per-instruction certificates for the fixed two-sign packet and one paid guard slot."""

import numpy as np

from simulations.cassette_adder import projected_range
from simulations.cassette_return_stress import PAIRS, PERIOD, PORTS, READ_PORT, REFS, floor


CLEAR, TOGGLE, HOLD, SET, QUIET, START = range(6)
POLICIES = ('plain', 'hold', 'silent', 'after')


def trigger(previous, code):
    return ((previous == SET) & (code == TOGGLE)) | ((previous == CLEAR) & (code == HOLD))


def schedule(codes, policy):
    """Index added slots by the useful command at risk, without rescanning inserted commands."""
    if policy not in POLICIES:
        raise ValueError(policy)
    previous = START
    for tick, code in enumerate(codes.ravel()):
        insert = trigger(previous, code)
        if insert and policy in ('hold', 'silent'):
            yield tick, HOLD if policy == 'hold' else QUIET, policy
        yield tick, code, 'use'
        if insert and policy == 'after':
            yield tick, HOLD, policy
        previous = code


def allowed(policy, read, previous, code):
    """Possible adjacent physical slots, including an arbitrary preset at a word boundary."""
    if policy not in POLICIES:
        raise ValueError(policy)
    if previous == QUIET:
        return policy == 'silent' and code in (TOGGLE, HOLD)
    if policy in ('plain', 'after') or not trigger(previous, code):
        return True
    return policy == 'hold' and previous == CLEAR and read == 0


def join_bounds(model, seconds, frequency, angle, guard, hz, radius, step_hz=.5):
    """R103 lower bounds indexed by read, immediately preceding slot, and command."""
    if hz < 0 or radius < 0 or step_hz <= 0 or abs(model.ratio) >= 1:
        raise ValueError('expected stable motion and nonnegative errors')
    count = int(np.ceil(hz / step_hz))
    offsets = np.linspace(-hz, hz, 2 * count + 1)
    phases = 2j * np.pi * offsets[:, None, None, None]
    axes = REFS[:, None, None, None, None, None]
    rotation = np.exp(phases * seconds)[:, None, :, :, None, :, None] * axes
    current = model.current * rotation
    previous = model.previous * rotation * np.exp(phases * PERIOD / frequency)[..., None, None, None]
    direction = PAIRS[:, READ_PORT].T[:, None, None, :]

    def pairs(terms):
        return terms[..., PORTS, PAIRS].sum(axis=-1)

    def error(terms, times):
        width = hz / count if count else 0.
        scale = 1.1 * abs(REFS)[:, None, None, None] * width ** 2 / 8
        return scale * (abs(terms).max(axis=-1) * (2 * np.pi * times[:, :, None, :]) ** 2).sum(axis=-1)

    low, high = (pairs(floor(sign * current, angle, radius * abs(axes))) for sign in (1, -1))
    start = np.where(direction, low, high) - guard - error(model.current, seconds)[..., None]
    ratio = abs(model.ratio)
    tail = 1.1 * abs(axes * model.previous).max(axis=-1).sum(axis=-1) * ratio / (1 - ratio)
    quiet = start - tail[..., None]
    bottom, top = projected_range(previous, angle)
    history = np.where(direction[..., None, :], pairs(bottom)[..., None], -pairs(top)[..., None])
    combined = quiet[..., None, :] + history - error(model.previous, seconds + PERIOD / frequency)[..., None, None]
    reduce_axes = (0, 1, 3, 4)
    return np.concatenate((combined.min(axis=reduce_axes), quiet.min(axis=reduce_axes)[:, None],
                           start.min(axis=reduce_axes)[:, None]), axis=1)