"""R310. Validate the frozen phase choices on direct evaluations at jittered times."""

from collections import defaultdict

import numpy as np

from analysis.cassette_presignal import EARLY, POST
from analysis.cassette_presignal_validation import TOTALS
from analysis.cassette_synchrony import Pair
from analysis.cassette_synchrony_challenge import Shot, assemblies, sample_plate, sample_times, shape_check
from analysis.cassette_synchrony_reader import pickup
from analysis.cassette_synchrony_turn import assemble, dual, individual
from simulations.cassette_synchrony import DOSES, installed


COUNT = 128
SEEDS = (20261248, 20261249, 20261250, 20261251)
JITTER_SEED = 20261252
JITTER = (0., .05, .25)
GRIDS = dict(shared=(0, 0), drifting=(0, 1), jitter50=(2, 3), jitter250=(4, 5))


def grids(clocks, unit_jitter):
    baseline = sample_times(np.r_[EARLY, POST], clocks[2:])
    seconds = np.vstack([baseline + level * 1e-6 * unit_jitter for level in JITTER])
    return seconds[:, :len(EARLY)], seconds[:, len(EARLY):]


def challenge(count=COUNT):
    generator = np.random.default_rng(JITTER_SEED)
    records, metadata, jitter = [], [], []
    for details, field, profile, settings, changed, gains, clocks in assemblies(count, SEEDS):
        noise = generator.uniform(-1., 1., (2, len(EARLY) + len(POST)))
        actual, rotation = installed(field, profile, DOSES[-1])
        details.update(shape_check(field, actual, rotation, profile, DOSES[-1]))
        metadata.append(details)
        jitter.append(noise)
        records.append(sample_plate(actual, settings, changed, gains, *grids(clocks, noise)))
        if len(records) % 32 == 0:
            print('unseen clocks', len(records), flush=True)
    return metadata, np.stack(jitter), Shot(*(np.stack(values) for values in zip(*records)))


def matched(shot, clock):
    indices = GRIDS[clock]
    return Pair(shot.installed, pickup(shot.early, indices), shot.calibration, pickup(shot.observed, indices))


def validate(shot):
    first = shot.first()
    for signed in (True, False):
        for placement, rule, schedule, single, model, sensitivity in assemble(signed):
            info = dict(points=1 if signed else 2, rule=rule, slots=' '.join(map(str, schedule.first % 16)),
                        sensitivity=sensitivity)
            for clock, (left, _) in GRIDS.items():
                if clock != 'shared':
                    data = first._replace(observed=first.observed[:, [0, left // 2]])
                    for row in individual(data, schedule, single, placement):
                        yield dict(clock=clock, **info, **row)
                if not placement:
                    for row in dual(matched(shot, clock), model, schedule):
                        yield dict(clock=clock, **info, **row)


def totals(records, keys):
    groups = defaultdict(list)
    for row in records:
        groups[tuple(row[key] for key in keys)].append(row)
    for identity, group in groups.items():
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('fixture repeated within one condition')
        yield dict(**dict(zip(keys, identity)), fixtures=len(group), samples=group[0]['samples'],
                   windows=sum(row['correct'] == 5 and not row['clipped'] for row in group),
                   robust=sum(row['certified'] == 5 and not row['clipped'] for row in group),
                   lower=min(row['lower'] for row in group), max_gain=max(row['gain'] for row in group),
                   **{key: sum(row[key] for row in group) for key in TOTALS})