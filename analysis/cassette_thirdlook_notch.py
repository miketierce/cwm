"""R401. Translate both contacts without moving the direct arrival sequence."""

from collections import defaultdict
from itertools import product

import numpy as np

from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_cyclefold_validation import LEVELS, RATES
from analysis.cassette_flight import NOISE
from analysis.cassette_thirdlook_design import Design, observe, verify_rule
from analysis.cassette_thirdlook_symbol import controls, test_guide, thresholds
from analysis.cassette_thirdlook_walk import AGES, impulse
from simulations.cassette_cyclefold import STEPS
from simulations.cassette_stencil import TICK


OFFSETS = np.arange(25) / 8.
LOSSES = (.85, 1., 1.15)
ENDS = ((0., 0.), (.25, .25), (1., 1.), (2., 2.), (0., 2.), (2., 0.))
SEEDS = tuple(range(20261321, 20261328))


def translated(device, offset):
    distance = offset * TICK
    if not -device.left < distance < device.right:
        raise ValueError('outside guide')
    return device._replace(left=device.left + distance, right=device.right - distance)


def limits(matrix, program, extra):
    oriented = matrix[program.picks] * program.signs[:, None]
    own = oriented[AGES, AGES]
    other = abs(oriented).sum(axis=1) - abs(own)
    empty = other + extra + NOISE
    present = np.minimum(.25 * own, own) - empty
    return np.stack((empty, present)) * CODES


def state(design, offset, factor, ends, full):
    segment = translated(design.device, offset)
    line = segment.line._replace(damping=segment.line.damping * factor)
    segment = segment._replace(line=line, compliance_us=ends, end_drag=(.05, .05))
    matrix, span, extra = impulse(segment, full=full)
    ratio = span / design.program.span
    matrix, extra = matrix * ratio, extra * ratio
    peak = np.linalg.norm(matrix, ord=np.inf) + extra + NOISE
    sample = matrix[design.program.picks[3]]
    return dict(offset=offset, factor=factor, left_us=ends[0], right_us=ends[1], turns=matrix.shape[1],
                peak=peak, extra=extra, desired=sample[3], echo=sample[7],
                leakage=abs(sample).sum() - abs(sample[3])), matrix[design.program.picks], limits(matrix, design.program, extra)


