"""R379. Compare repeat-specific rules on unseen guides and buffered analog references."""

from collections import defaultdict

import numpy as np

from analysis.cassette_cyclefold_control import ADDRESS, pulse_area, settling
from analysis.cassette_cyclefold_reader import HISTORY, RANGE
from analysis.cassette_cyclefold_repeat import amplitude, classes
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_select import LENGTHS
from analysis.cassette_cyclefold_threshold import CODES, cascade, interval, witnesses
from analysis.cassette_cyclefold_validation import COUNT, LEVELS, RATES, cases, mechanical, pickup, store
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import ERROR, adc
from analysis.cassette_rendezvous_shape import SPAN
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS
from simulations.cassette_flight import SLOT
from simulations.cassette_rendezvous_shape import SAMPLES


SEEDS = (20261283, 20261284, 20261285, 20261286, 20261287, 20261288, 20261289)
SECOND = 20261290


def cohort(count=COUNT, seeds=SEEDS, second=SECOND):
    records = list(cases(count, seeds))
    generator = np.random.default_rng(second)
    errors = np.array([(generator.uniform(-.01, .01), generator.uniform(-.002, .002)) for _ in records])
    return records, errors


def typical(length):
    repeated = np.where(HISTORY < length, amplitude(length), 0.)
    return np.stack((repeated, np.where(HISTORY == 0, .9, 0.), repeated * (-1.) ** HISTORY, np.zeros(LAPS)))


def voltage(record, second, scale, plan, single):
    gain, cutoff, wake, times = pickup(record, True)
    starts = record.starts(scale)
    spacing = record.interval(scale) - .75e-6
    factors = 1 + np.array([record.component + record.change, sum(second)])
    rates = -np.log(plan.ratios) / PERIOD * factors
    if single:
        raw, tail = cascade(rates, starts, wake, times, cutoff, spacing)
        values = gain * raw / plan.span
        extra = gain * tail / plan.span
        return values[[plan.index]], extra, np.linalg.norm(values, ord=np.inf) + extra + NOISE, wake + times[plan.index]
    matrices, uncertainties, last = [], [], []
    for rate, span, timing in zip(rates, plan.span, (times, SAMPLES + record.fixture.extra_us * 1e-6)):
        profile = gain / span * pulse_area(rate) * settling(rate, timing, cutoff)
        state = np.exp(rate * (starts - wake))
        matrices.append(np.outer(profile, state))
        uncertainties.append(abs(profile).max() * state[-1] / np.expm1(rate * spacing))
        last.append(wake + timing[ADDRESS])
    peak = max(np.linalg.norm(raw, ord=np.inf) + extra for raw, extra in zip(matrices, uncertainties)) + NOISE
    return np.stack([raw[ADDRESS] for raw in matrices]), max(uncertainties), peak, max(last)


def scalar(plan, row, extra):
    details = interval(row, plan.length, extra)
    threshold = plan.threshold
    margin = min(details['low'] - threshold - .5, threshold + .5 - details['high']) / CODES
    examples = witnesses(row, plan.length)
    if not details['train']:
        positive, _, _, _ = next(classes(plan.length))
        reach = abs(row) @ positive.radius
        position = np.clip(row @ positive.center / reach, -1., 1.) if reach else 0.
        examples[0] = positive.center - np.sign(row) * position * positive.radius
    levels = examples @ row
    noise = NOISE * np.sign(levels)
    noise[0] = -np.clip(levels[0], -NOISE, NOISE)
    codes = adc(levels + noise)
    wrong = abs(codes) * CODES > threshold
    wrong[0] = not wrong[0]
    index = int(wrong.argmax()) if wrong.any() else int(np.argmin(abs(abs(codes) * CODES - threshold - .5)))
    typical_codes = adc(typical(plan.length) @ row)
    expected = abs(typical_codes) * CODES > threshold
    correct = np.array_equal(expected, [True, False, False, False])
    evidence = examples[index], noise[index:index + 1], codes[index:index + 1]
    return margin, bool(wrong.any()), correct, index, details['low'], details['high'], evidence


def projections(plan, matrix, extra):
    boxes = list(classes(plan.length))
    positive = boxes[0][0]
    centers = np.stack([item[1].center for item in boxes])
    radii = np.stack([item[1].radius for item in boxes])
    weights = plan.directions @ matrix
    lower = weights @ positive.center - abs(weights) @ positive.radius
    upper = (weights * centers + abs(weights) * radii).sum(axis=1)
    budget = (ERROR + extra) * abs(plan.directions).sum(axis=1)
    margins = np.r_[lower - plan.thresholds - budget, plan.thresholds - upper - budget]
    signs = np.sign(weights)
    examples = np.vstack((positive.center - signs * positive.radius, centers + signs * radii))
    adverse = NOISE * np.sign(plan.directions)
    noise = np.vstack((-adverse, adverse))
    codes = adc(examples @ matrix.T + noise)
    wrong = plan.decision(codes)
    wrong[:len(boxes)] = ~wrong[:len(boxes)]
    index = int(np.argmin(np.where(wrong, margins, np.inf))) if wrong.any() else int(margins.argmin())
    samples = adc(typical(plan.length) @ matrix.T)
    correct = np.array_equal(plan.decision(samples), [True, False, False, False])
    evidence = examples[index], noise[index], codes[index]
    return margins.min(), bool(wrong.any()), correct, index, None, None, evidence


