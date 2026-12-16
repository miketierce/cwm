"""R291. Predict the unoccupied portion of the late motion without seeing any load."""

from typing import NamedTuple

import numpy as np
from scipy import linalg

from analysis.cassette_frame_sampling import PHASES, WINDOWS
from analysis.cassette_innovation import correction
from analysis.cassette_innovation_challenge import TRUTH
from analysis.cassette_innovation_cone import split
from analysis.cassette_innovation_null import complement
from analysis.cassette_presignal import BOUND, POST, PREFIX, PRIOR, SENSORS, prefix, times
from simulations.cassette_frame_null import basis
from simulations.cassette_presignal import components


METHODS = ('static', 'scale', 'common', 'weak', 'physical', 'strong')
RIDGE = dict(common=1., weak=.01, physical=1., strong=100.)


class Bank(NamedTuple):
    reference: np.ndarray
    encoder: np.ndarray


def archived_bank(placement='before'):
    with np.load(PRIOR / 'one_cycle.npz', allow_pickle=False) as archive:
        reference = archive['nominal_' + placement]
        encoder = complement(archive['derivatives_' + placement].T)
    return Bank(reference, encoder)


def cycles(samples, indices=slice(None), stride=1, offset=0):
    if stride not in (1, 2, 4):
        raise ValueError('expected a cycle stride of 1, 2 or 4')
    if not 0 <= offset < stride:
        raise ValueError('offset outside the sampling stride')
    phases = PHASES[WINDOWS.ravel()].reshape(9, 16)[indices, offset::stride]
    kernel = np.exp(-1j * phases) * (stride / 8)
    return np.einsum('...ij,ij->...i', samples.reshape(*samples.shape[:-1], *kernel.shape), kernel)


def model_columns(field, seconds):
    nominal = components(field, seconds).sum(axis=1)
    frequency = (components(field, seconds, ppm=1.) - components(field, seconds, ppm=-1.)).real / 2
    damping = (components(field, seconds, 300.3) - components(field, seconds, 299.7)).real / .002
    common = np.column_stack((frequency.sum(axis=1) * 50., damping.sum(axis=1) * .1,
                              nominal.real * .0001, -nominal.imag * .0001))
    return np.column_stack((common, frequency * 25., damping * .05)) / np.sqrt(3.)


def regression(early, late, ridge=1.):
    covariance = early @ early.T + ridge * BOUND ** 2 * np.eye(len(early))
    return linalg.solve(covariance, early @ late.T, assume_a='pos').T


def operators(ticks=PREFIX, field=None):
    columns = model_columns(basis(sources=SENSORS) if field is None else field, times(np.r_[ticks, POST]))
    early = columns[:len(ticks)]
    late = cycles(columns[len(ticks):].T).T
    result = {'static': np.zeros((len(late), len(ticks)), complex)}
    for name, ridge in RIDGE.items():
        stop = 4 if name == 'common' else None
        result[name] = regression(early[:, :stop], late[:, :stop], ridge)
    return result


def real_gain(operator):
    return np.linalg.norm(np.vstack((operator.real, operator.imag)), ord=2)


def decision(templates, signals, cost):
    outcome = split(signals[None], templates, cost, 'all', TRUTH)
    return {field: outcome[field] for field in ('cases', 'correct', 'certified', 'false', 'missed', 'wrong', 'ties',
                                               'lower', 'gain', 'answers', 'passed')}


def score(data, bank, predictors, ticks=PREFIX, methods=METHODS, stride=1):
    templates = bank.reference @ bank.encoder.T
    installed = prefix(data.before, ticks)
    changes = prefix(data.current, ticks) - installed[:, None]
    for fixture, reference in enumerate(installed):
        baseline = cycles(data.calibration[fixture], stride=stride)
        mapping = bank.encoder @ correction(bank.reference[0], baseline)
        late_cost = np.sqrt(3. * stride) * np.linalg.norm(mapping, ord=2)
        for name in methods:
            if name == 'scale':
                operator = np.outer(baseline, reference) / (reference @ reference)
            else:
                operator = predictors[name]
            early_cost = np.sqrt(24.) * real_gain(mapping @ operator)
            for condition, difference in enumerate(changes[fixture]):
                queried = data.query[fixture, condition]
                forecast = operator @ difference
                observed = cycles(queried, stride=stride)
                audit = observed[0] - baseline
                corrected = (observed - forecast) @ mapping.T
                record = decision(templates, corrected, late_cost + early_cost)
                yield dict(fixture=fixture, condition=condition, method=name, samples=0 if name == 'static' else len(ticks),
                           mismatch=np.linalg.norm(audit), residual=np.linalg.norm(audit - forecast),
                           projected=np.linalg.norm(mapping @ (audit - forecast)),
                           early_gain=early_cost, **record)


def summary(records):
    for condition in sorted({row['condition'] for row in records}):
        for method in dict.fromkeys(row['method'] for row in records):
            group = [row for row in records if row['method'] == method and row['condition'] == condition]
            totals = {field: sum(row[field] for row in group)
                      for field in ('cases', 'correct', 'certified', 'false', 'missed', 'wrong', 'ties')}
            yield dict(condition=condition, method=method, fixtures=len(group), **totals,
                       lower=min(row['lower'] for row in group), gain=max(row['gain'] for row in group),
                       projected_rms=np.sqrt(np.mean([row['projected'] ** 2 for row in group])),
                       residual_rms=np.sqrt(np.mean([row['residual'] ** 2 for row in group])))