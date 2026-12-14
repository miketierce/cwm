"""Find legal input histories that challenge a conservative sign-independent bound."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from analysis.cassette_clock_bounds import TRIPLES
from simulations.cassette_four_level import decode
from simulations.cassette_gate import HISTORY


COUNTS = TRIPLES.sum(axis=1)
INCOMING = TRIPLES[:, 2]
OUTGOING = COUNTS >> 1


def idle_frame(sample):
    """Rotate per active call; through one silent frame the residual decays, never resets."""
    decay = sample.lane.decay
    maps = {key: np.stack((values[0], values[1] * decay)) for key, values in sample.maps.items()}
    lane = replace(sample.lane, decay=decay ** 2)
    return replace(sample, lane=lane, maps=maps)


def adverse_factors(projections, angle):
    shift = np.clip(-np.angle(projections), -angle, angle)
    phasors = np.exp(1j * shift)
    return phasors * np.where((projections * phasors).real >= 0, 1.1, .9)


def legal_history(contribution):
    """Maximize additive costs through binary carry, allowing a new carry-in at byte boundaries."""
    best = np.zeros(2)
    choices = []
    for index, values in enumerate(contribution[:-1]):
        if index % 8 == 0:
            best[:] = best.max()
        candidate = best[INCOMING] + values
        selected = np.array([np.argmax(np.where(OUTGOING == bit, candidate, -np.inf)) for bit in (0, 1)])
        choices.append((selected, int(np.argmax(candidate))))
        best = candidate[selected]
    if len(choices) % 8 == 0:
        best[:] = best.max()
    final = best[INCOMING] + contribution[-1]
    path = [int(np.argmax(final))]
    for index in range(len(choices) - 1, -1, -1):
        selected, free = choices[index]
        path.append(free if index % 8 == 7 else selected[INCOMING[path[-1]]])
    return np.array(path[::-1]), final.max()


def search(sample, method, frequency, quiet, timing_us, offset):
    """Extremize each reachable last-bit decision from rest after eight complete bytes."""
    lane = sample.lane
    terms = sample.maps[method]
    angle = 2 * np.pi * frequency * timing_us * 1e-6
    candidates = []
    for bit in range(8):
        target = HISTORY + bit
        turn = target % 4
        earlier = np.arange(target)
        history = terms[1, earlier % 4] * lane.decay ** (target - earlier - 1)[:, None, None]
        values = lane.axis * (-1j) ** turn * np.concatenate((history, terms[0, turn][None]))
        for sign in (-1, 1):
            gains = adverse_factors(sign * values, angle)
            costs = (sign * values * gains).real[:, np.arange(3), TRIPLES].sum(axis=-1)
            limits = (sign * (2 * COUNTS - 3) + 1) * lane.cutoff
            limits[sign * (2 * COUNTS - 3) == 3] = np.inf
            costs[-1] -= limits
            codes, peak = legal_history(costs)
            bits = TRIPLES[codes]
            drive = gains[np.arange(target + 1)[:, None], np.arange(3), bits]
            slack = -peak - 3 * quiet - offset * lane.cutoff
            candidates.append((slack, sign, bits, drive))
    return min(candidates, key=lambda item: item[0])


def replay(sample, method, quiet, offset, example):
    """Forward replay. After bit zero, the actual carry comes only from the previous read."""
    slack, sign, operands, drive = example
    lane = sample.lane
    terms = sample.maps[method]
    memory = 0j
    rows = []
    for index, ((first, second, initial), pulses) in enumerate(zip(operands, drive)):
        if index % 8 == 0:
            predicted = int(initial)
            expected = int(initial)
        bits = np.array([first, second, predicted], int)
        turn = index % 4
        now, previous = terms[:, turn, np.arange(3), bits] @ pulses
        measured = (lane.axis * (-1j) ** turn * (memory + now)).real
        memory = lane.decay * memory + previous
        noise = sign * 3 * quiet if index == len(operands) - 1 else 0.
        value = (measured + noise) / lane.cutoff + sign * offset
        total, carry = decode(value)
        true_count = first + second + expected
        if expected != initial:
            raise ValueError('inconsistent reference carry in candidate history')
        actual = int(total) + 2 * int(carry)
        rows.append(dict(frame=index, first=first, second=second, input_carry=predicted,
                         reference_carry=expected, normalized=value, noise_mv=noise, offset=sign * offset,
                         actual=actual, expected=true_count, wrong=bool(actual != true_count),
                         **{f'gain_{slot}': abs(pulse) for slot, pulse in enumerate(pulses)},
                         **{f'phase_{slot}': np.angle(pulse) for slot, pulse in enumerate(pulses)}))
        expected = int(true_count >> 1)
        predicted = int(carry)
    if slack < -1e-8 and not any(row['wrong'] for row in rows):
        raise ValueError('extremal sign calculation did not survive causal replay')
    return rows