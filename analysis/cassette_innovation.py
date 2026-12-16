"""R276. A scheduled load change in a moving, previously empty plate."""

from itertools import product
from typing import NamedTuple

import numpy as np
from scipy.linalg import block_diag

from analysis.cassette_frame_balance import MASSES, NOISE
from analysis.cassette_frame_band import demodulate
from analysis.cassette_frame_echo import HELD, LABELS, TEST_LABELS, anchor_map, classify
from analysis.cassette_frame_location import POINTS, SHIFT
from analysis.cassette_frame_sampling import PHASES
from simulations.cassette_frame_null import basis
from simulations.cassette_frame_plate import orbit
from simulations.cassette_frame_transient import CHECKPOINTS
from simulations.cassette_innovation import response


LAUNCHES = (*range(2, 17), 'limit')
PRIMARY = 9
READERS = ('current', 'pair', 'difference', 'prediction')
CONDITIONS = tuple(product((-50, 0, 50), (270., 300., 330.), (0., .0001)))
SITE = POINTS[9]
SENSORS = orbit(SITE)
LABEL_EMPTY = 4
ANCHOR = 1. / 32


class Panel(NamedTuple):
    cold: np.ndarray
    ringing: np.ndarray
    comoving: np.ndarray


def fields(field, masses, quality=300., ppm=0., phases=PHASES):
    solutions = [response(field, mass, phases, quality, ppm * 1e-6) for mass in (0., *masses)]
    return Panel(*(np.concatenate([getattr(result, key)[..., :1 if index == 0 else 4, :]
                                  for index, result in enumerate(solutions)], axis=-2) for key in Panel._fields))


def measure(panel, gain):
    return Panel(*(demodulate((record * gain).real, 9) for record in panel))


def panels():
    nominal = measure(fields(basis(sources=SENSORS), MASSES), 1.)
    field = basis(receiver=SHIFT, sources=SENSORS)
    calibration = measure(fields(field, ()), 1.005)
    measured = []
    for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
        panel = fields(field, MASSES + HELD, quality, ppm)
        for error in (0., .0001):
            measured.append(measure(panel, 1.005 * (1 + 1j * error)))
        print('empty history', ppm, quality, flush=True)
    trials = Panel(*(np.stack(entries) for entries in zip(*measured)))
    return nominal, calibration, trials


def episode(panel, launch, drive, comoving=False):
    emitted = panel.excitation(drive) if isinstance(drive, str) else drive * panel.cold
    if launch == 1:
        if not drive or drive == 'silent':
            raise ValueError('no field to observe from rest')
        return emitted, None
    index = CHECKPOINTS.index(launch)
    earlier = CHECKPOINTS.index(launch - 1 if launch != 'limit' else launch)
    previous = panel.ringing[..., earlier, 0, :] + panel.cold[..., 0, :]
    past = panel.comoving if comoving else panel.ringing
    current = past[..., index, :, :] + emitted
    return current, previous


def correction(nominal, measured):
    return anchor_map(nominal, measured, int(abs(nominal).argmax()))


def projection(name, empty, previous):
    width = len(empty)
    if name == 'current':
        return np.eye(width)
    if name == 'pair':
        return np.eye(2 * width)
    if name not in ('difference', 'prediction'):
        raise ValueError('unknown history reader')
    length = np.linalg.norm(previous)
    if length == 0.:
        raise ValueError('missing prior motion')
    direction = previous.conj() / length
    predictor = np.eye(width) if name == 'difference' else np.outer(empty, direction) / length
    return np.block([[np.eye(width), -predictor], [np.zeros((1, width)), ANCHOR * direction[None]]])


def features(reference, installed, observations, name):
    templates, prior = reference
    current, previous = observations
    mapping = correction(templates[0], installed[0][0])
    operator = projection(name, templates[0], prior)
    noise = np.sqrt(3.)
    if name != 'current':
        mapping = block_diag(mapping, correction(prior, installed[1]))
        templates = np.column_stack((templates, np.broadcast_to(prior, templates.shape)))
        current = np.concatenate((current, np.broadcast_to(previous[:, None], current.shape)), axis=-1)
        noise *= np.sqrt(2.)
    transform = operator @ mapping
    return current @ transform.T, templates @ operator.T, noise * np.linalg.norm(transform, ord=2)


def counts(answers, margins, truth, gain):
    correct = answers == truth
    empty = truth == LABEL_EMPTY
    wrong_location = ~empty & (answers >= 0) & (answers != LABEL_EMPTY) & ~correct
    clear = (margins > gain * NOISE) & correct
    return dict(cases=len(truth), correct=int(correct.sum()), certified=int(clear.sum()),
                empty=int(empty.sum()), false=int((empty & (answers >= 0) & ~correct).sum()),
                missed=int((~empty & (answers == LABEL_EMPTY)).sum()), wrong=int(wrong_location.sum()),
                ties=int((answers < 0).sum()), lower=float(margins.min() / gain), gain=float(gain),
                answers=' '.join(map(str, answers)), passed=' '.join(map(str, clear.astype(int))))


def evaluate(signals, templates, gain, labels=TEST_LABELS):
    truth = np.tile(labels, len(signals))
    values = signals.reshape(-1, signals.shape[-1])
    answers, margins = classify(values, truth, templates)
    return counts(answers, margins, truth, gain)


def service(nominal, calibration, trials):
    for launch in (1, *LAUNCHES):
        for drive in ((1,) if launch == 1 else (0, 1)):
            reference, installed, measured = (episode(panel, launch, drive) for panel in (nominal, calibration, trials))
            for name in (('current',) if launch == 1 else READERS):
                signals, templates, gain = features(reference, installed, measured, name)
                yield dict(launch=launch, drive_ms=4 * drive, reader=name, prior_bytes=0 if name == 'current' else 144,
                           template_bytes=templates.nbytes, **evaluate(signals, templates, gain))