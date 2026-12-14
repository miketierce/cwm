"""R44. Post-hoc challenge to the averaging of the extended PIO first high.

Freeze R42. Weight the first-cycle fundamental by the one-cycle turn-on
difference where available, and the rest by the subsequent periodic train.
Compare with whole-slot averaging and the fitted-pole first fraction. Bound
every sign and prior frame for +/-10% gain, 0, 0.1, 0.25 and 0.5 us *bounded*
timing, and 3 quiet RMS of projected error. No threshold or phase refitting.
This is not an out-of-band harmonic or a measured duty-change model.
"""

from __future__ import annotations

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_execution_study import BASE, ROOT, record
from analysis.cassette_four_slots import ages, banks, edges
from analysis.cassette_four_study import four_sources
from analysis.cassette_history_tail import estimate
from analysis.cassette_mixer_study import OUTPUT
from analysis.cassette_tail_archive import archive
from simulations.cassette_adder import projected_range
from simulations.cassette_clock import fundamental
from simulations.cassette_gate import HISTORY
from simulations.coupled_cassette import TERM_DIRECTORY, run_entries


TRIPLES = np.array(list(product((0, 1), repeat=3)))
METHODS = ('average', 'pole', 'localized')
BOUNDS = (0., .1, .25, .5)


def cycle_phasors(commands):
    steady, delta, average = np.empty((3, 4, 3, 2), complex)
    for row in commands:
        if row['path'] != 'plate':
            continue
        index = row['turn'], row['slot'], row['bit']
        ticks, high, delay = (row[name] for name in ('period', 'high', 'delay'))
        steady[index] = fundamental(ticks, high, delay - 1)
        delta[index] = fundamental(ticks, high, delay, 1) - steady[index]
        average[index] = fundamental(ticks, high, delay, row['cycles'])
        np.testing.assert_allclose(average[index], steady[index] + delta[index] / row['cycles'], atol=1e-12)
    return steady, delta, average


def contributions(bank, settings, template):
    rows = [row for row in settings if row['window'] == bank.window and row['path'] == 'plate']
    widths = np.array([row['cycles'] for row in rows])
    weights = np.array([row['gain'] * np.exp(1j * np.deg2rad(row['phase_deg'])) for row in rows])
    starts, ends = ages(widths, bank.timing['wait'])
    frame = bank.timing['frame']
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda run: run['run_id'])
    up = edges(entry, bank.window, bank.frequency, frame, True)
    rate = estimate(template)[0][0] * 1e6 / bank.frequency
    steady, delta, average = cycle_phasors(bank.commands)
    for index, label in enumerate(bank.labels):
        if label['path'] != 'plate':
            continue
        lane = bank.lanes[index]
        raw = lane.taps[:2] / weights
        trace = up[label['capture']]
        np.testing.assert_allclose(raw[0], trace[starts] - trace[ends], atol=1e-9)
        old_rate = rate.real / label['tail'] + 1j * rate.imag
        decay = np.array([rate, old_rate])[:, None]
        fitted = raw * np.expm1(-decay) / np.expm1(-decay * widths)
        offsets = np.stack((starts, starts + frame))
        first = trace[offsets] - trace[offsets - 1]
        localized = np.where(np.isfinite(first), first, fitted)
        steady_terms = steady * raw[:, None, :, None]
        terms = {'average': average * raw[:, None, :, None],
                 'pole': steady_terms + delta * fitted[:, None, :, None],
                 'localized': steady_terms + delta * localized[:, None, :, None]}
        np.testing.assert_allclose(terms['average'], lane.taps[:2, None, :, None] * bank.drives[index]
                                   * (1j ** np.arange(4))[None, :, None, None], atol=1e-9)
        yield index, terms


def worst(lane, terms, frequency, quiet, bound, rotating):
    """Minimum distance to a wrong sum or carry, including adversarial prior signs."""
    offsets = np.arange(1, HISTORY + 1)
    radians = 2 * np.pi * frequency * bound * 1e-6
    guard = 3 * quiet
    maximum = np.max(abs(terms[1]), axis=(0, 2)).sum()
    guard += 1.1 * maximum * abs(lane.decay) ** HISTORY / (1 - abs(lane.decay))
    counts = TRIPLES.sum(axis=1)
    lower = np.array([-np.inf, -2, 0, 2])[counts] * lane.cutoff
    upper = np.array([-2, 0, 2, np.inf])[counts] * lane.cutoff
    trials = []
    for turn in range(4 if rotating else 1):
        axis = lane.axis * (-1j) ** turn
        current = axis * terms[0, turn, np.arange(3), TRIPLES]
        low, high = projected_range(current, radians)
        old_turns = (turn - offsets) % 4 if rotating else np.zeros_like(offsets)
        old = terms[1, old_turns] * (axis * lane.decay ** (offsets - 1))[:, None, None]
        old_low, old_high = projected_range(old, radians)
        minimum = old_low.min(axis=-1).sum()
        maximum = old_high.max(axis=-1).sum()
        distances = np.minimum(low.sum(axis=1) + minimum - lower, upper - high.sum(axis=1) - maximum) - guard
        critical = int(distances.argmin())
        trials.append(dict(turn=turn, triple=critical, history_mv=max(abs(minimum), abs(maximum)),
                           slack_mv=distances[critical], separated=bool(distances[critical] > 0)))
    return min(trials, key=lambda row: row['slack_mv'])


def sweep(paths, settings, templates):
    for bank in paths:
        for index, terms in contributions(bank, settings, templates[bank.window]):
            for method, bound, rotating in product(METHODS, BOUNDS, (False, True)):
                result = worst(bank.lanes[index], terms[method], bank.frequency, bank.quiet, bound, rotating)
                yield dict(window=bank.window, **bank.labels[index], method=method, bound_us=bound,
                           rotating=rotating, **result)


def summarize(rows):
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[key] for key in ('window', 'method', 'bound_us', 'rotating')), []).append(row)
    for (window, method, bound, rotating), group in groups.items():
        weakest = min(group, key=lambda row: row['slack_mv'])
        yield dict(window=window, method=method, bound_us=bound, rotating=rotating, cases=len(group),
                   sufficient=sum(row['separated'] for row in group), minimum=weakest['slack_mv'],
                   median=np.median([row['slack_mv'] for row in group]), worst_capture=weakest['capture'],
                   tail=weakest['tail'], turn=weakest['turn'], triple=weakest['triple'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'bounds')
    output = parser.parse_args().output
    paths, settings, hashes = banks()
    _, templates, _, _, _ = archive(OUTPUT)
    rows = list(sweep(paths, settings, templates))
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary}, hashes, extra=four_sources() + [Path(__file__)],
           protocol=__doc__, bounds=BOUNDS)
    for row in summary:
        if row['rotating'] or row['method'] == 'localized':
            print(row['window'], row['method'], row['rotating'], row['bound_us'], row['sufficient'], '/', row['cases'],
                  round(row['minimum'], 3), round(row['median'], 3))


if __name__ == '__main__':
    main()