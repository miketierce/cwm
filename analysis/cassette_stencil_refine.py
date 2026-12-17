"""R361. Numerical resolution and signed witnesses for insufficient sampling."""

import numpy as np

from analysis.cassette_flight import TOLERANCE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_pilot import calibrated
from analysis.cassette_rendezvous_return import MULTIPLIERS
from analysis.cassette_stencil_bin import missing
from analysis.cassette_stencil_service import assess, factors, observations
from analysis.cassette_stencil_validation import LIMIT, STEPS, pinned, programs


def omissions(raw):
    for name in ('balance', 'independent'):
        for level in MULTIPLIERS:
            for fixture, matrix in enumerate(raw[f'{name}_{level}_matrix']):
                for row, history in missing(matrix):
                    yield dict(plan=name, level=level, fixture=fixture, **row), history


def updated(case, name, level, pins, segments, plans, steps):
    if name == 'shape':
        reference, live = (pinned(case, level, active, pins, steps)[2][name] for active in (False, True))
        result, _, _ = calibrated(live[0].inverse, reference[1], live[1], 1, case.history, case.noise[:4])
        return result, max(reference[-1], live[-1]), live[2]
    segment = {name: segments[name]} if name in segments else {}
    rail = {name: plans[name]} if name in plans else {}
    reference, live = (observations(case, level, active, segment, rail, steps)[name] for active in (False, True))
    scales, _ = factors(live.inverse, reference.matrix)
    codes = adc(live.matrix @ case.history + case.noise[live.indices])
    result, _ = assess(live.inverse, live.matrix, scales, codes, case.history)
    return result, max(reference.peak, live.peak), live.latest_us


def refine(cases, lag, service, segments, plans):
    pins = programs()
    for name in ('shape', 'light', 'balance', 'independent'):
        records = lag if name == 'shape' else service
        for level in MULTIPLIERS:
            rows = [row for row in records if row['plan'] == name and row['level'] == level and row['pilots']]
            nearest = min(rows, key=lambda item: abs(item['upper'] - TOLERANCE))
            worst = max(rows, key=lambda item: item['upper'])
            for reason, row in (('nearest', nearest), ('worst', worst)):
                case = cases[row['fixture']]
                fine, peak, end = updated(case, name, level, pins, segments, plans, STEPS * 2)
                change = abs(fine['upper'] - row['upper'])
                same = (fine['served'] and peak < LIMIT and end <= 1000.) == bool(row['served'])
                if change > 1e-6 or not same:
                    raise ValueError('numerical resolution changed the result')
                yield dict(plan=name, fixture=case.index, level=level, reason=reason, original=row['upper'],
                           refined=fine['upper'], change=change, same=int(same), peak=peak,
                           factor_change=abs(row['factor'] - fine['factor']))