"""Post-hoc sensitivity to omitted late history, not new measured pulse sequences."""

from __future__ import annotations

import argparse
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_archive import WIDTH_US, load_archive
from analysis.cassette_history_study import OUTPUT, gates, write_table
from simulations.cassette_history import (
    LAGS, PERIODS, REPEATS, SEED, age_grid, coefficients, schedules, study_case,
)
from simulations.cassette_preflight import ROOT, native


GUARDS = (0, 1000, 2500, 5000)
TAIL_SCALES = (1., 1.5)


def estimate(template):
    """Fit two effective poles, one per inferred drive, only through 1.5 ms of training."""
    times = template['times']
    training = template['train']
    first = times <= 1500
    logs = np.log(abs(training[first])) + 1j * np.unwrap(np.angle(training[first]), axis=0)
    slope, intercept = np.polyfit(times[first], logs, 1)
    if np.any(slope.real >= 0):
        raise ValueError('nondecaying fitted tail')
    model = np.exp(np.outer(times[~first], slope) + intercept)
    late = template['test'][~first]
    error = np.linalg.norm(model - late, axis=0) / np.linalg.norm(late, axis=0)
    return slope, dict(tau_ms=(-.001 / slope.real).tolist(), offset_hz=(slope.imag * 1e6 / (2 * np.pi)).tolist(),
                       held_relative_complex_error=error.tolist())


def extended(template, period, lag, poles, guard, scale):
    """Append a continuous exponential at the last supported sample; never change current taps."""
    interval, grid, _, response = coefficients(template, period, lag)
    duration = interval + guard
    indices = np.arange(17)[:, None]
    ages = grid[0] + indices * duration
    times = template['times']
    tail = poles.real / scale + 1j * poles.imag
    for key in response:
        def release(age):
            valid = np.minimum(age, times[-1])
            measured = template[key][np.searchsorted(times, valid)]
            return measured * np.exp((age - valid)[..., None] * tail)

        taps = release(ages) - release(ages + WIDTH_US)
        np.testing.assert_allclose(taps[0], response[key][0], atol=1e-11)
        response[key] = taps
    return duration, response


def sweep(templates):
    diagnostics = {}
    rows = []
    for target, template in templates.items():
        poles, diagnostics[target] = estimate(template)
        for period, lag in product(PERIODS, LAGS):
            if age_grid(template, period, lag) is None:
                continue
            frame, _, _, truncated = coefficients(template, period, lag)
            weights = schedules(truncated['train'][0])
            for guard, scale in product(GUARDS, TAIL_SCALES):
                duration, response = extended(template, period, lag, poles, guard, scale)
                for mode in ('coded', 'blank'):
                    for scenario in ('variable', 'tx_error'):
                        scores = [study_case(response['train'], response['test'], weights[mode], template['frequency'],
                                              template['noise'], SEED + 100000 + 100 * lag + repeat, scenario)
                                  for repeat in range(REPEATS)]
                        rows.append(dict(target=target, period_us=period, lag=lag, base_us=frame,
                                         guard_us=guard, total_us=duration, tail_scale=scale,
                                         scenario=scenario, probe=mode, past_rms_mv=scores[0]['past_rms_mv'],
                                         **gates(scores)))
    return diagnostics, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'history_challenge_20261213')
    output = parser.parse_args().output
    templates, _, _ = load_archive(ROOT)
    diagnostics, rows = sweep(templates)
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'tails.csv', rows)
    (output / 'fit.json').write_text(json.dumps(diagnostics, indent=2, allow_nan=False, default=native) + '\n')
    print(diagnostics)
    for period, lag in product(PERIODS, LAGS):
        subset = [row for row in rows if row['period_us'] == period and row['lag'] == lag]
        if subset:
            print(period, lag, [(guard, *[round(min(row['worst_ba'] for row in subset
                                                     if row['probe'] == mode and row['guard_us'] == guard), 4)
                                         for mode in ('coded', 'blank')]) for guard in GUARDS])


if __name__ == '__main__':
    main()