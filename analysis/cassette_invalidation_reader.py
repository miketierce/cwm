"""R218. Transfer from changes on a shared terminal to parallel dirty bits."""

from itertools import combinations

import numpy as np

from analysis.cassette_chord import GRID, STRESSES, voltage
from analysis.cassette_invalidation import CONTEXT
from analysis.cassette_invalidation_wave import (
    FULL, LEGAL, POSITIONS, WIDTHS, count_bits, incidence, layout, nearest,
)
from analysis.cassette_spatial import capture
from simulations.cassette_chord import GRID_STEPS, LIMIT, SCALE, electrical_modes
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_first_veto import LATE, certificate, wired_bank
from simulations.cassette_fixed_rom import ALLOWANCE, TONES
from simulations.cassette_spatial import hub, patch_model, singletons, spatial_trace


SEED = 20261220
ROUNDS = 16
FRAMES = ROUNDS * len(POSITIONS) * LIMIT
DESIGNS = ('glass', 'capped', 'wired')


def schedule():
    rng = np.random.default_rng(SEED)
    tests = []
    for size in range(1, LIMIT + 1):
        for _ in range(ROUNDS):
            order = rng.permutation(POSITIONS)
            tests.extend(order[(np.arange(len(order))[:, None] + np.arange(size)) % len(order)])
    for size in (1, 2):
        tests.extend(combinations(POSITIONS, size))
    ids = np.full((len(tests), LIMIT), -1, int)
    sizes = np.array(list(map(len, tests)))
    for index, group in enumerate(tests):
        ids[index, :len(group)] = group
    truth = np.zeros(len(tests), np.uint32)
    for size in range(1, LIMIT + 1):
        active = sizes == size
        truth[active] = nearest(ids[active, :size])
    if len(np.unique(truth[FRAMES:])) != CONTEXT * (CONTEXT + 1) // 2:
        raise ValueError('incomplete result alphabet')
    return ids, sizes, truth


def stimulus(ids, sizes, stressed):
    rng = np.random.default_rng(SEED)
    result = np.empty((len(ids), len(GRID)))
    for size in range(1, LIMIT + 1):
        selected = sizes == size
        active = ids[selected, :size]
        gains = rng.uniform(LOW, HIGH, active.shape) if stressed else 1.
        phases = rng.uniform(-np.pi, np.pi, active.shape) if stressed else 0.
        result[selected] = voltage(active, gains, phases)
    return result


def screen(tile, ids, design):
    if design == 'wired':
        model = electrical_modes(TONES[ids])
        gain = 1
    else:
        gain = tile[1] * len(ids)
        if design == 'capped':
            gain = min(gain, 65)
        model = patch_model(tile, ids, gain)
    return dict(gain=gain, **certificate(model, np.isin(np.arange(len(TONES)), ids), LEGAL, LATE))


def plan(design, width, safe, inspect):
    selected = {}
    constant = unsplit = 0
    groups = layout(width)
    for ids, output in groups:
        full = inspect(ids)
        unsplit += int(full['certified'])
        if safe or full['certified'] or len(ids) == 1:
            parts = [ids]
        else:
            parts = []
            for lane in range(4):
                patch = ids[ids % 4 == lane]
                if not len(patch):
                    continue
                if inspect(patch)['certified']:
                    parts.append(patch)
                else:
                    parts.extend(np.array([site]) for site in patch)
        for part in parts:
            key = tuple(part.tolist())
            test = inspect(part)
            gate = test['gate']
            if safe and not test['certified']:
                gate = (np.ceil(test['present'] * GRID_STEPS) - 1) / GRID_STEPS
                if gate < 0:
                    constant |= output
                    continue
            if gate >= test['present'] or (not safe and not test['certified']):
                raise ValueError('unsafe detector: cannot authorize a clean window')
            if key not in selected:
                selected[key] = dict(ids=' '.join(map(str, key)), members=len(part), output=0,
                                     threshold=gate, **test)
            selected[key]['output'] |= output
    label = dict(design=design, policy='safe' if safe else 'windows' if width else 'sites', width=width)
    channels = [dict(**label, **row) for row in selected.values()]
    plan_row = dict(**label, groups=len(groups), unsplit=unsplit, certified=not constant and all(
        row['certified'] for row in channels), exact=not safe or (width == 1 and unsplit == len(groups)),
        meters=len(channels), taps=sum(row['members'] for row in channels), constant=constant,
        peak_gain=max((row['gain'] for row in channels), default=0))
    return plan_row, channels


