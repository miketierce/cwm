"""Post-hoc R24: predicting the measured complex response at a fixed carrier bin."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_tracking_study import OUTPUT
from analysis.cassette_tracking_zoom import CALIBRATION, WINDOWS, evaluate, load_sweeps


def predict_center(frequencies, response, reference, probes, predicted_shift):
    """Translate the calibration curve, then estimate remaining complex gain from two flanks."""
    center = np.argmin(abs(frequencies - reference))
    flanks = [np.argmin(abs(frequencies - point)) for point in probes]
    initial = response[:CALIBRATION].mean(axis=0)
    derivative = np.gradient(initial, frequencies)
    drifted = initial - predicted_shift[:, None] * derivative
    measured = response[CALIBRATION - 1:-1, flanks]
    expected = drifted[:, flanks]
    gain = np.sum(measured * expected.conj(), axis=1) / np.sum(abs(expected) ** 2, axis=1)
    return dict(frozen=np.full(len(measured), initial[center]), previous_bin=response[CALIBRATION - 1:-1, center],
                translation=drifted[:, center], bridge=drifted[:, center] * gain)


def replay():
    saved, sweeps, _ = load_sweeps()
    settings, decisions = evaluate(saved, sweeps)
    rows = []
    for key in WINDOWS:
        frequencies = sweeps[0][key][0]
        response = np.stack([cycle[key][1] for cycle in sweeps])
        calibration = settings[key]['calibration_hz']
        center = np.argmin(abs(frequencies - calibration))
        predicted_shift = np.array([row['prediction_hz'] - calibration for row in decisions
                                    if row['window'] == key and row['method'] == 'two_probes'])
        estimates = predict_center(frequencies, response, calibration, settings[key]['probes_hz'], predicted_shift)
        for method, prediction in estimates.items():
            for cycle, value in enumerate(prediction, start=CALIBRATION + 1):
                actual = response[cycle - 1, center]
                rows.append(dict(window=key, cycle=cycle, method=method, measured_mv_per_mv=abs(actual),
                                 predicted_mv_per_mv=abs(value), residual_gain=abs(actual / value) - 1,
                                 residual_phase_deg=np.angle(actual / value, deg=True),
                                 residual_complex=abs(actual / value - 1)))
    return rows


def summarize(rows):
    for key in WINDOWS:
        for name in ('frozen', 'previous_bin', 'translation', 'bridge'):
            subset = [row for row in rows if row['window'] == key and row['method'] == name]
            def errors(metric):
                return np.abs([row[metric] for row in subset])

            yield dict(window=key, method=name, median_complex_pct=100 * np.median(errors('residual_complex')),
                       p95_complex_pct=100 * np.percentile(errors('residual_complex'), 95),
                       p95_gain_pct=100 * np.percentile(errors('residual_gain'), 95),
                       p95_phase_deg=np.percentile(errors('residual_phase_deg'), 95),
                       over_3pct=int(np.sum(errors('residual_gain') > .03)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_zoom_20261213')
    output = parser.parse_args().output
    rows = replay()
    report = list(summarize(rows))
    if (output / 'phase.csv').exists() or (output / 'phase_summary.csv').exists():
        raise FileExistsError('use a new zoom output directory')
    output.mkdir(parents=True, exist_ok=True)
    write_table(output / 'phase.csv', rows)
    write_table(output / 'phase_summary.csv', report)
    print('window method | median, p95 complex %, p95 gain %, p95 deg, cycles >3% gain')
    for item in report:
        print(item['window'], item['method'], *(round(item[key], 3) for key in
              ('median_complex_pct', 'p95_complex_pct', 'p95_gain_pct', 'p95_phase_deg', 'over_3pct')))


if __name__ == '__main__':
    main()