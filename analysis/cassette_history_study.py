"""R15-R18 study runner. Data-derived pulse templates, synthetic input sequences."""

import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from analysis.cassette_history_archive import READ_US, WIDTH_US, load_archive
from simulations.cassette_history import (
    LAGS, PERIODS, PLAIN, REPEATS, SAMPLES, SCENARIOS, SEED, age_grid, coefficients,
    project, schedules, spectrum, study_case,
)
from simulations.cassette_preflight import ROOT, native
from simulations.coupled_cassette import NULL_DIRECTORY, RING_DIRECTORY


OUTPUT = ROOT / 'data/results/coupled_cassette/history_20261213'
PROTOCOL = ROOT / 'docs/CASSETTE_HISTORY_PROTOCOL.md'


def write_table(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def electrical(grid, measured, lifetime_us):
    """Synthetic common-mode artifact only; October's driven dummy was not a ringdown."""
    scale = np.exp(-grid / lifetime_us) * (1 - np.exp(-WIDTH_US / lifetime_us))
    return (scale * measured)[..., None] * np.array([10 * np.exp(.07j), 11.])


def null_depth(training, testing, weights):
    train = project(training, weights)[0]
    test = project(testing, weights)[0]
    rows = []
    for index, vector in enumerate(weights):
        gain = np.linalg.norm(vector)
        reference = np.linalg.norm(testing[0, index]) * gain
        rejection = None if not reference else -20 * np.log10(max(abs(test[index]) / reference, 1e-15))
        rows.append(dict(age=index, real1=vector[0].real, imag1=vector[0].imag,
                         real2=vector[1].real, imag2=vector[1].imag, norm=gain,
                         train_mv=abs(train[index]), held_mv=abs(test[index]), suppression_db=rejection))
    return rows


def gates(scores):
    controls = all(abs(row[key] - .5) <= .05 for key in ('missing', 'incoherent') for row in scores)
    order = None if scores[0]['order_ba'] is None else min(row['order_ba'] for row in scores)
    weakest = min(row['accuracy'] for row in scores)
    return dict(worst_ba=weakest, worst_order=order, worst_word=min(row['word'] for row in scores),
                worst_stored=min(row['stored_isolated'] for row in scores),
                max_match_error=max(row['matched_error'] for row in scores),
                controls=controls, passed=controls and weakest >= .95,
                order_pass=None if order is None else order >= .95)


def sweep(templates):
    rows, details, trials, pickup, skipped = [], [], [], [], []
    for target, template in templates.items():
        for period, lag in product(PERIODS, LAGS):
            key = dict(target=target, period_us=period, lag=lag, symbols=lag + 1)
            if age_grid(template, period, lag) is None:
                skipped.append(dict(**key, required_us=READ_US + lag * period + WIDTH_US))
                continue
            frame, grid, valid, paths = coefficients(template, period, lag)
            training, testing = paths['train'], paths['test']
            launches = schedules(training[0])
            labels = dict(**key, frame_us=frame, prior_supported=int(valid[1:].sum()))
            for name, weights in launches.items():
                params = dict(**labels, probe=name)
                details.extend(dict(**params, **record) for record in null_depth(training, testing, weights))
                for scenario in SCENARIOS:
                    comparisons = []
                    for repeat in range(REPEATS):
                        seed = SEED + 100 * lag + repeat
                        outcome = study_case(training, testing, weights, template['frequency'],
                                             template['noise'], seed, scenario)
                        comparisons.append(outcome)
                        trials.append(dict(**params, scenario=scenario, seed=seed, **outcome))
                    taps = project(testing, weights, error=scenario == 'tx_error')
                    rows.append(dict(**params, scenario=scenario, command_sq=np.sum(abs(weights) ** 2),
                                     **spectrum(taps[0]), **gates(comparisons)))
                if name not in ('coded', 'blank'):
                    continue
                for lifetime in (50., 500., 1500.):
                    artifact = electrical(grid, valid, lifetime)
                    for mode, train, test in [('pickup_only', training, artifact),
                                              ('pickup_refit', artifact, artifact),
                                              ('added_to_signal', training, testing + artifact)]:
                        scores = [study_case(train, test, weights, template['frequency'], template['noise'],
                                             SEED + 100 * lag + repeat, 'variable') for repeat in range(REPEATS)]
                        pickup.append(dict(**params, mode=mode, lifetime_us=lifetime, **gates(scores)))
    return dict(scores=rows, launches=details, trials=trials, electrical=pickup), skipped


def summarize(tables):
    summary = []
    rows = tables['scores']
    groups = {}
    for row in rows:
        key = row['target'], row['period_us'], row['lag'], row['scenario']
        groups.setdefault(key, {})[row['probe']] = row
    for (target, period, lag, scenario), cases in groups.items():
        coded, blank = cases['coded'], cases['blank']
        best = max(cases[name]['worst_ba'] for name in PLAIN)
        fixed = cases.get('common_null', {}).get('worst_ba')
        record = dict(target=target, period_us=period, lag=lag, scenario=scenario,
                      prior_supported=coded['prior_supported'], plain=best, common=fixed,
                      coded=coded['worst_ba'], blank=blank['worst_ba'], stored=coded['worst_stored'],
                      order=coded['worst_order'], word=coded['worst_word'], passed=coded['passed'],
                      shaping_gain=coded['passed'] and coded['worst_ba'] - best >= .05,
                      accuracy_advantage=coded['passed'] and coded['worst_ba'] - max(
                          blank['worst_ba'], coded['worst_stored']) >= .05)
        summary.append(record)
    return summary


def run(output):
    templates, audit, entry = load_archive(ROOT)
    if not templates:
        raise ValueError('no supported chronological split')
    files = [PROTOCOL, Path(__file__), Path(__file__).with_name('cassette_history_archive.py'),
             ROOT / entry['raw_file'], ROOT / entry['meta_file']]
    files.extend(ROOT / NULL_DIRECTORY / name for name in ('null_result.json', 'log.jsonl', 'score_null.py', 'null_capture.py'))
    files.extend(ROOT / RING_DIRECTORY / name for name in ('score_ring.py', 'ring_capture.py'))
    files.extend(ROOT / 'simulations' / name for name in ('cassette_history.py', 'coupled_cassette.py',
                                                          'cassette_deadline.py', 'cassette_relational.py'))
    metadata = dict(protocol=PROTOCOL.read_text(), input_hashes={str(path.relative_to(ROOT)):
                    hashlib.sha256(path.read_bytes()).hexdigest() for path in files}, audit=audit,
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    seed=SEED, trials_per_repeat=SAMPLES, repeats=REPEATS, lags=LAGS,
                    periods_us=PERIODS, width_us=WIDTH_US, read_us=READ_US)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, default=native, allow_nan=False) + '\n')
    tables, skipped = sweep(templates)
    report = summarize(tables)
    for name, records in tables.items():
        write_table(output / f'{name}.csv', records)
    summary = dict(skipped=skipped, scores=report, counts={key: len(rows) for key, rows in tables.items()})
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False, default=native) + '\n')
    print('Eligible anchors:', list(templates), 'counts', summary['counts'])
    print('period lag condition: plain common coded blank stored order word | pass')
    for row in report:
        print(row['period_us'], row['lag'], row['scenario'], *[
            '-' if row[key] is None else f'{row[key]:.4f}' for key in
            ('plain', 'common', 'coded', 'blank', 'stored', 'order', 'word')], row['passed'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    run(parser.parse_args().output)