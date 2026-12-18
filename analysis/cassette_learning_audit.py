"""Verify the R417-R439 freeze or compare a fresh same-environment rebuild."""

import argparse
import csv
from pathlib import Path

import numpy as np

from analysis.cassette_learning_report import STUDIES, folder
from analysis.cassette_learning_run import verify
from analysis.cassette_mixer_challenge import file_hash


FREEZE = '5bb2e61ab1c4c11132fe46cdeafd31a04bdea3e721312dd0e1b9ce87dfad6582'
VARIABLE = {('motion', 'convergence.csv'): {'first', 'second', 'last', 'relative'},
            ('resolution', 'comparison.csv'): {'rms'}, ('resolution', 'scores.csv'): {'margin', 'older_rms'}}
ATOL = 1e-10


def compare_table(first, second, allowed):
    with first.open() as earlier, second.open() as later:
        reference, trial = list(csv.DictReader(earlier)), list(csv.DictReader(later))
    if len(reference) != len(trial):
        raise ValueError('row count ' + str(second))
    maximum = 0.
    for original, fresh in zip(reference, trial):
        if list(original) != list(fresh):
            raise ValueError('columns ' + str(second))
        for key, value in original.items():
            if value != fresh[key]:
                if key not in allowed:
                    raise ValueError(f'non-numerical mismatch {second} {key}')
                delta = abs(float(value) - float(fresh[key]))
                if not delta <= ATOL:
                    raise ValueError(f'large difference {second} {key}')
                maximum = max(maximum, delta)
    return maximum


def compare_motion(first, second):
    maximum, decisions = 0., 0
    with np.load(first, allow_pickle=False) as reference, np.load(second, allow_pickle=False) as trial:
        if reference.files != trial.files:
            raise ValueError('changed fields ' + str(second))
        for name in reference.files:
            before, after = reference[name], trial[name]
            if before.shape != after.shape or before.dtype != after.dtype:
                raise ValueError('shape or dtype ' + name)
            if not name.endswith(('_reading', '_cold')):
                np.testing.assert_array_equal(before, after)
                continue
            delta = abs(before - after).max()
            if not delta <= ATOL:
                raise ValueError(f'large response difference {name}')
            maximum = max(maximum, delta)
            if name.endswith('_reading'):
                np.testing.assert_array_equal(before[:, 1], after[:, 1])
                mask = reference['modes']
                for column in (0, 2):
                    votes = [np.where(mask, abs(values[:, column]) < .0312, values[:, column] >= 0)
                             for values in (before, after)]
                    np.testing.assert_array_equal(*votes)
                    decisions += len(mask)
    return maximum, decisions


def audit(rebuilt=None):
    if file_hash(folder('report') / 'inventory.json') != FREEZE:
        raise ValueError('report inventory changed')
    total, exact = 0, 0
    for name in (*STUDIES, 'report'):
        saved = folder(name)
        original = verify(saved)
        total += len(original['outputs']) + 1
        if rebuilt is None:
            continue
        directory = rebuilt / saved.name
        candidate = verify(directory)
        if {key: val for key, val in candidate.items() if key != 'outputs'} != {
                key: val for key, val in original.items() if key != 'outputs'}:
            raise ValueError('run configuration changed: ' + name)
        if candidate['outputs'].keys() != original['outputs'].keys():
            raise ValueError('output names changed: ' + name)
        changed = []
        for item in original['outputs']:
            if candidate['outputs'][item] == original['outputs'][item]:
                exact += 1
                continue
            changed.append(item)
            if (name, item) in VARIABLE:
                print(name, item, 'max', compare_table(saved / item, directory / item, VARIABLE[name, item]))
            elif name == 'resolution' and item == 'records.npz':
                maximum, bits = compare_motion(saved / item, directory / item)
                print(name, item, 'max', maximum, 'same decisions', bits)
            else:
                raise ValueError('unexpected change: ' + str(directory / item))
        if not changed:
            if file_hash(saved / 'inventory.json') != file_hash(directory / 'inventory.json'):
                raise ValueError('unexpected inventory change: ' + name)
            exact += 1
    print('verified', total, 'files;', 'frozen only' if rebuilt is None else f'{exact} byte-identical, decisions unchanged')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuilt', type=Path)
    audit(parser.parse_args().rebuilt)