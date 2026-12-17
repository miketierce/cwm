"""R404. A frozen four-age reader facing uncertain contact times."""

import csv

import numpy as np

from analysis.cassette_cyclefold_reader import HISTORY, RANGE, remainder
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_flight import NOISE
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_thirdlook_control import DEAD_ZONE, OFFSET
from analysis.cassette_thirdlook_notch import translated
from analysis.cassette_thirdlook_study import OUTPUT as PRIOR
from analysis.cassette_thirdlook_walk import AGES, layout
from simulations.cassette_cyclefold import PERIOD, STEPS, response
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


GUIDE = translated(layout(-7, 19, 120.), .375)
GAIN = 1. / .8021869215153753
PICKS = np.array([25, 19, 12, 5])
LIMITS = np.array([220, 134, 84, 51])
DIRECT = np.full(4, int(CODES * DEAD_ZONE))
MINIMUM = .25
TIMING_US = (0., .25, .5, 1., 2., 4., 8., 12., 16., 24., 32.)
HOLDS = (0., 100., 10.)


def envelope(bank, picks, common=False):
    """Raw empty ceiling and positive floor; sign symmetry covers negative events."""
    if bank.ndim != 3 or bank.shape[2] < 4 or not len(bank) or not np.isfinite(bank).all():
        raise ValueError('need finite option-by-time-by-age responses')
    own = bank[:, picks, AGES]
    signal = np.minimum(own * MINIMUM, own)
    magnitude = abs(bank)
    if common:
        sums = magnitude.sum(axis=2)
        other = sums[:, picks] - abs(own)
        return np.stack((other.max(axis=0), (signal - other).min(axis=0))), sums.max(axis=0)
    largest = magnitude.max(axis=0)
    guard = largest.sum(axis=1)
    other = guard[picks] - largest[picks, AGES]
    return np.stack((other, signal.min(axis=0) - other)), guard


def grade(edges, guard, limits, budget, capture=0.):
    empty = (edges[0] + budget) * CODES
    floor = (edges[1] - budget) * CODES
    margins = np.stack((limits + .5 - empty, floor - limits - .5))
    present, age = np.unravel_index(margins.argmin(), margins.shape)
    peak = max(capture, np.max(guard + budget))
    clear = (np.rint(empty) <= limits) & (np.rint(floor) > limits)
    return dict(peak=peak, overload=int(peak >= RANGE), margin_codes=margins.min(), age=int(age),
                present=int(present), empty=empty[age], floor=floor[age],
                passed=int(peak < RANGE and clear.all()))


def adverse(bank, picks, row, common):
    age, present = row['age'], row['present']
    values = bank[:, picks[age]]
    scores = abs(values)
    scores[:, age] = -np.minimum(MINIMUM * values[:, age], values[:, age]) if present else 0.
    if common:
        choices = np.full(values.shape[1], scores.sum(axis=1).argmax())
    else:
        choices = scores.argmax(axis=0)
    selected = bank[choices, :, np.arange(len(choices))].T
    target = selected[picks[age]]
    history = np.where(target < 0., -1., 1.) * (-1. if present else 1.)
    history[age] = (MINIMUM if target[age] >= 0. else 1.) if present else 0.
    return choices, history, selected


def evaluate(bank, extra, common=False, picks=PICKS, limits=LIMITS, noise=NOISE, capture=0.):
    edges, guard = envelope(bank, picks, common)
    row = grade(edges, guard, limits, noise + extra, capture)
    choices, history, selected = adverse(bank, picks, row, common)
    errors = np.zeros(4)
    age = row['age']
    errors[age] = np.broadcast_to(noise, (4,))[age] * (-1 if row['present'] else 1)
    digits = np.rint(CODES * (selected[picks] @ history + errors)).astype(int)
    decoded = np.sign(digits) * (abs(digits) > limits)
    failed = not row['overload'] and not np.array_equal(decoded, np.sign(history[:4]))
    if row['passed'] and failed:
        raise ValueError('allowed history defeated a certified word')
    row.update(failed=int(failed), unresolved=int(not (row['passed'] or failed or row['overload'])))
    return row, dict(edges=edges, guard=guard, choices=choices, history=history, noise=errors,
                     digits=digits, selected=selected[picks])


def replay():
    with np.load(PRIOR / 'model.npz', allow_pickle=False) as model:
        if (not np.array_equal(model['reverse_picks'], PICKS) or not np.all(model['reverse_signs'] == 1.)
                or float(model['reverse_span']) * GAIN != 1.):
            raise ValueError('changed R390 calibration')
    with (PRIOR / 'translated.csv').open() as stream:
        rows = [item for item in csv.DictReader(stream) if item['plan'] == 'original']
    with np.load(PRIOR / 'translated.npz', allow_pickle=False) as data:
        for level in (1, 8):
            for scale in (1, 5):
                key = f'word_original_{level}_{scale}_'
                matrices, guards = data[key + 'matrix'], data[key + 'guard']
                for item in rows:
                    if (int(item['level']), int(item['scale'])) != (level, scale):
                        continue
                    fixture = int(item['fixture'])
                    edges, _ = envelope(matrices[fixture, None], AGES)
                    row = grade(edges, guards[fixture], LIMITS, NOISE + float(item['extra']))
                    if (row['passed'] != int(item['passed']) or row['overload'] != int(item['overload'])
                            or abs(row['margin_codes'] - float(item['margin_codes'])) > 1e-8):
                        raise ValueError('changed R402 envelope')
                    yield dict(level=level, scale=scale, fixture=fixture, **row)


def direct(peaks, instants, reads, tau_ms, common=False):
    """Pre-cue capture at the fiducial, with optional fixed-time-constant storage."""
    if np.any(reads <= instants) or tau_ms < 0.:
        raise ValueError('invalid storage timing')
    retain = np.exp((instants - reads) * 1e3 / tau_ms) if tau_ms else np.ones(4)
    budget = NOISE + OFFSET + retain * NOISE if tau_ms else np.full(4, NOISE)
    bank = (peaks * retain)[:, :, None] * np.eye(4)
    return evaluate(bank, 0., common, AGES, DIRECT, budget, np.max(abs(peaks)) + NOISE)


def timing(steps=STEPS):
    wave = response(GUIDE, steps=steps)
    instants = SLOT / 2 - PERIOD * AGES
    for shift in TIMING_US:
        delays = np.array([-shift, 0., shift]) * 1e-6
        bank = np.stack([wave.sample(-PERIOD * HISTORY + delay) for delay in delays]) * GAIN
        extra = GAIN * remainder(GUIDE, shift=delays[-1])
        peaks = np.broadcast_to(np.cos(np.pi * delays[:, None] / SLOT) ** 2 / SPAN, (3, 4))
        for common in (False, True):
            row, proof = evaluate(bank, extra, common)
            yield dict(shift_us=shift, common=int(common), reader='guide', extra=extra, **row), proof, bank
            for tau in HOLDS:
                row, proof = direct(peaks, instants, WAKE + SAMPLES[:4], tau, common)
                yield dict(shift_us=shift, common=int(common), reader=f'direct{int(tau)}', extra=0.,
                           **row), proof, None