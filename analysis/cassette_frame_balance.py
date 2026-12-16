"""R259. Compare empty-state nulling, baseline subtraction and stronger reference controls."""

from itertools import product

import numpy as np

from simulations.cassette_frame_null import (
    MASS, basis, channel, classify, drives, scattered, signs, unit,
)
from simulations.cassette_frame_plate import CENTER


MASSES = (.001, MASS, .05)
NOISE = 1e-4
GAINS = np.array([1., 1j, -1., -1j])
PLANS = ('pair', 'triad', 'mixed', 'three', 'balanced', 'fit_triad', 'fit_balanced', 'stale', 'twin')


def settings(system):
    layouts = drives(system)
    triad = np.array([[1., -1., 0., 0.], [1., 1., -2., 0.]])
    layouts['triad'] = unit(triad)
    layouts['pair'] = unit(np.array([[1., -1., 0., 0.], [1j, -1j, 0., 0.]]))
    return layouts


def balance(drive, baseline):
    support = np.any(drive != 0, axis=0)
    measured = np.where(support, baseline, 0.)
    direction = unit(measured)
    return unit(drive - np.outer(drive @ direction, direction.conj()))


def radii(values, templates):
    reference = unit(templates)
    overlap = abs(reference @ reference.conj().T)
    np.fill_diagonal(overlap, 0.)
    nearest = np.arccos(np.clip(overlap.max(axis=1), 0., 1.))
    alignment = abs((unit(values) * reference.conj()).sum(axis=1))
    margin = nearest / 2 - np.arccos(np.clip(alignment, 0., 1.))
    return np.linalg.norm(values, axis=1) * np.sin(np.maximum(0., margin))


def boundary(values, forms):
    eigenvalues, vectors = np.linalg.eigh(forms)
    positive, negative = vectors[..., -1], vectors[..., 0]
    high = np.sum(positive.conj() * values, axis=-1)
    low = np.sum(negative.conj() * values, axis=-1)
    gap = np.where(eigenvalues[..., -1] > 1e-12, abs(high) - abs(low), 0.)
    step = (negative * np.exp(1j * np.angle(low))[..., None] -
            positive * np.exp(1j * np.angle(high))[..., None]) * (gap / 2)[..., None]
    return gap / np.sqrt(2.), step


def exact_radii(values, templates):
    reference = unit(templates)
    projectors = reference[..., None] * reference[:, None].conj()
    rivals = np.array([[other for other in range(4) if other != label] for label in range(4)])
    forms = projectors[:, None] - projectors[rivals]
    distances, changes = boundary(values[:, None], forms)
    return distances.min(axis=1), forms, changes


def sign_radii(values):
    real = np.array([[0., 1.], [1., 0.]])
    imaginary = np.array([[0., -1j], [1j, 0.]])
    directions = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]])
    forms = directions[:, :, None, None] * np.stack((real, imaginary))
    distances, _ = boundary(values[:, None], forms)
    return distances.min(axis=1)


def fixtures():
    yield 'ideal', basis(), np.ones(4)
    yield 'offset', basis(receiver=CENTER + np.array([1e-5, -1e-5])), 1 + .005 * GAINS


