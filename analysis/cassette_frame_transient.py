"""R261. Time-specific dark combinations versus raw and calibrated direct pickups."""

from itertools import product

import numpy as np

from analysis.cassette_frame_balance import GAINS, MASSES, NOISE, balance, boundary, fixtures, settings
from simulations.cassette_frame_null import basis, channel, scattered, unit
from simulations.cassette_frame_transient import DEADLINES, PRIMARY, response


PLANS = ('early1', 'early2', 'equal2', 'raw3', 'steady3', 'early3', 'early4')


def projection(name, patterns, installed, ideal, steady):
    if name == 'steady3':
        return balance(patterns['triad'], steady)
    if name in ('early3', 'early4'):
        return balance(patterns['triad' if name == 'early3' else 'balanced'], installed)
    outputs = np.eye(4, dtype=complex)[:int(name[-1])]
    if name == 'equal2':
        outputs = outputs * (ideal / installed)
    return outputs


def decide(loaded, templates):
    signals = loaded.reshape(-1, loaded.shape[-1])
    rays = unit(templates.reshape(-1, templates.shape[-1]))
    classes = np.arange(len(rays)) % 4
    labels = np.arange(len(signals)) % 4
    scores = abs(unit(signals) @ rays.conj().T)
    best = np.stack([scores[:, classes == label].max(axis=1) for label in range(4)], axis=1)
    tied = (best >= best.max(axis=1)[:, None] - 1e-10).sum(axis=1) > 1
    winners = np.where(tied, -1, best.argmax(axis=1))
    correct = np.where(labels[:, None] == classes, scores, -np.inf).argmax(axis=1)
    rivals = np.nonzero(labels[:, None] != classes)[1].reshape(len(labels), -1)
    projection = rays[..., None] * rays[:, None].conj()
    forms = projection[correct, None] - projection[rivals]
    distances = boundary(signals[:, None], forms)[0].min(axis=1)
    return winners, distances


def traces(field, quality=300., drift=0.):
    empty = response(field, 0., quality, drift)[:, 0]
    loaded = np.stack([response(field, mass, quality, drift) for mass in MASSES], axis=1)
    return empty, loaded


def sweep():
    nominal = channel(basis())
    patterns = settings(nominal)
    reference, templates = traces(basis())
    for fixture, field, gains in fixtures():
        background = channel(field).baseline * gains
        empty = response(field, 0.)[:, 0] * gains
        trials = []
        for drift, quality in product((-50, 0, 50), (270., 300., 330.)):
            blank, loaded = traces(field, quality, drift * 1e-6)
            for error in (0., 1e-4):
                factors = gains * (1 + 1j * error * GAINS)
                trials.append((blank * factors, loaded * factors))
        blanks, signals = (np.stack(values, axis=1) for values in zip(*trials))
        for index, deadline in enumerate(DEADLINES):
            for name in PLANS:
                actual = projection(name, patterns, empty[index], reference[index], background)
                ideal = projection(name, patterns, reference[index], reference[index], nominal.baseline)
                bank = (scattered(nominal)[None] if name == 'steady3' else templates[index]) @ ideal.T
                received = signals[index] @ actual.T
                weights = np.linalg.norm(actual, ord=2)
                answers, margins = decide(received, bank)
                labels = np.arange(len(answers)) % 4
                floor = np.linalg.norm(received, axis=-1).min()
                ceiling = np.linalg.norm(blanks[index] @ actual.T, axis=-1).max()
                yield dict(fixture=fixture, deadline_ms=deadline, plan=name, channels=int(name[-1]),
                           calibration=int(name in ('equal2', 'steady3', 'early3', 'early4')),
                           rays=bank.shape[0] * 4, noise_gain=weights, cases=len(labels),
                           correct=int((answers == labels).sum()), ambiguous=int((answers < 0).sum()),
                           certified=int(((margins > weights * NOISE) & (answers == labels)).sum()),
                           lower=margins.min() / weights, presence_gap=floor - ceiling - 2 * weights * NOISE)
        print('transient fixture', fixture, flush=True)


def cutoffs():
    index = DEADLINES.index(PRIMARY)
    baseline = response(basis(), .01)[index]
    for order in (1, 2, 3):
        values = response(basis(order), .01)[index]
        for name in ('raw', 'triad'):
            pattern = settings(channel(basis()))['triad'] if name == 'triad' else np.eye(4)
            signal = values @ pattern.T
            difference = (values - baseline) @ pattern.T
            yield dict(order=order, modes=84 * order ** 2, pattern=name, deadline_ms=PRIMARY,
                       relative=np.linalg.norm(difference) / np.linalg.norm(baseline @ pattern.T),
                       min_norm=np.linalg.norm(signal, axis=1).min())