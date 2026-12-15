"""R204. What can decide an expiry without the new path's future answers?"""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_expiry import AGES, endpoint


WAITS = (1, 2, 4, 8, 16, 24, 31, CONTEXT)


def address(paths, name):
    before = np.broadcast_to(paths.before[:, None], paths.after.shape)
    if name == 'pair':
        return before * SIZE + paths.after
    if name == 'old':
        return before
    if name == 'new':
        return paths.after
    if name == 'global':
        return np.zeros_like(before)
    raise ValueError('unknown calibration group')


def transfer(training, paths):
    for name in ('global', 'new', 'old', 'pair'):
        keys = address(training.paths, name)
        counts = np.bincount(keys.ravel(), minlength=SIZE ** 2)
        veto = np.zeros((len(counts), CONTEXT), bool)
        np.logical_or.at(veto, keys, training.changed)
        veto[counts == 0] = True
        target = address(paths, name)
        skip = AGES >= endpoint(veto)[target, None]
        yield name, skip, (counts[target] == 0).sum()
        if name == 'pair':
            yield 'pair_age', ~veto[target], (counts[target] == 0).sum()


def streak(changed, length):
    """Confirm with a paid evaluation; only the following cursor can be skipped."""
    if not 1 <= length <= CONTEXT:
        raise ValueError('invalid streak length')
    matches = np.zeros(changed.shape[:-1], int)
    copy = np.zeros_like(changed)
    for age in AGES:
        stopped = matches == length
        copy[..., age] = stopped
        active = ~stopped
        matches[active] = np.where(changed[..., age][active], 0, matches[active] + 1)
    return copy


def gaps(changed):
    """For audit only: longest quiet interval terminated by a disagreement."""
    ages = np.broadcast_to(AGES, changed.shape)
    previous = np.maximum.accumulate(np.where(changed, ages, -1), axis=-1)
    prior = np.full_like(previous, -1)
    prior[..., 1:] = previous[..., :-1]
    distance = np.where(changed, ages - prior - 1, 0)
    return distance.max(axis=-1), distance.argmax(axis=-1)


def score(changed, skip, rule, wait=0, unseen=0):
    wrong = changed & skip
    return dict(rule=rule, wait=wait, edits=changed.shape[0] * changed.shape[1], unseen=unseen,
                windows=changed.size, paid=(~skip).sum(), copied=skip.sum(), wrong=wrong.sum(),
                failed_edits=wrong.any(axis=2).sum(), failed_paths=wrong.any(axis=(1, 2)).sum(),
                exact=not wrong.any())


def challenge(training, test):
    changed = test.changed
    for name, skip, unseen in transfer(training, test.paths):
        yield score(changed, skip, name, unseen=unseen)
    longest, _ = gaps(changed)
    for length in WAITS:
        fixed = np.broadcast_to(AGES >= length, changed.shape)
        yield score(changed, fixed, 'fixed', wait=length)
        trial = score(changed, streak(changed, length), 'streak', wait=length)
        if trial['failed_edits'] != (longest >= length).sum():
            raise ValueError('causal stopping disagrees with retrospective gap audit')
        yield trial