def evaluate(plan, drive, training, empty, trials):
    support = int(np.any(drive != 0, axis=0).sum())
    fitted = plan.startswith('fit_')
    if fitted:
        drive = balance(drive, empty)
    baseline = empty @ drive.T
    labels = np.arange(4)
    cases = wrong = ambiguous = guaranteed = simple = 0
    certified = sign_certified = 0
    exact_min = sign_min = np.inf
    equality = 0.
    max_empty = 0.
    min_loaded = weakest = np.inf
    for system, gains in trials:
        leakage = (system.baseline * gains) @ drive.T
        if plan == 'stale':
            leakage = leakage - baseline
        elif plan == 'twin':
            leakage = np.zeros_like(leakage)
        max_empty = max(max_empty, np.linalg.norm(leakage))
        for mass in MASSES:
            signals = (scattered(system, mass) * gains) @ drive.T + leakage
            result = classify(signals, training)
            radiuses = radii(signals, training)
            distances, forms, changes = exact_radii(signals, training)
            at_tie = signals[:, None] + changes
            residual = np.einsum('...i,...ij,...j->...', at_tie.conj(), forms, at_tie)
            equality = max(equality, float(abs(residual).max()))
            exact_min = min(exact_min, distances.min())
            certified += int(((distances > NOISE) & (result == labels)).sum())
            min_loaded = min(min_loaded, np.linalg.norm(signals, axis=1).min())
            weakest = min(weakest, radiuses.min())
            cases += len(signals)
            ambiguous += int((result < 0).sum())
            wrong += int(((result >= 0) & (result != labels)).sum())
            guaranteed += int((radiuses > NOISE).sum())
            if plan.endswith('balanced'):
                simple += int((signs(signals) == labels).sum())
                margins = sign_radii(signals)
                sign_min = min(sign_min, margins.min())
                sign_certified += int((margins > NOISE).sum())
    return dict(plan=plan, sources=support, calibration=support if fitted or plan == 'stale' else 0,
                readings=len(drive) * (2 if plan == 'twin' else 1), cases=cases, wrong=wrong, ambiguous=ambiguous,
                guaranteed=guaranteed, radius=weakest, max_empty=max_empty, min_loaded=min_loaded,
                presence_gap=min_loaded - max_empty - 2 * NOISE, signs=simple if plan.endswith('balanced') else None,
                certified=certified, signed_radius=exact_min, equality=equality,
                sign_certified=sign_certified if plan.endswith('balanced') else None,
                sign_radius=sign_min if plan.endswith('balanced') else None)


def ordinary(training, trials):
    reference = unit(training.reshape(-1, 2))
    projectors = reference[..., None] * reference[:, None].conj()
    labels = np.arange(4)
    rivals = np.array([np.flatnonzero(np.arange(len(reference)) % 4 != label) for label in labels])
    cases = wrong = ambiguous = certified = 0
    weakest = min_loaded = np.inf
    max_empty = 0.
    for system, gains in trials:
        max_empty = max(max_empty, np.linalg.norm((system.baseline * gains)[:2]))
        for mass in MASSES:
            signals = ((system.baseline + scattered(system, mass)) * gains)[:, :2]
            scores = abs(unit(signals) @ reference.conj().T).reshape(4, len(MASSES), 4)
            best = scores.max(axis=1)
            winners = best.argmax(axis=1)
            tied = (best >= best.max(axis=1)[:, None] - 1e-10).sum(axis=1) > 1
            correct = labels + 4 * scores[labels, :, labels].argmax(axis=1)
            forms = projectors[correct, None] - projectors[rivals]
            distance = boundary(signals[:, None], forms)[0].min(axis=1)
            certified += int(((distance > NOISE) & ~tied & (winners == labels)).sum())
            min_loaded = min(min_loaded, np.linalg.norm(signals, axis=1).min())
            weakest = min(weakest, distance.min())
            cases += len(signals)
            wrong += int(((winners != labels) & ~tied).sum())
            ambiguous += int(tied.sum())
    return dict(cases=cases, wrong=wrong, ambiguous=ambiguous, certified=certified, lower=weakest,
                presence_gap=min_loaded - max_empty - 2 * NOISE)


def trials(field, installed):
    shifts = product((-50, 0, 50), (270., 300., 330.), (0., 1e-4))
    return [(channel(field, drift=shift * 1e-6, quality=quality), installed * (1 + 1j * error * GAINS))
            for shift, quality, error in shifts]


def direct_controls():
    ideal = channel(basis())
    training = np.stack([(ideal.baseline + scattered(ideal, mass))[:, :2] for mass in MASSES])
    for fixture, field, installed in fixtures():
        for scenario, tests in (('nominal', [(channel(field), installed)]), ('drift', trials(field, installed))):
            yield dict(fixture=fixture, scenario=scenario, **ordinary(training, tests))


def sweep():
    ideal = channel(basis())
    layouts = settings(ideal)
    for fixture, field, installed in fixtures():
        empty = channel(field).baseline * installed
        for scenario, tests in (('nominal', [(channel(field), installed)]), ('drift', trials(field, installed))):
            for plan in PLANS:
                name = 'ordinary' if plan in ('stale', 'twin') else plan.removeprefix('fit_')
                drive = layouts[name]
                training = scattered(ideal) @ drive.T
                yield dict(fixture=fixture, scenario=scenario, **evaluate(plan, drive, training, empty, tests))