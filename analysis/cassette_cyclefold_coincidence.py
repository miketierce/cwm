"""R381-R382. Two fixed thresholds and the limits of a positive answer."""

from collections import defaultdict
from itertools import product

import numpy as np
from scipy.optimize import linprog

from analysis.cassette_cyclefold_challenge import direct, evaluate, scheduled, typical, voltage
from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_repeat import classes
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_cyclefold_validation import LEVELS, RATES, mechanical, store
from analysis.cassette_cyclefold_windows import LENGTH, margins
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import adc
from simulations.cassette_cyclefold import LAPS, STEPS


SEEDS = (20261291, 20261292, 20261293, 20261294, 20261295, 20261296, 20261297)
SECOND = 20261298
FIRST, LAST = np.triu_indices(LENGTH, 2)


def sparse_copy(matrix):
    if matrix.shape != (2, LAPS):
        raise ValueError('expected two full observations')
    wanted = matrix @ typical(LENGTH)[0]
    pairs = np.stack((matrix[:, FIRST].T, matrix[:, LAST].T), axis=-1)
    candidates = abs(np.linalg.det(pairs)) > 1e-14
    strengths = np.full((len(pairs), 2), np.inf)
    strengths[candidates] = np.linalg.inv(pairs[candidates]) @ wanted
    valid = np.flatnonzero((strengths.min(axis=1) >= 0.) & (strengths.max(axis=1) <= 1.))
    if not len(valid):
        return None
    index = valid[np.argmin(strengths[valid].max(axis=1))]
    activity = np.zeros(LAPS)
    activity[[FIRST[index], LAST[index]]] = strengths[index]
    actual = matrix @ activity
    if abs(wanted - actual).max() > 1e-10:
        raise ValueError('unresolved two-pulse match')
    return activity, dict(first=FIRST[index], second=LAST[index], near=strengths[index, 0], far=strengths[index, 1],
                          error=abs(actual - wanted).max(), same=int(np.array_equal(adc(actual), adc(wanted))))


def dual(matrix, thresholds, boxes):
    difference = matrix[0] - matrix[1]
    roots = -matrix[1, difference != 0.] / difference[difference != 0.]
    points = np.r_[0., roots[(roots > 0.) & (roots < 1.)], 1.]
    normals = np.column_stack((points, 1. - points))
    projected = normals @ matrix
    centers = np.stack([box.center for box in boxes])
    radii = np.stack([box.radius for box in boxes])
    support = (projected @ centers.T + abs(projected) @ radii.T) - (normals @ thresholds)[:, None]
    return support.min(axis=0)


def joint(matrix, thresholds, box):
    constraints = np.column_stack((-matrix, np.ones(2)))
    bounds = list(zip(box.center - box.radius, box.center + box.radius)) + [(None, None)]
    fit = linprog(np.r_[np.zeros(LAPS), -1.], constraints, -thresholds, bounds=bounds, method='highs',
                  options=dict(primal_feasibility_tolerance=1e-9, dual_feasibility_tolerance=1e-9))
    if not fit.success:
        raise ValueError(fit.message)
    return np.clip(fit.x[:-1], box.center - box.radius, box.center + box.radius)


def check(program, matrix, extra):
    positive, negative = margins(program, matrix, extra)
    independent = min(positive.min(), negative.min())
    oriented = matrix * program.orientation[:, None]
    split = (program.thresholds + .5) / CODES
    rivals = [item[1] for item in classes(LENGTH)]
    train = next(classes(LENGTH))[0]
    weakest = oriented @ train.center - abs(oriented) @ train.radius - split
    competition = dual(oriented, split, rivals)
    min_index, max_index = weakest.argmin(), competition.argmax()
    gap = min(weakest[min_index], -competition[max_index]) - NOISE - extra
    late = max_index + 2
    adverse = joint(oriented, split, rivals[max_index])
    achieved = (oriented @ adverse - split).min()
    if abs(achieved - competition[max_index]) > 1e-7:
        raise ValueError('simultaneous voltage bounds disagree')
    events = np.vstack((train.center - np.sign(oriented) * train.radius, adverse))
    noise = NOISE * np.array([-1., -1., 1.])[:, None] * program.orientation
    codes = adc(events @ matrix.T + noise)
    errors = program.accepts(codes) != np.array([True, True, False])
    principal = 2 if -competition[max_index] < weakest[min_index] else min_index
    index = int(errors.argmax()) if errors.any() else int(principal)
    usual = program.accepts(adc(typical(LENGTH) @ matrix.T))
    typical_ok = np.array_equal(usual, [True, False, False, False])
    certified = independent > 0. or gap > 1e-10
    if certified and (errors.any() or not typical_ok):
        raise ValueError('threshold claim has a counterexample')
    return dict(early=positive[0], late=positive[1], negative=negative.min(), independent=int(independent > 0.),
                margin=gap, typical=int(typical_ok), passed=int(certified), failed=int(errors.any()),
                case=index if index < 2 else late, rival=max_index, dual_error=abs(achieved - competition[max_index])), (
                    events[index], noise[index], codes[index])


