"""R324. Two timestamps as two places on a one-way path."""

from typing import NamedTuple

import numpy as np
from scipy.linalg import qr

from analysis.cassette_flight_history import reconstruct
from analysis.cassette_flight_tolerance import KEPT, check, compile_reader
from analysis.cassette_flight_two import POSITIONS, TARGETS
from simulations.cassette_flight import END, FAST, RATE, SLOT, WAKE
from simulations.cassette_flight_controls import lobes
from simulations.cassette_flight_guide import DELAY, INDICES, arriving, combine, paths


RETURN = .1
LENGTHS = (213, 216, 219)
READERS = ('sum', 'separate', 'peaks', 'compact')


class Reader(NamedTuple):
    name: str
    span: float
    indices: np.ndarray
    inverse: np.ndarray

    def measure(self, channels):
        if self.name == 'sum':
            source = channels.mean(axis=0)
        elif self.name == 'ring':
            source = channels
        else:
            source = np.vstack(channels)
        return source[self.indices] / self.span


def ring():
    slot = np.arange(-13, 4)
    phase = (slot[:, None] - INDICES) * SLOT + 1.5 / RATE
    return lobes(phase)[..., 0]


def taps(length=216):
    delays = DELAY / RATE * np.array([1., length / 72.])
    return np.stack([arriving(INDICES * SLOT + delay)[:KEPT] for delay in delays])


def indices_for(name, channels):
    if name == 'peaks':
        rows = [np.argmax(abs(channels[site][:, columns]), axis=0) + site * KEPT
                for site, columns in enumerate(np.split(POSITIONS, 2))]
        indices = np.concatenate(rows)
    elif name == 'compact':
        rows = [qr(values.T, mode='economic', pivoting=True)[2][:8] + site * KEPT
                for site, values in enumerate(channels)]
        indices = np.concatenate(rows)
    elif name == 'ring':
        indices = TARGETS + 13
    elif name in ('sum', 'separate'):
        indices = np.arange(KEPT if name == 'sum' else 2 * KEPT)
    else:
        raise ValueError('unknown tap plan')
    if len(np.unique(indices)) != len(indices):
        raise ValueError('duplicate sample on one channel')
    return indices


def compile_taps(name, channels):
    source = channels if name == 'ring' else channels.mean(axis=0) if name == 'sum' else np.vstack(channels)
    span = 1.05 * np.linalg.norm(source, ord=np.inf)
    indices = indices_for(name, channels)
    fit = reconstruct(source[indices] / span, POSITIONS)
    return Reader(name, span, indices, fit.inverse)


def readers():
    span, echo = compile_reader(RETURN)
    designs = {plan: Reader('echo', span, np.arange(KEPT), inverse) for plan, inverse in echo.items()}
    pair = taps()
    designs.update({name: compile_taps(name, pair) for name in READERS})
    designs['ring'] = compile_taps('ring', ring())
    return designs


def compare(designs):
    for length in LENGTHS:
        pair = taps(length)
        candidates = designs if length == 216 else {name: compile_taps(name, pair) for name in READERS}
        for plan, reader in candidates.items():
            if reader.name == 'echo':
                channels = combine(paths(), RETURN)[None, :KEPT]
            elif reader.name == 'ring':
                channels = ring()
            else:
                channels = pair
            matrix = reader.measure(channels)
            output = check(matrix, reader.inverse)
            lower = reconstruct(matrix, POSITIONS).lower.max()
            yield dict(plan=plan, length_mm=72 if reader.name == 'echo' else 0 if plan == 'ring' else length,
                       span=reader.span, samples=len(reader.indices), indices=' '.join(map(str, reader.indices)),
                       lower=lower, **output)


RATES = (1, 10, 100, 500, 1000)


def budget(designs, summaries):
    for row in summaries:
        plan, path = row['plan'], row['path']
        reader = designs[plan]
        direct = plan == 'ring'
        length = 0 if direct else 72 if reader.name == 'echo' else 216
        time = DELAY * length / (72 * RATE)
        sites = 2 if length == 216 else 1
        channels = 0 if direct else 1 if plan == 'sum' else sites
        indices = reader.indices
        last = 0 if direct else int((indices % KEPT).max()) + 1
        concurrent = 0 if direct else int(np.bincount(indices % KEPT).max())
        late = 0 if direct else len(indices)
        coefficients = 0 if direct else reader.inverse.size
        if row['samples'] != len(indices) or concurrent > channels:
            raise ValueError('inconsistent sample bill')
        yield dict(plan=plan, path=path, served=row['served'], fixtures=row['fixtures'], length_mm=length,
                   flight_us=time * 1e6, slots=time / SLOT, straight_fast_km=time * FAST / 1000.,
                   pickup_sites=sites, filters=channels, summer=int(plan == 'sum'), simultaneous=concurrent,
                   always_sps=int(1. / SLOT) if direct else 0, kept_words=17 if direct else 0,
                   ring_bytes=26 if direct else 0, late=late, packed_late=(12 * late + 7) // 8,
                   full=channels * last, live_us=last / RATE * 1e6,
                   cue_to_data_us=0. if direct else (WAKE - END + last / RATE) * 1e6,
                   crossover_hz=None if direct else 1. / (SLOT * late),
                   coefficients=coefficients, products=8 if direct else coefficients,
                   array_bytes=8 * coefficients + len(indices) + 8)


def rates(bills):
    for row in bills:
        for requests in RATES:
            yield dict(plan=row['plan'], path=row['path'], requests=requests,
                       gated_sps=row['always_sps'] + requests * row['late'],
                       full_sps=row['always_sps'] + requests * row['full'],
                       filter_seconds=requests * row['filters'] * row['live_us'] * 1e-6,
                       nonoverlap=int(requests * row['cue_to_data_us'] < 1e6))