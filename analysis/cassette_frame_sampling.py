"""R266. Sample-count, switching and error budgets on one from-rest acquisition."""

from itertools import product

import numpy as np

from analysis.cassette_frame_balance import GAINS, MASSES, NOISE, fixtures
from analysis.cassette_frame_echo import HELD, LABELS, TEST_LABELS, anchor_map, classify
from simulations.cassette_frame_null import FREQUENCY, basis, unit
from simulations.cassette_frame_plate import CENTER, orbit
from simulations.cassette_frame_transient import CHECKPOINTS, STATES, analytic_record, repeated, response, train


RATE = 48000
WINDOWS = np.array([0, 60, 144])[:, None] + np.arange(48)
PHASES = 2 * np.pi * FREQUENCY * (np.arange(192) + .5) / RATE
OUTSIDE = (.003, .015, .04)
VECTORS = dict(A=np.array([1., 0.]), B=np.array([0., 1.]), S=unit(np.array([1., 1.])),
               D=unit(np.array([1., -1.])), L=unit(np.array([1., -31 / 32])))


def schedules():
    for name in ('SDD', 'AAA', 'LLL', 'AAB', 'ABB'):
        yield name, list(zip(name, WINDOWS))
    first, middle, last = WINDOWS
    yield 'split', [('A', first), ('A', middle[:16]), ('B', middle[32:]), ('B', last)]
    for name, groups in (('mux2', (first, last)), ('mux3', WINDOWS)):
        yield name, [(site, window[index::2]) for window in groups for index, site in enumerate('AB')]
    yield 'parallel', [(site, window) for window in (first, last) for site in 'AB']


def inventory(name, plan):
    visits = sorted((int(tick), letter) for letter, ticks in plan for tick in ticks)
    changes = [(late[0] - early[0] - 1) for early, late in zip(visits, visits[1:]) if early[1] != late[1]]
    if name == 'parallel':
        changes = []
    return dict(plan=name, sites=1 if name == 'AAA' else 2, streams=2 if name == 'parallel' else 1,
                switches=len(changes), slack_us=min(changes) * 1e6 / RATE if changes else None,
                samples=len(visits), phasors=len(plan), template_bytes=16 * len(LABELS) * len(plan),
                calibration_bytes=16 * len(plan), shortest=min(len(ticks) for _, ticks in plan))


def sample(records, plan):
    results = []
    peak = 0.
    for letter, ticks in plan:
        values = records[..., ticks, :2] @ VECTORS[letter]
        peak = max(peak, float(abs(values).max()))
        results.append((values @ np.exp(-1j * PHASES[ticks])) * (2 / len(ticks)))
    return np.stack(results, axis=-1), peak


def traces(field, masses, quality=300., drift=0.):
    blank = analytic_record(field, 0., PHASES, quality, drift)[:, :1]
    loaded = [analytic_record(field, mass, PHASES, quality, drift) for mass in masses]
    return np.concatenate([blank, *loaded], axis=1).transpose(1, 0, 2)


def panels():
    reference = traces(basis(), MASSES).real
    for fixture, field, installed in fixtures():
        empty = (analytic_record(field, 0., PHASES)[:, 0] * installed).real
        cases = []
        for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
            values = traces(field, MASSES + HELD, quality, ppm * 1e-6)
            for error in (0., 1e-4):
                cases.append((values * installed * (1 + 1j * error * GAINS)).real)
        yield fixture, reference, empty, np.concatenate(cases), np.tile(TEST_LABELS, len(cases))
        print('sampled fixture', fixture, flush=True)
    position = CENTER + [1e-5, -1e-5]
    gain = 1 + .005 * GAINS
    cutoff = (traces(basis(3, receiver=position), MASSES + HELD) * gain).real
    yield 'cutoff', reference, cutoff[0], cutoff, TEST_LABELS
    cases = []
    for offset in product((-.00005, .00005), repeat=2):
        field = basis(receiver=position, contacts=orbit(np.array([.014, .030]) + offset))
        values = traces(field, OUTSIDE, 285., 35e-6)
        cases.append((values * gain * (1 + 1j * 1e-4 * GAINS)).real)
    empty = (analytic_record(basis(receiver=position), 0., PHASES)[:, 0] * gain).real
    yield 'location', reference, empty, np.concatenate(cases), np.tile(LABELS, len(cases))


def score(panel, reference, empty, observations, truth):
    for name, plan in schedules():
        template, _ = sample(reference, plan)
        measured, empty_peak = sample(empty, plan)
        signals, loaded_peak = sample(observations, plan)
        if name in ('SDD', 'LLL'):
            mapping = anchor_map(template[0], measured, 0)
        else:
            mapping = np.diag(template[0] / measured)
        answers, margins = classify(signals @ mapping.T, truth, template)
        cost = inventory(name, plan)
        gain = np.linalg.norm(mapping, ord=2) * np.sqrt(48 / cost['shortest'])
        lower = float(margins.min() / gain)
        peak = max(empty_peak, loaded_peak)
        span = 2. ** np.ceil(np.log2(peak))
        bits = None
        if lower > 0. and (answers == truth).all():
            limit = 2 * span * np.sqrt(cost['samples'] / 24) / lower
            bits = int(np.floor(np.log2(limit)) + 1)
        yield dict(panel=panel, **cost, cases=len(truth), correct=int((answers == truth).sum()),
                   certified=int(((answers == truth) & (margins > gain * NOISE)).sum()),
                   empty_false=int(((truth == 4) & (answers < 4)).sum()), lower=lower, noise_gain=gain,
                   peak=peak, range=span, bits=bits)


