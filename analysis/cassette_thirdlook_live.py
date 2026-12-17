"""R398. Compare signed strength retrieval with recognition on new running assemblies."""

from collections import defaultdict
from itertools import product

import numpy as np

from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_validation import LEVELS, RATES
from analysis.cassette_flight import TOLERANCE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_thirdlook_control import direct
from analysis.cassette_thirdlook_design import observe, verify_rule
from analysis.cassette_thirdlook_register import Decoder, evaluate, installation, pilot
from analysis.cassette_thirdlook_walk import AGES
from simulations.cassette_cyclefold import PERIOD, STEPS
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


def schedules(choices):
    selected = [(row, fit) for row, fit in choices if row['selected']]
    sizes = {4, 29}
    passed = [row['reads'] for row, _ in selected if row['passed'] and row['reads'] > 4]
    if passed:
        sizes.add(min(passed))
    return {row['reads']: Decoder(np.fromstring(row['indices'], sep=' ', dtype=int), fit.inverse, np.zeros((4, 4)))
            for row, fit in selected if row['reads'] in sizes}


def reference(record, scale, tau):
    control, values = direct(record, scale, tau)
    nominal_ages = WAKE + SAMPLES[:4] + AGES * PERIOD - SLOT / 2
    gain = SPAN * np.exp(1e3 * nominal_ages / tau) if tau else np.full(4, SPAN)
    residual = gain * values[0] - 1.
    bound = abs(residual) + gain * (values[1] + 1. / 4096)
    trial = np.sign(residual)
    worst = gain * adc(values[0] * trial + values[1])
    actual = abs(worst - trial).max()
    if actual > bound.max() + 1e-9:
        raise ValueError('direct amplitude bound missed example')
    return dict(fixture=record.fixture.index, scale=scale, tau_ms=tau, peak=control['peak'], latest_us=control['latest_us'],
                upper=bound.max(), corner=actual, worst=int(bound.argmax()), passed=int(bound.max() <= TOLERANCE)), values


def prepare(design, selected, record, level, steps=STEPS):
    observation = dict(installation(record, level, design, steps))
    reference = observation['stationary']
    calibrated, codes = pilot(reference)
    readers = dict(fixed=selected, pilot=calibrated)
    return readers, observation, codes


def register(records, nominee, selected, designs, comparisons):
    raw, summaries, controls, binary = defaultdict(list), [], [], []
    signals = defaultdict(lambda: defaultdict(list))

    def store_result(guide, phase, record, level, scale, signal, plans):
        key = f'{guide}_{level}_{phase}_{scale}'
        union = np.unique(np.concatenate([decoder.picks for decoder in plans.values()]))
        if guide == 'register' and phase == 'live':
            union = np.union1d(union, nominee.program.picks)
        arrays = signals[guide + '_' + str(level)]
        arrays[key + '_matrix'].append(signal.matrix[union])
        arrays[key + '_times'].append(signal.times[union])
        arrays[key + '_wake'].append(signal.wake)
        arrays[key + '_guard'].append(abs(signal.matrix).sum(axis=1))
        if not arrays[key + '_indices']:
            arrays[key + '_indices'].append(union)
        for plan, decoder in plans.items():
            row, example = evaluate(decoder, signal, record)
            identifier = None if example is None else len(raw['history'])
            summaries.append(dict(fixture=record.fixture.index, guide=guide, phase=phase, level=level, scale=scale,
                                  plan=plan, example=identifier, **row))
            if example is not None:
                for name, values in example.items():
                    if name in ('noise', 'adverse', 'sample'):
                        values = np.pad(values, (0, len(SAMPLES) - len(values)))
                    raw[name].append(values)

    for record in records:
        for scale, tau in product(RATES, (0., 100., 10.)):
            row, values = reference(record, scale, tau)
            controls.append(row)
            raw['control'].append(values)
        for level in LEVELS:
            readers, initial, codes = prepare(nominee, selected, record, level)
            raw[f'pilot_{level}'].append(codes)
            for phase, signal in initial.items():
                store_result('register', phase, record, level, 1, signal, readers)
            current = observe(record, level, nominee.device, nominee.program.span, RATES)
            for scale, signal in zip(RATES, current):
                store_result('register', 'live', record, level, scale, signal, readers)
                row, _ = verify_rule(nominee.program, signal)
                binary.append(dict(fixture=record.fixture.index, level=level, scale=scale, plan='register', **row))
            for guide, design in designs.items():
                current = observe(record, level, design.device, design.program.span, RATES)
                plans = {f'fixed{size}': decoder for size, decoder in comparisons[guide].items()}
                for scale, signal in zip(RATES, current):
                    store_result(guide, 'live', record, level, scale, signal, plans)
        if (record.fixture.index + 1) % 16 == 0:
            print('four-strength installations', record.fixture.index + 1, flush=True)
    signals['evidence'] = raw
    return summaries, controls, binary, {name: {key: np.stack(values) for key, values in data.items()}
                                        for name, data in signals.items()}


def summary(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['guide'], row['phase'], row['level'], row['scale'], row['plan']].append(row)
    for (guide, phase, level, scale, plan), group in grouped.items():
        eligible = [row for row in group if not row['overload']]
        counts = {key: sum(row[key] for row in eligible) for key in ('passed', 'failed', 'correct')}
        yield dict(guide=guide, phase=phase, level=level, scale=scale, plan=plan, reads=group[0]['reads'],
                   fixtures=len(group), **counts, overload=len(group) - len(eligible),
                   unresolved=len(eligible) - counts['passed'] - counts['failed'],
                   worst=max((row['upper'] for row in eligible), default=None),
                   median=np.median([row['upper'] for row in eligible]) if eligible else None,
                   center_pass=sum(row['center'] <= TOLERANCE for row in eligible),
                   oldest=sum(row['worst'] == 3 for row in eligible), peak=max(row['peak'] for row in group))


def refine(records, summaries, raw, design, selected):
    for level, scale, name in product(LEVELS, RATES, ('fixed', 'pilot')):
        group = [row for row in summaries if (row['guide'], row['phase'], row['level'], row['scale'], row['plan'])
                 == ('register', 'live', level, scale, name) and not row['overload']]
        closest = min(group, key=lambda row: abs(row['upper'] - TOLERANCE))
        worst = max(group, key=lambda row: row['upper'])
        for reason, row in (('closest', closest), ('worst', worst)):
            index = row['fixture']
            record = records[index]
            readers, _, codes = prepare(design, selected, record, level, 2 * STEPS)
            fine, = observe(record, level, design.device, design.program.span, [scale], 2 * STEPS)
            updated, _ = evaluate(readers[name], fine, record)
            guide = f'register_{level}'
            key = f'{guide}_live_{scale}'
            earlier = raw[guide][key + '_matrix'][index]
            indices = raw[guide][key + '_indices'][0]
            delta = np.linalg.norm(fine.matrix[indices] - earlier, ord=np.inf)
            changed = int(not np.array_equal(codes, raw['evidence'][f'pilot_{level}'][index]))
            if (changed or fine.peak >= RANGE or delta >= ALLOWANCE or row['passed'] != updated['passed']
                    or abs(row['upper'] - updated['upper']) >= 1e-5):
                raise ValueError('register resolution check failed')
            yield dict(plan=name, fixture=index, level=level, scale=scale, reason=reason, aggregate=delta,
                       pilot_changed=changed, original=row['upper'], refined=updated['upper'],
                       change=abs(row['upper'] - updated['upper']))