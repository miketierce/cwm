"""R262-R264. Five-way empty/site decisions from space, time or both."""

from itertools import product

import numpy as np

from analysis.cassette_frame_balance import GAINS, MASSES, NOISE, boundary, fixtures
from simulations.cassette_frame_null import basis, unit
from simulations.cassette_frame_plate import CENTER
from simulations.cassette_frame_transient import response


HELD = (.002, .005, .02, .035)
WINDOWS = (1, 2, 4)
SCHEDULES = ((4,), (1, 2), (1, 4), WINDOWS)
LABELS = np.r_[4, np.tile(np.arange(4), len(MASSES))]
TEST_LABELS = np.r_[LABELS, np.tile(np.arange(4), len(HELD))]
LEAKS = (0., *(2. ** -power for power in range(10, -1, -1)), 2.)


def observations(field, masses, quality=300., drift=0.):
    blank = response(field, 0., quality, drift, WINDOWS)[:, :1]
    loads = [response(field, mass, quality, drift, WINDOWS) for mass in masses]
    return np.concatenate([blank, *loads], axis=1).transpose(1, 0, 2)


def classify(signals, truth, dictionary, labels=LABELS):
    reference = unit(dictionary)
    matches = abs(unit(signals) @ reference.conj().T)
    best = np.stack([matches[:, labels == label].max(axis=1) for label in range(5)], axis=1)
    tied = (best >= best.max(axis=1)[:, None] - 1e-10).sum(axis=1) > 1
    answers = np.where(tied, -1, best.argmax(axis=1))
    projectors = reference[..., None] * reference[:, None].conj()
    margin = np.zeros(len(truth))
    for label in np.unique(truth):
        group = truth == label
        best_right = np.where(labels == label, matches[group], -np.inf).argmax(axis=1)
        forms = projectors[best_right, None] - projectors[labels != label]
        distance = boundary(signals[group, None], forms)[0]
        margin[group] = distance.min(axis=1)
    return answers, margin


def costs(traces, reference, empty, scenario, fixture):
    truth = np.tile(TEST_LABELS, len(traces))
    original = np.tile(np.arange(len(TEST_LABELS)) < len(LABELS), len(traces))
    for times in SCHEDULES:
        indices = [WINDOWS.index(time) for time in times]
        for receivers, calibrated in ((1, False), (1, True), (2, True), (3, True)):
            count = receivers * len(times)
            dictionary = reference[:, indices, :receivers].reshape(len(LABELS), count)
            signals = traces[:, :, indices, :receivers].reshape(-1, count)
            measured = empty[indices, :receivers].ravel()
            factors = dictionary[0] / measured if calibrated else np.ones(count)
            answers, margin = classify(signals * factors, truth, dictionary)
            gain = abs(factors).max()
            for group, selected in (('known', original), ('intermediate', ~original)):
                correct = answers == truth
                yield dict(fixture=fixture, scenario=scenario, group=group, receivers=receivers,
                           calibrated=int(calibrated), windows='-'.join(map(str, times)), deadline_ms=max(times),
                           phasors=count, template_bytes=dictionary.size * 16, equalizer_bytes=16 * count * int(calibrated),
                           cases=int(selected.sum()), correct=int((selected & correct).sum()),
                           ambiguous=int((selected & (answers < 0)).sum()),
                           empty_false=int((selected & (truth == 4) & (answers >= 0) & (answers != 4)).sum()),
                           missed=int((selected & (truth != 4) & (answers == 4)).sum()),
                           certified=int((selected & correct & (margin > gain * NOISE)).sum()),
                           lower=float(margin[selected].min() / gain))


def combine(values, leak):
    weights = unit(np.array([1., leak - 1.]))
    return values[..., :2] @ weights


def null_checks(reference):
    for times in ((1, 4), WINDOWS):
        indices = [WINDOWS.index(time) for time in times]
        for leak in LEAKS:
            fields = combine(reference[:, indices], leak)
            opposite = fields[1:].reshape(len(MASSES), 2, 2, -1)
            first, second = unit(opposite[:, :, 0]), unit(opposite[:, :, 1])
            correlation = abs(np.sum(first.conj() * second, axis=-1))
            yield dict(windows='-'.join(map(str, times)), leak=leak, empty=np.linalg.norm(fields[0]),
                       reversed_peak=abs(opposite[:, :, 0] + opposite[:, :, 1]).max(),
                       overlap=correlation.max(), minimum=correlation.min())


def leakage(traces, reference, empty, scenario, fixture):
    truth = np.tile(TEST_LABELS, len(traces))
    known = np.tile(np.arange(len(TEST_LABELS)) < len(LABELS), len(traces))
    for times in ((1, 4), WINDOWS):
        indices = [WINDOWS.index(time) for time in times]
        for leak in LEAKS:
            templates = combine(reference[:, indices], leak)
            calibration = combine(empty[indices], leak)
            signals = combine(traces[:, :, indices], leak).reshape(-1, len(times))
            valid = min(abs(calibration).min(), abs(templates[0]).min()) > 1e-10
            if valid:
                gains = templates[0] / calibration
                answers, margins = classify(signals * gains, truth, templates)
                radii = margins / abs(gains).max()
            else:
                answers = np.full_like(truth, -1)
                radii = np.zeros(len(truth))
            for group, selected in (('known', known), ('intermediate', ~known)):
                correct = answers == truth
                yield dict(fixture=fixture, scenario=scenario, group=group, windows='-'.join(map(str, times)),
                           leak=leak, valid=int(valid), cases=int(selected.sum()), correct=int((selected & correct).sum()),
                           ambiguous=int((selected & (answers < 0)).sum()),
                           empty_false=int((selected & (truth == 4) & (answers >= 0) & (answers != 4)).sum()),
                           missed=int((selected & (truth != 4) & (answers == 4)).sum()),
                           certified=int((selected & correct & (radii > NOISE)).sum()),
                           lower=radii[selected].min(), peak=abs(signals[selected]).max())


