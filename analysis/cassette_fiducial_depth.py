"""R412. Separate slot depth and shared-trigger conservatism without changing the decoder."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_live as live
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_strike as strike
from analysis import cassette_fiducial_width as width
from analysis.cassette_cyclefold_validation import LEVELS, RATES, pickup
from analysis.cassette_thirdlook_design import hardware
from simulations.cassette_fiducial import kernel


def previous(rows, arrays):
    reader = edge.READER
    for row in rows:
        data = arrays[f"live_{row['level']}_{row['scale']}"]
        key = f"{row['fixture']}_"
        lower, upper = (data[key + field][reader.picks] for field in ('lower', 'upper'))
        maximum = np.maximum(abs(lower), abs(upper))
        maximum[fid.AGES, fid.AGES] = 0.
        own = np.diag(lower)
        other = maximum.sum(axis=1) + fid.NOISE + row['extra']
        empty = reader.levels + .5 - fid.CODES * other
        present = fid.CODES * (np.minimum(own * fid.MINIMUM, own) - other) - reader.levels - .5
        digits = data[key + 'digits']
        decoded = np.sign(digits) * (abs(digits) > reader.levels)
        target = np.sign(data[key + 'history'][:4])
        margins = np.minimum(empty, present)
        if abs(margins.min() - row['margin_codes']) > 1e-8:
            raise ValueError('age decomposition changed word margin')
        for index, values in enumerate(maximum):
            peak = values.argmax()
            yield dict(level=row['level'], scale=row['scale'], fixture=row['fixture'], age=index + 1,
                       own=own[index], empty=empty[index], present=present[index], margin_codes=margins[index],
                       trigger=values[4], recent=values[:4].sum(), middle=values[5:10].sum(), old=values[10:].sum(),
                       rival=strike.ORDER[peak], strongest=values[peak], actual=target[index], decoded=decoded[index],
                       passed=int(not row['overload'] and margins[:index + 1].min() > 0.),
                       failed=int(not row['overload'] and np.any(target[:index + 1] != decoded[:index + 1])))


def summary(rows):
    for level, scale, age in product(LEVELS, RATES, range(1, 5)):
        group = [row for row in rows if (row['level'], row['scale'], row['age']) == (level, scale, age)]
        yield dict(level=level, scale=scale, depth=age, fixtures=len(group),
                   passed=sum(row['passed'] for row in group), failed=sum(row['failed'] for row in group),
                   isolated=sum(row['margin_codes'] > 0. for row in group),
                   worst=min(row['margin_codes'] for row in group),
                   empty=min(row['empty'] for row in group), present=min(row['present'] for row in group))


def cells(grid):
    for index in range(6):
        choices = slice(2 * index, 2 * index + 11)
        lower = grid['lower'][choices].min(axis=0)
        upper = grid['upper'][choices].max(axis=0)
        lower[:, 4] = grid['lower'][:, :, 4].min(axis=0)
        upper[:, 4] = grid['upper'][:, :, 4].max(axis=0)
        yield dict(grid, lower=lower, upper=upper)


def adverse(guide, record, row, starts, times):
    pulses = {ratio: guide.impulse('half', strike.DURATION * ratio) for ratio in strike.RATIOS}
    gain = pickup(record, True)[0]
    reader = edge.READER
    trials = []
    for strength, direction, offset in product((1., fid.MINIMUM), (-1., 1.), strike.shifts(live.SPREAD)):
        noise = -direction * edge.EDGE_ERROR
        residual = (edge.crossing(edge.THRESHOLD, 1., strength, gain, noise)
                    + direction * edge.APERTURE_US - edge.ADVANCE_US)
        bank = strike.strike_bank(pulses, strike.RATIOS, live.SPREAD, offset, residual, row['wake'],
                                  times, row['gain'], starts)
        bank[:, :, 4] = strength * bank[4, :, 4]
        result, proof = fid.evaluate(bank, row['extra'], picks=reader.picks, limits=reader.levels)
        proof['choices'][4] = 4
        proof['history'][4] *= strength
        proof['selected'][:, 4] /= strength
        trials.append((dict(strength=strength, direction=direction, offset_us=offset, edge_us=residual,
                            failed=result['failed'], example_margin=result['margin_codes']), proof))
        if result['failed']:
            break
    return min(trials, key=lambda trial: (-trial[0]['failed'], trial[0]['example_margin']))


def resolve(record, row):
    segment, _ = hardware(record, row['level'], loss.device(*edge.NOMINEE))
    guide = kernel(segment, row['cutoff'], window=row['window'])
    starts = live.clock(record, row['scale'])[:row['laps']]
    times = pickup(record, True)[3]
    grid, = width.timing_hulls(guide, 32, 2, row['gain'], row['wake'], times, [starts])
    split = list(cells(grid))
    checked = [width.certify(interval, row['extra']) for interval in split]
    trial, proof = adverse(guide, record, row, starts, times)
    passed = min(item['passed'] for item in checked)
    if passed and trial['failed']:
        raise ValueError('physical witness contradicts shared timing bound')
    results = dict(fixture=row['fixture'], level=row['level'], scale=row['scale'], original=row['margin_codes'],
                   margin_codes=min(item['margin_codes'] for item in checked), peak=max(item['peak'] for item in checked),
                   passed=passed, unresolved=int(not (passed or trial['failed'])), **trial)
    proof.update({key: np.stack([interval[key] for interval in split]) for key in ('lower', 'upper')})
    return results, proof