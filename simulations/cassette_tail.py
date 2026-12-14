"""Sequential operands in one passive region with a fixed, read-last clock."""

from __future__ import annotations

from itertools import product

import numpy as np
from scipy.linalg import expm

from analysis.cassette_port_roles import MIN_GAIN, ROLES
from simulations.cassette_gate import HISTORY
from simulations.cassette_release import DELAY_US, SPAN, WAITS


ROUTE = ROLES['AD->BC']
PHASES = (1., 1j, -1., -1j)
PROBE_STEPS = np.arange(4, 21) / 20
AMPLITUDES = (.25, .5, .75, 1.)


def clock(anchor, length, delay_us=DELAY_US):
    lifetime = anchor['quality'] / np.pi
    frame = int(np.ceil(2 * lifetime))
    trailing = int(np.ceil(length * lifetime)) + int(np.ceil(DELAY_US * 1e-6 * anchor['frequency_hz']))
    delay = int(np.ceil(delay_us * 1e-6 * anchor['frequency_hz']))
    return frame, frame - trailing, delay, trailing - delay


def tail_maps(chain, quality, ports, timing):
    """Maps from each drive to the read window, with no simultaneous forcing."""
    frame, payload, wait, probe = timing
    if payload < 1 or wait < 0 or probe < 4 or payload + wait + probe != frame:
        raise ValueError('invalid time allocation for sequential operands')
    drive, listen = ROUTE
    dynamic = chain.state_matrix
    identity = np.eye(len(dynamic))
    position = 1j * chain.response([chain.reference_hz])[0] @ ports[:, drive] / quality
    steady = np.vstack((position, 1j * position))
    advance = expm(dynamic * (2 * np.pi * frame))
    if np.linalg.norm(np.linalg.matrix_power(advance, HISTORY), 2) > 1e-10:
        raise ValueError('insufficient prehistory')
    aperture = expm(dynamic * SPAN)
    integral = np.linalg.solve(dynamic - 1j * identity, aperture - identity) / SPAN
    read = ports[:, listen].T @ integral[:chain.size]
    prepared = np.eye(len(dynamic)) - expm(dynamic * (2 * np.pi * payload))
    before = expm(dynamic * (2 * np.pi * (wait + probe) - SPAN)) @ prepared
    during = expm(dynamic * (2 * np.pi * probe - SPAN))
    previous = read @ expm(dynamic * (2 * np.pi * frame - SPAN))

    def components(source):
        transient = np.column_stack((before @ source[:, 0], -during @ source[:, 1]))
        result = np.empty((HISTORY + 1, 2, 2), complex)
        result[0] = read @ transient
        remaining = aperture @ transient
        remaining[:, 1] += source[:, 1]
        for lag in range(1, HISTORY + 1):
            result[lag] = previous @ remaining
            remaining = advance @ remaining
        return result

    direct = components(steady)
    direct[0, :, 1] += ports[:, listen].T @ position[:, 1]
    return direct, components(steady.conj())


def nominate(anchor, structure, single):
    chain = structure.oscillator(anchor)
    choices = []
    for length in PROBE_STEPS:
        if clock(anchor, length, max(WAITS))[3] < 4:
            continue
        timing = clock(anchor, length)
        direct, image = tail_maps(chain, anchor['quality'], structure.ports, timing)
        for amplitude, degrees in product(AMPLITUDES, range(0, 360, 90)):
            query = amplitude * PHASES[degrees // 90]
            pair = np.array([[1., 1.], [query, -query]])
            output = abs(direct[0] @ pair + image[0] @ pair.conj())
            if single:
                bright, dark = output[0]
                threshold = ((bright + dark) / 2) ** 2
                margin = (bright - dark) / 2
            else:
                bright, dark = output.diagonal(), output[:, ::-1].diagonal()
                threshold = None
                margin = np.min(bright - dark) / np.sqrt(2)
            if np.all(bright >= 2 * dark) and np.min(bright) >= MIN_GAIN:
                frame, payload, wait, probe = timing
                choices.append(dict(length=length, amplitude=amplitude, degrees=degrees, threshold=threshold,
                                    margin=margin, frame=frame, payload=payload, wait=wait, probe=probe,
                                    period_us=1e6 * frame / chain.reference_hz,
                                    latency_us=1e6 * (frame + wait + probe) / chain.reference_hz))
    if not choices:
        return None
    return max(choices, key=lambda row: (row['margin'], -row['latency_us']))