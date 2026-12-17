"""R388. Keep times needed by close pairs and reuse projections across sparse supports."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold_reader import GRID
from analysis.cassette_flight_history import ERROR
from analysis.cassette_thirdlook import LENGTH, TRAIN, TRIPLES, alternatives, assess, screen
from analysis.cassette_thirdlook_clock import SUPPORTS


class Bank(NamedTuple):
    picks: np.ndarray
    directions: np.ndarray
    thresholds: np.ndarray

    def decision(self, samples):
        values = samples @ self.directions.T
        return ((values > self.thresholds).all(axis=-1) | (-values > self.thresholds).all(axis=-1))


def bank(indices, results):
    return Bank(np.array(indices), np.stack([example['direction'] for _, example in results]),
                np.array([row['threshold'] for row, _ in results]))


def support(matrix, program, extra):
    weights = program.directions @ matrix[program.picks]
    cost = (ERROR + extra) * abs(program.directions).sum(axis=1)
    low = weights @ TRAIN.center - abs(weights) @ TRAIN.radius - program.thresholds - cost
    ceiling = program.thresholds - cost - abs(weights[:, LENGTH:]).sum(axis=1)
    current = weights[:, :LENGTH]
    alternate = current @ (TRAIN.center[:LENGTH] * (-1.) ** np.arange(LENGTH))
    variation = abs(current) @ TRAIN.radius[:LENGTH]
    rivals = np.column_stack((abs(current[:, SUPPORTS]).sum(axis=2), variation - alternate, variation + alternate))
    return low, ceiling[:, None] - rivals


def cover(matrix, program, extra):
    count = len(TRIPLES) + 2
    eligible = np.zeros((len(program.thresholds), count), bool)
    for start in range(0, len(eligible), 128):
        chunk = slice(start, start + 128)
        part = Bank(program.picks, program.directions[chunk], program.thresholds[chunk])
        train, margin = support(matrix, part, extra)
        eligible[chunk] = (train[:, None] > 1e-10) & (margin > 1e-10)
    needed = np.ones(count, bool)
    retained, rows = [], []
    while needed.any():
        gains = eligible[:, needed].sum(axis=1)
        index = int(gains.argmax())
        if not gains[index]:
            raise ValueError('incomplete nominal coverage')
        retained.append(index)
        needed &= ~eligible[index]
        rows.append(dict(step=len(rows), source=index, count=gains[index], remaining=needed.sum()))
    compact = Bank(program.picks, program.directions[retained], program.thresholds[retained])
    train, margin = support(matrix, compact, extra)
    if min(train.min(), margin.max(axis=0).min()) <= 1e-10:
        raise ValueError('uncertified merged projections')
    return rows, compact


def critical_pairs(matrix, extra, full, critical):
    for index in critical:
        row, example = full[index]
        delta = abs(matrix @ (example['pair'][0] - example['pair'][1])) / 2
        yield dict(support=index, positions=row['positions'], distance=row['distance'],
                   discriminating=' '.join(map(str, np.flatnonzero(delta > ERROR + extra))))


def prune(matrix, extra, rivals, critical, attempt, archive=None):
    picks = GRID
    log = []
    while len(picks) > 3:
        choices = []
        for removed in picks:
            candidate = tuple(item for item in picks if item != removed)
            values = matrix[list(candidate)]
            comparisons = [assess(values, rivals[index][2], extra) for index in critical]
            minimum = min(row['margin'] for row, _ in comparisons)
            gap = minimum - ERROR - extra
            if archive is not None:
                dual = bank(candidate, comparisons)
                archive[f'prune_{attempt}_{len(candidate)}_{removed}'] = np.column_stack((
                    dual.directions, dual.thresholds))
            choices.append((gap, candidate, removed))
        best = min(choices, key=lambda item: (-item[0], item[1][-1], item[1]))
        for gap, candidate, removed in choices:
            log.append(dict(attempt=attempt, reads=len(candidate), indices=' '.join(map(str, candidate)),
                            removed=removed, gap=gap,
                            selected=int(removed == best[2] and gap > 1e-10)))
        if best[0] <= 1e-10:
            break
        picks = best[1]
    return log, picks


def select(matrix, extra, full, archive=None):
    rivals = list(alternatives())
    critical = sorted(range(len(TRIPLES)), key=lambda index: full[index][0]['distance'])[:8]
    pairs = list(critical_pairs(matrix, extra, full, critical))
    history, attempts = [], []
    for attempt in range(6):
        log, picks = prune(matrix, extra, rivals, critical, attempt, archive)
        history.extend(log)
        checked = list(screen(matrix[list(picks)], extra))
        if archive is not None:
            trial = bank(picks, checked)
            archive[f'attempt_{attempt}'] = np.column_stack((trial.directions, trial.thresholds))
        weakest = min(range(len(checked)), key=lambda index: checked[index][0]['margin'])
        failed = [index for index, (row, _) in enumerate(checked) if not row['passed']]
        attempts.append(dict(attempt=attempt, indices=' '.join(map(str, picks)), reads=len(picks),
                             critical=' '.join(map(str, critical)), misses=len(failed), weakest=weakest,
                             margin=checked[weakest][0]['margin'], collisions=sum(row['collision'] for row, _ in checked)))
        if not failed:
            return pairs, history, attempts, bank(picks, checked), checked
        if weakest in critical:
            raise ValueError('pruning dropped a necessary direction')
        critical.append(weakest)
    return pairs, history, attempts, bank(GRID, full), full