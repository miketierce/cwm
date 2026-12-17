"""R413-R414. An unsigned edge, three older signs and the delayed current hit."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_live as live
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_strike as strike
from analysis import cassette_fiducial_width as width
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_validation import LEVELS, RATES
from simulations.cassette_cyclefold import STEPS
from simulations.cassette_flight import RATE


SEEDS = tuple(range(20261335, 20261342))
JITTER_SEED = 20261342
PICKS = np.r_[edge.READER.picks[:3], 33]
LEVELS_ADC = np.r_[edge.READER.levels[:3], 0]
TIMES = (np.arange(34) + .5) / RATE
TARGETS = np.array([0, 1, 2, 4])


def assess(intervals, extra, wake, times):
    lower, upper = intervals['lower'], intervals['upper']
    maximum = np.maximum(abs(lower), abs(upper))
    guard = maximum.sum(axis=1) + fid.NOISE + extra
    own = lower[PICKS, TARGETS]
    other = guard[PICKS] - maximum[PICKS, TARGETS]
    present = fid.CODES * (np.minimum(own * fid.MINIMUM, own) - other) - LEVELS_ADC - .5
    empty = LEVELS_ADC[:3] + .5 - fid.CODES * other[:3]
    margins = np.minimum(empty, present[:3])
    limiting = margins.argmin()
    early_peak, peak = guard[:29].max(), guard.max()
    early = (wake + times[PICKS[0]]) * 1e6 + live.ERROR_US
    latest = (wake + times[PICKS[-1]]) * 1e6 + live.ERROR_US
    passed = int(early_peak < fid.RANGE and margins.min() > 0. and early <= 1000.)
    signed = int(passed and peak < fid.RANGE and present[3] > 0. and latest <= 1000.)
    return dict(extra=extra, early_us=early, latest_us=latest, early_peak=early_peak, peak=peak,
                overload=int(early_peak >= fid.RANGE), late_denied=int(peak >= fid.RANGE),
                trigger_early=maximum[PICKS[:3], 4].max(), trigger_late=own[3],
                late_other=other[3], sign_margin=present[3], age=int(limiting),
                present=int(present[limiting] <= empty[limiting]), margin_codes=margins.min(),
                one=int(early_peak < fid.RANGE and margins[0] > 0.),
                two=int(early_peak < fid.RANGE and margins[:2].min() > 0.), passed=passed, signed=signed)


def nominal():
    for steps in (STEPS, 2 * STEPS):
        (row, intervals), = width.challenge(steps, times=TIMES, divisions=(1,))
        yield dict(steps=steps, **assess(intervals, row['extra'], loss.WAKE, TIMES)), intervals


def adverse(row, pulses, starts, times, edge_gain):
    error = edge.crossing(edge.THRESHOLD, 1., 1., edge_gain, 0.) - edge.ADVANCE_US
    for offset in (0., -live.SPREAD, live.SPREAD):
        bank = strike.strike_bank(pulses, strike.RATIOS, live.SPREAD, offset, error, row['wake'],
                                  times, row['gain'], starts)
        bank[:, :, 4] = bank[4, :, 4]
        choices, history, selected = fid.adverse(bank, edge.READER.picks, row, False)
        choices[4] = 4
        noise = np.zeros(4)
        noise[row['age']] = fid.NOISE * (-1. if row['present'] else 1.)
        noise[3] = -np.sign(history[4]) * fid.NOISE
        digits = np.rint(fid.CODES * (selected[PICKS] @ history + noise)).astype(int)
        decoded = np.sign(digits) * (abs(digits) > LEVELS_ADC)
        failed = not np.array_equal(decoded[:3], np.sign(history[:3]))
        wrong = decoded[3] != np.sign(history[4])
        if (failed and row['passed']) or (wrong and row['sign_margin'] > 0.):
            raise ValueError('delayed observation contradicted envelope')
        if failed or row['passed']:
            break
    row.update(failed=int(failed and not row['overload']), wrong=int(wrong and not row['late_denied']),
               offset_us=offset, edge_us=error)
    return dict(history=history, choices=choices, selected=selected[PICKS], noise=noise, digits=digits)


def evaluate(record, level, extra_times, scales=RATES, full=False, steps=STEPS):
    observed = live.observe(record, level, scales, full, steps, extra_times)
    for info, intervals, pulses, starts, times, edge_gain, extra in observed:
        row = dict(**info, **assess(intervals, extra, info['wake'], times))
        proof = adverse(row, pulses, starts, times, edge_gain)
        if (np.any(proof['selected'] > intervals['upper'][PICKS] + 1e-11)
                or np.any(proof['selected'] < intervals['lower'][PICKS] - 1e-11)):
            raise ValueError('delayed observation escaped the bounds')
        yield row, dict(starts=starts, times=times, **intervals, **proof)


def extensions(count):
    jitter = np.random.default_rng(JITTER_SEED).uniform(-.05, .05, (count, 5))
    return TIMES[29:] + jitter * 1e-6


def validate(records, extra_times):
    rows, controls, arrays = [], [], {}
    for record in records:
        index = record.fixture.index
        controls.extend(live.direct(record))
        for level in LEVELS:
            for row, proof in evaluate(record, level, extra_times[index]):
                archive = arrays.setdefault(f"return_{level}_{row['scale']}", {})
                archive.update({f'{index}_{key}': value for key, value in proof.items()})
                rows.append(row)
        if (index + 1) % 12 == 0:
            print('late direction assemblies', index + 1, flush=True)
    return rows, controls, arrays


def summary(rows):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if (row['level'], row['scale']) == (level, scale)]
        totals = {key: sum(row[key] for row in group) for key in (
            'one', 'two', 'passed', 'failed', 'overload', 'signed', 'wrong', 'late_denied')}
        yield dict(level=level, scale=scale, fixtures=len(group), **totals,
                   unresolved=len(group) - totals['passed'] - totals['failed'] - totals['overload'],
                   worst=min(row['margin_codes'] for row in group), sign=min(row['sign_margin'] for row in group),
                   weakest_late=min(row['trigger_late'] for row in group),
                   **{key: max(row[key] for row in group) for key in (
                       'early_us', 'latest_us', 'early_peak', 'peak', 'trigger_early', 'late_other')})


def refine(records, extra_times, rows, arrays):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if (row['level'], row['scale']) == (level, scale)]
        for label in ('early', 'full'):
            margins = np.array([row['margin_codes'] for row in group])
            if label == 'full':
                margins = np.minimum(margins, [min(row['sign_margin'], (fid.RANGE - row['peak']) * fid.CODES)
                                               for row in group])
            for reason, position in (('closest', abs(margins).argmin()), ('worst', margins.argmin())):
                old = group[position]
                index = old['fixture']
                (row, proof), = evaluate(records[index], level, extra_times[index], (scale,), True, 2 * STEPS)
                original = arrays[f'return_{level}_{scale}'][f'{index}_selected']
                delta = np.linalg.norm(proof['selected'][:, :old['laps']] - original, ord=np.inf)
                if delta > ALLOWANCE or any(old[key] != row[key] for key in ('passed', 'signed', 'failed')):
                    raise ValueError('delayed reader changed on refinement')
                yield dict(service=label, reason=reason, aggregate=delta, original=old['margin_codes'], **row)