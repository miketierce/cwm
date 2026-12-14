"""Clocked, two-operand cassette transfers. All amplitudes are normalized, not volts."""

from __future__ import annotations

import numpy as np
from scipy.linalg import expm

from analysis.cassette_port_roles import MIN_GAIN, TARGET


WIDTHS = (.05, .1, .2, .4, .8, 1.6)
COASTS = np.arange(201) / 100
DRIVE_TIME = np.r_[np.inf, np.repeat(WIDTHS, len(COASTS))]
FREE_TIME = np.r_[0., np.tile(COASTS, len(WIDTHS))]
CONTRAST = .6
ERROR = .1


def envelope(chain, quality):
    return quality * (-chain.damping + 1j * (chain.stiffness - np.eye(chain.size)))


def schedules(generator):
    """All drive/coast maps from rest, steady drive first. Time is in amplitude lifetimes."""
    poles, modes = np.linalg.eig(generator)
    if np.any(poles.real >= 0):
        raise ValueError('a steady transfer requires decaying modes')
    weights = np.empty((len(DRIVE_TIME), len(poles)), complex)
    weights[0] = -1 / poles
    weights[1:] = np.exp(FREE_TIME[1:, None] * poles) * np.expm1(DRIVE_TIME[1:, None] * poles) / poles
    return (modes * weights[:, None, :]) @ np.linalg.inv(modes)


def exact_pulse(chain, quality, duration, coast, ports):
    """Second-order complex carrier response, including velocity in carrier-time units."""
    position = 1j * chain.response([chain.reference_hz])[0] @ ports / quality
    steady = np.vstack((position, 1j * position))
    rotating = 2 * quality * (chain.state_matrix - 1j * np.eye(2 * chain.size))
    driven = steady if np.isinf(duration) else steady - expm(rotating * duration) @ steady
    state = expm(rotating * coast) @ driven if coast else driven
    return state[:chain.size], state[chain.size:]


def block(transfer, drive, listen, quadrature=False):
    selected = transfer[..., listen, :][..., drive]
    if quadrature:
        selected = selected * np.array([[1., 1j], [1j, -1.]])
    return selected


def metrics(transfer, calibration=None):
    """Keep raw mechanical visibility distinct from shape after one common gain."""
    singular = np.linalg.svd(transfer, compute_uv=False)[..., 1]
    power = abs(transfer @ TARGET) ** 2
    total = power.sum(axis=-2)
    difference = power[..., 0, :] - power[..., 1, :]
    balance = np.divide(difference, total, out=np.zeros_like(total), where=total > 0)
    margin = np.minimum(balance[..., 0], -balance[..., 1])
    if calibration is None:
        amplitude = (abs(transfer) ** 2).sum(axis=(-2, -1))
        projection = (transfer.conj() * TARGET).sum(axis=(-2, -1))
        calibration = np.divide(projection, amplitude, out=np.zeros_like(projection), where=amplitude > 0)
    residual = np.asarray(calibration)[..., None, None] * transfer - TARGET
    error = np.linalg.norm(residual, axis=(-2, -1)) / np.sqrt(2.)
    return dict(gain=singular, margin=margin, scale=calibration, error=error)


def choose(scores, indices):
    """Return a nominal choice only if both ports and both routing tests qualify."""
    eligible = indices[(scores['gain'][indices] >= MIN_GAIN) & (scores['margin'][indices] >= CONTRAST)]
    if not len(eligible):
        return None
    elapsed = DRIVE_TIME[eligible] + FREE_TIME[eligible]
    return eligible[np.lexsort((elapsed, scores['error'][eligible]))[0]]