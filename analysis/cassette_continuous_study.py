"""R46-R47: restart, free-running pulses and bipolar sign selection."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from analysis.cassette_execution_study import MIXER, ROOT, sources
from analysis.cassette_four_slots import ages, banks, edges
from analysis.cassette_four_study import four_sources
from analysis.cassette_history_tail import estimate
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import save_run
from analysis.cassette_tail_archive import archive
from simulations.cassette_adder import Lane
from simulations.cassette_clock import fundamental
from simulations.cassette_continuous import BOUNDS, METHODS, bounds, carrier, fields
from simulations.coupled_cassette import TERM_DIRECTORY, run_entries


BASE = ROOT / 'data/results/coupled_cassette/continuous_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_CONTINUOUS_PROTOCOL.md'


@dataclass(frozen=True)
class Sample:
    edge: str
    capture: int
    tail: float
    supported: int
    lane: Lane
    maps: dict


def clocks_for(commands):
    return {name: carrier(commands, name.endswith('polarity'), name.startswith('center_'))
            for name in METHODS if name != 'restart'}


def startup(clock, widths, weights, pulses):
    steady = fundamental(clock.period, clock.width, clock.delay - 1)
    delta = np.zeros_like(steady)
    for key in np.ndindex(clock.delay.shape):
        delta[key] = fundamental(clock.period, clock.width[key], clock.delay[key], 1) - steady[key]
    average = steady + delta / widths[None, :, None]
    expected = pulses * weights[None, :, None] * (1j ** np.arange(4))[:, None, None]
    np.testing.assert_allclose(average, expected, atol=1e-11)
    return steady, delta


def reconstruct(trace, rising, starts, ends, frame, boundary, rate, lifetime):
    """A difference of lagged steps; predict only terms outside recorded support."""
    sign = 1 if rising else -1
    current = sign * (trace[starts] - trace[ends])
    if not np.isfinite(current).all():
        raise ValueError('unsupported current frame')
    old_rate = rate.real / lifetime + 1j * rate.imag
    decay = np.exp(old_rate * frame)
    prior = boundary * (np.exp(old_rate * ends) - np.exp(old_rate * starts))
    support = np.isfinite(trace[starts + frame]) & np.isfinite(trace[ends + frame])
    recorded = sign * (trace[starts + frame] - trace[ends + frame])
    prior = np.where(support, recorded, prior)
    raw = np.stack((current, prior))
    ages_at_start = np.stack((starts, starts + frame))
    first = sign * (trace[ages_at_start] - trace[ages_at_start - 1])
    slopes = np.array([rate, old_rate])[:, None]
    fitted = raw * np.expm1(-slopes) / np.expm1(-slopes * (starts - ends))
    return raw, np.where(np.isfinite(first), first, fitted), decay, int(support.sum())


def samples(bank, settings, template, later):
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda item: item['run_id'])
    frame = bank.timing['frame']
    frequency = bank.frequency
    rate = estimate(template)[0][0] * 1e6 / frequency
    widths = np.array([row['cycles'] for row in settings if row['window'] == bank.window and row['path'] == 'plate'])
    starts, ends = ages(widths, bank.timing['wait'])
    if starts[0] != frame or ends[-1] != 0:
        raise ValueError('inconsistent frame')
    methods, observations = {}, []
    for path in ('plate', 'filter'):
        commands = [row for row in bank.commands if row['path'] == path]
        clocks = clocks_for(commands)
        methods[path] = clocks
        rows = [row for row in settings if row['window'] == bank.window and row['path'] == path]
        weights = np.array([row['gain'] * np.exp(1j * np.deg2rad(row['phase_deg'])) for row in rows])
        pulses = next(table for table, label in zip(bank.drives, bank.labels) if label['path'] == path)
        steady, delta = startup(clocks['periodic'], widths, weights, pulses)
        enrolled = {(row['tail'], row['capture']): lane for row, lane in zip(bank.labels, bank.lanes)
                    if row['path'] == path}
        if path == 'filter':
            for (lifetime, index), lane in enrolled.items():
                slopes = np.array([rate, rate.real / lifetime + 1j * rate.imag])[:, None]
                raw = lane.taps[:2] / weights
                first = raw * np.expm1(-slopes) / np.expm1(-slopes * widths)
                observations.append(Sample(path, index, lifetime, 0, lane, fields(raw, first, steady, delta, clocks)))
            continue
        for edge in ('up', 'down'):
            rising = edge == 'up'
            traces = edges(entry, bank.window, frequency, frame, rising)
            if not rising:
                traces = np.pad(traces, ((0, 0), (0, frame)), constant_values=np.nan)
                np.testing.assert_allclose(traces[:, frame], later['down'][:, 2], atol=1e-8)
            if len(traces) != len(later[edge]):
                raise ValueError('different held capture count')
            for index, trace in enumerate(traces):
                boundary = later['down'][:, 2].mean() if rising else trace[frame]
                for lifetime in (1., 1.5):
                    raw, first, decay, support = reconstruct(trace, rising, starts, ends, frame, boundary, rate, lifetime)
                    lane = enrolled[lifetime, index if rising else 0]
                    if rising:
                        np.testing.assert_allclose(raw * weights, lane.taps[:2], atol=1e-9)
                    np.testing.assert_allclose(decay, lane.decay)
                    maps = fields(raw, first, steady, delta, clocks)
                    observations.append(Sample(edge, index, lifetime, support, lane, maps))
    return observations, methods


def load():
    paths, settings, hashes = banks()
    _, templates, capture_hashes, _, later = archive(MIXER)
    if hashes != capture_hashes:
        raise ValueError('different raw capture hashes')
    return [(bank, *samples(bank, settings, templates[bank.window], later[bank.window])) for bank in paths], hashes


def controls(method):
    yield 'nominal', 0., False
    yield 'offset', .02, False
    if method.endswith('polarity'):
        yield 'inversion', 0., True
        yield 'both', .02, True


def stress(bank, observations, methods):
    for sample in observations:
        path = 'filter' if sample.edge == 'filter' else 'plate'
        labels = dict(window=bank.window, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                      supported=sample.supported)
        for method, terms in sample.maps.items():
            clock = methods[path].get(method)
            for rotate in (False, True):
                for timing in BOUNDS:
                    for condition, offset, inverted in controls(method):
                        _, _, slack = bounds(sample.lane, terms, bank.frequency, bank.quiet, timing,
                                             rotate, offset, inverted)
                        turn, triple = np.unravel_index(slack.argmin(), slack.shape)
                        yield dict(**labels, method=method, rotating=rotate, phase_us=timing, condition=condition,
                                   slack_mv=slack[turn, triple], separated=bool(slack.min() > 0),
                                   turn=turn, triple=triple, guard_us=clock.guard_us if clock else None,
                                   gated=bool(clock and clock.guard_us > .25 and slack.min() > 0))


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in ('window', 'edge', 'method', 'rotating', 'phase_us', 'condition'))].append(row)
    for (window, edge, method, rotating, timing, condition), group in groups.items():
        weakest = min(group, key=lambda item: item['slack_mv'])
        yield dict(window=window, edge=edge, method=method, rotating=rotating, phase_us=timing, condition=condition,
                   cases=len(group), separated=sum(row['separated'] for row in group),
                   gated=sum(row['gated'] for row in group), worst_mv=weakest['slack_mv'],
                   capture=weakest['capture'], tail=weakest['tail'], turn=weakest['turn'], triple=weakest['triple'])


def run_sources():
    return sources() + four_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_clock_bounds.py',
                                       ROOT / 'simulations/cassette_continuous.py']


def save(folder, tables, hashes, extra=(), **metadata):
    save_run(folder, tables, run_sources() + list(extra), captures=hashes,
             schedule_sha256=file_hash(MIXER / 'tail/timing.csv'), **metadata)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'margins')
    output = parser.parse_args().output
    paths, hashes = load()
    cases, schedules = [], []
    for bank, observations, methods in paths:
        cases.extend(stress(bank, observations, methods))
        for path, clocks in methods.items():
            for method, clock in clocks.items():
                for turn, slot, bit in np.ndindex(clock.delay.shape):
                    schedules.append(dict(window=bank.window, path=path, method=method, turn=turn, slot=slot,
                                          bit=bit, ticks=clock.period, shift=clock.shift, guard=clock.guard,
                                          guard_us=clock.guard_us, high=clock.width[turn, slot, bit],
                                          delay=clock.delay[turn, slot, bit], invert=bool(clock.bipolar and bit == 0)))
    totals = list(summary(cases))
    save(output, {'cases.csv': cases, 'summary.csv': totals, 'carriers.csv': schedules}, hashes, bounds=BOUNDS)
    print('window edge method condition | separated and with edge guard, cases, worst mV at 0.25 us')
    for row in totals:
        if row['rotating'] and row['phase_us'] == .25 and row['method'] in ('restart', 'center_periodic', 'center_polarity'):
            print(*[row[key] for key in ('window', 'edge', 'method', 'condition', 'separated', 'gated', 'cases')],
                  round(row['worst_mv'], 3))


if __name__ == '__main__':
    main()