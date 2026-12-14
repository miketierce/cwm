"""R64. Move the two four-cycle read windows without moving the launches."""

import numpy as np

from analysis.cassette_difference import BITS, METHOD, ROOT, SHORT, original
from analysis.cassette_four_slots import TERM_DIRECTORY, ages, fit, four_cycles, run_entries
from simulations.cassette_timed_logic import Timing


SHIFTS = (-1, 0, 1)
DELAY = BITS * SHORT


def step_windows(samples, times, frequency, edge_s, rising, cycles, offsets):
    """Use the R62 zero-age anchor plus the observed change across a straddling window."""
    def project(end):
        return four_cycles(samples, times, frequency, end)

    steady = 0j if rising else project(edge_s - np.ceil(frequency * .00005) / frequency)
    before = project(edge_s)
    result = np.empty((len(offsets), *cycles.shape), complex)
    for index, offset in enumerate(offsets):
        for point in np.ndindex(cycles.shape):
            age = cycles[point]
            if age:
                value = project(edge_s + age / frequency + offset)
            else:
                value = steady + (project(edge_s + offset) - before if offset > 0 else 0j)
            result[(index, *point)] = value
    return result


def archived(entry, bank, cycles, offsets):
    frequency = bank.frequency
    rate = entry['settings']['sample_rate_hz']
    records = {}
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        valid = (meta['target'] == bank.window) & (meta['status'] == 'ok') & (meta['ovf'] == 0)
        valid &= (meta['clipA'] == 0) & (meta['clipB'] == 0)

        def voltage(channel):
            counts = raw['ring_' + channel]
            scale = 256 if counts.dtype == np.int8 else 1
            return counts.astype(float) * scale * float(raw['mv_per_count_' + channel])

        received, drive = voltage('A'), voltage('B')
        times = np.arange(received.shape[1]) / rate
        for edge in ('up', 'down'):
            rising = edge == 'up'
            keep = valid & (meta['kind'] == edge)
            if not rising:
                keep &= meta['cond'] == 'grounded'
            if not np.allclose(meta['f_act'][keep], frequency, rtol=0, atol=.001):
                raise ValueError('different carrier')
            for capture, index in enumerate(np.flatnonzero(keep)):
                start = meta['edge_s'][index]
                steady = times >= start + .00035 if rising else times < start - .00005
                reference = fit(drive[index, steady], times[steady], frequency)
                if abs(reference) < 1:
                    raise ValueError('missing phase reference')
                points = np.searchsorted(times, start + offsets[-1]) - np.searchsorted(times, start)
                if points != 1:
                    raise ValueError('expected one sample after the edge')
                measured = step_windows(received[index], times, frequency, start, rising, cycles, offsets)
                response = measured[:, :, 0] - measured[:, :, 1]
                records[edge, capture] = (1 if rising else -1) * response * np.exp(-1j * np.angle(reference))
    return records


def pair(clock, early, late):
    def windows(terms):
        return np.stack((terms[SHIFTS.index(early), 0], terms[SHIFTS.index(late), 1]))

    return Timing(windows(clock.current), windows(clock.first), windows(clock.fitted), clock.ratio)


def load():
    bank, samples, methods, hashes, groups = original()
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    rate = entry['settings']['sample_rate_hz']
    offsets = np.array(SHIFTS) / rate
    frame = bank.timing['frame']
    widths = np.array([next(row['cycles'] for row in bank.commands if row['path'] == 'plate' and row['slot'] == slot)
                       for slot in range(3)])
    boundaries = np.stack(ages(widths, bank.timing['wait']))
    cycles = boundaries + np.array([0, DELAY])[:, None, None]
    records = archived(entry, bank, cycles, offsets)
    nominal = next(sample.lane.decay for sample in samples if sample.tail == 1.)
    shifted = np.maximum(0., cycles + (offsets * bank.frequency)[:, None, None, None])
    pole = nominal ** (shifted / frame)
    response = pole[:, :, 1] - pole[:, :, 0]
    response /= response[SHIFTS.index(0), 0].copy()
    clocks = []
    for sample, (fixed, _) in zip(samples, groups[1, DELAY]):
        if sample.edge == 'filter':
            current = response[:, :, None, :, None] * fixed.current[0]
        else:
            phase = (sample.lane.axis * (-1j) ** np.arange(4))[:, None, None]
            command = methods['plate'][METHOD].phasor * phase
            current = records[sample.edge, sample.capture][:, :, None, :, None] * command
        older = sample.lane.decay ** (offsets * bank.frequency / frame)
        fitted = older[:, None, None, None, None] * fixed.fitted[[0, -1]]
        clock = Timing(current, fitted, fitted, fixed.ratio)
        center = pair(clock, 0, 0)
        for name in ('current', 'first', 'fitted'):
            actual, expected = getattr(center, name), getattr(fixed, name)[[0, -1]]
            np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-8)
        if not np.isfinite(current).all():
            raise ValueError('missing aperture projection')
        clocks.append(clock)
    if len(clocks) != len(samples) or set(records) != {(item.edge, item.capture) for item in samples if item.edge != 'filter'}:
        raise ValueError('changed response bank')
    return bank, samples, methods, hashes, rate, clocks