def alternatives(matrix):
    sparse = sparse_copy(matrix)
    yield 'pair', None if sparse is None else sparse[0]
    fixed = np.zeros(LAPS)
    fixed[[2, 8]] = 1.
    yield 'fixed', fixed
    columns = np.column_stack((matrix[:, 0], matrix[:, 6] + matrix[:, 9]))
    triple = None
    if abs(np.linalg.det(columns)) > 1e-14:
        factors = np.linalg.solve(columns, matrix @ typical(LENGTH)[0])
        if min(factors) >= 0. and max(factors) <= 1.:
            triple = np.zeros(LAPS)
            triple[[0, 6, 9]] = factors[[0, 1, 1]]
    yield 'triple', triple


def impostors(program, matrix, cascade, voltage_row):
    center = matrix @ typical(LENGTH)[0]
    for name, activity in alternatives(matrix):
        result = dict(kind=name, positions='', strengths='', error=None, same=0, accepted=None, cascade=None,
                      direct=None, first_code=None, second_code=None)
        if activity is not None:
            recorded = matrix @ activity
            codes = adc(recorded)
            leak = adc(np.array([voltage_row @ activity]))[0]
            positions = np.flatnonzero(activity)
            residual = abs(recorded - center).max()
            if name != 'fixed' and residual > 1e-10:
                raise ValueError('unverified sparse copy')
            result.update(positions=' '.join(map(str, positions)), strengths=' '.join(map(str, activity[positions])),
                          error=residual, same=int(np.array_equal(codes, adc(center))), accepted=int(program.accepts(codes)),
                          cascade=int(abs(leak) * CODES > cascade.threshold), direct=int(np.all(activity[:2] > .05)),
                          first_code=int(codes[0] * CODES), second_code=int(codes[1] * CODES))
        yield result


def challenge(records, second, program, comparison, cascade):
    if len(records) != len(second):
        raise ValueError('missing component variation')
    rows, copies, controls, evidence = [], [], [], defaultdict(list)
    raw = {level: defaultdict(list) for level in LEVELS}
    for record, other in zip(records, second):
        index = record.fixture.index
        signs = direct(record, LENGTH)
        analog = {}
        for scale in RATES:
            values = voltage(record, other, scale, cascade, True)
            analog[scale] = values[0][0]
            stats, _ = evaluate('cascade', cascade, *values)
            controls.append(dict(fixture=index, scale=scale, direct=signs['passed'], direct_margin=signs['margin'], **stats))
            evidence[f'cascade{scale}'].append(analog[scale])
        for level in LEVELS:
            for scale, wave in zip(RATES, mechanical(record, level, RATES, program.span)):
                store(raw[level], f'live{scale}', wave)
                matrix, extra, peak, end = scheduled(wave, 'beam2', comparison)
                if not np.array_equal(program.picks, comparison.picks) or peak >= RANGE or end > .001:
                    raise ValueError('unavailable common schedule')
                previous, _ = evaluate('beam2', comparison, matrix, extra, peak, end)
                checked, example = check(program, matrix, extra)
                rows.append(dict(fixture=index, level=level, scale=scale, peak=peak, latest_us=end * 1e6, extra=extra,
                                 bank_pass=previous['passed'], bank_failure=previous['failed'], **checked))
                for name, content in zip(('history_pair', 'noise_pair', 'codes_pair'), example):
                    evidence[name].append(content)
                for result in impostors(program, matrix, cascade, analog[scale]):
                    copies.append(dict(fixture=index, level=level, scale=scale, **result))
        if (index + 1) % 24 == 0:
            print('two-window installations', index + 1, flush=True)
    archives = {level: {key: np.stack(values) for key, values in data.items()} for level, data in raw.items()}
    return rows, copies, controls, archives, {key: np.stack(values) for key, values in evidence.items()}


def summary(rows):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if (row['level'], row['scale']) == (level, scale)]
        yield dict(level=level, scale=scale, fixtures=len(group), worst=min(row['margin'] for row in group),
                   **{field: sum(row[field] for row in group) for field in
                      ('independent', 'passed', 'failed', 'typical', 'bank_pass', 'bank_failure')})


def copy_counts(copies):
    for level, scale, kind in product(LEVELS, RATES, ('pair', 'fixed', 'triple')):
        group = [row for row in copies if (row['level'], row['scale'], row['kind']) == (level, scale, kind)]
        feasible = [row for row in group if row['error'] is not None]
        yield dict(level=level, scale=scale, kind=kind, fixtures=len(group), feasible=len(feasible),
                   maximum=max((row['error'] for row in feasible), default=None),
                   **{key: sum(row[key] for row in feasible) for key in ('same', 'accepted', 'cascade', 'direct')})


def refine(records, rows, raw, program):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if (row['level'], row['scale']) == (level, scale)]
        nearest = min(group, key=lambda row: abs(row['margin']))
        worst = min(group, key=lambda row: row['margin'])
        for reason, row in (('nearest', nearest), ('worst', worst)):
            index = row['fixture']
            wave, = mechanical(records[index], level, (scale,), program.span, 2 * STEPS)
            actual, _ = check(program, wave.matrix[program.picks], wave.uncert)
            delta = np.linalg.norm(wave.matrix - raw[level][f'live{scale}_matrix'][index], ord=np.inf)
            if delta > ALLOWANCE or wave.peak >= RANGE or row['passed'] != actual['passed']:
                raise ValueError('window decision changed at finer density')
            yield dict(level=level, scale=scale, fixture=index, reason=reason, aggregate=delta,
                       original=row['margin'], refined=actual['margin'], change=abs(row['margin'] - actual['margin']))