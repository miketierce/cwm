"""Conditional release of a push-pull operand into a separate mechanical output."""

from __future__ import annotations

import numpy as np
from scipy.linalg import expm

from simulations.cassette_operands import Structure
from simulations.coupled_cassette import OscillatorChain


BONDS = np.array([[1., 0., -1., 0.], [0., 1., -1., 0.], [0., 0., -1., 1.]])
SPRINGS = (.3, 1., 3., 10.)
ACTUATORS = ('arm', 'link_10', 'link_30', 'link_100')
DELAY_US = 200
WAITS = (140, 150, 250, 330)
COASTS = np.arange(4, 81) / 40
SPAN = 8 * np.pi
DESIRED = np.array([[1., 1j], [-1., -1j]])


def chamber(anchor, spring, offsets=0., strengths=1., detune=0., connected=True):
    """L and R meet at B. Only B connects to D. Tune before any held perturbation."""
    quality = anchor['quality']
    diagonal = np.sum(BONDS ** 2, axis=0) * spring
    tuning = quality * (np.sqrt(1 - diagonal / quality) - 1)
    factors = np.array([1., 1., float(connected)]) * strengths
    geometry = Structure(tuning, np.eye(4), BONDS, spring * factors, .3 * factors)
    return geometry.oscillator(anchor, detune=detune, offsets=offsets)


def change_load(chain, anchor, actuator, side):
    stiffness = chain.stiffness.copy()
    damping = chain.damping.copy()
    if actuator in ('arm', 'center'):
        port = side if actuator == 'arm' else 2
        quality = anchor['quality']
        stiffness[port, port] += (1 + anchor['shift_linewidths'] / quality) ** 2 - 1
        damping[port, port] += (1 / anchor['paired_tau_ratio'] - 1) / quality
    elif actuator in ACTUATORS:
        fraction = int(actuator.split('_')[1]) / 100
        direction = np.outer(BONDS[side], BONDS[side])
        stiffness += fraction * chain.stiffness[side, 2] * direction
        damping += fraction * chain.damping[side, 2] * direction
    else:
        raise ValueError('unknown load')
    if min(np.linalg.eigvalsh(stiffness)[0], np.linalg.eigvalsh(damping)[0]) <= 0:
        raise ValueError('non-passive chamber')
    return OscillatorChain(stiffness, damping, chain.reference_hz)


def prepare(chain, anchor, cycles, skew=0.):
    """Real state at mute, columns for unit real and unit imaginary payloads."""
    signs = np.array([1., -1.])
    split = signs * (1 + .01 * signs * skew) * np.exp(1j * np.deg2rad(2 * signs * skew)) / np.sqrt(2)
    transfer = chain.response([chain.reference_hz])[0]
    position = 1j * transfer[:, :2] @ split / anchor['quality']
    steady = np.r_[position, 1j * position]
    stopped = steady - expm(chain.state_matrix * (2 * np.pi * cycles)) @ steady
    return np.column_stack((stopped.real, -stopped.imag))


def at_switch(chain, anchor, cycles, wait_us=DELAY_US, skew=0.):
    delay = 2 * np.pi * chain.reference_hz * wait_us * 1e-6
    return expm(chain.state_matrix * delay) @ prepare(chain, anchor, cycles, skew)


def read_clock(anchor, coast):
    return 2 * np.pi * anchor['frequency_hz'] * DELAY_US * 1e-6 + 2 * anchor['quality'] * coast


def read_map(after, state, center, wait_us):
    """Integrate D in a fixed clock window even if the switch occurred early or late."""
    delay = 2 * np.pi * after.reference_hz * wait_us * 1e-6
    start = center - SPAN / 2
    if start < delay:
        raise ValueError('read begins before release')
    dynamic = after.state_matrix
    rotating = dynamic - 1j * np.eye(8)
    advance = expm(dynamic * SPAN)
    integral = np.linalg.solve(rotating, advance - np.eye(8))
    first = expm(dynamic * (start - delay)) @ state
    output = (2 / SPAN) * np.exp(-1j * start) * (integral[3] @ first)
    return output, advance @ first


def weaker_gain(maps):
    components = np.stack((maps.real, maps.imag), axis=-2)
    return np.linalg.svd(components, compute_uv=False)[..., 1].min(axis=-1)


def calibrate(chain, anchor, cycles, actuator):
    state = at_switch(chain, anchor, cycles)
    branches = [change_load(chain, anchor, actuator, side) for side in (0, 1)]
    latest = 2 * np.pi * chain.reference_hz * max(WAITS) * 1e-6
    choices = COASTS[read_clock(anchor, COASTS) >= latest + SPAN / 2]
    responses = np.array([[read_map(after, state, read_clock(anchor, coast), DELAY_US)[0]
                           for after in branches] for coast in choices])
    chosen = int(weaker_gain(responses).argmax())
    transfer = responses[chosen]
    scale = np.vdot(transfer, DESIRED) / np.vdot(transfer, transfer).real
    return choices[chosen], scale


def release(chain, anchor, cycles, actuator, coast, wait_us=DELAY_US, skew=0.):
    """No drive after mute. Changing a spring does work even at continuous position."""
    state = at_switch(chain, anchor, cycles, wait_us, skew)
    stored = chain.energy(state.T)
    outputs, opened, restored = [], [], []
    for side in (0, 1):
        after = change_load(chain, anchor, actuator, side)
        response, final = read_map(after, state, read_clock(anchor, coast), wait_us)
        outputs.append(response)
        opened.append((after.energy(state.T) - stored) / stored)
        restored.append((chain.energy(final.T) - after.energy(final.T)) / stored)
    maps = np.stack(outputs)
    positive = np.maximum(opened, 0.) + np.maximum(restored, 0.)
    local_motion = np.sum(state.reshape(2, 4, 2) ** 2, axis=(0, 2))
    return maps, dict(gain=weaker_gain(maps), b_fraction=local_motion[2] / local_motion.sum(),
                      d_fraction=local_motion[3] / local_motion.sum(), stored_min=min(stored),
                      open_min=np.min(opened), open_max=np.max(opened), restore_min=np.min(restored),
                      restore_max=np.max(restored), positive_max=np.max(positive))


def propagate_payload(maps, action, payload):
    """The selector only chooses a passive response; the payload was applied earlier."""
    selected = maps[(~action).astype(int)]
    return selected[:, 0] * payload.real + selected[:, 1] * payload.imag