def compile_plans():
    tile = hub([POSITIONS])
    plans, channels = [], []
    for design in DESIGNS:
        cache = {}

        def inspect(ids):
            key = tuple(ids.tolist())
            if key not in cache:
                cache[key] = screen(tile, ids, design)
            return cache[key]

        for width, safe in [(0, False), (1, False)] + [(width, True) for width in WIDTHS[:-1]]:
            settings, readers = plan(design, width, safe, inspect)
            plans.append(settings)
            channels.extend(readers)
    return plans, channels


def channel_group(plan_row, channels):
    return [row for row in channels if all(row[key] == plan_row[key] for key in ('design', 'policy', 'width'))]


def read(sites, plan_row, channels, offset):
    result = np.full(len(sites), plan_row['constant'], np.uint32)
    if not channels:
        return result
    weights = np.zeros((len(POSITIONS), len(channels)))
    for index, row in enumerate(channels):
        members = np.fromstring(row['ids'], sep=' ', dtype=int)
        weight = 1. if row['design'] == 'wired' else row['gain'] / len(members)
        weights[np.searchsorted(POSITIONS, members), index] = weight
    tests = sites @ weights + offset > np.array([row['threshold'] for row in channels])
    outputs = np.array([row['output'] for row in channels], np.uint32)
    result |= np.bitwise_or.reduce(np.where(tests, outputs, 0), axis=1)
    return result


