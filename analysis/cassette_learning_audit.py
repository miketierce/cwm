"""Verify the R417-R443 freezes or compare a fresh same-environment rebuild."""

import argparse
import csv
from pathlib import Path

import numpy as np

from analysis.cassette_learning_report import STUDIES, folder
from analysis.cassette_learning_run import verify
from analysis.cassette_mixer_challenge import file_hash


FREEZE = '5bb2e61ab1c4c11132fe46cdeafd31a04bdea3e721312dd0e1b9ce87dfad6582'
SUPPLEMENTS = {'program': 'fffed6cfe2411c31b5e2e70efe01bcc06388b0b6d135450cbb53ee020300889b',
                    'saddle': 'db2e7adddd035d47eaa67f736e748dd5ed485259ca5fb0ca668d070fed621118'}
VARIABLE = {('motion', 'convergence.csv'): {'first', 'second', 'last', 'relative'},
                ('resolution', 'comparison.csv'): {'rms'}, ('resolution', 'scores.csv'): {'margin', 'older_rms'},
                ('program', 'probes.csv'): {'signed', 'older', 'power_norm', 'tail', 'witness', 'spare'},
                ('program', 'directions.csv'): {'derivative_error', 'singular', 'rms', 'smaller', 'larger'},
                ('program', 'spectra.csv'): {'first', 'condition'}}
ATOL = 1e-10
DERIVATIVE_ATOL = 1e-12 / 5e-5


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
                tolerance = ATOL
                if key == 'condition':
                    tolerance += 1e-7 * abs(float(value))
                elif key in ('derivative_error', 'singular', 'rms', 'smaller', 'larger', 'first') and (
                        second.parent.name == 'learning_program_20261217'):
                    tolerance = DERIVATIVE_ATOL
                if not delta <= tolerance:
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


def verify_probes(directory):
    with np.load(directory / 'records.npz') as records, (directory / 'probes.csv').open() as stream:
        for row in csv.DictReader(stream):
            key = '_'.join(row[item] for item in ('architecture', 'task', 'family', 'device'))
            kernel, witness = records[key + '_kernel'], records[key + '_witness']
            raw = kernel[0] @ records['probe'] + np.sum(kernel[1:] * witness)
            margin = (1 - 2 * int(row['task'])) * raw - 3 * np.hypot(.002, .001)
            if abs(margin - float(row['witness'])) > ATOL or int(margin < 0) != int(row['failed']):
                raise ValueError('adverse history mismatch: ' + key)


def verify_factory(directory):
    from simulations import cassette_learning_saddle as joint

    with np.load(directory / 'records.npz') as records, (directory / 'scores.csv').open() as stream:
        ratio = records['ratios'][np.unravel_index(records['clock_scores'].argmax(), records['clock_scores'].shape)[0]]
        inputs = records['test']
        truth = inputs @ np.array([[1., .5], [-.65, 1.], [.3, .5]]) >= 0
        for row in csv.DictReader(stream):
            task, index = int(row['task']), int(row['device'])
            key = '_'.join(row[item] for item in ('family', 'task', 'device', 'plan'))
            transfer = records[key]
            if row['plan'] == 'factory':
                choices = np.stack([joint.transfer(records['positions'][task], ratio, 48, draw=records['draws'][index],
                                                   broad=row['family'] == 'broad', trim_mg=mass) for mass in range(11)])
                chosen = int(np.argmax(np.sum(abs(choices) ** 2, axis=1)))
                if chosen != int(row['added_mg']):
                    raise ValueError('trim selection changed: ' + key)
                np.testing.assert_allclose(choices[chosen], transfer, atol=ATOL, rtol=0.)
            values = inputs @ transfer if row['plan'] == 'direct' else (
                np.sum(inputs * records['launch'] * transfer, axis=1).real + records['noise'] - float(row['threshold']))
            accuracy = np.mean((values[:, None] >= 0) == truth, axis=0)
            if accuracy[task] != float(row['accuracy']) or accuracy[1 - task] != float(row['crossed']):
                raise ValueError('saddle score mismatch: ' + key)


def compare_program(first, second):
    with np.load(first, allow_pickle=False) as original, np.load(second, allow_pickle=False) as candidate:
        if original.files != candidate.files:
            raise ValueError('program fields changed')
        for key in original.files:
            if key.endswith(('_draws', '_positions', '_witness')) or key == 'probe':
                np.testing.assert_array_equal(original[key], candidate[key])
            else:
                derived = key.endswith(('_left', '_right', '_jacobian', '_jacobian_sigma'))
                np.testing.assert_allclose(original[key], candidate[key], rtol=0.,
                                           atol=DERIVATIVE_ATOL if derived else ATOL)


def audit(rebuilt=None, supplements=False):
    if file_hash(folder('report') / 'inventory.json') != FREEZE:
        raise ValueError('report inventory changed')
    total, exact = 0, 0
    studies = [*STUDIES, 'report']
    if supplements:
        studies.extend(SUPPLEMENTS)
    for name in studies:
        saved = folder(name)
        if name in SUPPLEMENTS and file_hash(saved / 'inventory.json') != SUPPLEMENTS[name]:
            raise ValueError('supplement inventory changed: ' + name)
        original = verify(saved)
        if name == 'program':
            verify_probes(saved)
        if name == 'saddle':
            verify_factory(saved)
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
            elif name == 'program' and item == 'records.npz':
                compare_program(saved / item, directory / item)
                verify_probes(directory)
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
    parser.add_argument('--supplements', action='store_true')
    args = parser.parse_args()
    audit(args.rebuilt, args.supplements)