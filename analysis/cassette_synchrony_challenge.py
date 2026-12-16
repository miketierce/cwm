"""R307. Paired live clocks and asymmetry, with one or two receivers."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_presignal import EARLY, POST, times
from analysis.cassette_presignal_aperture import FIELDS, banks, single
from analysis.cassette_presignal_challenge import Cohort, simulate_fixture, specimen
from analysis.cassette_presignal_direct import direct
from analysis.cassette_presignal_mirror import mirror
from analysis.cassette_synchrony import PRIOR, Pair
from analysis.cassette_synchrony_reader import evaluate, pickup
from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_synchrony import DOSES, boundary, contact, empty_step, installed, patch, receivers


COUNT = 64
SEEDS = (20261244, 20261245, 20261246, 20261247)
CONDITIONS = dict(shared=((0, 0), (0, 0)), fixed=((0, 1), (0, 1)), common_rate=((2, 2), (2, 2)),
                  drifting=((2, 3), (2, 3)), swapped=((3, 2), (2, 3)))
PLANS = ('bridge', 'stacked', 'late_null', 'scalar', 'span12', 'affine12', 'affine48', 'known_rate')
SCALE = 2 * np.pi * FREQUENCY


class Shot(NamedTuple):
    installed: np.ndarray
    early: np.ndarray
    calibration: np.ndarray
    observed: np.ndarray
    after_blank: np.ndarray
    after: np.ndarray

    def first(self):
        return Cohort(self.installed[:, 0], self.early[:, 0, ::2],
                      np.stack((self.calibration[:, 0], self.after_blank), axis=1),
                      np.stack((self.observed[:, 0, ::2], self.after), axis=2))


def sample_times(ticks, clocks):
    seconds = times(ticks)
    return seconds + (clocks[:, :1] + clocks[:, 1:] * seconds) * 1e-6


def capture(field, settings, changed, second, clocks):
    early = sample_times(EARLY, clocks)
    late = sample_times(POST, clocks)
    return sample_plate(field, settings, changed, second, early, late)


def sample_plate(field, settings, changed, second, early, late):
    if not (early.min() > 1 / FREQUENCY and early.max() < .0045 and late.min() > .005 and
            len(early) == len(late) and np.all(np.diff(early) > 0.) and np.all(np.diff(late) > 0.)):
        raise ValueError('clock outside the quiet acquisition schedule')
    initial = empty_step(field)
    blank = np.array([settings['installed'], second['installed']])[:, None]
    gate = SCALE * (times(POST) - .005)
    reference = (initial.pulse(SCALE * times(EARLY), 0.) * blank).real
    calibration = (initial.pulse(gate, -5.) * blank).real
    after_blank = (initial.pulse(gate, 0.) * blank).real[0]
    quality, drift = changed['quality'], changed['ppm'] * 1e-6
    moving = empty_step(field, quality, drift)
    gain = np.array([changed['gain'], second['gain']])[:, None]
    prior = (moving.pulse(SCALE * early.ravel(), 0.) * gain).real.reshape(2, len(early), -1)
    phases = SCALE * (late.ravel() - .005)
    passive = [moving.pulse(phases, -5.)]
    active = [moving.pulse(phases, 0.)]
    start = boundary(field, settings['lead'], quality, drift)
    for site in range(4):
        coast, step = contact(field, site, settings['mass'], settings['fraction'], phases, quality, drift, start)
        passive.append(coast)
        active.append(step)

    def measure(values):
        records = (np.stack(values, axis=1) * gain[:, None]).real
        return records.reshape(2, 5, len(late), len(POST)).transpose(0, 2, 1, 3)

    return Shot(reference, prior, calibration, measure(passive), after_blank, measure(active)[0, ::2])


def shape_check(field, transformed, rotation, profile, dose):
    inertia = np.eye(len(profile)) + dose * np.outer(profile, profile)
    stiffness = np.diag((field.frequencies / FREQUENCY) ** 2)
    squared = (transformed.frequencies / FREQUENCY) ** 2
    direct = field.sources @ np.linalg.solve(stiffness - .87 ** 2 * inertia, field.center)
    through_modes = transformed.sources @ (transformed.center / (squared - .87 ** 2))
    errors = dict(gram=abs(rotation.T @ inertia @ rotation - np.eye(len(profile))).max(),
                  stiffness=abs(rotation.T @ stiffness @ rotation - np.diag(squared)).max(),
                  transfer=abs(direct - through_modes).max())
    if not np.isfinite(list(errors.values())).all() or max(errors.values()) >= 1e-7:
        raise ValueError('inconsistent installed modal representation')
    return dict(**errors, imbalance=abs(direct[0] - direct[1]))


def consistency():
    primary, secondary = (np.random.default_rng(seed) for seed in SEEDS[:2])
    field, settings, changed = specimen(primary)
    other, gains = mirror(field, secondary)
    clocks = np.array([[0., 0.], [1., 0.], [0., 0.], [1., 0.]])
    pair = receivers(field, other)
    simulated = capture(pair, settings, changed, gains, clocks)
    for channel, (pickup_field, overrides) in enumerate(((field, {}), (other, gains))):
        prior = simulate_fixture(pickup_field, dict(settings, **overrides), dict(changed, **overrides))
        errors = dict(early=abs(prior.early - simulated.early[channel, :2]).max(),
                      calibration=abs(prior.calibration[0] - simulated.calibration[channel]).max(),
                      passive=abs(prior.observed[:, 0] - simulated.observed[channel, :2]).max())
        if channel == 0:
            errors['active'] = max(abs(prior.observed[0, 1] - simulated.after[0]).max(),
                                   abs(prior.calibration[1] - simulated.after_blank).max())
        if not np.isfinite(list(errors.values())).all() or max(errors.values()) >= 1e-7:
            raise ValueError(f'changed R299 limiting dynamics for channel {channel}: {errors}')
        for path, error in errors.items():
            yield dict(channel=channel, path=path, peak=error)


def assemblies(count, seeds):
    primary, secondary, timer, position = [np.random.default_rng(seed) for seed in seeds]
    for index in range(count):
        field, settings, changed = specimen(primary)
        other, gains = mirror(field, secondary)
        pair = receivers(field, other)
        left, right = timer.uniform(-1., 1., 2)
        first_rate, second_rate = timer.uniform(-100., 100., 2)
        clocks = np.array([[left, 0.], [right, 0.], [left, first_rate], [right, second_rate]])
        point = position.uniform([.003, .003], [.039, .087])
        profile = patch(2, point)
        details = dict(fixture=index, **settings, **{'second_' + key: value for key, value in gains.items()},
                       left_us=left, right_us=right, left_ppm=first_rate, right_ppm=second_rate,
                       patch_x_mm=1000. * point[0], patch_y_mm=1000. * point[1])
        yield details, pair, profile, settings, changed, gains, clocks


def fixtures(count=COUNT, seeds=SEEDS, doses=DOSES):
    metadata, checks = [], []
    records = {dose: [] for dose in doses}
    for details, pair, profile, settings, changed, gains, clocks in assemblies(count, seeds):
        metadata.append(details)
        index = details['fixture']
        for dose in doses:
            actual, rotation = installed(pair, profile, dose)
            checks.append(dict(fixture=index, dose=dose, **shape_check(pair, actual, rotation, profile, dose)))
            records[dose].append(capture(actual, settings, changed, gains, clocks))
        if (index + 1) % 16 == 0:
            print('asymmetric pairs', index + 1, flush=True)
    return metadata, checks, {dose: Shot(*(np.stack(values) for values in zip(*group)))
                              for dose, group in records.items()}


def select(shot, clock):
    early, late = CONDITIONS[clock]
    return Pair(shot.installed, pickup(shot.early, early), shot.calibration, pickup(shot.observed, late))


def relative(metadata, clock):
    left, right = CONDITIONS[clock][1]
    intercept = np.array([row['right_us'] - row['left_us'] for row in metadata])
    rate = np.array([row['right_ppm'] - row['left_ppm'] for row in metadata]) * .001
    if left == right:
        return np.zeros((len(metadata), 2))
    if right == 1:
        rate.fill(0.)
    return np.column_stack((intercept + 2.5 * rate, rate))


def sweep(metadata, shots, geometry, plans=PLANS):
    for dose, shot in shots.items():
        for clock in CONDITIONS:
            observed = select(shot, clock)
            for row in evaluate(observed, geometry, relative(metadata, clock), plans):
                yield dict(dose=dose, clock=clock, **row)


def controls(shots):
    with np.load(PRIOR / 'model.npz', allow_pickle=False) as archive:
        raw = archive['nominal'], archive['derivatives']
        secant, columns = archive['secant'], archive['columns']
    ordinary = banks(raw, 4)
    for dose, shot in shots.items():
        samples = shot.first()
        for row in single(samples, ordinary, columns, 4, (12,), ('static', 'span48')):
            clock = 'drifting' if row.pop('delay_us') else 'fixed'
            yield dict(dose=dose, clock=clock, **row)
        for index in range(len(samples.installed)):
            fixture = Cohort(*(values[index:index + 1] for values in samples))
            for row in direct(fixture, raw, secant, (12,), (4,), (('time_joint', 9), ('time_split', 9))):
                clock = 'drifting' if row['delay_us'] else 'fixed'
                method = row['placement'] + '_' + row['method']
                row.update(fixture=index, gain=row['max_gain'])
                yield dict(dose=dose, clock=clock, method=method, bits=12, stride=4, sites=1,
                           samples=row['samples'], clipped=row['clipped'], **{key: row[key] for key in FIELDS})