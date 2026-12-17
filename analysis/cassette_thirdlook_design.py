"""R390. Select a clock once and test every admissible negative support."""

from typing import NamedTuple

import numpy as np
from scipy.optimize import linprog

from analysis.cassette_cyclefold_control import Observation
from analysis.cassette_cyclefold_reader import HISTORY, RANGE, remainder
from analysis.cassette_cyclefold_repeat import classes
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_cyclefold_validation import pickup
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import ERROR, adc
from analysis.cassette_stencil_service import finite
from analysis.cassette_thirdlook import LENGTH, TRAIN, TRIPLES, sparse
from analysis.cassette_thirdlook_schedule import Bank, support
from analysis.cassette_thirdlook_walk import Windows, compile_windows, impulse, layout
from simulations.cassette_cyclefold import PERIOD, STEPS, response
from simulations.cassette_flight import WAKE
from simulations.cassette_flight_guide import arriving
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import Segment


NOMINATIONS = dict(reverse=(-7, 19, 120.), forward=(7, 17, 75.))
CONTROLS = dict(low_loss=(-7, 19, 30.), aligned=(0, 40, 120.))
ALTERNATES = tuple(other for _, other, label, _ in classes(LENGTH) if label == 'alternate')


class Design(NamedTuple):
    device: Segment
    program: Windows


def hardware(record, level, device):
    actual, ratio = finite(record.fixture, level, True, device)
    loss = device.line.damping * (1 + record.fixture.errors(True).damping)
    return actual._replace(line=actual.line._replace(damping=loss)), ratio


def observe(record, level, device, span, scales, steps=STEPS):
    actual, ratio = hardware(record, level, device)
    gain, cutoff, wake, times = pickup(record, True)
    factor = gain * ratio / span
    wave = response(actual, cutoff, steps)
    for scale in scales:
        spacing = record.interval(scale) - .25e-6
        uncertainty = remainder(actual, spacing, .25e-6, wake)
        yield Observation(wave.sample(record.starts(scale), times, wake) * factor, uncertainty * factor, wake, times)


def constraints(program):
    if isinstance(program, Windows):
        return np.diag(program.signs), (program.thresholds + .5) / CODES, NOISE
    return program.directions, program.thresholds, ERROR


def margins(program, matrix, extra):
    directions, thresholds, error = constraints(program)
    bank = Bank(program.picks, directions, thresholds)
    return support(matrix, bank, extra + error - ERROR)


def adverse(matrix, directions, thresholds, box):
    weights = directions @ matrix
    conditions = np.column_stack((-weights, -directions, np.ones(len(weights))))
    bounds = list(zip(box.center - box.radius, box.center + box.radius))
    bounds.extend([(-NOISE, NOISE)] * len(matrix))
    fit = linprog(np.r_[np.zeros(len(bounds)), -1.], conditions, -thresholds, bounds=bounds + [(None, None)],
                  method='highs', options=dict(primal_feasibility_tolerance=1e-9, dual_feasibility_tolerance=1e-9))
    if not fit.success:
        raise ValueError(fit.message)
    history = np.clip(fit.x[:len(box.center)], box.center - box.radius, box.center + box.radius)
    noise = np.clip(fit.x[len(box.center):-1], -NOISE, NOISE)
    return history, noise


def verify_rule(program, signal):
    end = (signal.wake + signal.times[program.picks].max()) * 1e6
    row = dict(reads=len(program.picks), peak=signal.peak, latest_us=end, overload=int(signal.peak >= RANGE),
               train=None, sparse=None, alternate=None, margin=None, position=None, support=None,
               typical=None, passed=0, failed=0, expected=None)
    if row['overload']:
        return row, None
    observed = signal.matrix[program.picks]
    directions, thresholds, _ = constraints(program)
    positive, negative = margins(program, signal.matrix, signal.uncert)
    strongest = negative.max(axis=0)
    position = int(positive.argmin())
    support_id = int(strongest.argmin())
    margin = min(positive[position], strongest[support_id])
    train = TRAIN.center - np.sign(directions[position] @ observed) * TRAIN.radius
    noise = -NOISE * np.sign(directions[position])
    readings = adc(observed @ train + noise)
    example = dict(history=train, noise=noise, codes=readings)
    expected = 1
    failure = not program.decision(readings)
    if not failure and strongest[support_id] <= 1e-10:
        rival = (sparse(TRIPLES[support_id]) if support_id < len(TRIPLES)
                 else ALTERNATES[support_id - len(TRIPLES)])
        history, noise = adverse(observed, directions, thresholds, rival)
        readings = adc(observed @ history + noise)
        example = dict(history=history, noise=noise, codes=readings)
        expected = 0
        failure = program.decision(readings)
    typical = program.decision(adc(observed @ TRAIN.center))
    if margin > 1e-10 and (failure or not typical):
        raise ValueError('certificate missed an admissible counterexample')
    row.update(train=positive[position], sparse=strongest[:len(TRIPLES)].min(),
               alternate=strongest[len(TRIPLES):].min(), margin=margin, typical=int(typical),
               position=position, support=support_id, passed=int(margin > 1e-10 and end <= 1000.),
               failed=int(failure), expected=expected)
    return row, example


def freeze():
    designs, records, arrays = {}, [], {}
    for name, parameters in {**NOMINATIONS, **CONTROLS}.items():
        segment = layout(*parameters)
        matrix, span, extra = impulse(segment, full=True)
        diagnostic, _, program = compile_windows(matrix, span, extra)
        if name in CONTROLS:
            program = designs['reverse'].program
            matrix = matrix * (span / program.span)
            extra *= span / program.span
        else:
            designs[name] = Design(segment, program)
        signal = Observation(matrix, extra, WAKE, SAMPLES)
        row, _ = verify_rule(program, signal)
        if name in NOMINATIONS and not row['passed']:
            raise ValueError('unverified age assignment')
        records.append(dict(plan=name, slip=parameters[0], first=parameters[1], loss=parameters[2],
                            span=program.span, extra=extra, recompiled=diagnostic['gap'],
                            recompiled_pass=diagnostic['passed'], **row))
        arrays[name + '_matrix'] = matrix
        for label, values in program._asdict().items():
            arrays[f'{name}_{label}'] = values
        if name in NOMINATIONS:
            low, competitors = margins(program, matrix, extra)
            arrays[name + '_train'] = low
            arrays[name + '_negative'] = competitors
            delay = (segment.gap + 2 * segment.length * HISTORY[:4]) / segment.line.speed
            arrays[name + '_direct'] = arriving(delay - HISTORY[:4] * PERIOD, samples=SAMPLES)
    return designs, records, arrays