"""R234. Full-band, arbitrary-phase one-sided tolerance guards with release history."""

import numpy as np

from simulations.cassette_chord import GRID_STEPS, SCALE, electrical_modes, power_terms, released
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, SLOT, TONES
from simulations.cassette_spatial import hub, patch_model


COMPONENTS = 64
IDS = np.arange(COMPONENTS)
MINIMUM = SCALE * LOW
MAXIMUM = SCALE * HIGH * np.sqrt(COMPONENTS)
DEPTH = 8
DESIGNS = ('terminal', 'glass', 'capped', 'wired')


def encode(delta, radius):
    if delta.shape != (len(radius), COMPONENTS) or (radius < 0).any():
        raise ValueError('expected a nonnegative radius and 64 residual components')
    ratio = np.divide(delta, radius[:, None], out=np.zeros_like(delta, dtype=float), where=radius[:, None] > 0)
    return SCALE * np.clip(ratio, -1., 1.)


def model_for(design, **condition):
    if design == 'terminal':
        return None
    if design == 'wired':
        return electrical_modes(TONES[IDS])
    if design not in ('glass', 'capped'):
        raise ValueError('unknown meter')
    tile = hub([IDS], **condition)
    return patch_model(tile, IDS, COMPONENTS ** 2 if design == 'glass' else 65)


def matrices(model):
    """Real coordinates are all cosine components followed by all imaginary ones."""
    symmetric, hermitian, plus, minus = power_terms(model)
    basis = np.eye(len(TONES), dtype=complex)[:, IDS]
    basis = np.column_stack((basis, 1j * basis))
    quadratic = (basis.T @ symmetric @ basis + basis.conj().T @ hermitian @ basis).real
    read = basis.T @ plus + basis.conj().T @ minus
    return (quadratic + quadratic.T) / 2, read, released(model) @ basis, np.exp(model[0] * SLOT)


def guard(model):
    smallest = largest = 1.
    early = tail = 0.
    if model is not None:
        matrix, read, injection, coast = matrices(model)
        spectrum = np.linalg.eigvalsh(matrix)
        smallest, largest = spectrum[0], spectrum[-1]
        for delay in range(DEPTH):
            early += np.linalg.norm((read @ ((coast ** delay)[:, None] * injection)).real, 2)
        ratio = abs(coast).max()
        if ratio >= 1:
            raise ValueError('unbounded history')
        tail = np.linalg.norm(read, 2) * np.linalg.norm(injection, 2) * ratio ** DEPTH / (1 - ratio)
    return threshold(smallest, largest, early, tail, MAXIMUM)


def threshold(smallest, largest, early, tail, ceiling):
    if ceiling < MINIMUM:
        raise ValueError('no unsafe norm in the declared range')
    penalty = ceiling * (early + tail)
    candidates = [MINIMUM, ceiling]
    if smallest > 0:
        candidates.append(np.clip(penalty / (2 * smallest), MINIMUM, ceiling))
    floor = min(smallest * radius ** 2 - penalty * radius for radius in candidates) - ALLOWANCE
    gate = max(0., (np.ceil(GRID_STEPS * floor) - 1) / GRID_STEPS)
    return dict(minimum=smallest, maximum=largest, first=early, tail=tail, penalty=penalty,
                floor=floor, threshold=gate, enabled=gate > 0)


class Meter:
    def __init__(self, model):
        self.model = model
        if model is not None:
            self.quadratic, self.read, self.injection, self.coast = matrices(model)
            self.state = np.zeros_like(self.coast)

    def signal(self, drives):
        if drives.ndim != 2 or drives.shape[1] != COMPONENTS:
            raise ValueError('expected one row of 64 amplitudes per slot')
        if self.model is None:
            return (abs(drives) ** 2).sum(axis=1)
        data = np.column_stack((drives.real, drives.imag))
        steady = (data @ self.quadratic * data).sum(axis=1)
        terminal = data @ self.read
        inject = data @ self.injection.T
        for index in range(len(data)):
            steady[index] += (terminal[index] @ self.state).real
            self.state = self.coast * self.state + inject[index]
        return steady