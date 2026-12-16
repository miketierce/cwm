"""R289. Reconstruct only the pre-contact information missing from the R288 archive."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_frame_sampling import RATE, WINDOWS
from analysis.cassette_innovation import NOISE, SENSORS
from analysis.cassette_innovation_drift import DRIFTS, FIXTURES, SEED
from analysis.cassette_innovation_study import OUTPUT as PRIOR
from analysis.cassette_innovation_window import setup
from simulations.cassette_frame_null import basis
from simulations.cassette_presignal import coast


EARLY = np.arange(16, 216)
PREFIX = np.arange(168, 216)
POST = WINDOWS.ravel() + 240
BOUND = NOISE * np.sqrt(24.)


class Data(NamedTuple):
    before: np.ndarray
    current: np.ndarray
    calibration: np.ndarray
    query: np.ndarray


def times(ticks):
    return (ticks + .5) / RATE


def signal(field, quality, ppm, gain):
    empty = coast(field, times(np.r_[EARLY, POST]), quality, ppm)
    return (gain * empty).real


def previous():
    generator = np.random.default_rng(SEED)
    with np.load(PRIOR / 'modal_drift.npz', allow_pickle=False) as archive:
        calibration = archive['calibration'][:, 0]
        query = archive['trials'][:, :, 0]
    reference, signals, checks = [], [], []
    for index in range(FIXTURES):
        field, settings = setup(generator)
        offsets = generator.uniform(-1., 1., size=(2, len(field.frequencies)))
        installed = signal(field, 300., 0., settings['installed'])
        reference.append(installed[:len(EARLY)])
        current = []
        for condition, (ppm, loss) in enumerate(DRIFTS):
            values = signal(field, settings['quality'] * (1 + loss * offsets[1]),
                            settings['ppm'] + ppm * offsets[0], settings['gain'])
            current.append(values[:len(EARLY)])
            baseline = abs(installed[len(EARLY):] - calibration[index]).max()
            unchanged = abs(values[len(EARLY):] - query[index, condition, 0]).max()
            if max(baseline, unchanged) >= 1e-7:
                raise ValueError('inconsistent empty continuation')
            checks.append(dict(fixture=index, condition=condition, ppm=ppm, loss=loss,
                               baseline=baseline, unchanged=unchanged))
        signals.append(current)
    return Data(np.stack(reference), np.stack(signals), calibration, query), checks


def prefix(values, ticks=PREFIX):
    indices = np.asarray(ticks) - EARLY[0]
    if np.any(indices < 0) or np.any(indices >= len(EARLY)):
        raise ValueError('outside the pre-contact record')
    return values[..., indices]


def baseline_errors():
    for ppm, _ in DRIFTS:
        record, = rows(PRIOR / 'drift.csv', placement='before', cycles=9, extra_ppm=ppm, bits=0)
        labels = np.fromstring(record['answers'], sep=' ', dtype=int).reshape(FIXTURES, 5)
        yield labels != [4, 0, 1, 2, 3]