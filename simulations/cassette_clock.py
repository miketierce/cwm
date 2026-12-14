"""Offline PIO carrier approximation. Never import the board firmware."""

from __future__ import annotations

import numpy as np


TICKS_PER_US = 126
SYS_CLOCK = TICKS_PER_US * 1_000_000
DUTIES = np.arange(10, 101)
DELAYS = (0, 200, 1000, 1500, 2000)


def period(frequency):
    ticks = round(SYS_CLOCK / frequency)
    if ticks < 8 or not np.isclose(frequency * ticks, SYS_CLOCK, rtol=1e-10):
        raise ValueError('use the archived actual PIO carrier, not a fitted free frequency')
    return ticks


def high_ticks(ticks, duty):
    return ((ticks - 6) * duty + 500) // 1000 + 3


def fundamental(ticks, width, delay, cycles=None):
    """Integral over nominal slot, relative to steady 100-permille duty at zero phase."""
    def integral(start, length):
        return np.sin(np.pi * length / ticks) * np.exp(-1j * np.pi * (2 * start + length) / ticks)

    reference = integral(0, high_ticks(ticks, 100))
    if cycles is None:
        return integral(delay, width) / reference
    if cycles < 1 or not 0 <= delay < ticks or not 0 < width < ticks:
        raise ValueError('invalid PIO slot')
    # The first HIGH skips one MOV. Later rising edges occur at k*period + delay - 1.
    offset = delay - 1
    value = integral(0, min(width + offset, cycles * ticks))
    if cycles > 1:
        value += (cycles - 2) * integral(offset, width)
        value += integral(offset, min(width, ticks - offset))
    if offset < 0:
        value += integral(offset, -offset)
    return value / (cycles * reference)


def pulse_program(frequency, timing, weights):
    """Return sign-indexed drive factors in the rotating frame of the already weighted taps."""
    ticks = period(frequency)
    widths = high_ticks(ticks, DUTIES)
    magnitudes = np.sin(np.pi * widths / ticks) / np.sin(np.pi * widths[-1] / ticks)
    choices = np.argmin(abs(abs(weights)[:, None] - magnitudes), axis=1)
    turns = 1j ** np.arange(4)
    table = {name: np.empty((4, 2, 2), complex) for name in ('ideal', 'rounded', 'startup')}
    rows = []
    counts = timing['frame'] - timing['wait'] - timing['probe'], timing['probe']
    for turn, slot, bit in np.ndindex(4, 2, 2):
        sign = 2 * bit - 1
        unit = turns[turn] * weights[slot]
        width = int(widths[choices[slot]])
        center = (width - widths[-1]) / 2
        delay = round(-np.angle(sign * unit) * ticks / (2 * np.pi) - center) % ticks
        rounded = fundamental(ticks, width, delay)
        startup = fundamental(ticks, width, delay, counts[slot])
        table['ideal'][turn, slot, bit] = sign
        table['rounded'][turn, slot, bit] = rounded / unit
        table['startup'][turn, slot, bit] = startup / unit
        rows.append(dict(turn=turn, slot=slot, bit=bit, cycles=counts[slot], period=ticks,
                         duty=int(DUTIES[choices[slot]]), high=width, delay=delay, first_high=width + delay - 1,
                         rounded_error=abs(rounded - sign * unit), startup_error=abs(startup - sign * unit),
                         startup_gain=abs(startup / unit), startup_degrees=np.angle(startup / (sign * unit), deg=True)))
    return table, rows


def budgets(frequency, timing):
    tick = period(frequency) / TICKS_PER_US
    frame = timing['frame'] * tick
    available = (timing['frame'] - timing['probe']) * tick
    for delay in DELAYS:
        yield dict(delay_us=delay, frame_us=frame, read_us=4 * tick, silence_us=timing['wait'] * tick,
                   feedback_us=available, slack_us=available - delay, legal=delay <= available)