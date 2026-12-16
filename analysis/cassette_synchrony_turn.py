"""R308. Two real samples in each period at a geometry-selected pair of phases."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_innovation import SENSORS
from analysis.cassette_innovation_drift import quantized
from analysis.cassette_innovation_null import complement
from analysis.cassette_innovation_prefix import ablation
from analysis.cassette_presignal import POST, times
from analysis.cassette_presignal_aperture import FIELDS
from analysis.cassette_presignal_clock import LAYOUTS
from analysis.cassette_presignal_forecast import Bank
from analysis.cassette_synchrony import PRIOR, directions, rate_weights
from analysis.cassette_synchrony_challenge import SCALE, select
from analysis.cassette_synchrony_reader import early_read, geometry, read
from simulations.cassette_frame_null import basis
from simulations.cassette_synchrony import empty_step


RULES = ('fixed', 'quiet', 'steep')
PAIRED = ('bridge', 'late_null', 'scalar', 'stacked', 'affine12')


class Sampling(NamedTuple):
    first: np.ndarray
    kernel: np.ndarray

    def measure(self, records, bits=0):
        values, clipped = quantized(records[..., np.stack((self.first, self.first + 4))], bits)
        return (values[..., 0, :] - 1j * values[..., 1, :]) * self.kernel, clipped


class Signed(NamedTuple):
    first: np.ndarray

    def measure(self, records, bits=0):
        return quantized(records[..., self.first], bits)


def sampling(slots):
    slots = np.asarray(slots)
    if slots.shape != (9,) or not np.issubdtype(slots.dtype, np.integer) or np.any((slots < 0) | (slots > 11)):
        raise ValueError('invalid sampling slots')
    first = np.arange(9) * 16 + slots
    return Sampling(first, np.exp(-1j * SCALE * times(POST[first])))


def choices(slopes):
    squared = slopes.reshape(9, 16) ** 2
    energy = squared[:, :12] + squared[:, 4:]
    return dict(fixed=np.zeros(9, dtype=int), quiet=energy.argmin(axis=1), steep=energy.argmax(axis=1))


def real_choices(slopes, empty):
    rates = abs(slopes.reshape(9, 16))
    return dict(fixed=np.zeros(9, dtype=int), quiet=rates.argmin(axis=1), steep=rates.argmax(axis=1),
                peak=abs(empty.reshape(9, 16)).argmax(axis=1))


def templates():
    yield from assemble(False)


def assemble(signed):
    with np.load(PRIOR / 'model.npz', allow_pickle=False) as archive:
        nominal, derivatives, secant = archive['nominal'], archive['derivatives'], archive['secant']
    step = empty_step(basis(sources=SENSORS))
    gate = SCALE * (times(POST) - .005)
    active = (step.pulse(gate + SCALE * 1e-7, 0.) - step.pulse(gate - SCALE * 1e-7, 0.))[0].real / .2
    _, velocity, growth = directions(POST)
    taps = dict(affine12=rate_weights(LAYOUTS['span12']))
    for placement, slope in enumerate((velocity, active)):
        patterns = real_choices(slope, nominal[placement, 0]) if signed else choices(slope)
        for rule, slots in patterns.items():
            schedule = Signed(np.arange(9) * 16 + slots) if signed else sampling(slots)
            reference, _ = schedule.measure(nominal[placement])
            axes, _ = schedule.measure(derivatives[:, placement])
            timing, _ = schedule.measure(secant[placement])
            direction, _ = schedule.measure(slope)
            single = dict(nominal_control=reference, derivatives_control=np.vstack((axes, timing)))
            pair = None
            if not placement:
                bank = Bank(reference, complement(axes.T))
                pair = geometry(bank, direction, schedule.measure(growth)[0], taps, 1 if signed else 2)
            yield placement, rule, schedule, single, pair, np.linalg.norm(direction)


def dual(pair, model, schedule, methods=PAIRED):
    for index in range(len(pair.observed)):
        blank, clipped = schedule.measure(pair.calibration[index], 12)
        observed, overloaded = schedule.measure(pair.observed[index], 12)
        for method in methods:
            delay, extra, samples = 0., 0, 18 * model.samples_per_cycle
            if method == 'affine12':
                delay, extra = early_read(pair.installed[index], pair.early[index], method, model.taps[method])
                samples += 24
            record = read(model, blank, observed, method, delay)
            yield dict(fixture=index, method=method, sites=2, samples=samples, clipped=clipped + overloaded + extra,
                       **{key: record[key] for key in FIELDS if key != 'fixture'})


def individual(samples, schedule, model, placement):
    count = 9 if isinstance(schedule, Signed) else 18
    for index in range(len(samples.installed)):
        blank, clipped = schedule.measure(samples.calibration[index:index + 1, placement], 12)
        observed, overloaded = schedule.measure(samples.observed[index:index + 1, 1, placement], 12)
        for rule in ('joint', 'split'):
            record = ablation(model, 'control', 'null_' + rule, 9, observed / np.sqrt(8.), blank)
            record['gain'] = record['max_gain'] * np.sqrt(8.)
            name = ('after_' if placement else 'before_') + 'time_' + rule
            yield dict(fixture=index, method=name, sites=1, samples=count, clipped=clipped + overloaded,
                       **{key: record[key] for key in FIELDS if key != 'fixture'})


def sweep(shots):
    yield from sparse(shots, False, ('common_rate', 'drifting', 'swapped'), RULES)


def sparse(shots, signed, clocks, rules):
    for placement, rule, schedule, single, model, gain in assemble(signed):
        if rule not in rules:
            continue
        info = dict(rule=rule, slots=' '.join(map(str, schedule.first % 16)), sensitivity=gain)
        for dose, shot in shots.items():
            for row in individual(shot.first(), schedule, single, placement):
                yield dict(dose=dose, clock='drifting', **info, **row)
            if not placement:
                for clock in clocks:
                    for row in dual(select(shot, clock), model, schedule):
                        yield dict(dose=dose, clock=clock, **info, **row)


def signs(shots):
    yield from sparse(shots, True, ('drifting',), (*RULES, 'peak'))