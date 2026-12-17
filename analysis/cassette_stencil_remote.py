"""R364. Account for the far end of the otherwise matched three-port rail."""

from collections import defaultdict

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous import bound
from analysis.cassette_stencil_echo import TARGET
from analysis.cassette_stencil_service import Observation, assess, direct, factors, paired, rail
from analysis.cassette_stencil_validation import LIMIT, STEPS, cohort
from simulations.cassette_flight import WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import TICK
from simulations.cassette_stencil_rail import closed, returns


MARGINS = (2, 8, 13, 26, 52, 72, 96, 108, 110, 112, 116, 120, 128, 144, 192, 256)
TEST = dict(matched=0, short=26, edge=112, long=144, peak=-1)
COUNT = 48
SEEDS = (20261272, 20261273, 20261274)
SUPPORT_SEED = 20261275


def fixtures(count=COUNT):
    return list(cohort(count, SEEDS, SUPPORT_SEED))


def propagation(plan, device, margin, cutoff, steps):
    if not margin:
        return next(returns(device, [plan.pulses()], cutoff, steps))
    length = plan.rail.sites[2] + margin * TICK
    return closed(device, length, plan.pulses(), cutoff, steps)


def evaluate(install, live, history, noise):
    peak = max(install.peak, live.peak)
    scheduled = max(np.linalg.norm(record.matrix, ord=np.inf) for record in (install, live)) + NOISE
    row = dict(latest_us=live.latest_us, peak=peak, scheduled=scheduled, overload=int(peak >= LIMIT),
               schedule_overload=int(scheduled >= LIMIT), nominal=bound(live.matrix, live.inverse, TARGET).max(),
               minimum=None, factor=None, maximum=None, corner=None, realized=None, upper=None,
               served=0, failed=0, correct=None)
    if scheduled < LIMIT:
        scales, _ = factors(live.inverse, install.matrix)
        capture = adc(live.matrix @ history + noise[live.indices])
        audit, _ = assess(live.inverse, live.matrix, scales, capture, history)
        row.update({key: value for key, value in audit.items() if key in row})
        if row['overload'] or row['latest_us'] > 1000.:
            row['served'] = 0
    return row


def scan(plan):
    reference = None
    for margin in (0, *MARGINS):
        wave = propagation(plan, plan.rail, margin, LOWPASS, 512)
        times = plan.times()
        values = plan.combine(wave.sample(np.r_[times, SAMPLES]))
        if reference is None:
            reference = values
        matrix = values[:len(times)]
        peak = np.linalg.norm(values, ord=np.inf) + NOISE
        record = Observation(plan.inverse, matrix, peak, (WAKE + times.max()) * 1e6, np.arange(len(times)))
        audit = evaluate(record, record, np.zeros(len(TARGET[0])), np.zeros(len(times)))
        yield dict(margin=margin, length_mm=1e3 * (plan.rail.sites[2] + margin * TICK),
                   first_tick=74 + 2 * margin - 256 if margin else None,
                   change=np.linalg.norm(matrix - reference[:len(times)], ord=np.inf),
                   guard_change=np.linalg.norm(values - reference, ord=np.inf), **audit), values


def measurements(case, plan, margin, steps=STEPS):
    for live in (False, True):
        if margin < 0:
            yield direct(case, live, 2.)
        else:
            device, ratio = rail(case, 1, live, plan.rail)
            cutoff = LOWPASS * (1 + case.errors(live).cutoff)
            wave = propagation(plan, device, margin, cutoff, steps)
            yield paired(case, live, plan, wave, ratio)


def check(cases, plan):
    records, raw = [], defaultdict(list)
    for case in cases:
        for name, margin in TEST.items():
            reference, current = measurements(case, plan, margin)
            raw[name + '_install'].append(reference.matrix)
            raw[name + '_matrix'].append(current.matrix)
            if not raw[name + '_inverse']:
                raw[name + '_inverse'].append(current.inverse)
                raw[name + '_indices'].append(current.indices)
            result = evaluate(reference, current, case.history, case.noise)
            records.append(dict(fixture=case.index, plan=name, margin=margin, **result))
        if (case.index + 1) % 24 == 0:
            print('finite three-port', case.index + 1, flush=True)
    return records, {name: np.stack(values) for name, values in raw.items()}


def summary(entries):
    for name, margin in TEST.items():
        rows = [row for row in entries if row['plan'] == name]
        valid = [row for row in rows if row['upper'] is not None]
        yield dict(plan=name, margin=margin, fixtures=len(rows), served=sum(row['served'] for row in rows),
                   failed=sum(row['failed'] for row in rows), overloaded=sum(row['overload'] for row in rows),
                   schedule_overload=sum(row['schedule_overload'] for row in rows), tested=len(valid),
                   peak=max(row['peak'] for row in rows), scheduled=max(row['scheduled'] for row in rows),
                   worst=max((row['upper'] for row in valid), default=None))


def refine(cases, plan, entries):
    group = [row for row in entries if row['plan'] == 'long' and row['upper'] is not None]
    nearest = min(group, key=lambda row: abs(row['upper'] - TOLERANCE))
    worst = max(group, key=lambda row: row['upper'])
    for reason, row in (('nearest', nearest), ('worst', worst)):
        case = cases[row['fixture']]
        first, last = measurements(case, plan, row['margin'], STEPS * 2)
        result = evaluate(first, last, case.history, case.noise)
        if result['served'] != row['served'] or abs(result['upper'] - row['upper']) > 1e-6:
            raise ValueError('finite end changed with density')
        yield dict(fixture=case.index, reason=reason, original=row['upper'], refined=result['upper'],
                   change=abs(result['upper'] - row['upper']), same=1)