"""R440. Test two frozen physical rules against unknown prior inputs."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_learning_run import ROOT, RESULTS, run, verify
from analysis.cassette_learning_stream import steps
from simulations import cassette_learning as model
from simulations import cassette_learning_motion as motion
from simulations import cassette_learning_pack as pack


SOURCES = dict(steady=('retrain', 'trained'), reduced=('stream', 'positions'), loaded=('resolution', 'positions'))
PROBE = np.array([1., -1., 0.]) / np.sqrt(2.)
RMS = np.hypot(.002, .001)
DEPTH = 32


class Channel(NamedTuple):
    transition: np.ndarray
    drive: np.ndarray
    sensor: np.ndarray

    @property
    def row(self):
        return self.sensor @ self.drive


def system(name, points, draw=None, broad=False):
    if name == 'reduced':
        device = model.plant(points, model.EMPTY if draw is None else draw, broad=broad)
        carry, first, advance, second, idle, gain = steps(device)
        drive = np.column_stack((advance @ first, second)).real
        return Channel(advance @ carry @ idle, drive, gain * np.eye(8)[3])
    if draw is None:
        draw = np.zeros(14)
    frequency, placement, spring, mass = (.002, .01, .10, .05) if broad else (60e-6, .0025, .025, .002)
    locations = points + placement * draw[:3]
    settings = dict(offsets=frequency * draw[3:7], masses=1 + mass * draw[7:11],
                    strength=.30 * (1 + spring * draw[11:14]))
    if name == 'loaded':
        frame = motion.frame(locations, 12, **settings)
        return Channel(frame.carry @ frame.idle, frame.excitation, frame.sensor)
    if name != 'steady':
        raise ValueError(name)
    response = pack.response(pack.SLIDE, 4, 24, motion.RATIO, network='hub', positions=locations, **settings)
    real = (response[-1, :-1] * np.exp(1j * model.PHASE)).real
    return Channel(np.zeros((1, 1)), real[None], np.ones(1))


def history(channel):
    transition, drive, sensor = channel
    reach, observe = [], []
    current, reading = drive, sensor
    for _ in range(DEPTH):
        reach.append(current)
        observe.append(reading)
        current = transition @ current
        reading = reading @ transition
    reach = np.column_stack(reach)
    observe = np.stack(observe)
    kernel = observe @ drive
    contraction = np.linalg.norm(np.linalg.matrix_power(transition, DEPTH), ord='fro')
    tail = (np.sqrt(reach.shape[1]) * np.linalg.norm(reading) * np.linalg.norm(reach, ord='fro')
            / (1 - contraction)) if contraction < 1 else np.inf
    return reach, observe, kernel, contraction, tail


def record_spectrum(matrix, prefix, data):
    singular = np.linalg.svd(matrix, compute_uv=False)
    data[prefix] = matrix
    data[prefix + '_sigma'] = singular
    rank = np.count_nonzero(singular > singular[0] * 1e-9)
    return dict(field=prefix, rows=matrix.shape[0], columns=matrix.shape[1], numerical=rank,
                useful=np.count_nonzero(singular > 6 * RMS), first=singular[0],
                condition=singular[0] / singular[rank - 1] if rank else '')


def differentiate(name, points, step):
    return np.column_stack([(system(name, points + direction).row - system(name, points - direction).row)
                            / (2 * step) for direction in step * np.eye(3)])


def characterize(name, points, task, builds, data, tables):
    key = f'{name}_{task}_'
    ideal = system(name, points)
    tables['spectra'].append(record_spectrum(ideal.row[None], key + 'input', data))
    if name != 'steady':
        reach, observe, kernel, _, _ = history(ideal)
        for label, matrix in [('reach', reach), ('observe', observe), ('hankel', observe @ reach), ('looks', kernel)]:
            tables['spectra'].append(record_spectrum(matrix, key + label, data))
    jacobian = differentiate(name, points, 5e-5)
    error = np.linalg.norm(differentiate(name, points, 1e-4) - jacobian) / np.linalg.norm(jacobian)
    tables['spectra'].append(record_spectrum(jacobian, key + 'jacobian', data))
    left, singular, right = np.linalg.svd(jacobian)
    data[key + 'right'] = right
    data[key + 'left'] = left
    excursions = np.zeros((3, 2))
    for axis, direction in enumerate(right):
        for column, sign in enumerate((-1., 1.)):
            moved = points + .02 * sign * direction
            if np.all((moved >= .28) & (moved <= .72)):
                excursions[axis, column] = sign * ((system(name, moved).row - ideal.row) @ left[:, axis])
    for family in ('trim', 'broad'):
        live = []
        for index, draw in enumerate(builds):
            current = system(name, points, draw, family == 'broad')
            _, _, kernel, contraction, tail = history(current)
            live.append(current.row)
            polarity = 1 - 2 * task
            desired = polarity * (current.row @ PROBE)
            older = np.sum(abs(kernel[1:]))
            witness = -polarity * np.sign(kernel[1:])
            achieved = desired + polarity * (kernel[1:] * witness).sum() - 3 * RMS
            spare = desired - older - tail - 3 * RMS
            data[f'{key}{family}_{index}_kernel'] = kernel
            data[f'{key}{family}_{index}_witness'] = witness
            tables['probes'].append(dict(architecture=name, task=task, family=family, device=index,
                                         signed=desired, older=older, power_norm=contraction, tail=tail,
                                         witness=achieved, spare=spare, passed=int(spare > 0.),
                                         failed=int(achieved < 0.), unresolved=int(spare <= 0. <= achieved)))
        deviations = np.asarray(live) - ideal.row
        for axis, (smaller, larger) in enumerate(np.sort(excursions, axis=1)):
            sigma = np.sqrt(np.mean((deviations @ left[:, axis]) ** 2) + RMS ** 2)
            valid = error <= .001
            tables['directions'].append(dict(architecture=name, task=task, family=family, axis=axis,
                                             derivative_error=error, singular=singular[axis], rms=sigma,
                                             smaller=smaller, larger=larger, two=int(valid and smaller >= 3 * sigma),
                                             either=int(valid and larger >= 3 * sigma)))


def study():
    data = dict(probe=PROBE, reduced_draws=model.population(20261418, 16),
                plate_draws=np.random.default_rng(20261419).normal(size=(16, 14)))
    tables = dict(spectra=[], directions=[], probes=[])
    for name, (source, field) in SOURCES.items():
        base = RESULTS / f'learning_{source}_20261217'
        verify(base)
        with np.load(base / 'records.npz') as archive:
            designs = archive[field]
        data[name + '_positions'] = designs
        for task, positions in enumerate(designs):
            builds = data['reduced_draws' if name == 'reduced' else 'plate_draws']
            characterize(name, positions, task, builds, data, tables)
        for family in ('trim', 'broad'):
            probes = [row for row in tables['probes'] if row['architecture'] == name and row['family'] == family]
            groups = [row for row in tables['directions'] if row['architecture'] == name and row['family'] == family]
            print(name, family, 'pairs', np.all(np.array([row['passed'] for row in probes]).reshape(2, 16), axis=0).sum(),
                  'min spare', min(row['spare'] for row in probes), 'two/either per rule',
                  [np.array([row[key] for row in groups]).reshape(2, 3).sum(axis=1).tolist() for key in ('two', 'either')],
                  'max derivative change', max(row['derivative_error'] for row in groups), flush=True)
    return tables, data, dict(depth=DEPTH, bounded_error=3 * RMS, probe='unit opposite first pair, then silence',
                              old='independently bounded earlier inputs', activation='sign', code_bits=1)


if __name__ == '__main__':
    sources = ['analysis/cassette_learning_program.py', 'tests/test_cassette_learning_program.py',
               'analysis/cassette_learning_stream.py', 'simulations/cassette_learning_motion.py',
               'simulations/cassette_learning_pack.py', 'simulations/chladni_plates.py']
    for source, _ in SOURCES.values():
        base = RESULTS / f'learning_{source}_20261217'
        sources.extend(str((base / item).relative_to(ROOT)) for item in ('inventory.json', 'records.npz'))
    run(__doc__, study, sources, ['CAPACITY', 'STREAM', 'MOTION', 'PROGRAM'], [20261418, 20261419])