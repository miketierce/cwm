"""R132. Bound time-varying references and audit them against whole rival trajectories."""

from itertools import product

import numpy as np

from analysis.cassette_event_bank import launch, owners, ports
from analysis.cassette_opposed import CASES
from analysis.cassette_rom_service import address
from simulations.cassette_crossing import DWELL, RISING, WINDOW, components, history_bound, sample, wrong_at_each_time
from simulations.cassette_fixed_rom import ALLOWANCE, TONES


GAINS = np.array(list(product((.9, 1.1), repeat=3)))
LOSS, BIAS = CASES['guarded']
INTERVALS = 128
STEPS = 2048


def endpoint(field, sense):
    limit = 2 * np.pi * TONES[:, None] * .25e-6
    phase = np.clip(-np.angle(sense * field), -limit, limit)
    signal = (field * np.exp(1j * phase)).real
    transfer = 1 + sense * LOSS * np.sign(signal)
    return transfer * signal, phase, transfer


def envelope(field, members, extra):
    """A positive affine denominator puts each gain ratio extremum at a box vertex."""
    high, _, _ = endpoint(field, 1)
    low, _, _ = endpoint(field, -1)
    target = low[np.arange(3), members]
    needed = np.full(high.shape[-1], -np.inf)
    available = np.full((len(members), high.shape[-1]), np.inf)
    rivals = np.empty((high.shape[-1], 3), int)
    drives = np.empty_like(rivals, float)
    for gain in GAINS:
        values, ids = wrong_at_each_time(high * gain[:, None, None], members)
        level = (values + extra) / (gain.mean() * (1 - BIAS))
        improve = level > needed
        needed[improve] = level[improve]
        rivals[improve] = ids[improve]
        drives[improve] = gain
        weakest = (gain @ target - extra) / gain.mean()
        available = np.minimum(available, weakest / (1 + BIAS * np.sign(weakest)))
    return np.maximum(needed, 0.), available, rivals, drives


def dwell_margin(traces):
    length = int(np.ceil(DWELL * INTERVALS / WINDOW)) + 1
    return np.lib.stride_tricks.sliding_window_view(traces, length, axis=1).min(axis=2).max(axis=1)


def quantize(needed):
    codes = np.floor(needed * STEPS).astype(int) + 1
    if (codes < 0).any() or (codes >= 2 * STEPS).any():
        raise ValueError('clock outside reference range')
    return codes / STEPS


def clock_test(layout):
    shared = {}
    screens = []
    for parts, _ in layout:
        terms = components(parts, *ports(parts), WINDOW)
        field, _, pad = sample(terms, RISING, INTERVALS)
        extra = ALLOWANCE + (history_bound(terms, RISING) + 1.1 * pad) * (1 + LOSS)
        needed, available, _, _ = envelope(field, owners(parts), extra)
        width = len(parts)
        shared[width] = np.maximum(shared.get(width, 0.), needed)
        screens.append((width, needed, available))
    details = []
    for index, (width, needed, available) in enumerate(screens):
        local = dwell_margin(available - needed)
        common = dwell_margin(available - shared[width])
        rounded = dwell_margin(available - quantize(shared[width]))
        details.append(dict(row=index, width=width, keys=len(common), local_min=local.min(), shared_min=common.min(),
                    rounded_min=rounded.min(), local_pass=(local > 0).sum(), shared_pass=(common > 0).sum(),
                    rounded_pass=(rounded > 0).sum()))
        clocks = [dict(width=width, node=tick, time_us=(tick / INTERVALS - .5) * WINDOW * 1e6,
               level=level, code=int(quantize(level) * STEPS))
              for width, curve in sorted(shared.items()) for tick, level in enumerate(curve)]
    return details, clocks


def cover_intervals(difference, step, duration=DWELL):
    """Each start bin needs one real trace dominating throughout every candidate interval in it."""
    spans = int(np.ceil(duration / step))
    count = difference.shape[1] - 1 - int(np.floor(duration / step))
    padded = np.pad(difference, ((0, 0), (0, 1)), mode='edge')
    windows = np.lib.stride_tricks.sliding_window_view(padded, spans + 2, axis=1)
    minima = windows[:, :count].min(axis=2)
    return minima.max(axis=0), minima.argmax(axis=0)


def blocking(layout, record):
    index = record['row']
    parts, _ = layout[index]
    terms = components(parts, *ports(parts), WINDOW)
    field, times, pad = sample(terms, RISING, INTERVALS)
    key, gains, phase, transfer, offset, bias = launch(parts, record, WINDOW, False)
    desired = ((gains * transfer * np.exp(1j * phase)) @ field[np.arange(3), key]).real + offset
    desired_upper = (desired + pad * 1.1 * (1 + LOSS)) / (gains.mean() * bias)
    _, _, rivals, drives = envelope(field, owners(parts), ALLOWANCE)
    _, angles, losses = endpoint(field, 1)
    ticks = np.arange(len(times))[:, None]
    phases = angles[np.arange(3), rivals, ticks]
    factors = losses[np.arange(3), rivals, ticks]
    inputs = drives * factors * np.exp(1j * phases)
    traces = (inputs[:, :, None] * field[np.arange(3), rivals]).real.sum(axis=1) + ALLOWANCE
    rival_lower = (traces - pad * 1.1 * (1 + LOSS)) / (drives.mean(axis=1)[:, None] * (1 - BIAS))
    difference = rival_lower - desired_upper
    step = WINDOW / INTERVALS
    gaps, selected = cover_intervals(difference, step)
    examples = []
    for start, witness in enumerate(selected):
        examples.append(dict(row=index, wanted=int(address(key)), interval=start, witness_tick=witness,
                             rival=int(address(rivals[witness])), gap=gaps[start],
                             **{f'gain_{bus}': drives[witness, bus] for bus in range(3)},
                             **{f'phase_{bus}': phases[witness, bus] for bus in range(3)},
                             **{f'transfer_{bus}': factors[witness, bus] for bus in range(3)}))
    return dict(row=index, wanted=int(address(key)), bins=len(gaps), blocked=(gaps > 0).sum(),
                minimum=gaps.min(), witnesses=len(np.unique(selected)), impossible=bool((gaps > 0).all())), examples