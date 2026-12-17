"""R370-R371. Requested and actual running weights of a synchronous but nonperiodic history."""

import numpy as np

from analysis.cassette_cyclefold import DEVICE, GAP
from analysis.cassette_cyclefold_age import DECAY, THROUGH
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR
from analysis.cassette_rendezvous import solve
from analysis.cassette_stencil_echo import AGO, WEIGHTS
from analysis.cassette_stencil_layout import MARGIN, instants
from simulations.cassette_cyclefold import LAPS, PHASES, SLOTS, STEPS, WINDOW, decay, response, slots
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import waves


RATIOS = (.5, .7, .825, THROUGH, .9, DECAY)
ALLOWANCE = 1e-5
SCHEDULE = instants(GAP, 4.125)
PAIR = np.array([6, 9])
MOTIFS = dict(single=(0,), triple=(0, -13, -26))
SIGNS = np.array([1., -1., 1.])


def weights(job, laps=LAPS, ratio=THROUGH):
    if laps < 2 or not 0. <= ratio < 1.:
        raise ValueError('invalid fading request')
    if job == 'running':
        return ((1 - ratio) * ratio ** np.arange(laps))[None], ratio ** laps
    latest = np.eye(2, laps)
    if job == 'ordered':
        return latest, 0.
    if job == 'recent':
        return latest[:1], 0.
    if job in ('mean', 'contrast'):
        return (latest[:1] + (1 if job == 'mean' else -1) * latest[1:]) / 2, 0.
    raise ValueError('unknown running request')


def dense_target(sequence):
    phase = WEIGHTS @ (AGO[:, :, None] == PHASES)
    return np.pad(np.kron(sequence, phase), ((0, 0), (0, 8)))


def motif_slots(pattern, laps=LAPS):
    return np.asarray(MOTIFS[pattern]) - SLOTS * np.arange(laps)[:, None]


def project(matrix, pattern):
    main = matrix[:, :-8].reshape(len(matrix), -1, SLOTS)
    positions = np.asarray(MOTIFS[pattern]) - PHASES[0]
    return main[:, :, positions] @ SIGNS[:len(positions)]


def commission():
    proof = decay(DEVICE)
    indices = slots()
    wake = WAKE + .17e-6
    previous = next(waves(DEVICE, ['ordinary'])).sample(wake=wake, starts=INDICES * SLOT)[0]
    reference = None
    for steps, window in ((STEPS, WINDOW), (2 * STEPS, WINDOW), (STEPS, WINDOW + 128)):
        wave = response(DEVICE, steps=steps, window=window)
        actual = wave.sample(INDICES * SLOT, wake=wake)
        matrix = wave.sample(indices * SLOT, wake=wake)
        if reference is None:
            reference = matrix
        legacy = abs(actual - previous).max()
        residual = np.linalg.norm(matrix - reference, ord=np.inf)
        if legacy >= 1e-6 or residual >= ALLOWANCE:
            raise ValueError('unresolved time-grid error')
        yield dict(steps=steps, window=window, rate=proof.rate, peak=proof.peak, low=proof.lower, high=proof.upper,
                   physical=proof.tail(wake - indices.min() * SLOT, SLOT),
                   alias=proof.alias(wave.period, indices.max() * SLOT, len(indices), wake),
                   difference=legacy, aggregate=residual, coefficient=abs(matrix - reference).max())


def score(matrix, target, tail, missing):
    fit = solve(matrix, target)
    amplification = abs(fit.inverse).sum(axis=1)
    upper = (fit.upper + tail * amplification + missing).max()
    record = dict(lower=fit.lower.max(), numerical=fit.upper.max(), tail=tail, target_tail=missing,
                  amplification=amplification.max(), upper=upper, passed=int(upper <= TOLERANCE),
                  impossible=int(fit.lower.max() > TOLERANCE))
    return record, fit


def history():
    indices = slots()
    wave = response(DEVICE)
    proof = decay(DEVICE)
    remainder = proof.tail(WAKE - indices.min() * SLOT, SLOT) + proof.alias(wave.period, indices.max() * SLOT, len(indices))
    data = wave.sample(indices * SLOT, np.r_[SAMPLES, SCHEDULE])
    for pattern in ('dense', *MOTIFS):
        dense = pattern == 'dense'
        raw = data if dense else project(data[:len(SAMPLES)], pattern)
        span = MARGIN * (np.linalg.norm(raw, ord=np.inf) + remainder + ALLOWANCE)
        tail = (remainder + ALLOWANCE) / span
        guard = np.linalg.norm(raw / span, ord=np.inf) + tail + NOISE
        if guard >= 1. - 2. ** -BITS:
            raise ValueError('nominal range')
        schedules = (np.arange(len(SAMPLES)), np.arange(len(SAMPLES), len(raw)) if dense else PAIR)
        for picks in schedules:
            matrix = raw[picks] / span
            for job in ('running', 'recent', 'mean', 'contrast', 'ordered'):
                if dense and job == 'ordered':
                    continue
                for ratio in RATIOS if job == 'running' else (0.,):
                    sequence, missing = weights(job, ratio=ratio)
                    target = dense_target(sequence) if dense else sequence
                    record, fit = score(matrix, target, tail, missing)
                    yield dict(pattern=pattern, reads=len(picks), request=job, ratio=ratio, span=span, guard=guard,
                               **record), matrix, target, fit


def diagnostics(entries):
    for row, matrix, target, fit in entries:
        if row['pattern'] == 'dense' or row['request'] != 'running' or row['ratio'] != THROUGH:
            continue
        realized = (fit.inverse @ matrix)[0]
        for index, value in enumerate(realized):
            yield dict(pattern=row['pattern'], reads=row['reads'], lap=index, wanted=target[0, index], actual=value,
                       residual=value - target[0, index])


def ideal_reference(ratio=THROUGH):
    if not 0. < ratio < 1.:
        raise ValueError('unstable sum')
    return dict(ratio=ratio, equal_pair=.5 * (1 - ratio ** 2), one_current=.5 * (1 + ratio),
                one_previous=.5 * (1 + ratio) / ratio, alternating=(1 - ratio) / (1 + ratio),
                constant=1., noise=ERROR, effective_turns=(1 + ratio) / (1 - ratio))