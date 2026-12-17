"""R399. Zero, positive or negative at four consecutive past markers."""

from collections import defaultdict
from itertools import product

import numpy as np

from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_cyclefold_validation import LEVELS, RATES
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import adc
from analysis.cassette_thirdlook import TRAIN
from analysis.cassette_thirdlook_control import DEAD_ZONE, direct
from analysis.cassette_thirdlook_design import observe
from analysis.cassette_thirdlook_walk import AGES
from simulations.cassette_cyclefold import LAPS, STEPS


SEEDS = tuple(range(20261314, 20261321))
MINIMUMS = (.125, .25, .5)
WORDS = np.array(list(product((-1., 0., 1.), repeat=4)))


def thresholds(program, nominal):
    peak = program.signs * nominal[program.picks, AGES]
    if min(peak) <= 0.:
        raise ValueError('unexpected polarity')
    return np.floor(.125 * CODES * peak).astype(int)


def decode(samples, limits):
    return np.sign(samples) * (abs(samples) * CODES > limits)


def classify(matrix, uncertainty, limits, minimum):
    if len(matrix) != 4 or matrix.shape[1] < 4 or not 0. < minimum <= 1.:
        raise ValueError('expected four observed ages')
    recent = matrix[:, :4]
    older = abs(matrix[:, 4:]).sum(axis=1)
    centers = WORDS * ((1 + minimum) / 2)
    radii = abs(WORDS) * ((1 - minimum) / 2)
    levels = centers @ recent.T
    room = radii @ abs(recent).T + older + uncertainty
    edges = np.stack((adc(levels - room), adc(levels + room)))
    matches = np.all(decode(edges, limits) == WORDS, axis=(0, 2))
    own = np.diag(recent)
    interference = abs(matrix).sum(axis=1) - abs(own)
    present = np.minimum(minimum * own, own) - interference - uncertainty
    absent = interference + uncertainty
    slack = np.stack((limits + .5 - absent * CODES, present * CODES - limits - .5))
    independent = (adc(present) * CODES > limits) & (adc(absent) * CODES <= limits)
    if matches.all() != independent.all():
        raise ValueError('word and age envelopes disagree')
    kind, age = np.unravel_index(slack.argmin(), slack.shape)
    return dict(words=int(matches.sum()), passed=int(matches.all()), margin_codes=slack.min(),
                age=age, kind=kind, interference=interference[age], amplitude=own[age],
                empty=absent[age], present=present[age]), matches


def test_guide(signal, program, limits, minimum):
    end = (signal.wake + signal.times[program.picks].max()) * 1e6
    if signal.peak >= RANGE or end > 1000.:
        raise ValueError('word probe outside the available range or deadline')
    matrix = signal.matrix[program.picks] * program.signs[:, None]
    result, matches = classify(matrix, NOISE + signal.uncert, limits, minimum)
    age, kind = result['age'], result['kind']
    history = np.sign(matrix[age]) * (1 - 2 * kind)
    history[age] = minimum if kind else 0.
    noise = np.eye(4)[age] * (1 - 2 * kind) * NOISE
    codes = adc(matrix @ history + noise)
    failed = not np.array_equal(decode(codes, limits), np.sign(history[:4]))
    if failed and result['passed']:
        raise ValueError('wrong signed register response')
    typical = np.all(decode(adc(WORDS @ matrix[:, :4].T), limits) == WORDS, axis=1).sum()
    truncated = np.zeros(LAPS)
    truncated[:4] = TRAIN.center[:4]
    mimic = program.decision(adc(signal.matrix[program.picks] @ truncated))
    center = program.decision(adc(signal.matrix[program.picks] @ TRAIN.center))
    return dict(minimum=minimum, peak=signal.peak, latest_us=end, extra=signal.uncert, failed=int(failed),
                unit_examples=typical, four=int(mimic), full=int(center), **result), dict(
                    history=history, noise=noise, codes=codes, words=matches)


def controls(record, scale, tau, minimum):
    original, rows = direct(record, scale, tau)
    levels, uncertainty = rows[:2]
    limits = np.full(4, int(DEAD_ZONE * CODES))
    result, _ = classify(np.diag(levels), uncertainty, limits, minimum)
    return dict(fixture=record.fixture.index, scale=scale, tau_ms=tau, minimum=minimum,
                peak=original['peak'], latest_us=original['latest_us'], **result), rows