def sampling_error():
    field = basis()
    for mass in (0., *MASSES):
        expected = response(field, mass, deadlines=(1., 2.25, 4.)).transpose(1, 0, 2)
        values = analytic_record(field, mass, PHASES).real.transpose(1, 0, 2)
        for name in ('AAA', 'SDD'):
            measured, _ = sample(values, list(zip(name, WINDOWS)))
            target = np.stack([expected[:, index, :2] @ VECTORS[letter] for index, letter in enumerate(name)], axis=1)
            yield dict(mass=mass, plan=name, peak=abs(measured - target).max(),
                       relative=np.linalg.norm(measured - target) / np.linalg.norm(target))


def records(solver, field, masses, quality=300., drift=0.):
    empty, maximum = solver(field, 0., PHASES, quality, drift)
    parts = [empty[:, :1]]
    for mass in masses:
        values, factors = solver(field, mass, PHASES, quality, drift)
        parts.append(values)
        maximum = np.maximum(maximum, factors)
    return np.concatenate(parts, axis=1), maximum


def carry():
    template, _ = records(repeated, basis(), MASSES)
    field = basis(receiver=CENTER + [1e-5, -1e-5])
    installed = 1 + .005 * GAINS
    empty = (repeated(field, 0., PHASES)[0][:, 0] * installed).real
    chosen = [(name, plan) for name, plan in schedules() if name in ('SDD', 'mux2', 'parallel')]
    results = {name: [] for name, _ in chosen}
    largest = np.zeros(len(STATES))
    for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
        values, factors = records(repeated, field, MASSES + HELD, quality, ppm * 1e-6)
        largest = np.maximum(largest, factors)
        for error in (0., 1e-4):
            observation = (values * installed * (1 + 1j * error * GAINS)).real
            for name, plan in chosen:
                results[name].append(sample(observation, plan)[0])
        print('carry', ppm, quality, flush=True)
    truth = np.tile(TEST_LABELS, 18)
    for name, plan in chosen:
        signals = np.concatenate(results[name], axis=1)
        reference = sample(template.real, plan)[0]
        blank = sample(empty, plan)[0]
        shortest = inventory(name, plan)['shortest']
        for index, (state, period) in enumerate(STATES):
            for matched in ((False, True) if index else (False,)):
                choice = index if matched else 0
                templates = reference[choice]
                measured = blank[choice]
                if name == 'SDD':
                    mapping = anchor_map(templates[0], measured, 0)
                else:
                    mapping = np.diag(templates[0] / measured)
                answers, margins = classify(signals[index] @ mapping.T, truth, templates)
                gain = np.linalg.norm(mapping, ord=2) * np.sqrt(48 / shortest)
                yield dict(plan=name, state=state, period_ms=period, matched=int(matched), cases=len(truth),
                           correct=int((answers == truth).sum()), ambiguous=int((answers < 0).sum()),
                           certified=int(((answers == truth) & (margins > gain * NOISE)).sum()),
                           lower=margins.min() / gain, multiplier=largest[index])


def read_train(values):
    plans = dict(schedules())
    signed = sample(values, plans['SDD'])[0]
    multiplexed = sample(values, plans['mux3'])[0]
    parallel = sample(values, [(site, ticks) for ticks in WINDOWS for site in 'AB'])[0]
    weights = np.array([VECTORS[site] for site in 'SDD'])
    reconstructed = (parallel.reshape(*signed.shape, 2) * weights).sum(axis=-1)
    np.testing.assert_allclose(reconstructed, signed, rtol=1e-12, atol=1e-11)
    reduced = (multiplexed.reshape(*signed.shape, 2) * weights).sum(axis=-1)
    return dict(SDD=signed, mux3=multiplexed, mux_signed=reduced)


def train_sweep():
    template = read_train(records(train, basis(), MASSES)[0].real)
    field = basis(receiver=CENTER + [1e-5, -1e-5])
    installed = 1 + .005 * GAINS
    blank = read_train((train(field, 0., PHASES)[0][:, 0] * installed).real)
    results = {name: [] for name in template}
    for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
        values = records(train, field, MASSES + HELD, quality, ppm * 1e-6)[0]
        for error in (0., 1e-4):
            measurement = read_train((values * installed * (1 + 1j * error * GAINS)).real)
            for name in results:
                results[name].append(measurement[name])
        print('train', ppm, quality, flush=True)
    truth = np.tile(TEST_LABELS, 18)
    for name, panels_by_state in results.items():
        signals = np.concatenate(panels_by_state, axis=1)
        for index, checkpoint in enumerate(CHECKPOINTS):
            for matched in (False, True):
                choice = index if matched else -1
                bank, measured = template[name][choice], blank[name][choice]
                if name == 'mux3':
                    mapping = np.diag(bank[0] / measured)
                else:
                    mapping = anchor_map(bank[0], measured, 0)
                answers, margins = classify(signals[index] @ mapping.T, truth, bank)
                gain = np.linalg.norm(mapping, ord=2) * (1. if name == 'SDD' else np.sqrt(2.))
                yield dict(plan=name, checkpoint=checkpoint, matched=int(matched), cases=len(truth),
                           correct=int((answers == truth).sum()), certified=int(((answers == truth) &
                                                                               (margins > gain * NOISE)).sum()),
                           lower=margins.min() / gain, template_bytes=bank.nbytes, blank_bytes=measured.nbytes)