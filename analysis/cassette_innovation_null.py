"""R277. Reject changes along the empty plate's physical nuisance directions."""

import numpy as np
from scipy.linalg import block_diag

from analysis.cassette_frame_echo import LABELS
from analysis.cassette_innovation import (
    ANCHOR, LAUNCHES, SENSORS, Panel, correction, episode, evaluate, features, fields, measure, projection,
)
from simulations.cassette_frame_null import basis


METHODS = ('dark2', 'dark3', 'pair2', 'difference2', 'predict2', 'predict3')


def directions():
    field = basis(sources=SENSORS)
    axes = []
    for quality, ppm in ((3., 0.), (0., 5.)):
        high = measure(fields(field, (), 300 + quality, ppm), 1.)
        low = measure(fields(field, (), 300 - quality, -ppm), 1.)
        axes.append(Panel(*((upper - lower) / 2 for upper, lower in zip(high, low))))
    axes.append(measure(fields(field, ()), 1j))
    return axes


def complement(axes):
    left, singular, _ = np.linalg.svd(axes, full_matrices=True)
    rank = int((singular > singular[0] * 1e-12).sum())
    return left[:, rank:].conj().T


def reader(method, current, previous):
    width = len(current)
    count = int(method[-1]) + 1
    now = current[:, :count]
    if method.startswith('dark'):
        return complement(now[:, 1:])
    earlier = previous[:, :count]
    if method.startswith('predict'):
        inverse = np.linalg.pinv(earlier, rcond=1e-12)
        phase = ANCHOR * np.linalg.norm(earlier[:, 0]) * inverse[0]
        return np.block([[np.eye(width), -now @ inverse], [np.zeros((1, width)), phase[None]]])
    base = projection(method[:-1], now[:, 0], earlier[:, 0])
    axes = base @ np.vstack((now, earlier))
    return complement(axes[:, 1:]) @ base


def matrices(nominal, axes, launch, drive):
    responses = [episode(panel, launch, drive) for panel in (nominal, *axes)]
    current = np.column_stack([now[0] for now, _ in responses])
    previous = np.column_stack([old for _, old in responses]) if launch != 1 else None
    return current, previous


def worst_angle(templates):
    normalized = templates / np.linalg.norm(templates, axis=1, keepdims=True)
    correlation = abs(normalized @ normalized.conj().T)
    maximum = correlation[LABELS[:, None] != LABELS].max()
    return float(np.rad2deg(np.arccos(np.clip(maximum, 0., 1.))))


def transforms(nominal, calibration, axes, launch, drive, method):
    current, previous = matrices(nominal, axes, launch, drive)
    blank, old_blank = episode(calibration, launch, drive)
    operator = reader(method, current, previous)
    mapping = correction(current[:, 0], blank[0])
    noise = np.sqrt(3.)
    if not method.startswith('dark'):
        mapping = block_diag(mapping, correction(previous[:, 0], old_blank))
        noise *= np.sqrt(2.)
    transform = operator @ mapping
    return operator, transform, noise * np.linalg.norm(transform, ord=2)


def join(records, paired):
    values, previous = records
    if paired:
        prior = np.broadcast_to(previous[..., None, :], values.shape)
        return np.concatenate((values, prior), axis=-1)
    return values


def project(panels, axes, launch, drive, method, comoving=False):
    nominal, calibration, trials = panels
    reference = episode(nominal, launch, drive)
    observed = episode(trials, launch, drive, comoving)
    if method not in METHODS:
        return features(reference, episode(calibration, launch, drive), observed, method)
    operator, mapping, gain = transforms(nominal, calibration, axes, launch, drive, method)
    paired = not method.startswith('dark')
    return join(observed, paired) @ mapping.T, join(reference, paired) @ operator.T, gain


def services(nominal, calibration, trials, axes):
    for launch in LAUNCHES:
        for drive in (0, 1):
            for method in METHODS:
                signals, bank, gain = project((nominal, calibration, trials), axes, launch, drive, method)
                source = join(episode(nominal, launch, drive), not method.startswith('dark'))
                retained = np.linalg.norm(bank[0]) / np.linalg.norm(source[0])
                yield dict(launch=launch, drive_ms=4 * drive, reader=method, dimensions=bank.shape[1],
                           angle=worst_angle(bank), retained=retained, transform_bytes=bank.shape[1] * source.shape[1] * 16,
                           template_bytes=bank.nbytes, **evaluate(signals, bank, gain))