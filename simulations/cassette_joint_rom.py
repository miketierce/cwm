"""R121-R122. Three tone buses and a passive force-balanced junction per row."""

import numpy as np

from simulations.cassette_adder import projected_range
from simulations.cassette_fixed_rom import ALLOWANCE, DENSITY, DRIVE, REFERENCE_Q, SLOT, THICKNESS, TONES, fundamental


REFERENCE_HZ = 100000.
OMEGA = 2 * np.pi * REFERENCE_HZ
CONTACT = np.sinc(.25) ** 2
REFERENCE_MASS = DENSITY * THICKNESS * fundamental(1.) / (4 * CONTACT ** 2 * REFERENCE_HZ)
SPRING = .10
APERTURE = 1e-6
THRESHOLD = .80


def junction(sides_um, spring=SPRING, quality=REFERENCE_Q, offset=0., thickness_um=100.,
             rotary=False, added_mass=0.):
    """Mass, viscous damping and stiffness in reference mass and angular time units."""
    sides = (np.asarray(sides_um, float) + offset) * 1e-6
    thickness = thickness_um * 1e-6
    if sides.ndim not in (1, 2) or sides.shape[-1] < 3 or not np.isfinite(sides).all() or (sides <= 0).any():
        raise ValueError('expected at least three positive side lengths per junction')
    if not (spring >= 0 and quality > 0 and added_mass >= 0 and thickness > 0):
        raise ValueError('passive junction required')
    bare = DENSITY * thickness * sides ** 2 / (4 * CONTACT ** 2 * REFERENCE_MASS)
    inertia = (np.pi * thickness / sides) ** 2 / 6 if rotary else 0.
    mass = bare * (1 + added_mass + inertia)
    elastic = bare * (fundamental(sides, thickness) / REFERENCE_HZ) ** 2
    damping = np.sqrt(mass * elastic) / quality
    width = sides.shape[-1]
    coupling = spring / REFERENCE_Q * (np.eye(width) - 1 / width)
    return mass, damping, elastic[..., None] * np.eye(width) + coupling


def response(sides_um, **conditions):
    """One signed aperture. Return complex source coefficients and an arbitrary-history bound."""
    mass, damping, stiffness = junction(np.atleast_2d(sides_um), **conditions)
    width = mass.shape[1]
    generator = np.zeros((len(mass), 2 * width, 2 * width))
    generator[:, :width, width:] = np.eye(width)
    generator[:, width:, :width] = -stiffness / mass[:, :, None]
    generator[:, width:, width:] = -np.eye(width) * (damping / mass)[:, :, None]
    poles, basis = np.linalg.eig(generator)
    if (poles.real >= 0).any() or np.any(np.linalg.cond(basis) > 1e8):
        raise ValueError('unstable or unresolved junction poles')
    pickup = basis[:, width:].mean(axis=1)
    residues = pickup[:, :, None] * np.linalg.inv(basis)[:, :, width:] / (mass[:, None, :] * REFERENCE_Q)
    if width > 3:
        residues = np.concatenate((residues[:, :, :-2].sum(axis=2, keepdims=True), residues[:, :, -2:]), axis=2)
    half = OMEGA * APERTURE / 2
    center = OMEGA * DRIVE - half
    tone = TONES / REFERENCE_HZ
    mean = np.exp(poles * center) * np.sinh(poles * half) / (poles * half)
    positive = 1 / (1j * tone - poles[..., None])
    kernel = positive * (np.sinc(tone * half / np.pi) - mean[..., None] * np.exp(-1j * tone * center))
    field = residues.swapaxes(1, 2) @ kernel
    negative = 1 / (-1j * tone - poles[..., None])
    release = abs(1 - np.exp(poles * (OMEGA * DRIVE))) * (abs(positive) + abs(negative)).max(axis=2) / 2
    carry = np.exp(poles.real * OMEGA * (SLOT - DRIVE)) / -np.expm1(poles.real * OMEGA * SLOT)
    memory = 1.1 * (abs(mean) * carry * release * abs(residues).sum(axis=2)).sum(axis=1)
    return field, memory