def switched(traces, reference, empty, scenario, fixture):
    truth = np.tile(TEST_LABELS, len(traces))
    known = np.tile(np.arange(len(TEST_LABELS)) < len(LABELS), len(traces))
    for times in ((1, 4), WINDOWS):
        epochs = np.array([WINDOWS.index(time) for time in times])
        for order in product(range(2), repeat=len(times)):
            sequence = ''.join('AB'[site] for site in order)
            locations = np.array(order)
            changes = np.flatnonzero(np.diff(locations))
            slack = min((times[index + 1] - times[index] - 1 for index in changes), default=None)
            templates = reference[:, epochs, locations]
            calibration = templates[0] / empty[epochs, locations]
            values = traces[:, :, epochs, locations].reshape(-1, len(times)) * calibration
            gain = abs(calibration).max()
            shifts = (-1., -.1, 0., .1, 1.) if sequence in ('AB', 'ABA') else (0.,)
            for phase in shifts:
                signals = values.copy()
                signals[:, -1] *= np.exp(1j * np.deg2rad(phase))
                answers, margin = classify(signals, truth, templates)
                correct = answers == truth
                remaining = np.maximum(0., margin - gain * NOISE)
                allowance = np.rad2deg(2 * np.arcsin(np.minimum(1., remaining / (2 * abs(signals[:, -1])))))
                for group, mask in (('known', known), ('intermediate', ~known)):
                    yield dict(fixture=fixture, scenario=scenario, group=group, sequence=sequence, phase_deg=phase,
                               switches=len(changes), slack_ms=slack, phasors=len(times), samples=48 * len(times),
                               cases=int(mask.sum()), correct=int((mask & correct).sum()),
                               certified=int((mask & correct & (margin > gain * NOISE)).sum()),
                               lower=margin[mask].min() / gain, allowance_deg=allowance[mask].min() if not phase else None)


def anchor_map(ideal, measured, index):
    if abs(measured[index]) < 1e-10:
        raise ValueError('silent phase reference')
    operator = np.eye(len(ideal), dtype=complex)
    operator[:, index] += (ideal - measured) / measured[index]
    return operator


def polarity(traces, reference, empty, scenario, fixture):
    truth = np.tile(TEST_LABELS, len(traces))
    known = np.tile(np.arange(len(TEST_LABELS)) < len(LABELS), len(traces))
    weights = dict(S=unit(np.array([1., 1.])), D=unit(np.array([1., -1.])), A=[1., 0.], B=[0., 1.])
    for name in ('SD', 'SDD', 'DSD', 'DDS', 'AB', 'ABA'):
        indices = [0, 2] if len(name) == 2 else [0, 1, 2]
        rows = np.array([weights[key] for key in name])
        anchor = name.index('S') if 'S' in name else 0
        templates = (reference[:, indices, :2] * rows).sum(axis=-1)
        measured = (empty[indices, :2] * rows).sum(axis=-1)
        observed = (traces[:, :, indices, :2] * rows).sum(axis=-1).reshape(-1, len(name))
        for fit in (False, True):
            operator = anchor_map(templates[0], measured, anchor) if fit else np.eye(len(name))
            gain = np.linalg.norm(operator, ord=2)
            shifts = (-1., -.1, 0., .1, 1.) if fit and name in ('SD', 'SDD') else (0.,)
            for phase in shifts:
                values = observed.copy()
                values[:, -1] *= np.exp(1j * np.deg2rad(phase))
                answers, margins = classify(values @ operator.T, truth, templates)
                correct = answers == truth
                for group, mask in (('known', known), ('intermediate', ~known)):
                    yield dict(fixture=fixture, scenario=scenario, group=group, plan=name, calibrated=int(fit),
                               phase_deg=phase, phasors=len(name), gain=gain, cases=int(mask.sum()),
                               correct=int((correct & mask).sum()), ambiguous=int(((answers < 0) & mask).sum()),
                               certified=int((mask & correct & (margins > gain * NOISE)).sum()),
                               lower=margins[mask].min() / gain)


def populations():
    reference = observations(basis(), MASSES)
    for fixture, field, installed in fixtures():
        empty = response(field, 0., deadlines=WINDOWS)[:, 0] * installed
        trials = []
        for ppm in (-50, 0, 50):
            for quality in (270., 300., 330.):
                values = observations(field, MASSES + HELD, quality, ppm * 1e-6)
                for error in (0., 1e-4):
                    trials.append(values * installed * (1 + 1j * error * GAINS))
        yield np.stack(trials), reference, empty, 'drift', fixture
        print('echo fixture', fixture, flush=True)
    field = basis(3, receiver=CENTER + [1e-5, -1e-5])
    values = observations(field, MASSES + HELD) * (1 + .005 * GAINS)
    yield values[None], reference, values[0], 'cutoff', 'offset'