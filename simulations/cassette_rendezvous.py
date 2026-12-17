"""R328. A fixed lag sets the spacing of two delayed observations."""

import numpy as np

from analysis.cassette_flight_tolerance import KEPT, TARGET
from simulations.cassette_flight import RATE, SLOT
from simulations.cassette_flight_guide import DELAY, INDICES, arriving


LAG = 13
FAR = 3 * DELAY
NEAR = FAR - int(LAG * SLOT * RATE)
SPEED = .072 * RATE / DELAY
DIFFERENCE = (TARGET[:4] - TARGET[4:]) / 2
COMMON = (TARGET[:4] + TARGET[4:]) / 2
GEOMETRIES = ((NEAR, FAR), (DELAY, FAR), (DELAY, FAR + 2))


def pair(near=NEAR, far=FAR):
    delays = np.array([near, far]) / RATE
    return np.stack([arriving(INDICES * SLOT + delay)[:KEPT] for delay in delays])


def geometry():
    for near, far in GEOMETRIES:
        channels = pair(near, far)
        for sign in (-1, 1):
            response = (channels[0] + sign * channels[1]) / 2
            common = response @ (2 * COMMON.T)
            opposite = response @ (2 * DIFFERENCE.T)
            yield dict(near=near, far=far, sign=sign, near_mm=1000 * SPEED * near / RATE,
                       far_mm=1000 * SPEED * far / RATE, lag=(far - near) / (SLOT * RATE),
                       common=abs(common).max(), opposite=abs(opposite).max(),
                       common_min=np.linalg.svd(common, compute_uv=False)[-1],
                       opposite_min=np.linalg.svd(opposite, compute_uv=False)[-1]), response