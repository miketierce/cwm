"""R271. Compare an ordinary spatial aperture and electronics on the same sample budget."""

from itertools import product

import numpy as np

from analysis.cassette_frame_balance import GAINS, MASSES, NOISE
from analysis.cassette_frame_echo import HELD, LABELS, TEST_LABELS, anchor_map, classify
from analysis.cassette_frame_sampling import OUTSIDE, PHASES, WINDOWS, sample
from simulations.cassette_frame_null import CONTACTS, FREQUENCY, SOURCES, basis, unit
from simulations.cassette_frame_plate import CENTER, footprint, orbit, sites
from simulations.cassette_frame_transient import modal_motion


POINTS = np.vstack((SOURCES[0], sites()[0]))
SHIFT = CENTER + [1e-5, -1e-5]
SEED = 20261234
FIXTURES = 64


def probes(order, points=POINTS):
    indices = [(horizontal, vertical) for horizontal in range(1, 6 * order + 1)
               for vertical in range(1, 14 * order + 1)]
    coordinates = orbit(points).reshape(-1, 2)
    return footprint(coordinates, indices, np.full(len(coordinates), .0015))


def spatial_response(field, sensors, mass, quality=300., drift=0., phases=PHASES):
    poles, shapes, amplitude, steady = modal_motion(field, mass, quality, drift)
    size = len(field.frequencies)
    free = (1 - 1j * poles)[:, None, None] * amplitude[:, :, None] * np.exp(np.outer(poles, phases))[:, None, :]
    modal = shapes @ free.reshape(2 * size, -1)
    modal = modal.reshape(size, 4, -1) + steady[..., None] * np.exp(1j * phases)
    outputs = np.stack([sensors[index] @ modal[:, index] for index in range(4)])
    return outputs.transpose(0, 2, 1)


def readings(order, offset, masses, quality=300., ppm=0., contacts=CONTACTS):
    field = basis(order, receiver=SHIFT if offset else CENTER, contacts=contacts)
    arrays = probes(order).reshape(4, len(POINTS), -1)
    sensors = np.concatenate((arrays, arrays[np.arange(4) ^ 1, :1]), axis=1)
    results = [spatial_response(field, sensors, mass, quality, ppm * 1e-6) for mass in (0., *masses)]
    return np.concatenate([results[0][:1], *results[1:]])


def received(values, offset, error=0.):
    gain = (1 + .005 * GAINS if offset else np.ones(4)) * (1 + 1j * error * GAINS)
    by_channel = np.r_[np.full(len(POINTS), gain[0]), gain[1]]
    return (values * by_channel).real


def panels():
    nominal = received(readings(2, False, MASSES), False)
    for offset in (False, True):
        blank = received(readings(2, offset, ()), offset)[0]
        trials = []
        for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
            signals = readings(2, offset, MASSES + HELD, quality, ppm)
            for error in (0., 1e-4):
                trials.append(received(signals, offset, error))
        fixture = 'offset' if offset else 'ideal'
        yield fixture, nominal, blank, np.concatenate(trials), np.tile(TEST_LABELS, len(trials))
        print('location fixture', fixture, flush=True)
    cutoff = received(readings(3, True, MASSES + HELD), True)
    yield 'cutoff', nominal, cutoff[0], cutoff, TEST_LABELS
    cases = []
    for displacement in product((-.00005, .00005), repeat=2):
        contacts = orbit(np.array([.014, .030]) + displacement)
        values = readings(2, True, OUTSIDE, 285., 35, contacts)
        cases.append(received(values, True, 1e-4))
    yield 'location', nominal, blank, np.concatenate(cases), np.tile(LABELS, len(cases))


def angle(templates):
    rays = unit(templates)
    correlation = abs(rays @ rays.conj().T)
    other = LABELS[:, None] != LABELS
    return float(np.rad2deg(np.arccos(np.clip(correlation[other].max(), 0., 1.))))


