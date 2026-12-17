"""R392. Matched all-history service checks on new assemblies with frozen thresholds."""

from collections import defaultdict
from itertools import product

import numpy as np

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_control import ADDRESS, Observation, pulse_area, settling
from analysis.cassette_cyclefold_reader import RANGE
from analysis.cassette_cyclefold_repeat import leak
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_validation import COUNT, LEVELS, RATES, cases, pickup, store
from analysis.cassette_flight import NOISE
from analysis.cassette_thirdlook_control import RATIOS, direct
from analysis.cassette_thirdlook_design import observe, verify_rule
from simulations.cassette_cyclefold import PERIOD, STEPS
from simulations.cassette_rendezvous_shape import SAMPLES


SEEDS = tuple(range(20261299, 20261306))
POLE_SEED = 20261306
FILTERS = dict(poles1=RATIOS[1], poles2=RATIOS[2])


def installations(count=COUNT, seeds=SEEDS, pole_seed=POLE_SEED):
    generator = np.random.default_rng(pole_seed)
    variations = np.array([(generator.uniform(-.01, .01, 3), generator.uniform(-.002, .002, 3))
                           for _ in range(count)])
    return list(cases(count, seeds)), variations


def voltage(record, variation, ratios, scale):
    gain, cutoff, wake, times = pickup(record, True)
    alternate = SAMPLES + record.fixture.extra_us * 1e-6
    starts = record.starts(scale)
    spacing = record.interval(scale) - .75e-6
    changes = np.r_[record.component + record.change, variation.sum(axis=0)]
    rates = -np.log(ratios) * (1 + changes) / PERIOD
    matrices, tails, clock = [], [], []
    for index, (ratio, rate) in enumerate(zip(ratios, rates)):
        timing = alternate if index == 1 else times
        _, span = leak(ratio)
        profile = gain / span * pulse_area(rate) * settling(rate, timing, cutoff)
        state = np.exp(rate * (starts - wake))
        matrices.append(np.outer(profile, state))
        tails.append(abs(profile).max() * state[-1] / np.expm1(rate * spacing))
        clock.append(timing[ADDRESS])
    matrix = np.stack([values[ADDRESS] for values in matrices])
    extra = max(tails)
    guards = np.stack([abs(values).sum(axis=1) for values in matrices])
    return Observation(matrix, extra, wake, np.asarray(clock)), guards


def save_example(rows, examples, record, name, program, level, scale, observation, peak=None):
    result, witness = verify_rule(program, observation)
    if peak is not None:
        result['peak'] = max(peak, result['peak'])
        if result['peak'] >= RANGE:
            result.update(passed=0, overload=1, failed=0)
    identifier = None if witness is None else len(examples['history'])
    rows.append(dict(fixture=record.fixture.index, plan=name, level=level, scale=scale,
                     example=identifier, extra=observation.uncert, **result))
    if witness is not None:
        examples['history'].append(witness['history'])
        for key in ('noise', 'codes'):
            examples[key].append(np.pad(witness[key], (0, len(SAMPLES) - len(witness[key]))))


def validate(records, variations, designs, aligned, span, voltage_banks):
    if len(records) != len(variations):
        raise ValueError('missing voltage dependencies')
    data = {(name, level): defaultdict(list) for name in ('aligned', *designs) for level in LEVELS}
    raw, evidence, controls, rows = defaultdict(list), defaultdict(list), [], []
    for record, variation in zip(records, variations):
        for scale in RATES:
            for tau in (0., 100., 10.):
                control, values = direct(record, scale, tau)
                controls.append(control)
                evidence['direct'].append(values)
            for name, ratios in FILTERS.items():
                signal, guards = voltage(record, variation, ratios, scale)
                key = f'{name}_{scale}'
                store(raw, key, signal)
                raw[key + '_guards'].append(guards)
                save_example(rows, evidence, record, name, voltage_banks[name], 0, scale, signal,
                             guards.max() + signal.uncert + NOISE)
        for (name, level), values in data.items():
            if name == 'aligned':
                segment, scale_adc, programs = DEVICE, span, aligned
            else:
                segment, program = designs[name]
                scale_adc, programs = program.span, {name: program}
            for scale, signal in zip(RATES, observe(record, level, segment, scale_adc, RATES)):
                store(values, f'live{scale}', signal)
                for label, candidate in programs.items():
                    save_example(rows, evidence, record, label, candidate, level, scale, signal)
        if (record.fixture.index + 1) % 16 == 0:
            print('sparse installations', record.fixture.index + 1, flush=True)
    groups = {f'{name}_{level}': values for (name, level), values in data.items()}
    groups.update(voltage=raw, witnesses=evidence)
    return rows, controls, {name: {key: np.stack(values) for key, values in group.items()}
                            for name, group in groups.items()}


def summary(rows):
    groups = defaultdict(list)
    for item in rows:
        groups[item['plan'], item['level'], item['scale']].append(item)
    for (name, level, scale), group in groups.items():
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('duplicate fixture')
        available = [row for row in group if not row['overload']]
        counts = {key: sum(row[key] for row in available) for key in ('passed', 'failed', 'typical')}
        yield dict(plan=name, level=level, scale=scale, reads=group[0]['reads'], fixtures=len(group),
                   **counts, overload=len(group) - len(available),
                   unresolved=len(available) - counts['passed'] - counts['failed'],
                   worst=min((row['margin'] for row in available), default=None),
                   peak=max(row['peak'] for row in group), latest_us=max(row['latest_us'] for row in group))


def refine(records, trials, raw, designs, aligned, span):
    for name, level, scale in product((*designs, 'short'), LEVELS, RATES):
        if name == 'short':
            segment, program, full_scale, source = DEVICE, aligned[name], span, 'aligned'
        else:
            segment, program = designs[name]
            full_scale, source = program.span, name
        group = [item for item in trials if (item['plan'], item['level'], item['scale']) == (name, level, scale)
                 and not item['overload']]
        closest = min(group, key=lambda row: abs(row['margin']))
        worst = min(group, key=lambda row: row['margin'])
        for reason, row in (('closest', closest), ('worst', worst)):
            index = row['fixture']
            fine, = observe(records[index], level, segment, full_scale, [scale], 2 * STEPS)
            result, _ = verify_rule(program, fine)
            earlier = raw[f'{source}_{level}'][f'live{scale}_matrix'][index]
            residual = np.linalg.norm(fine.matrix - earlier, ord=np.inf)
            if residual >= ALLOWANCE or result['overload'] or result['passed'] != row['passed']:
                raise ValueError('changed classification with finer time steps')
            yield dict(plan=name, level=level, scale=scale, fixture=index, reason=reason, aggregate=residual,
                       original=row['margin'], refined=result['margin'], change=abs(result['margin'] - row['margin']))