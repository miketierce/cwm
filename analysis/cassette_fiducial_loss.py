"""R408. Attenuate older returns while retaining four pre-trigger signs."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_strike as strike
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_thirdlook_notch import OFFSETS, translated
from analysis.cassette_thirdlook_walk import extent, layout
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, WINDOW, decay
from simulations.cassette_fiducial import kernel, truncation
from simulations.cassette_flight import RATE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


LOSSES = (90., 120., 150., 180., 210., 240.)
SOURCE = (.375, 120.)
TICKS = 10
WAKE = TICKS / RATE
PREVIOUS = strike.Reader(TICKS, np.array([26, 20, 12, 5]), np.array([149, 66, 51, 28]))


def device(offset, loss):
    return translated(layout(-7, 19, loss), offset)


def independent(segment, full=False, steps=STEPS, cutoff=LOWPASS, wake=WAKE, times=SAMPLES,
                gain=fid.GAIN, starts=-PERIOD * fid.HISTORY, spacing=PERIOD):
    laps, window = (LAPS, WINDOW) if full else extent(decay(segment), spacing)
    guide = kernel(segment, cutoff, steps, window)
    matrices = []
    for ratio in strike.RATIOS:
        pulse = guide.impulse('half', ratio * strike.DURATION)
        for delay in range(-5, 6):
            offsets = starts[strike.ORDER[:laps]] + delay * 1e-6
            offsets[4] = np.clip(delay, -1, 1) * 1e-6
            matrices.append(gain / ratio * pulse.sample(offsets, times, wake))
    older = truncation(segment, 5e-6 + strike.DURATION * max(strike.RATIOS),
                       strike.DURATION / (2 * min(strike.RATIOS)), spacing, wake, laps, window)
    return np.stack(matrices), gain * (ALLOWANCE + older)


def select(bank, extra):
    maximum = abs(bank).max(axis=0)
    own = bank[:, :, :4].min(axis=0)
    empty = maximum.sum(axis=1)[:, None] - maximum[:, :4] + extra + fid.NOISE
    floor = fid.MINIMUM * own - empty
    gap = np.where(own > 0., floor - empty, -np.inf)
    if not np.isfinite(gap.max(axis=0)).all():
        raise ValueError('no positive observation')
    picks = gap.argmax(axis=0)
    endpoints = np.rint(np.stack((empty, floor))[:, picks, fid.AGES] * fid.CODES)
    levels = (endpoints.sum(axis=0) // 2).astype(int)
    return strike.Reader(TICKS, picks, levels)


def assess(key, bank, extra, reader):
    edges, guard = fid.envelope(bank, reader.picks)
    row = fid.grade(edges, guard, reader.levels, extra + fid.NOISE)
    maximum = abs(bank[:, reader.picks]).max(axis=0)
    maximum[fid.AGES, fid.AGES] = 0.
    dominant = strike.ORDER[maximum.argmax(axis=1)]
    last = WAKE + SAMPLES[reader.picks].max()
    ordered = bool((np.diff(reader.picks) < 0).all())
    row['passed'] = int(row['passed'] and ordered and last <= .001 and row['margin_codes'] > 0.)
    return dict(offset=key[0], loss=key[1], turns=bank.shape[2], ordered=int(ordered), latest_us=last * 1e6,
                picks=' '.join(map(str, reader.picks)), levels=' '.join(map(str, reader.levels)), extra=extra,
                dominant=' '.join(map(str, dominant)), own=bank[:, reader.picks[3], 3].min(),
                eighth=maximum[3, 8], other=maximum[3].sum(), **row), np.vstack((edges, maximum[:, :4]))


def rank(record):
    return (-record['passed'], -record['margin_codes'], record['loss'], abs(record['offset'] - SOURCE[0]),
            record['latest_us'], record['offset'])


def grid():
    rows, details, programs = [], [], {}
    for key in product(OFFSETS, LOSSES):
        bank, extra = independent(device(*key))
        program = select(bank, extra)
        row, edges = assess(key, bank, extra, program)
        rows.append(row)
        details.append(edges)
        programs[key] = program
    selections = {'old': (SOURCE, PREVIOUS), 'new': (SOURCE, programs[SOURCE])}
    for label, keep in (('loss', 'offset'), ('offset', 'loss'), ('joint', None)):
        fixed = dict(zip(('offset', 'loss'), SOURCE))
        choice = min((row for row in rows if keep is None or row[keep] == fixed[keep]), key=rank)
        key = choice['offset'], choice['loss']
        selections[label] = (key, programs[key])
    return rows, np.stack(details), selections


def confirm(selections):
    checks, rows, proofs, banks = [], [], [], {}
    for key in dict.fromkeys(key for key, _ in selections.values()):
        segment = device(*key)
        bank, extra = independent(segment, full=True)
        pulses = strike.waves(segment)
        for name, (setting, reader) in selections.items():
            if key != setting:
                continue
            if name != 'old':
                fresh = select(bank, extra)
                if not (np.array_equal(fresh.picks, reader.picks) and np.array_equal(fresh.levels, reader.levels)):
                    raise ValueError('shortened transform changed the frozen schedule')
            result, _ = assess(key, bank, extra, reader)
            checks.append(dict(plan=name, **result))
            banks[name] = bank[:, reader.picks]
            for offset, pickoff in product(strike.shifts(2.), strike.shifts(1.)):
                actual = strike.strike_bank(pulses, strike.RATIOS, 2., offset, pickoff, WAKE)
                row, proof = fid.evaluate(actual, extra, picks=reader.picks, limits=reader.levels)
                if row['margin_codes'] < result['margin_codes'] - 1e-8 or row['peak'] > result['peak'] + 1e-10:
                    raise ValueError('joint scenario escaped independent envelope')
                rows.append(dict(plan=name, offset_us=offset, pickoff_us=pickoff, extra=extra, **row))
                proofs.append(proof)
    return checks, rows, proofs, banks