def projections(values, cycles):
    windows = WINDOWS.reshape(cycles, -1)
    lockin = 2 * np.exp(-1j * PHASES[windows]) / windows.shape[1]
    signals = np.einsum('...wsp,ws->...pw', values[..., windows, :-1], lockin)
    lobes = values[..., [0, -1]]
    extra = []
    for code in ('SDD', 'AAB'):
        letters = np.repeat(list(code), cycles // 3)
        extra.append(sample(lobes, list(zip(letters, windows)))[0])
    return np.concatenate((signals, np.stack(extra, axis=-2)), axis=-2)


def sweep():
    for fixture, nominal, blank, observations, truth in panels():
        for cycles in (3, 9):
            templates = projections(nominal, cycles)
            calibration = projections(blank, cycles)
            signals = projections(observations, cycles)
            angles = [angle(bank) for bank in templates.transpose(1, 0, 2)]
            chosen = int(np.argmax(angles[:len(POINTS)]))
            for index, separation in enumerate(angles):
                labels = templates[:, index]
                mapping = anchor_map(labels[0], calibration[index], int(abs(labels[0]).argmax()))
                answers, margins = classify(signals[:, index] @ mapping.T, truth, labels)
                noise_gain = np.linalg.norm(mapping, ord=2) * np.sqrt(cycles / 3)
                single = index < len(POINTS)
                name = str(index) if single else ('SDD', 'AAB')[index - len(POINTS)]
                yield dict(fixture=fixture, cycles=cycles, site=name, chosen=int(index == chosen), angle=separation,
                           horizontal_mm=POINTS[index, 0] * 1000 if single else None,
                           vertical_mm=POINTS[index, 1] * 1000 if single else None,
                           cases=len(truth), correct=int((answers == truth).sum()),
                           certified=int(((answers == truth) & (margins > noise_gain * NOISE)).sum()),
                           lower=margins.min() / noise_gain, template_bytes=labels.nbytes)


def fixture(generator):
    center = generator.uniform(-20, 20, 2)
    pickup = generator.uniform(-50, 50, 2)
    load = generator.uniform(-100, 100, 2)
    mass = np.exp(generator.uniform(np.log(.001), np.log(.05)))
    quality = generator.uniform(270, 330)
    ppm = generator.uniform(-50, 50)
    installed, drift = [generator.uniform(-bound, bound, 2) + 1j * generator.uniform(-bound, bound, 2)
                        for bound in (.005, .0001)]
    metadata = dict(center_x=center[0], center_y=center[1], pickup_x=pickup[0], pickup_y=pickup[1],
                    load_x=load[0], load_y=load[1], mass=mass, quality=quality, ppm=ppm,
                    gain_a=installed[0], gain_b=installed[1], drift_a=drift[0], drift_b=drift[1])
    contacts = orbit(CONTACTS[0] + load * 1e-6)
    field = basis(receiver=CENTER + center * 1e-6, contacts=contacts)
    arrays = probes(2, POINTS + pickup * 1e-6).reshape(4, len(POINTS), -1)
    sensors = np.concatenate((arrays, arrays[np.arange(4) ^ 1, :1]), axis=1)
    gains = (1 + installed)[np.r_[np.zeros(len(POINTS), int), 1]]
    blank = (spatial_response(field, sensors, 0.)[0] * gains).real
    gains *= (1 + drift)[np.r_[np.zeros(len(POINTS), int), 1]]
    phases = np.r_[PHASES, PHASES + 2 * np.pi * FREQUENCY * 1e-6]
    records = [spatial_response(field, sensors, weight, quality, ppm * 1e-6, phases) for weight in (0., mass)]
    values = (np.concatenate((records[0][:1], records[1])) * gains).real
    return metadata, blank, np.stack(np.split(values, 2, axis=1))


def challenge(count=FIXTURES):
    generator = np.random.default_rng(SEED)
    nominal = received(readings(2, False, MASSES), False)
    templates = {cycles: projections(nominal, cycles) for cycles in (3, 9)}
    truth = np.array([4, 0, 1, 2, 3])
    conditions, results = [], []
    ticks = WINDOWS.ravel()
    blanks, trials = [], []
    for index in range(count):
        settings, blank, records = fixture(generator)
        conditions.append(dict(fixture=index, **settings))
        blanks.append(blank[ticks, 9])
        trials.append(records[..., 9][..., ticks])
        for cycles in (3, 9):
            calibration = projections(blank, cycles)
            readings_by_site = projections(records, cycles)
            for site in (0, 9, 18, -2):
                reference = templates[cycles][:, site]
                mapping = anchor_map(reference[0], calibration[site], int(abs(reference[0]).argmax()))
                gain = np.linalg.norm(mapping, ord=2) * np.sqrt(cycles / 3)
                for delay, samples in enumerate(readings_by_site):
                    vectors = samples[:, site] @ mapping.T
                    for method in ('signed', 'magnitude'):
                        values, rays = (vectors, reference) if method == 'signed' else (abs(vectors), abs(reference))
                        answer, margin = classify(values, truth, rays)
                        certified = (answer == truth) & (margin > NOISE * gain)
                        results.append(dict(fixture=index, site='SDD' if site == -2 else str(site), cycles=cycles,
                                            delay_us=delay, method=method, cases=len(truth),
                                            correct=int((answer == truth).sum()), certified=int(certified.sum()),
                                            lower=float(margin.min() / gain), answers=' '.join(map(str, answer)),
                                            passed=' '.join(map(str, certified.astype(int)))))
        if (index + 1) % 16 == 0:
            print('new fixtures', index + 1, flush=True)
    samples = dict(ticks=ticks, nominal=nominal[:, :, 9][:, ticks], labels=LABELS, truth=truth,
                   empty=np.stack(blanks), records=np.stack(trials))
    return conditions, results, samples