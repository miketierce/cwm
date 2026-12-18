"""R428. A measured single-path archive is not a measurement of the learned star."""

import csv

import numpy as np

from analysis.cassette_learning_run import ROOT, run
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_tail_archive import extract
from simulations import coupled_cassette as archive


CALIBRATION = 'data/results/coupled_cassette/mixer_20261214/archive/calibration.csv'
WINDOW = 'F2:73500'


def sources():
    files = [CALIBRATION, 'analysis/cassette_learning_replay.py', 'analysis/cassette_tail_archive.py']
    for directory, names in [(archive.NULL_DIRECTORY, ['null_20261029_141642']),
                             (archive.TERM_DIRECTORY, ['F2_20261029_215522', 'F2_20261029_221306'])]:
        entries = {row['run_id']: row for row in archive.run_entries(ROOT, directory)}
        files.append(directory + '/log.jsonl')
        for name in names:
            for field in ('raw', 'meta'):
                path = entries[name][field + '_file']
                if file_hash(ROOT / path) != entries[name][field + '_sha256']:
                    raise ValueError('capture-time hash mismatch: ' + path)
                files.append(path)
    return files


def study():
    nulls = [{key: value for key, value in row.items() if key != 'conditions'} for row in archive.reanalyze_null(ROOT)]
    with (ROOT / CALIBRATION).open() as stream:
        frequency = float(next(row for row in csv.DictReader(stream) if row['window'] == WINDOW)['frequency'])
    entries = sorted(archive.run_entries(ROOT, archive.TERM_DIRECTORY), key=lambda row: row['run_id'])

    def estimate(timing):
        return [extract(entry, {WINDOW: timing}, {WINDOW: dict(frequency=frequency)})[WINDOW] for entry in entries]

    timing = dict(frame=195, probe=93, wait=9)
    try:
        early, late = estimate(timing)
    except ValueError as error:
        if 'outside recorded support' not in str(error):
            raise
        timing = dict(frame=187, probe=47, wait=15)
        early, late = estimate(timing)
    mean = early['down'][:, :2].mean(axis=0)
    axis = np.exp(-1j * np.angle(mean.sum()))
    level = (abs(mean.sum()) + abs(mean[0] - mean[1])) / 2
    pairs = np.random.default_rng(20261372).uniform(-1, 1, (4096, 2))
    noise = np.random.default_rng(20261373).normal(0., late['quiet'], len(pairs))
    data = dict(early=early['down'], down=late['down'], up=late['up'], axis=axis, noise=noise, pairs=pairs)
    scores = []
    for task in ('bipolar', 'slab'):
        inputs = np.sign(pairs) if task == 'bipolar' else pairs
        threshold = level if task == 'bipolar' else .65 * abs(mean.sum()) / 2
        labels = np.abs(inputs.sum(axis=1)) < (1. if task == 'bipolar' else .65)
        for source in ('down', 'up'):
            for index, taps in enumerate(late[source][:, :2]):
                for name, response in [('intact', taps), ('erase', taps * [0, 1]),
                                       ('skew', taps * [1, np.exp(2j * np.pi * frequency * .5e-6)]),
                                       ('direct', np.full(2, mean.sum() / 2))]:
                    values = inputs @ (response * axis).real + noise
                    correct = (abs(values) < threshold) == labels
                    margin = (threshold - abs(values)) * np.where(labels, 1, -1)
                    balanced = .5 * (correct[labels].mean() + correct[~labels].mean())
                    scores.append(dict(task=task, source=source, index=index, arm=name, level_mv=threshold,
                                       balanced=balanced, worst=margin.argmin(), margin_mv=margin.min(),
                                       passed=int(balanced >= (.99 if task == 'bipolar' else .9))))
    print(nulls, timing, mean, 'quiet', late['quiet'])
    for task in ('bipolar', 'slab'):
        for arm in ('intact', 'erase', 'skew', 'direct'):
            rows = [row for row in scores if row['task'] == task and row['arm'] == arm]
            print(task, arm, len(rows), sum(row['passed'] for row in rows), np.mean([row['balanced'] for row in rows]))
    return dict(nulls=nulls, scores=scores), data, dict(
        provenance='Null amplitudes reanalyzed, long-drive response differences reconstructed, numerical trials simulated',
        timing=timing, frequency=frequency, quiet_mv=late['quiet'], level_mv=level)


if __name__ == '__main__':
    run(__doc__, study, sources(), ['REPLAY'], [20261372, 20261373])