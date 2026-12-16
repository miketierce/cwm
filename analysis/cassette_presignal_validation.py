"""R299. Freeze the one- and two-channel choices against a disjoint simulation cohort."""

from collections import defaultdict

import numpy as np

from analysis.cassette_presignal_aperture import FIELDS, STRIDES, banks, sweep
from analysis.cassette_presignal_challenge import cohort
from analysis.cassette_presignal_direct import direct
from analysis.cassette_presignal_mirror import PAIRS, compare, second


COUNT = 192
PRIMARY_SEED = 20261241
MIRROR_SEED = 20261242
CLOCK_SEED = 20261243
CONTROL = (('joint', 9), ('time_joint', 9), ('time_split', 9))
TOTALS = ('cases', 'correct', 'certified', 'false', 'missed', 'wrong', 'ties', 'clipped')


def fixtures(count=COUNT):
    delays = np.random.default_rng(CLOCK_SEED).uniform(-1., 1., count)
    initial, samples = cohort(count, PRIMARY_SEED, delays)
    mirrors, other = second(count, PRIMARY_SEED, MIRROR_SEED, delays)
    for index, row in enumerate(initial):
        row.update(delay_us=delays[index], **{'second_' + key: value for key, value in mirrors[index].items()
                                             if key != 'fixture'})
    return initial, samples, other


def readings(samples, other, raw, columns):
    for row in sweep(samples, other, raw, columns):
        delay = row.pop('delay_us')
        yield dict(clock='shared' if delay else 'zero', **row)
    mismatched = other._replace(observed=other.observed[:, ::-1])
    for stride in STRIDES:
        model = banks(raw, stride)[0]
        for method, rule in (('stacked', 'split'), ('bridge9', 'phase')):
            for row in compare(samples, mismatched, (12,), (rule,), model, stride, {method: PAIRS[method]}):
                yield dict(clock='first' if row['delay_us'] else 'second', method=method, bits=12, stride=stride,
                           sites=2, samples=row['samples'], clipped=row['clipped'], **{key: row[key] for key in FIELDS})


def controls(samples, raw, secant):
    for row in direct(samples, raw, secant, plans=CONTROL):
        delay = row.pop('delay_us')
        yield dict(clock='shared' if delay else 'zero', **row)


def window_summary(records, alternatives):
    grouped = defaultdict(list)
    for row in records:
        key = row['method'], row['clock'], row['stride'], row['bits']
        grouped[key].append(row)
    for (method, clock, stride, bits), group in grouped.items():
        first = group[0]
        yield dict(method=method, clock=clock, stride=stride, bits=bits, samples=first['samples'], sites=first['sites'],
                   fixtures=len(group), windows=sum(row['correct'] == 5 and not row['clipped'] for row in group),
                   robust=sum(row['certified'] == 5 and not row['clipped'] for row in group),
                   lower=min(row['lower'] for row in group), **{key: sum(row[key] for row in group) for key in TOTALS})
    for row in alternatives:
        answers = np.fromstring(row['answers'], dtype=int, sep=' ').reshape(-1, 5)
        passes = np.fromstring(row['passed'], dtype=int, sep=' ').reshape(-1, 5)
        clean = (answers == [4, 0, 1, 2, 3]).all(axis=1)
        yield dict(method=row['placement'] + '_' + row['method'], clock=row['clock'], stride=row['stride'],
                   bits=row['bits'], samples=row['samples'], sites=1, fixtures=len(answers),
                   windows=int(clean.sum()) if not row['clipped'] else 0,
                   robust=int(passes.all(axis=1).sum()) if not row['clipped'] else 0,
                   lower=row['lower'], **{key: row[key] for key in TOTALS})