"""R326. Two-epoch control with the bounded plate, even granting a quiet future."""

import numpy as np

from analysis.cassette_flight import TOLERANCE
from analysis.cassette_flight_history import HISTORY, reconstruct
from analysis.cassette_flight_tolerance import KEPT
from analysis.cassette_flight_two import POSITIONS, TARGETS
from simulations.cassette_flight import DISTANCES, END, WAKE, late_matrix, plate, read
from simulations.cassette_flight_controls import resonators


def chronological(measure):
    earlier = range(max(HISTORY) // 4, 0, -1)
    return np.column_stack([measure(WAKE)[:KEPT], *(measure(WAKE + lag * END)[:KEPT] for lag in earlier)])


def finite(distance, order, velocity):
    field = plate(distance, order)
    return chronological(lambda wake: read(late_matrix(field, wake=wake, velocity=velocity)))


def locations():
    for order in (2, 3):
        combined = []
        for velocity, kind in ((False, 'displacement'), (True, 'velocity')):
            channels = {distance: finite(distance, order, velocity) for distance in DISTANCES}
            combined.extend(channels.values())
            for sites in ((6,), (36,), (72,), (6, 72), DISTANCES):
                yield order, kind, sites, np.stack([channels[key] for key in sites])
        yield order, 'both', DISTANCES, np.stack(combined)
    for quality in (10, 300):
        control = chronological(lambda wake: resonators(quality=quality, wake=wake))
        yield 0, f'modes{quality}', (), control[None]


def compare():
    for order, kind, sites, channels in locations():
        spans = 1.05 * abs(channels).sum(axis=2).max(axis=1)
        matrix = np.vstack(channels / spans[:, None, None])
        result = reconstruct(matrix, POSITIONS)
        weakest = int(result.lower.argmax())
        yield dict(order=order, kind=kind, mm=' '.join(map(str, sites)), channels=len(channels),
                   samples=len(matrix), rank=np.linalg.matrix_rank(matrix),
                   recent=result.upper[:4].max(), earlier=result.upper[4:].max(),
                   lower=result.lower.max(), upper=result.upper.max(), weakest=TARGETS[weakest],
                   gap=abs(result.upper - result.lower).max(), impossible=int(result.lower.max() > TOLERANCE),
                   passed=int(result.upper.max() <= TOLERANCE)), matrix, result