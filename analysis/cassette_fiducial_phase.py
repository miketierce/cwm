"""R415. A clock frequency is not a launch phase."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_live as live
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_return as late
from analysis import cassette_fiducial_strike as strike
from analysis import cassette_fiducial_width as width
from simulations.cassette_fiducial import kernel
from simulations.cassette_flight import RATE


MASTERS = (1, 2, 4, 8, 16, 32)
FRACTIONS = (0., .25, .5, .75, .999, 1.)


def plans():
    yield 'aligned', 0., 0.
    yield 'next', 0., 1 / RATE
    for multiple in MASTERS:
        half = .5 / (multiple * RATE)
        yield f'center{multiple}', -half, half


def expanded(guide, earliest, latest):
    starts = -fid.HISTORY * fid.PERIOD
    count = 32
    orders, residual = width.spectral(guide, count, fid.GAIN, loss.WAKE + latest, late.TIMES, starts)
    centers = starts[strike.ORDER] - (earliest + latest) / 2
    radius = np.full(len(centers), 5e-6)
    radius[4] = 1e-6
    radius += (latest - earliest) / 2
    pieces = int(np.ceil(2 * radius.max() * 1e6))
    step = 2 * radius.max() / pieces
    offsets = np.linspace(-radius.max(), radius.max(), pieces + 1)
    grid = centers + np.clip(offsets[:, None], -radius, radius)
    samples = np.empty((count, pieces + 1, len(late.TIMES), len(centers)))
    pad = np.zeros(samples.shape[2:])
    for index, ratio in enumerate(width.nodes(count)):
        pulse = guide.impulse('half', strike.DURATION * ratio)
        trial = pulse.sample(grid.ravel(), late.TIMES, loss.WAKE)
        samples[index] = trial.reshape(len(late.TIMES), *grid.shape).swapaxes(0, 1) * (fid.GAIN / ratio)
        error = edge.interpolation(pulse, loss.WAKE - centers, late.TIMES, radius, step)
        np.maximum(pad, error * (fid.GAIN / ratio), out=pad)
    lower, upper = width.hull(samples)
    timing = np.sqrt(2 * count - 1) * pad
    charge = timing + residual[:, None]
    return dict(lower=lower.min(axis=0) - charge, upper=upper.max(axis=0) + charge,
                spectral=residual, orders=orders, timing=timing)


def examples(pulses, phase, extra):
    for strength, direction, onset in product((1., fid.MINIMUM), (0., -1., 1.), strike.shifts(live.SPREAD)):
        lag = (edge.crossing(edge.THRESHOLD, 1., strength, 1., -direction * edge.EDGE_ERROR)
               + direction * edge.APERTURE_US - edge.ADVANCE_US)
        bank = strike.strike_bank(pulses, strike.RATIOS, live.SPREAD, onset, lag, loss.WAKE + phase, late.TIMES)
        bank[:, :, 4] = strength * bank[4, :, 4]
        intervals = dict(lower=bank.min(axis=0), upper=bank.max(axis=0))
        score = late.assess(intervals, extra, loss.WAKE + phase, late.TIMES)
        choices, history, selected = fid.adverse(bank, edge.READER.picks, score, False)
        choices[4] = 4
        history[4] *= strength
        selected[:, 4] /= strength
        signal = selected @ history
        noise = np.zeros(4)
        noise[score['age']] = fid.NOISE * (-1. if score['present'] else 1.)
        noise[3] = -np.sign(history[4]) * fid.NOISE
        digits = np.rint((signal[late.PICKS] + noise) * fid.CODES).astype(int)
        actual = np.sign(digits) * (abs(digits) > late.LEVELS_ADC)
        wrong = actual != np.sign(history[late.TARGETS])
        peak = abs(signal).max() + fid.NOISE + extra
        row = dict(phase_us=phase * 1e6, strength=strength, direction=direction, offset_us=onset,
                   edge_us=lag, peak=peak, failed=int(peak < fid.RANGE and wrong.any()),
                   weak=score['age'], present=score['present'], margin=score['margin_codes'])
        yield row, dict(choices=choices, history=history, selected=selected[late.PICKS], signal=signal,
                        noise=noise, digits=digits)


def challenge():
    device = loss.device(*edge.NOMINEE)
    guide = kernel(device)
    pulses = {ratio: guide.impulse('half', strike.DURATION * ratio) for ratio in strike.RATIOS}
    rows, trials, proofs, data = [], [], [], {}
    for label, earliest, latest in plans():
        extra = strike.charge(device, fid.GAIN, loss.WAKE + earliest, strike.RATIOS, 5e-6)
        intervals = expanded(guide, earliest, latest)
        data.update({label + '_' + key: value for key, value in intervals.items()})
        result = late.assess(intervals, extra, loss.WAKE + latest, late.TIMES)
        actual = 0
        for fraction in FRACTIONS if latest > earliest else (0.,):
            phase = earliest + fraction * (latest - earliest)
            options = list(examples(pulses, phase, extra))
            item, proof = min(options, key=lambda entry: (-entry[0]['failed'], entry[0]['margin']))
            if (np.any(proof['selected'] > intervals['upper'][late.PICKS] + 1e-11)
                    or np.any(proof['selected'] < intervals['lower'][late.PICKS] - 1e-11)):
                raise ValueError('phase escaped the continuous envelope')
            if item['failed'] and result['signed']:
                raise ValueError('physical phase defeated certificate')
            if fraction < 1.:
                actual += item['failed']
            trials.append(dict(plan=label, fraction=fraction, example=len(proofs), **item))
            proofs.append(proof)
        rows.append(dict(plan=label, earliest_us=earliest * 1e6, delay_us=latest * 1e6, errors=actual, **result))
    return rows, trials, proofs, data