def digital(waves, stressed):
    values = waves.copy()
    if stressed:
        values[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
    occupancy = capture(values)
    if occupancy[:, ~LEGAL].any() or not occupancy.any(axis=1).all():
        raise ValueError('illegal digital read')
    left = np.where(occupancy[:, :CONTEXT - 1], np.arange(1, CONTEXT), 0).max(axis=1)
    right = np.where(occupancy[:, CONTEXT:2 * CONTEXT - 1], np.arange(1, CONTEXT), CONTEXT).min(axis=1)
    return ((1 << left) - 1 | (FULL ^ ((1 << right) - 1))).astype(np.uint32)


def errors(result, truth):
    missed = truth & ~result
    extra = result & ~truth
    return dict(cases=len(result), dirty=count_bits(truth).sum(), all_dirty=(truth == FULL).sum(),
                wrong=(result != truth).sum(), unsafe=np.count_nonzero(missed), missing=count_bits(missed).sum(),
                extra=count_bits(extra).sum(), worst_extra=count_bits(extra).max())


def replay(plans, channels):
    ids, sizes, truth = schedule()
    stages = np.arange(len(truth)) < FRAMES
    for stressed in (False, True):
        waves = stimulus(ids, sizes, stressed)
        direct = digital(waves, stressed)
        np.testing.assert_array_equal(direct, truth)
        slots = np.arange(len(waves))
        plate = spatial_trace(hub([POSITIONS]), GRID, slots, waves)
        circuit = spatial_trace(wired_bank(POSITIONS), GRID, slots, waves)
        for plan_row in plans + [dict(design='direct', policy='fft', width=0, exact=True)]:
            design = plan_row['design']
            group = channel_group(plan_row, channels)
            sites = circuit if design == 'wired' else plate
            for offset in ((0.,) if design == 'direct' else (-ALLOWANCE, ALLOWANCE)):
                result = direct if design == 'direct' else read(sites, plan_row, group, offset)
                if (truth & ~result).any() or (plan_row['exact'] and (truth != result).any()):
                    raise ValueError('unqualified output mask')
                for stage, selection in (('balanced', stages), ('diagnostic', ~stages)):
                    yield dict(design=design, policy=plan_row['policy'], width=plan_row['width'], stage=stage,
                               stressed=stressed, offset=offset, **errors(result[selection], truth[selection]))


def perturb(plans, channels):
    truth = incidence()[POSITIONS]
    for condition, change in dict(nominal={}, **STRESSES).items():
        sites = SCALE ** 2 * singletons(hub([POSITIONS], **change))[POSITIONS]
        for plan_row in plans:
            if plan_row['design'] == 'wired':
                continue
            group = channel_group(plan_row, channels)
            for offset in (-ALLOWANCE, 0., ALLOWANCE):
                result = read(sites, plan_row, group, offset)
                failures = np.flatnonzero(truth & ~result)
                if condition == 'nominal' and len(failures):
                    raise ValueError('unsafe nominal singleton')
                yield dict(design=plan_row['design'], policy=plan_row['policy'], width=plan_row['width'],
                           condition=condition, offset=offset, **errors(result, truth),
                           site=POSITIONS[failures[0]] if len(failures) else None,
                           expected=truth[failures[0]] if len(failures) else None,
                           actual=result[failures[0]] if len(failures) else None)


def common_guard(channel, bounds):
    present = min(bound['present'] for bound in bounds)
    absent = max(bound['absent'] for bound in bounds)
    nominal = channel['threshold']
    safe = min(nominal, (np.ceil(present * GRID_STEPS) - 1) / GRID_STEPS)
    return dict(design=channel['design'], policy=channel['policy'], ids=channel['ids'], output=channel['output'],
                present=present, absent=absent, nominal=nominal, threshold=max(0., safe), force=safe < 0,
                old_positive=nominal < present, old_negative=nominal > absent,
                exact=safe >= 0 and absent < safe < present)


def challenge(plans, channels):
    ids, sizes, truth = schedule()
    waves = stimulus(ids, sizes, True)
    models = {name: hub([POSITIONS], **change) for name, change in dict(nominal={}, **STRESSES).items()}
    values = {name: spatial_trace(tile, GRID, np.arange(len(waves)), waves) for name, tile in models.items()}
    guards, cases = [], []
    for settings in plans:
        design = settings['design']
        if (design, settings['policy']) not in (('glass', 'windows'), ('capped', 'sites')):
            continue
        original = channel_group(settings, channels)
        revised = []
        constant = 0
        for channel in original:
            members = np.fromstring(channel['ids'], sep=' ', dtype=int)
            bounds = [screen(tile, members, design) for tile in models.values()]
            guard = common_guard(channel, bounds)
            guards.append(guard)
            if guard['force']:
                constant |= channel['output']
            revised.append(dict(channel, threshold=guard['threshold']))
        for name, sites in values.items():
            for mode, chosen in (('original', original), ('guarded', revised)):
                plan_row = settings if mode == 'original' else dict(settings, constant=constant)
                for offset in (-ALLOWANCE, ALLOWANCE):
                    result = read(sites, plan_row, chosen, offset)
                    if mode == 'guarded' and (truth & ~result).any():
                        raise ValueError('common guard missed a dirty window')
                    for stage, active in (('balanced', slice(None, FRAMES)), ('diagnostic', slice(FRAMES, None))):
                        failed = np.flatnonzero(truth[active] & ~result[active])
                        first = int(failed[0]) + (active.start or 0) if len(failed) else None
                        cases.append(dict(design=design, policy=settings['policy'], condition=name, mode=mode,
                                          offset=offset, stage=stage, **errors(result[active], truth[active]),
                                          slot=first, ids=' '.join(map(str, ids[first, :sizes[first]])) if len(failed) else '',
                                          missed_mask=int(truth[first] & ~result[first]) if len(failed) else 0))
    return guards, cases


def local_shifts():
    width = len(POSITIONS)
    alternating = np.where(np.arange(width) % 2 == 0, 1., -1.)
    ramp = np.linspace(-1., 1., width)
    for name, vector in (('alternating', alternating), ('ramp', ramp)):
        yield name, vector, 0.
        yield name + '_reverse', -vector, 0.
    rng = np.random.default_rng(SEED + 1)
    for index in range(8):
        yield f'corners_{index}', rng.choice([-1., 1.], width), 0.
    for index in range(8):
        yield f'uniform_{index}', rng.uniform(-1., 1., width), 0.
    yield 'larger_mass', np.ones(width), .001
    yield 'smaller_mass', -np.ones(width), .001


def independent_probes():
    return balanced_stream(SEED + 2)


def balanced_stream(seed):
    ids, sizes, truth = schedule()
    rng = np.random.default_rng(seed)
    waves = np.empty((FRAMES, len(GRID)))
    for size in range(1, LIMIT + 1):
        mask = sizes[:FRAMES] == size
        active = ids[:FRAMES][mask, :size]
        waves[mask] = voltage(active, rng.uniform(LOW, HIGH, active.shape), rng.uniform(-np.pi, np.pi, active.shape))
    return ids[:FRAMES], waves, truth[:FRAMES]


def local_challenge(plans, channels, guards):
    lookup = {(row['design'], row['ids']): row for row in guards}
    ids, waves, truth = independent_probes()
    for name, offsets, added in local_shifts():
        tile = hub([POSITIONS], offset=offsets, added_mass=added)
        sites = spatial_trace(tile, GRID, np.arange(FRAMES), waves)
        for settings in plans:
            design = settings['design']
            if (design, settings['policy']) not in (('glass', 'windows'), ('capped', 'sites')):
                continue
            readers, positive, negative = [], [], []
            constant = 0
            for row in channel_group(settings, channels):
                guard = lookup[design, row['ids']]
                threshold = guard['threshold']
                if guard['force']:
                    constant |= row['output']
                else:
                    bound = screen(tile, np.fromstring(row['ids'], sep=' ', dtype=int), design)
                    positive.append(bound['present'] - threshold)
                    negative.append(threshold - bound['absent'])
                readers.append(dict(row, threshold=threshold))
            for offset in (-ALLOWANCE, ALLOWANCE):
                result = read(sites, dict(settings, constant=constant), readers, offset)
                failures = errors(result, truth)
                if (min(positive) > 0 and failures['missing']) or (not constant and min(negative) > 0 and failures['extra']):
                    raise ValueError('local challenge contradicted a bound')
                wrong = np.flatnonzero(truth & ~result)
                yield dict(condition=name, design=design, offset=offset, mass=added,
                           sides=' '.join(map(str, offsets.tolist())), positive=min(positive), negative=min(negative),
                           failed_on=sum(value <= 0 for value in positive), failed_off=sum(value <= 0 for value in negative),
                           slot=wrong[0] if len(wrong) else None,
                           ids=' '.join(str(site) for site in ids[wrong[0]] if site >= 0) if len(wrong) else '',
                           missed_mask=int(truth[wrong[0]] & ~result[wrong[0]]) if len(wrong) else 0, **failures)


def envelope(plans, channels):
    models = {name: hub([POSITIONS], **change) for name, change in dict(nominal={}, **STRESSES).items()}
    for name, offsets, mass in local_shifts():
        models[name] = hub([POSITIONS], offset=offsets, added_mass=mass)
    _, waves, truth = balanced_stream(SEED + 3)
    routes, guards, cases = [], [], []
    for settings in plans:
        design = settings['design']
        if (design, settings['policy']) not in (('glass', 'windows'), ('capped', 'sites')):
            continue
        revised = []
        uncertain = constant = 0
        for row in channel_group(settings, channels):
            ids = np.fromstring(row['ids'], sep=' ', dtype=int)
            bounds = [screen(tile, ids, design) for tile in models.values()]
            present = min(item['present'] for item in bounds)
            absent = max(item['absent'] for item in bounds)
            threshold = (np.ceil(present * GRID_STEPS) - 1) / GRID_STEPS
            if threshold < 0:
                constant |= row['output']
            if threshold <= absent:
                uncertain |= row['output']
            guards.append(dict(design=design, policy=settings['policy'], ids=row['ids'], output=row['output'],
                               present=present, absent=absent, threshold=max(0., threshold), force=threshold < 0,
                               exact=threshold > absent, geometries=len(bounds)))
            revised.append(dict(row, threshold=max(0., threshold)))
        routes.append((dict(settings, constant=constant), revised, uncertain | constant))
    for condition, tile in models.items():
        sites = spatial_trace(tile, GRID, np.arange(FRAMES), waves)
        for plan_row, readers, uncertain in routes:
            for offset in (-ALLOWANCE, ALLOWANCE):
                result = read(sites, plan_row, readers, offset)
                if (truth & ~result).any() or (result & ~(truth | uncertain)).any():
                    raise ValueError('result outside certified mask interval')
                cases.append(dict(condition=condition, design=plan_row['design'], policy=plan_row['policy'],
                                  offset=offset, uncertain=uncertain, bound=count_bits(~truth & uncertain).sum(),
                                  **errors(result, truth)))
    return guards, cases