def selected(scores, ids):
    return np.take_along_axis(scores, ids[..., None], axis=2).sum(axis=1)[:, 0]


def strongest_other(scores, keys):
    """Every wrong triple differs on at least one bus; maximize the others freely."""
    best = scores.argmax(axis=2)
    allowed = keys if keys.ndim == 3 else keys[..., None] == np.arange(scores.shape[-1])
    others = np.where(allowed, -np.inf, scores).argmax(axis=2)
    loss = np.take_along_axis(scores, best[..., None], axis=2) - np.take_along_axis(scores, others[..., None], axis=2)
    replace = loss[:, :, 0].argmin(axis=1)
    rows = np.arange(len(scores))
    best[rows, replace] = others[rows, replace]
    return selected(scores, best), best


def separation(field, memory, keys, phase_us=None):
    """None means from rest at unit gain; zero still includes gain, offset and prior motion."""
    if phase_us is None:
        low = high = field.real
        uncertainty = 0.
    else:
        low, high = projected_range(field, 2 * np.pi * TONES * phase_us * 1e-6)
        uncertainty = memory + ALLOWANCE
    rival, inputs = strongest_other(high, keys)
    desired = np.where(keys, low, np.inf).argmin(axis=2) if keys.ndim == 3 else keys
    return selected(low, desired) - uncertainty, rival + uncertainty, desired, inputs


def extreme(field, query, phase_us, maximize):
    """Attain the from-rest endpoint on this row with independent real drives."""
    values = field[np.arange(3), query]
    sense = 1 if maximize else -1
    limit = 2 * np.pi * TONES[query] * phase_us * 1e-6
    angles = np.clip(-np.angle(sense * values), -limit, limit)
    gains = np.where(sense * (values * np.exp(1j * angles)).real > 0, 1.1, .9)
    return gains, angles, sense * ALLOWANCE


def firing(scores, threshold):
    """Prune only commands that cannot pass even with both other buses at their maxima."""
    maxima = scores.max(axis=1)
    first, second, third = (np.flatnonzero(values + maxima.sum() - peak >= threshold - 1e-12)
                            for values, peak in zip(scores, maxima))
    if not (len(first) and len(second) and len(third)):
        return np.empty(0, dtype=int)
    total = (scores[0, first, None, None] + scores[1, second, None] + scores[2, third])
    left, middle, right = np.nonzero(total > threshold)
    return (first[left] * scores.shape[1] + second[middle]) * scores.shape[1] + third[right]


def relative_scores(field, thresholds, phase_us, loss, bias, maximize):
    """Extrema of the signed signal minus a reference derived from the same three gains."""
    if not (0 <= loss < 1 and 0 <= bias < 1 and phase_us >= 0):
        raise ValueError('invalid drive or reference uncertainty')
    sense = 1 if maximize else -1
    radians = 2 * np.pi * TONES * phase_us * 1e-6
    angle = np.maximum(0., abs(np.angle(sense * field)) - radians)
    projection = sense * abs(field) * np.cos(angle)
    transfer = projection + sense * loss * abs(projection)
    net = transfer - (1 - sense * bias) * thresholds[:, None, None] / 3
    return net + sense * .1 * abs(net)


def tracked(solution, allowed, thresholds, loss=0., bias=0., phase_us=.25):
    field, memory, _ = solution
    low, high = (relative_scores(field, thresholds, phase_us, loss, bias, maximize) for maximize in (False, True))
    desired = np.where(allowed, low, np.inf).argmin(axis=2)
    rival, inputs = strongest_other(high, allowed)
    uncertainty = memory * (1 + loss) + ALLOWANCE
    on = selected(low, desired) - uncertainty
    off = -rival - uncertainty
    return on, off, desired, inputs