def validate(records, designs, arrays):
    raw, entries, direct_rows = defaultdict(list), [], []
    for name, design in designs.items():
        raw[name + '_limits'].append(thresholds(design.program, arrays[name + '_matrix']))
    for record in records:
        for scale, tau, minimum in product(RATES, (0., 100., 10.), MINIMUMS):
            row, stored = controls(record, scale, tau, minimum)
            direct_rows.append(row)
            if minimum == .25:
                raw['direct'].append(stored)
        for name, design in designs.items():
            program = design.program
            limits = raw[name + '_limits'][0]
            for level in LEVELS:
                for scale, signal in zip(RATES, observe(record, level, design.device, program.span, RATES)):
                    key = f'{name}_{level}_{scale}_'
                    raw[key + 'matrix'].append(signal.matrix[program.picks])
                    raw[key + 'guard'].append(abs(signal.matrix).sum(axis=1))
                    for minimum in MINIMUMS:
                        row, witness = test_guide(signal, program, limits, minimum)
                        entries.append(dict(fixture=record.fixture.index, plan=name, level=level, scale=scale, **row))
                        for field, values in witness.items():
                            raw[field].append(values)
        if (record.fixture.index + 1) % 24 == 0:
            print('ordered signs', record.fixture.index + 1, flush=True)
    return entries, direct_rows, {key: np.stack(items) for key, items in raw.items()}


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        key = row.get('plan', 'direct'), row.get('level', 0), row['scale'], row['minimum'], row.get('tau_ms')
        groups[key].append(row)
    for (plan, level, scale, minimum, tau), group in groups.items():
        if len({item['fixture'] for item in group}) != len(group):
            raise ValueError('duplicate symbol trial')
        yield dict(plan=plan, level=level, scale=scale, minimum=minimum, tau_ms=tau, fixtures=len(group),
                   passed=sum(row['passed'] for row in group), words=sum(row['words'] for row in group),
                   worst=min(row['margin_codes'] for row in group),
                   **{field: sum(row[field] for row in group) if field in group[0] else None
                      for field in ('failed', 'unit_examples', 'four', 'full')})


def refine(records, entries, designs, raw):
    for name, level, scale in product(designs, LEVELS, RATES):
        design = designs[name]
        program = design.program
        options = [row for row in entries if (row['plan'], row['level'], row['scale'], row['minimum'])
                   == (name, level, scale, .25)]
        closest = min(options, key=lambda row: abs(row['margin_codes']))
        worst = min(options, key=lambda row: row['margin_codes'])
        for reason, row in (('closest', closest), ('worst', worst)):
            index = row['fixture']
            fine, = observe(records[index], level, design.device, program.span, [scale], 2 * STEPS)
            current, _ = test_guide(fine, program, raw[name + '_limits'][0], .25)
            old = raw[f'{name}_{level}_{scale}_matrix'][index]
            residual = np.linalg.norm(fine.matrix[program.picks] - old, ord=np.inf)
            if residual > ALLOWANCE or current['passed'] != row['passed']:
                raise ValueError('word classification changed')
            yield dict(plan=name, level=level, scale=scale, reason=reason, fixture=index,
                       original=row['margin_codes'], refined=current['margin_codes'], aggregate=residual,
                       change=abs(current['margin_codes'] - row['margin_codes']))


def interference(entries, designs, raw):
    for row in entries:
        if row['minimum'] != .25:
            continue
        name, level, scale, index = (row[key] for key in ('plan', 'level', 'scale', 'fixture'))
        sampled = raw[f'{name}_{level}_{scale}_matrix'][index]
        matrix = sampled * designs[name].program.signs[:, None]
        limits = raw[name + '_limits'][0]
        own = np.diag(matrix[:, :4])
        off = abs(matrix)
        off[AGES, AGES] = 0.
        recent = off[:, :4].sum(axis=1)
        middle = off[:, 4:32].sum(axis=1)
        old = off[:, 32:].sum(axis=1)
        effects = {}
        for label, interference_sum in (('actual', recent + middle + old), ('only_recent', recent),
                                        ('only_older', middle + old), ('alone', np.zeros(4))):
            error = interference_sum + NOISE + row['extra']
            empty = limits + .5 - error * CODES
            present = (.25 * own - error) * CODES - limits - .5
            effects[label] = np.minimum(empty, present)
        if abs(effects['actual'].min() - row['margin_codes']) > 1e-8:
            raise ValueError('interference decomposition changed the reader')
        for age in AGES:
            yield dict(plan=name, level=level, scale=scale, fixture=index, age=age,
                       limiting=int(row['age'] == age), kind=row['kind'], peak_age=off[age].argmax(),
                       peak=off[age].max(), own=own[age], recent=recent[age], middle=middle[age], old=old[age],
                       **{key: values[age] for key, values in effects.items()})


def breakdown(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row['plan'], row['level'], row['scale'], row['fixture']].append(row)
    settings = defaultdict(list)
    for (plan, level, scale, _), group in groups.items():
        if len(group) != 4 or sum(row['limiting'] for row in group) != 1:
            raise ValueError('incomplete leakage trial')
        record = {name: int(min(row[name] for row in group) > 0.) for name in
                  ('actual', 'only_recent', 'only_older', 'alone')}
        worst, = [row for row in group if row['limiting']]
        settings[plan, level, scale].append(dict(**record, age=worst['age'], kind=worst['kind'],
                                               peak_age=worst['peak_age']))
    for (plan, level, scale), group in settings.items():
        failed = [row for row in group if not row['actual']]
        yield dict(plan=plan, level=level, scale=scale, fixtures=len(group),
                   **{key: sum(row[key] for row in group) for key in ('actual', 'only_recent', 'only_older', 'alone')},
                   empty=sum(row['kind'] == 0 for row in failed), present=sum(row['kind'] == 1 for row in failed),
                   peak_older=sum(row['peak_age'] >= 4 for row in failed),
                   **{f'age{age}': sum(row['age'] == age for row in failed) for age in AGES})