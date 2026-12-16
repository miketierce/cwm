"""R325. Evaluate fixed late readers under combined delay, shape and echo errors."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import adc
from analysis.cassette_flight_taps import READERS, RETURN
from analysis.cassette_flight_tolerance import KEPT, TARGET, check
from simulations.cassette_flight import RATE, SLOT, WAKE
from simulations.cassette_flight_guide import DELAY, INDICES, combine, paths


SEED = 20261253
EVENT_SEED = 20261254
COUNT = 128


class Errors(NamedTuple):
    ppm: float
    wake_us: float
    width_us: float
    echo: float
    gains: np.ndarray
    skew: float
    variable: np.ndarray
    jitter_us: np.ndarray
    ring_us: np.ndarray
    stray: float


def draw(generator):
    return Errors(generator.uniform(-100., 100.), generator.uniform(-.25, .25), generator.uniform(),
                  generator.uniform(-.01, .01), generator.uniform(-.005, .005, 2), generator.uniform(-.01, .01),
                  generator.uniform(-.005, .005, len(INDICES)), generator.uniform(-.05, .05, KEPT),
                  generator.uniform(-.05, .05, 17), generator.uniform(-.01, .01))


def inputs(errors):
    wake = WAKE + errors.wake_us * 1e-6
    samples = (np.arange(KEPT) + .5) / RATE + errors.jitter_us * 1e-6
    ticks = DELAY * (1 + errors.ppm * 1e-6)
    skew = errors.skew + errors.variable
    responses = [paths(ticks + sign * RATE * errors.width_us * 1e-6, wake, samples, skew=skew) for sign in (-1, 1)]
    full = np.zeros((max(len(item) for item in responses), KEPT, len(INDICES)))
    for response in responses:
        full[:len(response)] += response / 2
    gain = 1 + errors.gains
    echo = gain[0] * combine(full, RETURN * (1 + errors.echo))
    pair = full[:2] * gain[:, None, None]
    contaminated = (pair + errors.stray * full[[2, 4]] * gain[:, None, None]) / (1 + abs(errors.stray))
    phase = np.arange(-13, 4)[:, None] - INDICES + .375 + errors.ring_us[:, None] * 1e-6 / SLOT
    ring = gain[0] * np.sin(np.pi * phase) ** 2 * (1 + skew * np.sin(2 * np.pi * phase))
    ring *= (phase > 0.) & (phase < 1.)
    return dict(echo=echo[None], taps=pair, stray=contaminated, ring=ring)


def challenge(designs, count=COUNT):
    generator = np.random.default_rng(SEED)
    events = np.random.default_rng(EVENT_SEED)
    records, metadata, data = [], [], []
    for index in range(count):
        errors = draw(generator)
        matrices = inputs(errors)
        history = events.uniform(-1., 1., len(INDICES))
        noise = events.uniform(-NOISE, NOISE, (2, KEPT))
        ring_noise = events.uniform(-NOISE, NOISE, 17)
        raw = dict(**matrices, history=history, noise=noise, ring_noise=ring_noise,
                   variable=errors.variable, jitter_us=errors.jitter_us, ring_us=errors.ring_us)
        metadata.append(dict(fixture=index, ppm=errors.ppm, wake_us=errors.wake_us, width_us=errors.width_us,
                             echo=errors.echo, gain1=errors.gains[0], gain2=errors.gains[1], skew=errors.skew,
                             stray=errors.stray))
        for plan, reader in designs.items():
            alternatives = ('taps', 'stray') if reader.name in READERS else (reader.name,)
            for path in alternatives:
                matrix = reader.measure(matrices[path])
                audit = check(matrix, reader.inverse)
                variation = (ring_noise if path == 'ring' else noise.ravel())[reader.indices]
                capture = adc(matrix @ history + variation)
                answer = reader.inverse @ capture
                target = TARGET @ history
                error = abs(answer - target).max()
                if error > audit['upper'] + 1e-9:
                    raise ValueError('realized error outside the bound')
                key = plan + '_' + path
                raw[key + '_capture'] = capture
                raw[key + '_answer'] = answer
                last = 0. if path == 'ring' else (reader.indices % KEPT).max() + 1
                deadline = 0. if path == 'ring' else WAKE + last / RATE + (errors.wake_us + errors.jitter_us.max()) * 1e-6
                records.append(dict(fixture=index, plan=plan, path=path, samples=len(capture), deadline_us=deadline * 1e6,
                                    realized=error, correct=int(error <= TOLERANCE),
                                    served=int(audit['passed'] and deadline <= .001), **audit))
        data.append(raw)
    return metadata, records, {key: np.stack([item[key] for item in data]) for key in data[0]}


def summary(records):
    for plan, path in dict.fromkeys((row['plan'], row['path']) for row in records):
        group = [row for row in records if row['plan'] == plan and row['path'] == path]
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('repeated fixture')
        yield dict(plan=plan, path=path, fixtures=len(group), samples=group[0]['samples'],
                   served=sum(row['served'] for row in group), overload=sum(row['overload'] for row in group),
                   corner=sum(row['failed_example'] for row in group), correct=sum(row['correct'] for row in group),
                   failed=sum(bool(row['failed_example'] or not row['correct']) for row in group),
                   worst=max(row['upper'] for row in group), worst_realized=max(row['realized'] for row in group),
                   last_us=max(row['deadline_us'] for row in group))