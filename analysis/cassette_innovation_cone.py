"""R278. Separate the empty cone from location in its orthogonal complement."""

import numpy as np

from analysis.cassette_frame_balance import boundary
from analysis.cassette_innovation import LABEL_EMPTY, LABELS, LAUNCHES, NOISE, TEST_LABELS, counts
from analysis.cassette_innovation_null import project
from simulations.cassette_frame_null import unit


METHODS = ('current', 'difference', 'dark2', 'dark3', 'pair2', 'predict2', 'difference2')


def decompose(values, normal):
    scalar = values @ normal.conj()
    return abs(scalar), values - scalar[..., None] * normal


def location(values, truth, templates, labels):
    reference = unit(templates)
    lengths = np.linalg.norm(values, axis=1)
    scores = abs(values @ reference.conj().T)
    best = np.column_stack([scores[:, labels == label].max(axis=1) for label in range(4)])
    ties = (best >= best.max(axis=1, keepdims=True) - 1e-10 * lengths[:, None]).sum(axis=1) > 1
    answers = np.where(ties, -1, best.argmax(axis=1))
    projectors = reference[..., None] * reference[:, None].conj()
    margins = np.full(len(truth), np.inf)
    for label in range(4):
        active = truth == label
        if active.any():
            correct = np.where(labels == label, scores[active], -np.inf).argmax(axis=1)
            forms = projectors[correct, None] - projectors[labels != label]
            margins[active] = boundary(values[active, None], forms)[0].min(axis=1)
    return answers, margins


def binary(values, truth, templates):
    reference = unit(templates)
    similarities = abs(values @ reference.conj().T)
    nearest = similarities[:, 1:].argmax(axis=1) + 1
    projector = reference[..., None] * reference[:, None].conj()
    forms = projector[1:] - projector[0]
    distances = boundary(values[:, None], forms)[0]
    empty = truth == LABEL_EMPTY
    margins = np.where(empty, -distances.max(axis=1), distances[np.arange(len(values)), nearest - 1])
    advantage = similarities[np.arange(len(values)), nearest] - similarities[:, 0]
    tie = abs(advantage) <= 1e-10 * np.linalg.norm(values, axis=1)
    return np.where(tie, -1, (advantage > 0.).astype(int)), margins


def split(signals, templates, gain, mode, labels=TEST_LABELS, tangent=None):
    truth = np.tile(labels, len(signals))
    values = signals.reshape(-1, signals.shape[-1])
    selected = templates if mode in ('all', 'mixed') else templates[:5]
    direction = templates[1:] if mode == 'all' else templates[1:5]
    if mode == 'tangent':
        if tangent is None:
            raise ValueError('missing tangent responses')
        direction = tangent[1:5]
    elif mode not in ('light', 'all', 'mixed'):
        raise ValueError('unknown location rule')
    decision, detection = binary(values, truth, selected)
    normal = unit(templates[0])
    changes = decompose(direction, normal)[1]
    residual = decompose(values, normal)[1]
    localized, distances = location(residual, truth, changes, LABELS[1:len(changes) + 1])
    answers = np.where(decision == 1, localized, np.where(decision == 0, LABEL_EMPTY, -1))
    correct_detection = decision == (truth != LABEL_EMPTY).astype(int)
    return dict(mode=mode, binary_clear=int((correct_detection & (detection > gain * NOISE)).sum()),
                binary_correct=int(correct_detection.sum()), detection_min=float(detection.min() / gain),
                location_min=float(distances.min() / gain), template_bytes=selected.nbytes,
                extra_bytes=changes.nbytes if mode == 'tangent' else 0,
                **counts(answers, np.minimum(detection, distances), truth, gain))


def cone(signals, templates, gain, light=False, labels=TEST_LABELS):
    truth = np.tile(labels, len(signals))
    normal = unit(templates[0])
    count = 4 if light else len(templates) - 1
    amplitude, changes = decompose(templates[1:count + 1], normal)
    cutoff = .5 * np.arctan2(np.linalg.norm(changes, axis=1), amplitude).min()
    parallel, residual = decompose(signals.reshape(-1, signals.shape[-1]), normal)
    gap = np.linalg.norm(residual, axis=1) * np.cos(cutoff) - parallel * np.sin(cutoff)
    present = truth != LABEL_EMPTY
    decision = np.where(present, gap, -gap)
    selected, distance = location(residual, truth, changes, LABELS[1:count + 1])
    answers = np.where(gap > 0., selected, np.where(gap < 0., LABEL_EMPTY, -1))
    record = counts(answers, np.minimum(decision, distance), truth, gain)
    return dict(cutoff=float(np.rad2deg(cutoff)), detected=int((decision > 0).sum()),
                detection_clear=int((decision > gain * NOISE).sum()), detection_min=float(decision.min() / gain),
                binary_false=int((~present & (gap > 0)).sum()), binary_missed=int((present & (gap < 0)).sum()),
                template_bytes=templates[:count + 1].nbytes, **record)


def sweep(panels, axes):
    for launch in LAUNCHES:
        for drive in (0, 1):
            for method in METHODS:
                arguments = project(panels, axes, launch, drive, method)
                for light in (False, True):
                    yield dict(launch=launch, drive_ms=drive * 4, reader=method, light=int(light),
                               **cone(*arguments, light=light))