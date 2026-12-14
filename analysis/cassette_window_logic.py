"""R61 nomination. Only the earlier archive and previously fixed clock and calibration tables."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_report import BASE as CONTINUOUS
from analysis.cassette_continuous_report import FAST, TIMING, rows
from analysis.cassette_field_carry import BASE
from analysis.cassette_four_slots import ROOT, TERM_DIRECTORY, ages, edges, run_entries
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import save_run
from simulations.cassette_adder import projected_range
from simulations.cassette_continuous import Carrier
from simulations.cassette_field_carry import METHOD
from simulations.cassette_timed_logic import SLOTS, TRIPLES


PROTOCOL = ROOT / 'docs/CASSETTE_WINDOW_LOGIC_PROTOCOL.md'
CARRIERS = CONTINUOUS / 'margins/carriers.csv'
EARLY = 'F2_20261029_215522'
LATER = 'F2_20261029_221306'
ENDS = np.arange(32, 101, 4)


def fixed_program():
    settings = rows(TIMING, window=FAST, path='plate')
    commands = rows(CARRIERS, window=FAST, path='plate', method=METHOD)
    if len(settings) != 3 or len(commands) != 24:
        raise ValueError('missing calibration or pulse table')
    delays = np.full((4, 3, 2), -1)
    widths = np.zeros_like(delays)
    for row in commands:
        index = tuple(int(row[name]) for name in ('turn', 'slot', 'bit'))
        delays[index], widths[index] = int(row['delay']), int(row['high'])
    if np.any(delays < 0) or np.any(widths <= 0):
        raise ValueError('incomplete sign table')
    clock = Carrier(int(commands[0]['ticks']), widths, delays, int(commands[0]['shift']), int(commands[0]['guard']), False)
    axis = np.exp(1j * np.deg2rad(float(settings[0]['axis_deg'])))
    phasors = clock.phasor * (axis * (-1j) ** np.arange(4))[:, None, None]
    starts, ends = ages(np.array([int(item['cycles']) for item in settings]), int(settings[0]['wait']))
    return 126e6 / clock.period, phasors, starts, ends


def taps_at(entry, frequency, starts, ends, offsets, edge):
    trace = edges(entry, FAST, frequency, int(starts.max() + offsets.max()), edge == 'up')
    differences = trace[:, starts + offsets[:, None]] - trace[:, ends + offsets[:, None]]
    return differences if edge == 'up' else -differences


def rank(minimum):
    plateaus = np.lib.stride_tricks.sliding_window_view(minimum, 3).min(axis=1)
    if len(minimum) != len(ENDS) or not np.isfinite(plateaus).all():
        raise ValueError('incomplete calibration interval')
    return int(ENDS[1:-1][plateaus.argmax()]), plateaus


def nominate(entry):
    if entry['run_id'] != EARLY:
        raise ValueError('nomination requires the earlier record')
    frequency, phasors, starts, ends = fixed_program()
    phi = 2 * np.pi * frequency * .25e-6
    records, by_edge = [], []
    for edge in ('up', 'down'):
        raw = taps_at(entry, frequency, starts, ends, ENDS, edge)
        if not np.isfinite(raw).all():
            raise ValueError('missing calibration endpoint')
        values = raw[:, :, None, :, None] * phasors
        low, high = projected_range(values, phi)
        scores = np.where(TRIPLES[:, 2], low[..., SLOTS, TRIPLES].sum(axis=-1), -high[..., SLOTS, TRIPLES].sum(axis=-1))
        by_edge.append(scores.min(axis=(0, 2, 3)))
        for index, delay in enumerate(ENDS):
            subset = scores[:, index]
            capture, turn, triple = np.unravel_index(subset.argmin(), subset.shape)
            records.append(dict(edge=edge, models=len(raw), cycles=delay, capture=capture, turn=turn,
                                triple=triple, signal_mv=subset.min()))
    minima = np.minimum(*by_edge)
    center, scores = rank(minima)
    ranking = [dict(center=delay, left_mv=minima[index], middle_mv=minima[index + 1], right_mv=minima[index + 2],
                    worst_mv=score, selected=delay == center) for index, (delay, score) in enumerate(zip(ENDS[1:-1], scores))]
    return center, records, ranking


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'nomination')
    output = parser.parse_args().output
    entry, = [item for item in run_entries(ROOT, TERM_DIRECTORY) if item['run_id'] == EARLY]
    center, records, ranking = nominate(entry)
    captures = {entry[name]: file_hash(ROOT / entry[name]) for name in ('raw_file', 'meta_file')}
    sources = [Path(__file__), PROTOCOL, TIMING, CARRIERS, ROOT / 'analysis/cassette_four_slots.py',
               ROOT / 'simulations/cassette_adder.py', ROOT / 'simulations/cassette_continuous.py',
               ROOT / 'simulations/cassette_timed_logic.py', ROOT / 'analysis/cassette_clock_bounds.py']
    save_run(output, {'edges.csv': records, 'ranking.csv': ranking}, sources, captures=captures,
             run=EARLY, center=center, limit_us=.25, band=FAST)
    for row in ranking:
        print(row['center'], round(row['middle_mv'], 3), round(row['worst_mv'], 3), 'selected' if row['selected'] else '')


if __name__ == '__main__':
    main()