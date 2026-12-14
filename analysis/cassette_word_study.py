"""Offline pattern-detector challenge; finite-support and extrapolated arms stay separate."""

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_archive import load_archive
from analysis.cassette_history_study import write_table
from analysis.cassette_history_tail import GUARDS, TAIL_SCALES, estimate, extended
from simulations.cassette_history import REPEATS, SEED, coefficients, project
from simulations.cassette_preflight import ROOT, native, select
from simulations.cassette_word import SCENARIOS, WORD, detector, patterns, stream, vocabulary


OUTPUT = ROOT / 'data/results/coupled_cassette/word_20261213'
PROTOCOL = ROOT / 'docs/CASSETTE_WORD_PROTOCOL.md'


def score_grid(template):
    frame, _, _, truncated = coefficients(template, 250, 7)
    launches = patterns(truncated['train'][0])
    poles, diagnostics = estimate(template)
    truth, scores, weights = [], [], []
    words, labels = vocabulary()
    for name, commands in launches.items():
        taps = project(truncated['train'], commands)[0]
        polarity, threshold, _ = detector(taps, name == 'null')
        for word, label, level in zip(words, labels, abs(words @ taps) ** 2):
            truth.append(dict(probe=name, chronological=''.join('+' if sign > 0 else '-' for sign in word[::-1]),
                              group=label, intensity=level, accepted=polarity * level >= threshold))
        for index, (first, second) in enumerate(commands[::-1]):
            weights.append(dict(probe=name, slot=index, tx1_abs=abs(first), tx1_deg=np.angle(first, deg=True),
                                tx2_abs=abs(second), tx2_deg=np.angle(second, deg=True)))
    scenarios = [(0, 0., frame, truncated)]
    for guard, scale in product(GUARDS, TAIL_SCALES):
        period, taps = extended(template, 250, 7, poles, guard, scale)
        scenarios.append((guard, scale, period, taps))
    for guard, scale, period, paths in scenarios:
        for name, scenario, repeat in product(launches, SCENARIOS, range(REPEATS)):
            seed = SEED + 200000 + repeat
            score = stream(truncated['train'], paths['test'], launches[name], name, template, seed, scenario)
            scores.append(dict(probe=name, scenario=scenario, seed=seed, guard_us=guard, tail_scale=scale,
                               frame_us=period, **score))
    return dict(truth=truth, scores=scores, weights=weights), diagnostics


def summarize(rows):
    report = []
    for name, guard, condition in product(sorted({row['probe'] for row in rows}), GUARDS, SCENARIOS):
        cases = [row for row in rows if row['probe'] == name and row['guard_us'] == guard
                 and row['tail_scale'] and row['scenario'] == condition]
        if len(cases) != REPEATS * len(TAIL_SCALES):
            raise ValueError('incomplete tail or sequence challenge')
        report.append(dict(probe=name, guard_us=guard, scenario=condition,
                           passes=sum(bool(row['passed']) for row in cases),
                           sensitivity=min(row['sensitivity'] for row in cases),
                           max_flip=max(row['flip'] for row in cases),
                           max_permutation=max(row['permutation'] for row in cases),
                           max_rest=max(row['rest'] for row in cases),
                           min_precision=min(row['precision'] for row in cases),
                           min_stored=min(row['stored'] for row in cases),
                           min_source_dot=min(row['source_dot'] for row in cases)))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    output = parser.parse_args().output
    templates, audit, entry = load_archive(ROOT)
    template = templates['90615']
    tables, fit = score_grid(template)
    results = summarize(tables['scores'])
    files = [Path(__file__), PROTOCOL, ROOT / entry['raw_file'], ROOT / entry['meta_file'],
             ROOT / 'simulations/cassette_word.py', ROOT / 'simulations/cassette_history.py',
             ROOT / 'analysis/cassette_history_archive.py', ROOT / 'analysis/cassette_history_tail.py']
    info = dict(audit=audit, fit=fit, protocol=PROTOCOL.read_text(), code=WORD[::-1].tolist(),
                hashes={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
                counts={label: len(values) for label, values in tables.items()})
    output.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        write_table(output / f'{name}.csv', rows)
    write_table(output / 'summary.csv', results)
    (output / 'manifest.json').write_text(json.dumps(info, indent=2, default=native, allow_nan=False) + '\n')
    print('Passes / 6 per cell, order:', SCENARIOS)
    for name in sorted({row['probe'] for row in results}):
        print(name, [(guard, [row['passes'] for row in select(results, probe=name, guard_us=guard)])
                     for guard in GUARDS])
    for row in select(results, probe='both'):
        print(row['guard_us'], row['scenario'], *[f'{row[field]:.4f}' for field in
              ('sensitivity', 'max_flip', 'max_permutation', 'max_rest', 'min_precision')])


if __name__ == '__main__':
    main()