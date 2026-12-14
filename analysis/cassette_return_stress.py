"""R103. Quantify the fixed two-sign clock's sensitivity to response shape and evolution."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_stagger import (
    BASE as PRIOR, LIMIT, OFFSET, ROOT, SPACING, WINDOWS, archives, experiment, labels, responses, save, stream_sources,
)
from analysis.cassette_time_table import ledger
from simulations.cassette_return_stress import READ_PORT, ages, screen, witness


BASE = ROOT / 'data/results/coupled_cassette/return_stress_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_RETURN_STRESS_PROTOCOL.md'
REFERENCE = PRIOR / 'stagger/bounds.csv'
SEEDS = (20270014, 20270015, 20270016)
WINDOW_NAMES = tuple(WINDOWS)
DELAYS = [delay for delay, _ in WINDOWS.values()]
STRESSES = dict(frozen=(0., 0.), hz1=(1., 0.), hz5=(5., 0.), hz10=(10., 0.),
                quarter=(0., .0025), half=(0., .005), shape=(0., .01), joint=(5., .01))


def sources():
    return stream_sources() + [Path(__file__), PROTOCOL, REFERENCE, ROOT / 'analysis/cassette_stagger.py',
                               ROOT / 'docs/CASSETTE_STAGGER_PROTOCOL.md', ROOT / 'analysis/cassette_time_table.py',
                               ROOT / 'docs/CASSETTE_TIME_TABLE_PROTOCOL.md', ROOT / 'simulations/cassette_return_stress.py']


def setup():
    bank, samples, methods, hashes, rate, clocks, _ = experiment()
    timing = ledger(bank, methods, rate)
    if (SPACING, DELAYS, timing['early'], timing['late']) != (44, [124, 184], 207, 267) or not timing['shared_ok']:
        raise ValueError('changed two-sign clock or failed switching')
    models = {name: list(responses(bank, samples, methods, clocks, entry, DELAYS, SPACING))
              for name, entry in archives().items()}
    return bank, samples, methods, hashes, rate, models


def parameters(bank, rate, level):
    return (ages(bank.frequency, rate, DELAYS, SPACING), bank.frequency, 2 * np.pi * bank.frequency * LIMIT * 1e-6,
            3 * bank.quiet + OFFSET * level)


def validate(bank, samples, rate, models):
    reference = rows(REFERENCE)
    matched = 0
    for name, group in models.items():
        for sample, model in zip(samples, group):
            if name == 'earlier' and sample.edge == 'filter':
                continue
            bounds = screen(model, *parameters(bank, rate, sample.lane.cutoff), 0., 0.)
            for read, target in enumerate(WINDOW_NAMES):
                stored = reference[matched]
                for key, value in dict(archive=name, read=target, **labels(sample)).items():
                    if stored[key] != str(value):
                        raise ValueError(f'changed R101 sample: {key}')
                np.testing.assert_allclose([bounds.lower[read], bounds.rest[read], bounds.reachable[read]],
                                           [float(stored[key]) for key in ('minimum_mv', 'rest_mv', 'replay_mv')],
                                           atol=1e-8, rtol=0)
                matched += 1
    if matched != len(reference) or matched != 244:
        raise ValueError('incomplete baseline')
    return matched


def evaluate(model, params, level, identity, stresses=STRESSES):
    for name, (drift, fraction) in stresses.items():
        radius = level * fraction
        for linked in (False, True) if name in ('frozen', 'joint') else (False,):
            result = screen(model, *params, drift, radius, linked=linked)
            for read, window in enumerate(WINDOW_NAMES):
                example, prior, drive, delta = witness(model, *params, radius, result, read, linked)
                if example['replay_mv'] < result.lower[read] - 1e-8:
                    raise ValueError('decision below lower bound')
                yield dict(**identity, stress=name, limit_hz=drift, shape_mv=radius, linked=linked, window=window,
                           minimum_mv=result.lower[read], rest_mv=result.rest[read], grid_mv=result.grid_error[read],
                           passed=bool(result.lower[read] > 0), **example,
                           **{f'gain_{index}': abs(value) for index, value in enumerate((*prior, *drive))},
                           **{f'phase_{index}': np.angle(value) for index, value in enumerate((*prior, *drive))},
                           **{f'delta_{index}_re': value.real for index, value in enumerate(delta[read])},
                           **{f'delta_{index}_im': value.imag for index, value in enumerate(delta[read])})


def summary(cases):
    keys = ('archive', 'path', 'stress', 'linked', 'window')
    groups = defaultdict(list)
    for row in cases:
        groups[tuple(row[key] for key in keys)].append(row)
    for identity, group in groups.items():
        weakest = min(group, key=lambda row: row['minimum_mv'])
        yield dict(zip(keys, identity), models=len(group), passed=sum(row['passed'] for row in group),
                   wrong=sum(row['wrong'] for row in group), replay_mv=min(row['replay_mv'] for row in group),
                   grid_mv=max(row['grid_mv'] for row in group), rest_mv=min(row['rest_mv'] for row in group),
                   **{key: weakest[key] for key in ('minimum_mv', 'edge', 'capture', 'tail', 'code', 'previous')})


def limits(group, params, level):
    """Bracket loss of the family certificate, not the onset of a measurable error."""
    def worst(hz, radius):
        return min(screen(item, *params, hz, radius, step_hz=.25).lower.min() for item in group)

    for kind, upper, unit in (('shape', .1 * level, 'mV'), ('drift', 30., 'Hz')):
        def margin(limit):
            return worst(limit, 0.) if kind == 'drift' else worst(0., limit)

        lower = 0.
        if margin(upper) > 0:
            yield dict(kind=kind, unit=unit, guaranteed=upper, not_certified=None, positive_mv=margin(upper), negative_mv=None)
            continue
        for _ in range(14):
            center = (lower + upper) / 2
            if margin(center) > 0:
                lower = center
            else:
                upper = center
        yield dict(kind=kind, unit=unit, guaranteed=lower, not_certified=upper,
                   positive_mv=margin(lower), negative_mv=margin(upper))


def variation(samples, groups):
    """Unpaired distribution comparison: each edge capture once, not both assumed lifetimes."""
    for edge in ('up', 'down'):
        selected = [index for index, item in enumerate(samples) if item.edge == edge and item.tail == 1.]
        data = {name: np.stack([group[index].current[:, 1, 0, :, 1] for index in selected])
                for name, group in groups.items()}
        center = data['earlier'].mean(axis=0)
        for read, window in enumerate(WINDOW_NAMES):
            for port in range(2):
                values = data['later'][:, read, port]
                errors = abs(values - center[read, port])
                yield dict(edge=edge, window=window, pulse=port, age=DELAYS[read] + SPACING * (1 - port),
                           captures=len(values), mean_change_mv=abs(values.mean() - center[read, port]),
                           median_distance_mv=np.median(errors), maximum_distance_mv=errors.max(),
                           real_sd_mv=values.real.std(ddof=1), imag_sd_mv=values.imag.std(ddof=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'stress')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, models = setup()
    matched = validate(bank, samples, rate, models)
    cases, brackets = [], []
    for name, group in models.items():
        plate = []
        for index, (sample, model) in enumerate(zip(samples, group)):
            if sample.edge == 'filter':
                continue
            plate.append(model)
            identity = dict(archive=name, path='plate', index=index, **labels(sample))
            params = parameters(bank, rate, sample.lane.cutoff)
            cases.extend(evaluate(model, params, sample.lane.cutoff, identity))
        if len(plate) != 60:
            raise ValueError('changed plate bank')
        level = samples[0].lane.cutoff
        brackets.extend(dict(archive=name, **row) for row in limits(plate, parameters(bank, rate, level), level))
    totals = list(summary(cases))
    files = {'cases.csv': cases, 'summary.csv': totals, 'limits.csv': brackets, 'variation.csv': list(variation(samples, models))}
    save(output, files, hashes, sources(), stresses=STRESSES, baseline_rows=matched, clock_hz=bank.frequency,
         level_mv=level, quiet_mv=bank.quiet, drift_step_hz=.5, bracket_step_hz=.25)
    for row in totals:
        if row['window'] == 'older' or row['stress'] == 'joint':
            print(row['archive'], row['window'], row['stress'], 'linked' if row['linked'] else 'all',
                  row['passed'], '/', row['models'], 'wrong', row['wrong'], 'bound/replay',
                  round(row['minimum_mv'], 4), round(row['replay_mv'], 4))
    for row in brackets:
        print(row)


if __name__ == '__main__':
    main()