def evaluate(name, plan, matrix, extra, peak, end):
    summary = dict(plan=name, length=plan.length, reads=len(matrix), peak=peak, latest_us=end * 1e6, extra=extra,
                   overload=int(peak >= RANGE), margin=None, passed=0, failed=0, typical=None, worst=None,
                   low=None, high=None)
    if peak >= RANGE:
        return summary, None
    if len(matrix) == 1:
        result = scalar(plan, matrix[0], extra)
    else:
        result = projections(plan, matrix, extra)
    margin, failed, correct, index, low, high, example = result
    if margin > 1e-10 and (failed or not correct):
        raise ValueError('repetition rule contradicted a certified example')
    summary.update(margin=margin, passed=int(margin > 1e-10 and end <= .001), failed=int(failed),
                   typical=int(correct), worst=index, low=low, high=high)
    return summary, example


def direct(record, length):
    gain = pickup(record, True)[0] / SPAN
    timing = (record.sample_us[:2] - record.launch_us[:2]) * 1e-6 / SLOT
    observed = gain * np.cos(np.pi * timing) ** 2
    minimum = observed.min() * amplitude(length) * .9 - ERROR
    peak = observed.max() + NOISE
    margin = min(minimum - .05, .05 - ERROR)
    return dict(fixture=record.fixture.index, length=length, minimum=minimum, peak=peak,
                margin=margin, passed=int(margin > 0. and peak < RANGE))


def scheduled(signal, name, plan):
    picks = np.array([plan.index]) if name == 'beam1' else plan.picks
    return signal.matrix[picks], signal.uncert, signal.peak, signal.wake + signal.times[picks].max()


def challenge(records, second, rules, thresholds):
    data = {level: defaultdict(list) for level in (0, *LEVELS)}
    evidence, rows, digital = defaultdict(list), [], []
    designs = {(name, length): rule for (length, name), rule in rules.items()}
    designs['beam1', 32] = thresholds['beam', 32]
    designs['cascade', 32] = thresholds['cascade', 32]
    for record, other in zip(records, second):
        fixture = record.fixture.index
        digital.extend(direct(record, length) for length in LENGTHS)
        for level, raw in data.items():
            observations = (mechanical(record, level, RATES, designs['beam1', 32].span) if level else (None, None))
            for scale, signal in zip(RATES, observations):
                if level:
                    store(raw, f'live{scale}', signal)
                for (name, length), plan in designs.items():
                    if bool(level) != name.startswith('beam'):
                        continue
                    if level:
                        values = scheduled(signal, name, plan)
                    else:
                        values = voltage(record, other, scale, plan, name == 'cascade')
                        raw[f'{name}_{length}_{scale}'].append(values[0])
                    result, witness = evaluate(name, plan, *values)
                    key = None if witness is None else len(evidence['activity'])
                    rows.append(dict(fixture=fixture, level=level, scale=scale, witness=key, **result))
                    if witness is not None:
                        evidence['activity'].append(witness[0])
                        for field, series in zip(('noise', 'capture'), witness[1:]):
                            evidence[field].append(np.pad(series, (0, len(SAMPLES) - len(series))))
        if (fixture + 1) % 24 == 0:
            print('repetition installations', fixture + 1, flush=True)
    arrays = {level: {key: np.stack(values) for key, values in group.items()} for level, group in data.items()}
    return rows, digital, arrays, {key: np.stack(values) for key, values in evidence.items()}


def summary(entries):
    groups = defaultdict(list)
    for row in entries:
        groups[row['level'], row['scale'], row['length'], row['plan']].append(row)
    for (level, scale, length, name), rows in groups.items():
        tested = [row for row in rows if not row['overload']]
        if len({row['fixture'] for row in rows}) != len(rows):
            raise ValueError('duplicate repetition cases')
        yield dict(level=level, scale=scale, length=length, plan=name, fixtures=len(rows), reads=rows[0]['reads'],
                   passed=sum(row['passed'] for row in tested), failed=sum(row['failed'] for row in tested),
                   overload=len(rows) - len(tested), typical=sum(row['typical'] for row in tested),
                   worst=min((row['margin'] for row in tested), default=None), peak=max(row['peak'] for row in rows))


def refine(records, entries, raw, rules, thresholds):
    designs = {('beam1', 32): thresholds['beam', 32], ('beam29', 16): rules[16, 'beam29']}
    for level in LEVELS:
        for scale in RATES:
            for (name, length), plan in designs.items():
                group = [row for row in entries if (row['level'], row['scale'], row['length'], row['plan'])
                         == (level, scale, length, name) and not row['overload']]
                nearest = min(group, key=lambda row: abs(row['margin']))
                worst = min(group, key=lambda row: row['margin'])
                for reason, row in (('nearest', nearest), ('worst', worst)):
                    index = row['fixture']
                    signal, = mechanical(records[index], level, (scale,), thresholds['beam', 32].span, 2 * STEPS)
                    fresh, _ = evaluate(name, plan, *scheduled(signal, name, plan))
                    delta = np.linalg.norm(signal.matrix - raw[level][f'live{scale}_matrix'][index], ord=np.inf)
                    if delta > ALLOWANCE or fresh['passed'] != row['passed'] or fresh['overload']:
                        raise ValueError('inconsistent fine repetition decision')
                    yield dict(fixture=index, level=level, scale=scale, length=length, plan=name, reason=reason,
                               original=row['margin'], refined=fresh['margin'], change=abs(row['margin'] - fresh['margin']),
                               aggregate=delta)