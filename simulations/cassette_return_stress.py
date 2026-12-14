"""Shared post-release drift and local complex response errors on the frozen two-sign clock."""

from dataclasses import dataclass

import numpy as np

from simulations.cassette_adder import projected_range
from simulations.cassette_receiver import arc
from simulations.cassette_residual import PAIRS, PORTS, Packet


PERIOD = 480
READ_PORT = (1, 0)
REFS = np.asarray(arc(2.))


@dataclass(frozen=True)
class Screen:
    lower: np.ndarray
    rest: np.ndarray
    reachable: np.ndarray
    grid_error: np.ndarray
    indices: tuple
    frequencies: np.ndarray


def ages(frequency, rate, windows=(124, 184), spacing=44):
    """Seconds since each release for both windows, each displacement and both ports."""
    centers = np.array(windows)[:, None, None] + np.array([spacing, 0])
    return centers / frequency + np.arange(-1, 2)[None, :, None] / rate


def shifted(model, seconds, frequency, drift, delta=0.):
    """The earlier-packet phase advances another full packet on every recurrence."""
    rotation = np.exp(2j * np.pi * drift * seconds)[:, :, None, :, None]
    step = np.exp(2j * np.pi * drift * PERIOD / frequency)
    return Packet((model.current + delta) * rotation, model.previous * rotation * step, model.ratio * step)


def shape(model, changes):
    """A fixed local displacement for each age; the two bit polarities follow the same command axis."""
    center = model.current[:, 1:2]
    unit = np.divide(center, abs(center), out=np.ones_like(center), where=abs(center) > 0)
    return unit * np.asarray(changes)[:, None, None, :, None]


def floor(values, angle, radius):
    """Minimize signed projection over angle, then the disk and the multiplicative gain."""
    phase = np.minimum(np.pi, abs(np.angle(values)) + angle)
    low = abs(values) * np.cos(phase) - radius
    return np.minimum(.9 * low, 1.1 * low)


def screen(model, seconds, frequency, angle, guard, hz, radius, step_hz=.5, linked=False):
    """Continuous lower bound and a separate attainable two-packet grid minimum per read."""
    if hz < 0 or radius < 0 or step_hz <= 0 or abs(model.ratio) >= 1:
        raise ValueError('expected stable motion and nonnegative errors')
    samples = int(np.ceil(hz / step_hz))
    offsets = np.linspace(-hz, hz, 2 * samples + 1)
    axes = REFS
    phase = 2j * np.pi * offsets[:, None, None, None] * seconds
    rotation = np.exp(phase)[:, None, :, :, None, :, None] * axes[None, :, None, None, None, None, None]
    old_step = np.exp(2j * np.pi * offsets * PERIOD / frequency)[:, None, None, None, None, None, None]
    prior = rotation * model.previous * old_step
    bottom, top = projected_range(prior, angle)
    if linked:
        allowed = np.any(PAIRS[None] == np.arange(2)[:, None, None], axis=2)
        def permitted(limits):
            values = limits[..., PORTS, PAIRS].sum(axis=-1)
            return np.where(allowed[:, None, None], values, np.inf).min(axis=-1)

        old = np.stack((permitted(-top), permitted(bottom)), axis=-1)
    else:
        old = np.stack((-top.max(axis=-1).sum(axis=-1), bottom.min(axis=-1).sum(axis=-1)), axis=-1)
    old = np.minimum(old, 0.)
    magnitude = abs(model.ratio)
    remainder = 1.1 * abs(prior).max(axis=-1).sum(axis=-1) * magnitude / (1 - magnitude)
    newer = rotation * model.current
    scaled_radius = radius * abs(axes)[None, :, None, None, None, None, None]
    low, high = (floor(sign * newer, angle, scaled_radius)[..., PORTS, PAIRS].sum(axis=-1) for sign in (1, -1))
    target = PAIRS[:, READ_PORT].T[:, None, None, :]
    current = np.where(target, low, high) - guard
    history = np.where(target, old[..., 1, None], old[..., 0, None])
    finite = current + history

    def curvature(terms, times):
        return (abs(terms).max(axis=-1) * (2 * np.pi * times[:, :, None, :]) ** 2).sum(axis=-1)

    width = hz / samples if samples else 0.
    scale = 1.1 * abs(axes)[:, None, None, None] * width ** 2 / 8
    local = scale * curvature(model.current, seconds)
    error = local + scale * curvature(model.previous, seconds + PERIOD / frequency)
    reduce_axes = (0, 1, 3, 4, 5)
    lower = (finite - remainder[..., None] - error[..., None]).min(axis=reduce_axes)
    rest = (current - local[..., None]).min(axis=reduce_axes)
    reachable = finite[:, :3].min(axis=reduce_axes)
    indices = tuple(np.unravel_index(values.argmin(), values.shape) for values in finite[:, :3].transpose(2, 0, 1, 3, 4, 5))
    return Screen(lower, rest, reachable, error.max(axis=(0, 2, 3)), indices, offsets)


def witness(model, seconds, frequency, angle, guard, radius, tested, read, linked=False):
    """Realize a two-packet grid minimum, never using the tangent point as a physical phase."""
    sample, ref, place, turn, code = tested.indices[read]
    drift = tested.frequencies[sample]
    axis = REFS[ref]
    direction = 2 * int(PAIRS[code, READ_PORT[read]]) - 1
    clock = shifted(model, seconds, frequency, drift)
    index = read, place, turn

    def adverse(values, disk):
        phase = np.clip(-np.angle(-direction * axis * values), -angle, angle)
        rotation = np.exp(1j * phase)
        gain = np.where(direction * (axis * values * rotation).real < disk, 1.1, .9)
        return gain * rotation

    older = clock.previous[index]
    prior_drives = adverse(older, 0.)
    prior = (direction * axis * older * prior_drives).real[PORTS, PAIRS].sum(axis=1)
    if linked:
        prior[~np.any(PAIRS == read, axis=1)] = np.inf
    previous = int(prior.argmin()) if prior.min() < 0 else 4
    previous_drive = prior_drives[PORTS, PAIRS[previous]] if previous < 4 else np.zeros(2, complex)
    drive = adverse(clock.current[index][PORTS, PAIRS[code]], radius)
    change = np.zeros((2, 2), complex)
    unit = shape(model, np.ones((2, 2)))[read, 0, turn, PORTS, PAIRS[code]]
    rotation = np.exp(2j * np.pi * drift * seconds[read, place])
    change[read] = -direction * radius * np.conj(axis * rotation * unit * drive / abs(drive))
    perturbed = shifted(model, seconds, frequency, drift, shape(model, change))
    old = 0j if previous == 4 else older[PORTS, PAIRS[previous]] @ previous_drive
    terms = perturbed.current[index][PORTS, PAIRS[code]] * drive
    raw = (axis * (old + terms.sum())).real
    value = raw - direction * guard
    np.testing.assert_allclose(direction * value, tested.reachable[read], rtol=0, atol=1e-8)
    record = dict(read=read, previous=previous, code=code, target=int(direction > 0), turn=turn, shift=place - 1,
                  drift_hz=drift, axis_deg=np.angle(axis, deg=True), first_mv=(axis * terms[0]).real,
                  second_mv=(axis * terms[1]).real, prior_mv=(axis * old).real, value_mv=value,
                  replay_mv=direction * value, wrong=bool((value > 0) != (direction > 0)))
    return record, previous_drive, drive, change