def summarize(entries, original):
    data = np.stack([bounds for _, _, bounds in entries])
    empty, present = data[:, 0].max(axis=0), data[:, 1].min(axis=0)
    alternative = ((np.rint(empty) + np.rint(present)) // 2).astype(int)
    peak = max(row['peak'] for row, _, _ in entries)
    for method, limits_adc in (('original', original), ('midpoint', alternative)):
        gaps = np.minimum(limits_adc + .5 - empty, present - limits_adc - .5)
        yield dict(offset=entries[0][0]['offset'], method=method, peak=peak, margin=gaps.min(),
                   worst=gaps.argmin(), thresholds=' '.join(map(str, limits_adc)),
                   passed=int(gaps.min() > 0. and peak < RANGE))


def optimum(entries, method):
    return min((item for item in entries if item['method'] == method),
               key=lambda item: (item['peak'] >= RANGE, -item['margin'], item['offset']))


def design_grid(design, nominal):
    original = thresholds(design.program, nominal)
    records, scores, evidence = [], [], {}
    for index, offset in enumerate(OFFSETS):
        states = [state(design, offset, factor, ends, False) for factor, ends in product(LOSSES, ENDS)]
        records.extend(row for row, _, _ in states)
        scores.extend(summarize(states, original))
        evidence[f'grid_{index}_edges'] = np.stack([limits_adc for _, _, limits_adc in states])
        for variant, (_, matrix, _) in enumerate(states):
            evidence[f'grid_{index}_{variant}'] = matrix
    chosen = {name: optimum(scores, name)['offset'] for name in ('original', 'midpoint')}
    full, comparisons = [], {}
    for offset in sorted({0., *chosen.values()}):
        states = [state(design, offset, factor, ends, True) for factor, ends in product(LOSSES, ENDS)]
        for result in summarize(states, original):
            prior, = [entry for entry in scores if (entry['method'], entry['offset']) == (result['method'], offset)]
            if abs(prior['margin'] - result['margin']) > .001 or result['thresholds'] != prior['thresholds']:
                raise ValueError('grid and full response disagree')
            full.append(dict(**result, chosen=int(offset == chosen[result['method']])))
            if offset == chosen[result['method']] or offset == 0.:
                key = ('baseline' if result['method'] == 'original' else 'threshold') if offset == 0. else result['method']
                comparisons[key] = (Design(translated(design.device, offset), design.program),
                                    np.fromstring(result['thresholds'], dtype=int, sep=' '))
    return records, scores, full, comparisons, evidence


def challenge(records, plans):
    groups = defaultdict(list)
    for name, (design, limits_adc) in plans.items():
        groups[design.device].append((name, design.program, limits_adc))
    rows, decisions, references, raw = [], [], [], defaultdict(list)
    for record in records:
        fixture = record.fixture.index
        for scale, tau in product(RATES, (0., 100., 10.)):
            row, values = controls(record, scale, tau, .25)
            references.append(row)
            raw['direct'].append(values)
        for device, members in groups.items():
            source, program, _ = members[0]
            for level in LEVELS:
                signals = observe(record, level, device, program.span, RATES)
                for scale, signal in zip(RATES, signals):
                    key = f'{source}_{level}_{scale}_'
                    raw[key + 'matrix'].append(signal.matrix[program.picks])
                    raw[key + 'guard'].append(abs(signal.matrix).sum(axis=1))
                    result, _ = verify_rule(program, signal)
                    decisions.append(dict(plan=source, fixture=fixture, level=level, scale=scale, **result))
                    for name, _, limits_adc in members:
                        values = dict(plan=name, source=source, fixture=fixture, level=level, scale=scale,
                                      overload=int(signal.peak >= RANGE), example=None, minimum=.25,
                                      peak=signal.peak, latest_us=result['latest_us'], extra=signal.uncert,
                                      failed=0, unit_examples=None, four=None, full=None, words=None, passed=0,
                                      margin_codes=None, age=None, kind=None, interference=None, amplitude=None,
                                      empty=None, present=None)
                        if not values['overload']:
                            checked, example = test_guide(signal, program, limits_adc, .25)
                            values.update(checked, example=len(raw['codes']))
                            for field, data in example.items():
                                raw[field].append(data)
                        rows.append(values)
        if (fixture + 1) % 24 == 0:
            print('translated contacts', fixture + 1, flush=True)
    return rows, decisions, references, {key: np.stack(values) for key, values in raw.items()}


def paired(rows):
    for level, scale in product(LEVELS, RATES):
        group = [row for row in rows if row['level'] == level and row['scale'] == scale]
        baseline = {row['fixture']: row['passed'] for row in group if row['plan'] == 'baseline'}
        for name in ('baseline', 'threshold', 'original', 'midpoint'):
            cases = [row for row in group if row['plan'] == name]
            if len(cases) != len(baseline):
                raise ValueError('incomplete translated comparison')
            yield dict(plan=name, level=level, scale=scale, fixtures=len(cases),
                       better=sum(row['passed'] > baseline[row['fixture']] for row in cases),
                       worse=sum(row['passed'] < baseline[row['fixture']] for row in cases),
                       worst=min((row['margin_codes'] for row in cases if not row['overload']), default=None),
                       **{key: sum(row[key] for row in cases) for key in ('passed', 'failed', 'overload')})


def refine(records, rows, plans, raw):
    for name, level in product(('baseline', 'original', 'midpoint'), LEVELS):
        design, limits_adc = plans[name]
        program = design.program
        options = [row for row in rows if (row['plan'], row['level'], row['scale']) == (name, level, 1)
                   and not row['overload']]
        closest = min(options, key=lambda row: abs(row['margin_codes']))
        worst = min(options, key=lambda row: row['margin_codes'])
        for reason, row in (('closest', closest), ('worst', worst)):
            index = row['fixture']
            fine, = observe(records[index], level, design.device, program.span, [1], 2 * STEPS)
            actual, _ = test_guide(fine, program, limits_adc, .25)
            old = raw[f'{name}_{level}_1_matrix'][index]
            residual = np.linalg.norm(fine.matrix[program.picks] - old, ord=np.inf)
            if residual > ALLOWANCE or actual['passed'] != row['passed']:
                raise ValueError('translation changed at finer resolution')
            yield dict(plan=name, level=level, fixture=index, reason=reason, aggregate=residual,
                       original=row['margin_codes'], refined=actual['margin_codes'],
                       change=abs(actual['margin_codes'] - row['margin_codes']))