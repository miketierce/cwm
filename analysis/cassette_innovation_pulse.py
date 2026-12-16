"""R283. Probe a moving plate for just one cycle, with no change to its prehistory."""

from itertools import product
from typing import NamedTuple

import numpy as np

from analysis.cassette_frame_band import demodulate
from analysis.cassette_innovation import HELD, LAUNCHES, MASSES, PHASES, SENSORS, SHIFT, TEST_LABELS, evaluate
from analysis.cassette_innovation_cone import split
from analysis.cassette_innovation_null import project
from simulations.cassette_frame_null import basis
from simulations.cassette_innovation import histories


WAVES = {'silent': (0., 0), 'late': (2.5, 1), 'reverse': (2.5, -1), 'early': (0., 1), 'full': (0., 12)}
PLANS = (('current', 'joint'), ('dark2', 'light'), ('dark2', 'all'), ('difference2', 'light'))


class Waveforms(NamedTuple):
    cold: np.ndarray
    ringing: np.ndarray
    comoving: np.ndarray
    early: np.ndarray
    late: np.ndarray
    full: np.ndarray

    def excitation(self, wave):
        if wave == 'reverse':
            return -self.late
        if wave == 'silent':
            return 0.
        if wave not in WAVES:
            raise ValueError('unknown probe schedule')
        return getattr(self, wave)


def simulate(field, masses, quality=300., ppm=0., phases=PHASES, cycles=12):
    parts = []
    for index, mass in enumerate((0., *masses)):
        motion, step = histories(field, mass, phases, quality, ppm * 1e-6, cycles)
        conditioning = motion.cold if cycles == 12 else step.pulse(phases, 0., cycles)
        values = (conditioning, motion.ringing, motion.comoving, step.pulse(phases, 0.),
                  step.pulse(phases, 2.5), motion.cold)
        parts.append([value[..., :1 if index == 0 else 4, :] for value in values])
    return Waveforms(*(np.concatenate(group, axis=-2) for group in zip(*parts)))


def readings(values, gain):
    return Waveforms(*(demodulate((value * gain).real, 9) for value in values))


def references(cycles):
    ideal = basis(sources=SENSORS)
    source = simulate(ideal, MASSES, cycles=cycles)
    nominal = readings(source, 1.)
    axes = []
    for quality, ppm in ((3., 0.), (0., 5.)):
        high = readings(simulate(ideal, (), 300. + quality, ppm, cycles=cycles), 1.)
        low = readings(simulate(ideal, (), 300. - quality, -ppm, cycles=cycles), 1.)
        axes.append(Waveforms(*((upper - lower) / 2 for upper, lower in zip(high, low))))
    return nominal, axes


def experiments(cycles=12):
    nominal, axes = references(cycles)
    field = basis(receiver=SHIFT, sources=SENSORS)
    calibration = readings(simulate(field, (), cycles=cycles), 1.005)
    trials = []
    for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
        values = simulate(field, MASSES + HELD, quality, ppm, cycles=cycles)
        trials.extend(readings(values, 1.005 * (1 + 1j * error)) for error in (0., .0001))
        print('conditioning cycles', cycles, ppm, quality, flush=True)
    return (nominal, calibration, Waveforms(*(np.stack(group) for group in zip(*trials)))), axes


def score(panels, axes, launch, wave, method, rule, moving):
    arguments = project(panels, axes, launch, wave, method, moving)
    record = evaluate(*arguments) if rule == 'joint' else split(*arguments, rule, labels=TEST_LABELS)
    return {key: record[key] for key in ('cases', 'correct', 'certified', 'false', 'missed', 'wrong', 'ties', 'lower', 'gain')}


def sweep(panels, axes):
    for wave, (start, cycles) in WAVES.items():
        for launch in LAUNCHES:
            for method, rule in PLANS:
                for moving in (False, True):
                    yield dict(wave=wave, onset=start, cycles=abs(cycles), launch=launch, reader=method,
                               rule=rule, comoving=int(moving), **score(panels, axes, launch, wave, method, rule, moving))


def budget(panels, axes, cycles):
    launches = (1, *LAUNCHES) if cycles == 12 else LAUNCHES
    for launch in launches:
        for wave in (('early', 'full') if launch == 1 else ('silent', 'early')):
            added = WAVES[wave][1]
            total = (launch - 1) * cycles + added if launch != 'limit' else None
            for method, rule in PLANS:
                if method == 'difference2' and launch == 1:
                    continue
                for moving in ((False,) if launch == 1 else (False, True)):
                    yield dict(launch=launch, conditioning=cycles if launch != 1 else 0, wave=wave, added=added,
                               total=total, force2_ms=total / 6 if total is not None else None,
                               elapsed_ms=(launch - 1) * 5 + 4 if launch != 'limit' else None, reader=method,
                               rule=rule, comoving=int(moving), **score(panels, axes, launch, wave, method, rule, moving))