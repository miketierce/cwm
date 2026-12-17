"""R351. Ordinary input on a finite filament, including all earlier round trips."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, ERROR
from analysis.cassette_rendezvous import solve
from analysis.cassette_stencil_echo import TARGET
from simulations.cassette_flight import RATE, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import LOADED, TICK, Filament, Segment, waves


GAPS = np.arange(38, 59) / 2.
PHASES = np.arange(8, 25) / 4.
CONTROLS = dict(string=Filament(), loss=Filament(damping=30.), beam=Filament(10., damping=30.),
                ports=LOADED._replace(diameter_um=0.))
MARGIN = 1.10


def instants(gap, phase):
    return (gap + np.asarray(phase)[..., None] + 4 * np.arange(4)) / RATE - WAKE


def errors(matrix, inverse):
    difference = abs(inverse @ matrix - TARGET)
    noise = ERROR * abs(inverse).sum(axis=1)
    support = (TARGET != 0.)
    return dict(taps=(difference * support).sum(axis=1).max(),
                other=(difference * ~support).sum(axis=1).max(),
                oldest=difference[:, INDICES < -30].sum(axis=1).max(),
                quantization=noise.max(), upper=(difference.sum(axis=1) + noise).max())


def ordinary(segment):
    gap = segment.gap / TICK
    times = instants(gap, PHASES)
    wave = next(waves(segment, ['ordinary']))
    raw = wave.sample(np.r_[SAMPLES, times.ravel()])[0]
    span = MARGIN * np.linalg.norm(raw, ord=np.inf)
    readings = raw / span
    primary = readings[len(SAMPLES):].reshape(len(PHASES), 4, -1)
    return span, readings[:len(SAMPLES)], primary


def examine(segment, name):
    gap = segment.gap / TICK
    span, uniform, timed = ordinary(segment)
    for phase, matrix in [*zip(PHASES, timed), (-1., uniform)]:
        times = SAMPLES if phase < 0. else instants(gap, phase)
        end = 1e6 * (WAKE + times[-1])
        peak = np.linalg.norm(matrix, ord=np.inf) + NOISE
        fit = solve(matrix, TARGET)
        quality = errors(matrix, fit.inverse)
        if peak >= 1 - 2. ** -BITS or end > 1000. or abs(quality['upper'] - fit.upper.max()) > 1e-8:
            raise ValueError('unverified layout')
        yield dict(model=name, gap=gap, phase=phase, mm=1e3 * segment.length, reads=len(times), span=span,
                   latest_us=end, peak=peak, lower=fit.lower.max(), passed=int(quality['upper'] <= TOLERANCE),
                   **quality), matrix, fit


def sweep():
    for gap in GAPS:
        segment = Segment(gap=gap * TICK)
        yield from examine(segment, 'loaded')
        if gap in (22., 23.):
            for name, line in CONTROLS.items():
                yield from examine(segment._replace(line=line), name)


def best(rows, reads, model='loaded'):
    return min((row for row in rows if row['reads'] == reads and row['model'] == model),
               key=lambda row: (row['upper'], row['gap'], row['phase']))