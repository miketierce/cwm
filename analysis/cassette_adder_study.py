"""R34. Eight-bit addition by time-sharing one archive-derived wave operator."""

import argparse
from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_history_tail import estimate
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_tail_archive import archive, extrapolate
from analysis.cassette_tail_balance import one_pole, program
from simulations.cassette_adder import FRAMES, SEEDS, WORDS, Lane, add, margin, score, workload


PROTOCOL = ROOT / 'docs/CASSETTE_ADDER_PROTOCOL.md'


def configurations(template, early, late, timing):
    frequency = template['frequency']
    pole = estimate(template)[0][0]
    training = early['down'].mean(axis=0)
    weights, axis, cutoff = program(training, 'both')
    for lifetime, rotate in product((1., 1.5), (False, True)):
        rate = pole.real / lifetime + 1j * pole.imag
        decay = np.exp(rate * timing['frame'] * 1e6 / frequency)
        settings = dict(tail=lifetime, rotate=rotate)
        ideal, phase, level = one_pole(timing, frequency, pole, training, lifetime)
        yield dict(**settings, edge='pole', capture=0, arm='electronic'), Lane(ideal, decay, phase, level, rotate)
        for edge in ('down', 'up'):
            for index, record in enumerate(late[edge]):
                labels = dict(**settings, edge=edge, capture=index)
                old = record[2] if edge == 'down' else late['down'][:, 2].mean()
                taps = weights * extrapolate(record[:2], old, timing, frequency, pole, lifetime)
                lane = Lane(taps, decay, axis, cutoff, rotate)
                yield dict(**labels, arm='live'), lane
                yield dict(**labels, arm='no_carry'), replace(lane, forget=True)
                yield dict(**labels, arm='no_history'), replace(lane, taps=taps * np.array([0., 1.]))
                yield dict(**labels, arm='reset'), replace(lane, taps=np.vstack((taps[0], np.zeros_like(taps[1:]))))


def summarize(rows, margins):
    for arm, rotate in product(('live', 'electronic', 'no_carry', 'no_history', 'reset'), (False, True)):
        group = [row for row in rows if row['arm'] == arm and row['rotate'] == rotate]
        bounds = [row for row in margins if row['arm'] == arm and row['rotate'] == rotate]
        yield dict(arm=arm, rotate=rotate, cases=len(group), passes=sum(row['passed'] for row in group),
                   worst_exact=min(row['exact'] for row in group), worst_triple=min(row['least'] for row in group),
                   max_errors=max(row['errors'] for row in group), total_errors=sum(row['errors'] for row in group),
                   bounds=len(bounds), sufficient=sum(row['sufficient'] for row in bounds),
                   min_slack_mv=min((row['slack_mv'] for row in bounds), default=None))


def sweep(base):
    timing, templates, hashes, early, late = archive(base)
    cases, bounds, summary = [], [], []
    for key, clock in timing.items():
        source = late[key]
        frequency, quiet = templates[key]['frequency'], source['quiet']
        labels, lanes = zip(*configurations(templates[key], early[key], source, clock))
        margins = [dict(window=key, **label, **margin(lane, frequency, quiet))
                   for label, lane in zip(labels, lanes) if label['arm'] in ('live', 'electronic')]
        local = []
        for seed in SEEDS:
            stream = workload(frequency, quiet, seed)
            outputs = add(stream, lanes)
            local.extend(dict(window=key, seed=seed, **label, **scores)
                         for label, scores in zip(labels, score(stream, outputs)))
        summary.extend(dict(window=key, word_ms=1000 * clock['frame'] * FRAMES / frequency, **row)
                       for row in summarize(local, margins))
        cases.extend(local)
        bounds.extend(margins)
    return {'cases.csv': cases, 'margins.csv': bounds, 'summary.csv': summary}, hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    tables, hashes = sweep(base)
    paths = [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_adder.py', ROOT / 'simulations/cassette_gate.py',
             ROOT / 'analysis/cassette_tail_balance.py', ROOT / 'analysis/cassette_tail_archive.py',
             ROOT / 'analysis/cassette_word_carriers.py', ROOT / 'analysis/cassette_history_tail.py']
    save_run(base / 'adder', tables, paths, captures=hashes, seeds=SEEDS, words=WORDS, frames_per_word=FRAMES,
             timing_sha256=file_hash(base / 'tail/timing.csv'))
    print('window, rotate, exact+triple passes, worst exact and triple, total errors, bounded passes and minimum slack (mV)')
    for row in tables['summary.csv']:
        if row['arm'] == 'live':
            print(row['window'], row['rotate'], row['passes'], '/', row['cases'], round(row['worst_exact'], 5),
                  round(row['worst_triple'], 5), row['total_errors'], row['sufficient'], '/', row['bounds'],
                  round(row['min_slack_mv'], 3))
    for arm in ('no_carry', 'no_history', 'reset', 'electronic'):
        group = [row for row in tables['summary.csv'] if row['arm'] == arm]
        print(arm, sum(row['passes'] for row in group), '/', sum(row['cases'] for row in group),
              'worst exact', min(row['worst_exact'] for row in group))


if __name__ == '__main__':
    main()