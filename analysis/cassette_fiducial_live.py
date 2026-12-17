"""R411. Unseen assemblies, continuous contact envelopes and achievable examples."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_strike as strike
from analysis import cassette_fiducial_width as width
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_validation import LEVELS, RATES, pickup
from analysis.cassette_thirdlook_design import hardware
from analysis.cassette_thirdlook_walk import extent
from simulations.cassette_cyclefold import LAPS, STEPS, WINDOW, decay
from simulations.cassette_fiducial import kernel, truncation
from simulations.cassette_flight import WAKE


SEEDS = tuple(range(20261328, 20261335))
SPREAD = 2.
ERROR_US = 1.


def clock(record, scale):
    wander = np.r_[0., np.cumsum(record.interval_us)] * 1e-6
    return -fid.HISTORY * record.interval(scale) - wander


def direct(record):
    gain, _, wake, times = pickup(record, True)
    if not .98 <= gain <= 1.02:
        raise ValueError('uncovered trigger gain')
    for scale in RATES:
        spacing = record.interval(scale) + np.array([-.25, .25]) * 1e-6
        rows = strike.event_controls(edge.READER, strike.RATIOS, SPREAD, ERROR_US, gain, clock(record, scale),
                                     spacing, wake - WAKE, times, edge.APERTURE_US * 1e-6)
        for row in rows:
            stale = row['gap_us'] - max(strike.RATIOS) * strike.DURATION * 1e6
            row['passed'] = int(row['passed'] and stale > 0.)
            yield dict(fixture=record.fixture.index, scale=scale, gain=gain, stale_us=stale,
                       polarity_pass=int(stale > 0. and edge.THRESHOLD > edge.EDGE_ERROR), **row)


def example(pulses, starts, wake, times, gain, edge_gain, extra):
    residual = edge.crossing(edge.THRESHOLD, 1., 1., edge_gain, 0.) - edge.ADVANCE_US
    reader = edge.READER
    trials = []
    for offset in (0., -SPREAD, SPREAD):
        bank = strike.strike_bank(pulses, strike.RATIOS, SPREAD, offset, residual, wake, times, gain, starts)
        bank[:, :, 4] = bank[4, :, 4]
        result, proof = fid.evaluate(bank, extra, picks=reader.picks, limits=reader.levels)
        proof['choices'][4] = 4
        trials.append((dict(offset_us=offset, edge_us=residual, **result), proof))
        if result['failed']:
            break
    return min(trials, key=lambda trial: (-trial[0]['failed'], trial[0]['margin_codes']))


def observe(record, level, scales, full, steps, extension=()):
    segment, ratio = hardware(record, level, loss.device(*edge.NOMINEE))
    edge_gain, cutoff, baseline, times = pickup(record, True)
    times = np.concatenate((times, extension))
    wake = loss.WAKE + baseline - WAKE
    gain = edge_gain * ratio * fid.GAIN
    shortest = [record.interval(scale) - .25e-6 for scale in scales]
    laps, window = (LAPS, WINDOW) if full else extent(decay(segment), min(shortest))
    clocks = [clock(record, scale)[:laps] for scale in scales]
    guide = kernel(segment, cutoff, steps, window)
    pulses = {factor: guide.impulse('half', strike.DURATION * factor) for factor in strike.RATIOS}
    count = {STEPS: 32, 2 * STEPS: 48}[steps]
    results = width.paired(guide, count, 1, gain, wake, times, clocks)
    for scale, spacing, starts, intervals in zip(scales, shortest, clocks, results):
        older = truncation(segment, 5e-6 + strike.DURATION * max(strike.RATIOS),
                           strike.DURATION / (2 * min(strike.RATIOS)), spacing, wake, laps, window)
        extra = gain * (older + ALLOWANCE)
        info = dict(fixture=record.fixture.index, level=level, scale=scale, laps=laps, window=window,
                    gain=gain, cutoff=cutoff, wake=wake, tail=older * gain)
        yield info, intervals, pulses, starts, times, edge_gain, extra


def evaluate(record, level, scales=RATES, full=False, steps=STEPS):
    for info, intervals, pulses, starts, times, edge_gain, extra in observe(record, level, scales, full, steps):
        wake, gain = info['wake'], info['gain']
        trial = width.certify(intervals, extra)
        actual, proof = example(pulses, starts, wake, times, gain, edge_gain, extra)
        selected = proof['selected']
        lower, upper = (intervals[key][edge.READER.picks] for key in ('lower', 'upper'))
        if np.any(selected < lower - 1e-11) or np.any(selected > upper + 1e-11):
            raise ValueError('allowed strike outside duration enclosure')
        last = (wake + times[edge.READER.picks].max()) * 1e6 + ERROR_US
        if last > 1000. or actual['peak'] > trial['peak'] + 1e-10:
            raise ValueError('invalid service timing or range envelope')
        failed = int(not trial['overload'] and actual['failed'])
        if failed and trial['passed']:
            raise ValueError('witness contradicts enclosure')
        row = dict(**info, latest_us=last,
                   offset_us=actual['offset_us'], edge_us=actual['edge_us'], failed=failed,
                   unresolved=int(not (trial['passed'] or failed or trial['overload'])), **trial)
        yield row, dict(starts=starts, times=times, **intervals, **proof)


def validate(records):
    rows, controls, arrays = [], [], {}
    for record in records:
        controls.extend(direct(record))
        for level in LEVELS:
            for row, proof in evaluate(record, level):
                prefix = f"{row['fixture']}_"
                archive = arrays.setdefault(f"live_{level}_{row['scale']}", {})
                archive.update({prefix + name: value for name, value in proof.items()})
                rows.append(row)
        if (record.fixture.index + 1) % 12 == 0:
            print('strike assemblies', record.fixture.index + 1, flush=True)
    return rows, controls, arrays


def summarize(rows):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if (row['level'], row['scale']) == (level, scale)]
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('duplicate assembly')
        margins = [row['margin_codes'] for row in group]
        yield dict(level=level, scale=scale, fixtures=len(group), median=np.median(margins),
                   worst=min(margins), best=max(margins), peak=max(row['peak'] for row in group),
                   latest_us=max(row['latest_us'] for row in group),
                   **{key: sum(row[key] for row in group) for key in ('passed', 'failed', 'overload', 'unresolved')},
                   **{f'age{age + 1}': sum(row['age'] == age and not row['passed'] for row in group)
                      for age in range(4)})


def refine(records, rows, arrays):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if (row['level'], row['scale']) == (level, scale)]
        closest = min(group, key=lambda item: abs(item['margin_codes']))
        worst = min(group, key=lambda item: item['margin_codes'])
        for label, original in (('closest', closest), ('worst', worst)):
            index = original['fixture']
            original_sample = arrays[f'live_{level}_{scale}'][f'{index}_selected']
            for steps in (STEPS, 2 * STEPS):
                (row, proof), = evaluate(records[index], level, (scale,), True, steps)
                common = proof['selected'][:, :original['laps']]
                delta = np.linalg.norm(common - original_sample, ord=np.inf)
                if row['offset_us'] != original['offset_us'] or delta > ALLOWANCE:
                    raise ValueError('physical example changed on full history')
                if row['passed'] != original['passed'] or row['failed'] != original['failed']:
                    raise ValueError('field decision changed on full history')
                yield dict(reason=label, steps=steps, original=original['margin_codes'], aggregate=delta, **row)