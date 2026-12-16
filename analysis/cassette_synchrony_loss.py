"""R311. Audit the discarded one-dimensional signal and split its two jobs."""

import numpy as np

from analysis.cassette_innovation import LABEL_EMPTY, counts
from analysis.cassette_innovation_challenge import TRUTH
from analysis.cassette_innovation_cone import binary
from analysis.cassette_presignal_mirror import signed_location
from analysis.cassette_synchrony_reader import decoder, early_read
from analysis.cassette_synchrony_turn import assemble
from analysis.cassette_synchrony_validation import GRIDS, matched
from simulations.cassette_frame_null import unit


def energy(values, direction):
    total = np.sum(abs(values) ** 2)
    lost = np.sum((values @ unit(direction).conj()).real ** 2)
    return total, lost


def audit(shot):
    for placement, rule, schedule, _, model, _ in assemble(True):
        if placement:
            continue
        for index in range(len(shot.observed)):
            blank, _ = schedule.measure(shot.calibration[index], 12)
            mapping, _, _, _, _ = decoder(model, blank, 'bridge')
            signed = {}
            for clock in ('shared', 'drifting', 'jitter250'):
                left, right = GRIDS[clock]
                pair = np.stack((shot.observed[index, 0, left], shot.observed[index, 1, right]))
                values, _ = schedule.measure(pair, 12)
                signed[clock] = (np.column_stack(values) @ mapping.T)[:, 1:]
            data = signed['drifting']
            for kind, values in (('time', data[0] - signed['shared'][0]),
                                 ('jitter', signed['jitter250'][0] - data[0]),
                                 ('load', data[1:] - data[0])):
                total, lost = energy(values, model.slope)
                yield dict(rule=rule, fixture=index, kind=kind, total=total, removed=lost)


def hybrids(shot):
    for placement, rule, schedule, _, model, _ in assemble(True):
        if placement:
            continue
        for clock in GRIDS:
            pair = matched(shot, clock)
            for index in range(len(shot.observed)):
                blank, clipped = schedule.measure(pair.calibration[index], 12)
                observed, overload = schedule.measure(pair.observed[index], 12)
                signals = np.column_stack(observed)
                mapping, rays, _, gain, _ = decoder(model, blank, 'late_null')
                detected, presence = binary(signals @ mapping.T, TRUTH, rays)
                for method in ('bridge', 'affine12'):
                    intact, templates, delta, cost, _ = decoder(model, blank, method)
                    values = signals @ intact.T
                    extra = 0
                    if method == 'affine12':
                        estimate, extra = early_read(pair.installed[index], pair.early[index], method, model.taps[method])
                        values += delta @ estimate
                    sites, location = signed_location(values, templates)
                    answers = np.where(detected == 1, sites, np.where(detected == 0, LABEL_EMPTY, -1))
                    result = counts(answers, np.minimum(presence / gain, location / cost), TRUTH, 1.)
                    yield dict(rule=rule, clock=clock, method=method, fixture=index, detection_gain=gain,
                               location_gain=cost, clipped=clipped + overload + extra,
                               samples=18 if method == 'bridge' else 42, **result)