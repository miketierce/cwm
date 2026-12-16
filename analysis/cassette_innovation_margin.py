"""R280. Test whether an uncertain location is reachable with real pickup noise."""

import numpy as np

from analysis.cassette_frame_band import demodulate
from analysis.cassette_frame_sampling import PHASES, WINDOWS
from analysis.cassette_innovation import CONDITIONS, LABEL_EMPTY, LAUNCHES, NOISE, TEST_LABELS, episode
from analysis.cassette_innovation_cone import decompose, split
from analysis.cassette_innovation_null import join, transforms
from simulations.cassette_frame_null import unit


def lift(phasors):
    samples = np.zeros(phasors.shape[:-1] + PHASES.shape)
    ticks = WINDOWS.reshape(9, 16)
    samples[..., ticks] = (phasors[..., None] * np.exp(1j * PHASES[ticks])).real
    return samples


def challenge(value, operator, templates, target):
    directions = unit(decompose(templates[1:5], unit(templates[0]))[1])
    observed = operator @ value
    scores = abs(directions.conj() @ observed)
    order = np.argsort(-scores)
    if order[0] != target:
        raise ValueError('expected correct nominal location')
    for competitor in order[1:]:
        pair = directions[[target, competitor]]
        gradient = operator.conj().T @ (pair.T @ (np.array([1., -1.]) * (pair.conj() @ observed)))
        direction = gradient.reshape(2, 9)
        scales = np.linalg.norm(direction, axis=1, keepdims=True)
        noise = -np.sqrt(3.) * NOISE * direction / np.where(scales == 0., 1., scales)
        samples = lift(noise)
        effective = demodulate(samples, 9).ravel()

        def decision(fraction):
            query = operator @ (value + fraction * effective)
            return int(split(query[None, None], templates, 1., 'light', labels=np.array([target]))['answers'])

        winner = decision(1.)
        fraction = None
        if winner != target:
            left, right = 0., 1.
            for _ in range(40):
                middle = (left + right) / 2
                if decision(middle) == target:
                    left = middle
                else:
                    right = middle
            fraction = right
        yield dict(rival=int(competitor), after=winner, fraction=fraction,
                   current=np.linalg.norm(samples[0]), previous=np.linalg.norm(samples[1]),
                   lift_error=abs(noise.ravel() - effective).max()), samples[:, WINDOWS.ravel()]


def audit(panels, axes):
    nominal, calibration, trials = panels
    records, perturbations = [], []
    for launch in LAUNCHES:
        encoder, transform, gain = transforms(nominal, calibration, axes, launch, 0, 'difference2')
        bank = join(episode(nominal, launch, 0), True) @ encoder.T
        observed = join(episode(trials, launch, 0), True)
        result = split(observed @ transform.T, bank, gain, 'light')
        passed = np.fromstring(result['passed'], sep=' ', dtype=int)
        for index in np.flatnonzero(passed == 0):
            case, column = divmod(int(index), len(TEST_LABELS))
            ppm, quality, shift = CONDITIONS[case]
            label = TEST_LABELS[column]
            if label == LABEL_EMPTY:
                raise ValueError('unexpected unresolved empty case')
            for entry, samples in challenge(observed[case, column], transform, bank, label):
                records.append(dict(launch=launch, case=case, column=column, ppm=ppm, quality=quality,
                                    shift=shift, target=label, **entry))
                perturbations.append(samples)
    return records, np.stack(perturbations)