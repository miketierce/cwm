"""R24. One-cycle-ahead predictions on saved October complex frequency sweeps."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_tracking_study import OUTPUT, PROTOCOL
from simulations.cassette_preflight import ROOT, native
from simulations.coupled_cassette import _offline_module


OVERNIGHT = ROOT / 'data/results/k_eff/overnight_20261026'
WINDOWS = ('F2:73500', 'F2:90500', 'F2:105000', 'F2:116500')
CALIBRATION = 5


def flank_estimate(frequencies, response, baseline_hz, width_hz):
    """Invert a local translation of the training log-amplitude curve at two fixed probes."""
    level = np.log(abs(response))
    calibration = np.median(level[:CALIBRATION], axis=0)
    low, high = [int(np.argmin(abs(frequencies - point))) for point in
                 (baseline_hz - width_hz / 2, baseline_hz + width_hz / 2)]
    if not frequencies[low] < baseline_hz < frequencies[high]:
        raise ValueError('cannot bracket reference resonance')
    gradient = np.gradient(calibration, frequencies)
    slope = gradient[low] - gradient[high]
    if not np.isfinite(slope) or abs(slope) < 1e-10:
        raise ValueError('no usable flank contrast')
    difference = level[:, high] - level[:, low]
    estimate = baseline_hz + (difference - (calibration[high] - calibration[low])) / slope
    return estimate, frequencies[low], frequencies[high], slope


def forecasts(fitted, flanks, other):
    """At index n, use at most n-1, including the cross-band predictor."""
    baseline = np.median(fitted[:CALIBRATION])
    other_baseline = np.median(other[:, :CALIBRATION], axis=1)
    common = np.median(other[:, CALIBRATION - 1:-1] / other_baseline[:, None], axis=0)
    return dict(frozen=np.full(len(common), baseline), last_fit=fitted[CALIBRATION - 1:-1],
                two_probes=flanks[CALIBRATION - 1:-1], common=baseline * common)


def load_sweeps():
    source = OVERNIGHT / 'zoom_fits.json'
    saved = json.loads(source.read_text())
    if not set(WINDOWS) <= set(saved['selection']['Q_usable']):
        raise ValueError('historical quality selections changed')
    fitter = _offline_module(OVERNIGHT / 'fit_zoom.py', 'tracking_archive_zoom')
    paths = [source, OVERNIGHT / 'fit_zoom.py', OVERNIGHT / 'log.jsonl', PROTOCOL, Path(__file__)]
    cycles = [json.loads(line) for line in paths[2].read_text().splitlines() if line.strip()]
    numbers = [row['cycle'] for row in cycles if row['event'] == 'cycle']
    if numbers != list(range(1, 46)):
        raise ValueError('expected 45 ordered overnight cycles')
    sweeps = []
    for number in numbers:
        path = OVERNIGHT / f'cycle_{number:03d}.npz'
        paths.append(path)
        with np.load(path, allow_pickle=False) as signals:
            sweeps.append(fitter.windows(signals))
    digest = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    return saved, sweeps, digest


def evaluate(saved, sweeps):
    data = {key: [saved['fits'][key][str(number)] for number in range(1, len(sweeps) + 1)] for key in WINDOWS}
    fits = {key: np.array([row['f0'] for row in values]) for key, values in data.items()}
    rows, settings = [], {}
    for key in WINDOWS:
        frequencies = sweeps[0][key][0]
        if not all(np.array_equal(record[key][0], frequencies) for record in sweeps):
            raise ValueError('fixed probe grid changed')
        transfer = np.stack([record[key][1] for record in sweeps])
        fitted = fits[key]
        reference = np.median(fitted[:CALIBRATION])
        linewidth = np.median([row['f0'] / row['Q'] for row in data[key][:CALIBRATION]])
        flank, low, high, slope = flank_estimate(frequencies, transfer, reference, linewidth)
        comparison = forecasts(fitted, flank, np.stack([fits[name] for name in WINDOWS if name != key]))
        baseline_bin = int(abs(frequencies - reference).argmin())
        settings[key] = dict(calibration_hz=reference, linewidth_hz=linewidth, probes_hz=[low, high],
                             slope_per_hz=slope, nearest_hz=frequencies[baseline_bin],
                             step_hz=np.median(np.diff(frequencies)), points=len(frequencies),
                             quality_range=np.ptp([row['Q'] for row in data[key]]) / data[key][0]['Q'],
                             peak_range=np.ptp([row['peak'] for row in data[key]]) / data[key][0]['peak'])
        for method, predictions in comparison.items():
            for index, prediction in enumerate(predictions, start=CALIBRATION):
                actual = fitted[index]
                ideal = int(abs(frequencies - actual).argmin())
                chosen = int(abs(frequencies - prediction).argmin())
                error = prediction - actual
                rows.append(dict(window=key, cycle=index + 1, method=method, reference_hz=actual,
                                 prediction_hz=prediction, error_hz=error, error_linewidth=error / linewidth,
                                 phase_error_deg_1750us=360 * .00175 * error, best_bin_hz=frequencies[ideal],
                                 predicted_bin_hz=frequencies[chosen], bin_change=chosen != baseline_bin,
                                 needed_change=ideal != baseline_bin, correct_bin=chosen == ideal,
                                 fixed_lag_hz=abs(frequencies[baseline_bin] - actual),
                                 tracked_lag_hz=abs(frequencies[chosen] - actual)))
    return settings, rows


def summarize(rows):
    for key in WINDOWS:
        for span, subset in [('held', range(6, 46)), ('steps', (11, 20)), ('quiet', range(21, 46))]:
            local = [row for row in rows if row['window'] == key and row['cycle'] in subset]
            for method in ('frozen', 'last_fit', 'two_probes', 'common'):
                group = [row for row in local if row['method'] == method]
                absolute = np.abs([row['error_hz'] for row in group])
                median, p95 = np.percentile(absolute, (50, 95))
                if method == 'frozen':
                    baseline, tail = median, p95
                reduction = 1 - median / baseline
                yield dict(window=key, span=span, method=method, cycles=len(group), median_hz=median,
                           p95_hz=p95, max_hz=max(absolute), median_reduction=reduction,
                           p95_linewidth=np.percentile(np.abs([row['error_linewidth'] for row in group]), 95),
                           p95_phase_deg=p95 * 360 * .00175, credit=bool(reduction >= .25 and p95 <= tail),
                           needed=sum(row['needed_change'] for row in group),
                           moved=sum(row['bin_change'] for row in group), correct=sum(row['correct_bin'] for row in group))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'tracking_zoom_20261213')
    output = parser.parse_args().output
    saved, sweeps, hashes = load_sweeps()
    settings, rows = evaluate(saved, sweeps)
    summary = list(summarize(rows))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'cycles.csv', rows)
    write_table(output / 'summary.csv', summary)
    (output / 'manifest.json').write_text(json.dumps(dict(hashes=hashes, windows=settings),
                                                    default=native, indent=2, allow_nan=False) + '\n')
    print('Window predictor | median p95 Hz | credit, needed bin changes, moved, correct /40')
    for item in summary:
        if item['span'] == 'held':
            print(item['window'], item['method'], round(item['median_hz'], 3), round(item['p95_hz'], 3),
                  item['credit'], item['needed'], item['moved'], item['correct'])


if __name__ == '__main__':
    main()