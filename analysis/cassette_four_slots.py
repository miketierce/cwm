"""R42. Select a three-pulse clock on early releases and reconstruct a later response bank."""

from __future__ import annotations

import numpy as np

from analysis.cassette_execution_study import Bank, MIXER, ROOT, WINDOWS
from analysis.cassette_history_tail import estimate
from analysis.cassette_tail_archive import archive, fit, four_cycles
from simulations.cassette_adder import Lane
from simulations.cassette_clock import pulse_program
from simulations.cassette_gate import HISTORY
from simulations.coupled_cassette import TERM_DIRECTORY, run_entries


def edges(entry, window, frequency, frame, rising):
    """Cycle-indexed phasors. Offset zero means the sustained reading or zero before turn-on."""
    rate = entry['settings']['sample_rate_hz']
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        keep = (meta['target'] == window) & (meta['kind'] == ('up' if rising else 'down'))
        keep &= (meta['status'] == 'ok') & (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
        if not rising:
            keep &= meta['cond'] == 'grounded'
        if not keep.any() or not np.allclose(meta['f_act'][keep], frequency, rtol=0, atol=.001):
            raise ValueError('changed archive selection')

        def voltage(channel):
            counts = raw['ring_' + channel][keep]
            scale = 256 if counts.dtype == np.int8 else 1
            return counts.astype(float) * scale * float(raw['mv_per_count_' + channel])

        received, drive = voltage('A'), voltage('B')
        starts = meta['edge_s'][keep]
    times = np.arange(received.shape[1]) / rate
    length = (2 if rising else 1) * frame + 1
    readings = np.full((len(starts), length), np.nan, complex)
    for index, start in enumerate(starts):
        steady = times >= start + .00035 if rising else times < start - .00005
        reference = fit(drive[index, steady], times[steady], frequency)
        if abs(reference) < 1:
            raise ValueError('missing reference')
        phase = np.exp(-1j * np.angle(reference))
        if rising:
            readings[index, 0] = 0.
        else:
            end = start - np.ceil(frequency * .00005) / frequency
            readings[index, 0] = phase * four_cycles(received[index], times, frequency, end)
        for cycle in range(4, length):
            end = start + cycle / frequency
            if end > times[-1]:
                break
            readings[index, cycle] = phase * four_cycles(received[index], times, frequency, end)
    return readings


def ages(widths, wait):
    gaps = np.arange(len(widths) - 1, -1, -1).reshape((-1,) + (1,) * (widths.ndim - 1))
    start = np.cumsum(widths[::-1], axis=0)[::-1] + wait * gaps
    return start, start - widths


def nominate(training, frequency, frame, wait):
    minimum = int(np.ceil(.0003 * frequency))
    room = frame - 2 * wait
    options = np.array([(first, second, room - first - second)
                        for first in range(minimum, room - 2 * minimum + 1)
                        for second in range(minimum, room - first - minimum + 1)])
    starts, ends = ages(options.T, wait)
    coefficients = training[ends] - training[starts]
    if not np.isfinite(coefficients).all():
        raise ValueError('insufficient calibration support')
    weakest = abs(coefficients).min(axis=0)
    choice = int(weakest.argmax())
    return options[choice], coefficients[:, choice], len(options)


def align(train):
    cutoff = min(abs(train))
    if not np.isfinite(cutoff) or cutoff <= 0:
        raise ValueError('unobservable operand')
    axis = np.exp(-1j * np.angle(train[0]))
    return cutoff / (train * axis), axis, cutoff


def commands(frequency, widths, weights):
    """Apply the existing independent slot quantizer to three pulse widths."""
    pulses, records = [], []
    for slot, (cycles, weight) in enumerate(zip(widths, weights)):
        timing = dict(frame=2 * cycles, wait=0, probe=cycles)
        table, rows = pulse_program(frequency, timing, np.repeat(weight, 2))
        pulses.append(table['startup'][:, 0])
        records.extend(dict(row, slot=slot) for row in rows if row['slot'] == 0)
    return np.stack(pulses, axis=1), records


def make_bank(window, clock, template, early, late, entries):
    frame, wait = clock['frame'], clock['wait']
    frequency = template['frequency']
    down = edges(entries[0], window, frequency, frame, False)
    up = edges(entries[1], window, frequency, frame, True)
    if len(up) != 20 or len(down) != len(early['down']):
        raise ValueError('capture count changed')
    original = clock['probe'] + wait
    np.testing.assert_allclose(down[:, original] - down[:, frame], early['down'][:, 0], atol=1e-8)
    np.testing.assert_allclose(up[:, frame] - up[:, original], late['up'][:, 0], atol=1e-8)
    widths, train, choices = nominate(down.mean(axis=0), frequency, frame, wait)
    starts, ends = ages(widths, wait)
    pole = estimate(template)[0][0] * 1e6 / frequency
    filter_train = np.exp(pole * ends) - np.exp(pole * starts)
    filter_scale = min(abs(train)) / min(abs(filter_train))
    tail = late['down'][:, 2].mean()
    settings, commands_log, lanes, drives, labels = [], [], [], [], []
    for path in ('plate', 'filter'):
        coefficients = train if path == 'plate' else filter_train * filter_scale
        weights, axis, cutoff = align(coefficients)
        table, rows = commands(frequency, widths, weights)
        commands_log.extend(dict(window=window, path=path, **row) for row in rows)
        for index, width in enumerate(widths):
            settings.append(dict(window=window, path=path, slot=index, options=choices, frame=frame, wait=wait,
                                 cycles=width, raw_mv=abs(coefficients[index]), phase_deg=np.angle(weights[index], deg=True),
                                 gain=abs(weights[index]), cutoff_mv=cutoff, axis_deg=np.angle(axis, deg=True),
                                 deadline_us=starts[0] * 1e6 / frequency - widths[2] * 1e6 / frequency))
        for lifetime in (1., 1.5):
            rate = pole.real / lifetime + 1j * pole.imag
            decay = np.exp(rate * frame)
            previous = (np.exp(rate * ends) - np.exp(rate * starts))
            previous *= tail if path == 'plate' else filter_scale * np.exp(pole * frame)
            for capture in range(len(up) if path == 'plate' else 1):
                current = up[capture, starts] - up[capture, ends] if path == 'plate' else coefficients
                if not np.isfinite(current).all():
                    raise ValueError('incomplete current pulse')
                prior = up[capture, starts + frame] - up[capture, ends + frame] if path == 'plate' else np.full(3, np.nan)
                support = np.isfinite(prior)
                first_echo = np.where(support, prior, previous)
                taps = weights * np.vstack((current, first_echo * decay ** np.arange(HISTORY)[:, None]))
                lanes.append(Lane(taps, decay, axis, cutoff, True))
                labels.append(dict(path=path, capture=capture, tail=lifetime, measured_echoes=int(support.sum())))
                drives.append(table)
    timing = dict(clock, probe=int(widths[2]))
    if (frame - timing['probe']) * 1e6 / frequency < 200:
        raise ValueError('carry unavailable at third slot')
    return Bank(window, frequency, timing, late['quiet'], labels, lanes, drives, commands_log), settings


def banks():
    clocks, templates, hashes, early, late = archive(MIXER)
    entries = sorted(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    result, settings = [], []
    for key in WINDOWS:
        bank, rows = make_bank(key, clocks[key], templates[key], early[key], late[key], entries)
        result.append(bank)
        settings.extend(rows)
    return result, settings, hashes