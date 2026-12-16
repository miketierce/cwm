"""R258. A center null, mirror excitations and a localized inertia change."""

from typing import NamedTuple

import numpy as np

from simulations.cassette_frame_plate import CENTER, SIDE, footprint, frequencies, modes, orbit
from simulations.cassette_fixed_rom import DENSITY, REFERENCE_Q, THICKNESS


FREQUENCY = 3000.
MASS = .01
MODAL_MASS = DENSITY * THICKNESS * np.prod(SIDE) / 4
SOURCES = orbit(np.array([.008, .016]))
CONTACTS = orbit(np.array([.014, .030]))
PARITIES = np.array([[1, -1, 1, -1], [1, 1, -1, -1], [1, -1, -1, 1]]) / 2
ORDERS = (1, 2, 4, 8, 16)


class Modes(NamedTuple):
    frequencies: np.ndarray
    sources: np.ndarray
    center: np.ndarray
    contacts: np.ndarray


class Channel(NamedTuple):
    baseline: np.ndarray
    local: np.ndarray
    pickup: np.ndarray
    self_response: np.ndarray


def basis(order=2, receiver=CENTER, sources=SOURCES, contacts=CONTACTS):
    indices = [(horizontal, vertical) for horizontal in range(1, 6 * order + 1)
               for vertical in range(1, 14 * order + 1)]
    return Modes(frequencies(indices), footprint(sources, indices, np.full(4, .0015)),
                 footprint(receiver, indices, np.array([.003]))[0], modes(contacts, indices))


def denominator(field, frequency=FREQUENCY, quality=REFERENCE_Q, drift=0.):
    ratio = field.frequencies * (1 + drift) / frequency
    return ratio ** 2 - 1. + 1j * ratio / quality


def channel(field, **conditions):
    response = 1. / denominator(field, **conditions)
    incident = field.sources * response
    return Channel(incident @ field.center, field.contacts @ incident.T,
                   field.contacts @ (response * field.center), field.contacts ** 2 @ response)


def scattered(system, mass=MASS):
    factor = mass * system.pickup / (1 - mass * system.self_response)
    return factor[:, None] * system.local


def loaded_solve(field, mass=MASS, **conditions):
    diagonal = np.diag(denominator(field, **conditions))
    return np.stack([field.center @ np.linalg.solve(diagonal - mass * np.outer(site, site), field.sources.T)
                     for site in field.contacts])


def drives(system):
    horizontal, vertical, product = PARITIES
    local = PARITIES @ system.local[0]
    if not np.isfinite(local).all() or (abs(local) < 1e-12).any():
        raise ValueError('unobservable reference parity')
    calibrated = np.stack((horizontal / local[0], vertical / local[1] + 1j * product / local[2]))
    calibrated /= np.linalg.norm(calibrated, axis=1, keepdims=True)
    return dict(pure=PARITIES[:2], three=PARITIES,
                mixed=np.stack((horizontal, (vertical + 1j * product) / np.sqrt(2))),
                balanced=calibrated, ordinary=np.eye(4)[:2])


def observe(system, drive, mass=MASS, subtract=False):
    transfer = scattered(system, mass)
    if not subtract:
        transfer = transfer + system.baseline
    return transfer @ drive.T


def signs(values):
    cross = values[..., 0].conj() * values[..., 1]
    down = cross.imag < 0
    across = (cross.real < 0) ^ down
    return across.astype(int) + 2 * down.astype(int)


def unit(values):
    lengths = np.linalg.norm(values, axis=-1, keepdims=True)
    if (lengths == 0).any():
        raise ValueError('zero received signal')
    return values / lengths


def classify(values, templates):
    scores = abs(unit(values) @ unit(templates).conj().T)
    answers = np.argmax(scores, axis=-1)
    ambiguous = np.sum(scores >= scores.max(axis=-1, keepdims=True) - 1e-10, axis=-1) > 1
    return np.where(ambiguous, -1, answers)


def minimum_angle(signals):
    normalized = unit(signals)
    overlaps = abs(normalized @ normalized.conj().T)
    return float(np.rad2deg(np.arccos(np.clip(overlaps[np.triu_indices(4, 1)].max(), 0., 1.))))


def patterns():
    system = channel(basis())
    factors = np.outer([.1, 1., 10.], np.exp(2j * np.pi * np.arange(16) / 16)).ravel()
    for name, drive in drives(system).items():
        signals = observe(system, drive, subtract=name == 'ordinary')
        queries = signals[None] * factors[:, None, None]
        labels = np.arange(4)
        answer = classify(queries, signals)
        power = classify(abs(queries) ** 2, abs(signals) ** 2)
        yield dict(plan=name, shots=len(drive), source_sites=int((abs(drive).max(axis=0) > 0).sum()),
                   baseline=float(abs(system.baseline @ drive.T).max()), min_signal=float(abs(signals).min()),
                   max_signal=float(abs(signals).max()), angle=minimum_angle(signals), tests=answer.size,
                   correct=int((answer == labels).sum()), ambiguous=int((answer == -1).sum()),
                   power_correct=int((power == labels).sum()),
                   simple=int((signs(queries) == labels).sum()) if name == 'balanced' else None)


def truncation():
    nominal = channel(basis())
    drive = drives(nominal)['balanced']
    reference = observe(nominal, drive)
    for order in ORDERS:
        field = basis(order)
        system = channel(field)
        signals = observe(system, drive)
        direct = loaded_solve(field) @ drive.T if order <= 2 else None
        yield dict(order=order, modes=len(field.frequencies), baseline=float(abs(system.baseline @ drive.T).max()),
                   min_signal=float(abs(signals).min()), relative=float(np.linalg.norm(signals - reference) /
                                                                       np.linalg.norm(reference)),
                   angle=minimum_angle(signals), correct=int((signs(signals) == np.arange(4)).sum()),
                   solve_peak=float(abs(direct - signals).max()) if direct is not None else None)