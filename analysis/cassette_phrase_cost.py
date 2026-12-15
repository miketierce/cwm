"""R138. Whole-service sensitivity prices for matched continuation selectors."""

import numpy as np

from analysis.cassette_exception import COUNT, SIZE
from analysis.cassette_exception_cost import DEADLINE_MS, events, price
from analysis.cassette_exception_holdout import resample
from analysis.cassette_phrase import DEPTHS
from simulations.cassette_fixed_rom import DRIVE, SLOT, WINDOW
from simulations.cassette_joint_rom import APERTURE


DIRECT = ('dense', 'repeated_dense', 'indexed', 'wired', 'wired_code')
PHYSICAL = ('aperture', 'aperture_code', 'awake', 'awake_code')


def charge(row, device, parts=None, qualify=False):
    physical = device in PHYSICAL
    path = device.split('_')[0]
    code = device.endswith('_code')
    if qualify and not physical:
        raise ValueError('only physical paths have startup qualification')
    depth, attempts, submitted = row['depth'], row['attempts'], row['submitted']
    if not attempts <= submitted <= attempts * depth or row['rounds'] + submitted != row['windows']:
        raise ValueError('invalid submitted work')
    slots = (attempts + (SIZE if qualify else 0)) if physical else 0
    counts = events(dict(row, path='serial' if device == 'serial' else 'phrase', stage=-1))
    counts['operations'] += 3 * (submitted - attempts)
    counts['setup_ms'] = 1000 * SLOT * slots + .5 * (submitted - attempts)
    storage = SIZE ** 2 * depth
    drive = receive = logic = routing = 0.
    maximum = 0
    if device == 'serial':
        storage = 0
    elif device in ('dense', 'repeated_dense'):
        repeated = device == 'repeated_dense'
        storage = COUNT if repeated else COUNT * depth
        counts['operations'] += submitted if repeated else attempts
        maximum = depth if repeated else 1
    elif device == 'indexed':
        storage += 2 * (SIZE ** 2 + 1) + (1 + depth) * parts['keys']
        counts['operations'] += 4 * attempts + 2 * row['probes']
        maximum = 4 + 2 * SIZE.bit_length()
    elif physical or path == 'wired':
        visits = slots if physical else attempts
        if code:
            storage = SIZE ** 2 * ((parts['code_bits'] + 7) // 8) + depth * parts['vocabulary']
            storage += (parts['straps'] * parts['code_bits'] + 7) // 8
            counts['operations'] += visits
        else:
            storage += (parts['strap_bits'] + 7) // 8
        contacts = parts['code_contacts' if code else 'contacts']
        taps = parts['plates'] + parts['straps'] + parts['joined'] + contacts
        counts['operations'] += 3 * visits + attempts
        maximum = 4 + int(code)
        if physical:
            counts['operations'] += 7 * slots
            maximum += 7
            taps += 3 * parts['opposed']
            drive = 3 * slots * DRIVE * 1000
            receive = parts['pickups'] * slots * (APERTURE if path == 'aperture' else WINDOW) * 1000
            logic = .001 * slots * parts['comparisons']
        else:
            logic = .001 * visits * parts['keys']
        routing = .001 * visits * taps
    elif device not in ('base', 'ordinary'):
        raise ValueError('unknown selector')
    counts['helper_bytes'] = storage
    budget = price(row, counts)
    support = budget['other_nj'] + drive + receive + routing + logic
    target_ms = row['rounds'] + .5 * submitted
    total_ms = target_ms + slots * SLOT * 1000 + counts['operations'] * 1e-6
    need_ms = 1000 * DRIVE * int(physical) + (6 * depth + 2 + maximum) * 1e-6 if attempts else 0.
    if need_ms > DEADLINE_MS:
        raise ValueError('modeled candidate deadline failure')
    return dict(method=row['method'], depth=depth, device=device, physical=physical, qualify=qualify,
                slots=slots, storage_bytes=storage, operations=counts['operations'], target_ms=target_ms,
                required_ms=need_ms, total_ms=total_ms, idle_nj=budget['standing_nj'], drive_nj=drive,
                receive_nj=receive, logic_nj=logic, routing_nj=routing, support_nj=support,
                per_id_1_5_nj=(1000 * target_ms + support) / row['tokens'],
                per_id_2_nj=(1000 * row['windows'] + support) / row['tokens'])


def costs(verified, hardware):
    specs = {row['depth']: row for row in hardware}
    tokens = verified[0]['tokens']
    serial = dict(method='serial', depth=0, tokens=tokens, attempts=0, submitted=0, singles=tokens,
                  rounds=tokens, windows=tokens, wrong=0, discarded=0)
    yield charge(serial, 'serial')
    for row in verified:
        if row['method'] != 'full':
            yield charge(row, row['method'])
            continue
        parts = specs[row['depth']]
        for device in DIRECT + PHYSICAL:
            yield charge(row, device, parts)
            if device in PHYSICAL:
                yield charge(row, device, parts, True)


def comparison(verified, bills):
    direct = [row for row in bills if not row['physical']]
    for field, extra in (('per_id_1_5_nj', 500), ('per_id_2_nj', 1000)):
        best = min(direct, key=lambda row: row[field])
        for row in verified:
            if row['method'] != 'full':
                continue
            candidates = [item for item in bills if item['method'] == 'full' and item['depth'] == row['depth']
                          and not item['qualify']]
            reader = min((item for item in candidates if item['physical']), key=lambda item: item[field])
            same = min((item for item in candidates if not item['physical']), key=lambda item: item[field])
            target = 1000 * row['rounds'] + extra * row['submitted']
            yield dict(extra_nj=extra, depth=row['depth'], device=reader['device'], cost=reader[field],
                       same_depth=same['device'], same_cost=same[field], best=best['device'],
                       best_depth=best['depth'], best_cost=best[field], target_only=target / row['tokens'],
                       support_per_launch=reader['support_nj'] / row['attempts'],
                       allowance_per_launch=(best[field] * row['tokens'] - target) / row['attempts'],
                       excess_per_launch=(reader[field] - best[field]) * row['tokens'] / row['attempts'])


def uncertainty(prompts, hardware):
    """Resample paired prompts, retaining one service startup rather than one per prompt."""
    specs = {row['depth']: row for row in hardware}
    groups = {depth: [row for row in prompts if row['method'] == 'full' and row['depth'] == depth]
              for depth in DEPTHS}
    _, draws = resample(np.arange(len(groups[1])))
    for depth, group in groups.items():
        np.testing.assert_array_equal([row['prompt'] for row in group], np.arange(len(group)))
        tokens = np.array([row['tokens'] for row in group])
        totals = draws @ tokens
        target = draws @ np.array([row['rounds'] * 1000 + 500 * row['submitted'] for row in group])
        samples = {}
        for device in ('aperture', 'aperture_code', *DIRECT):
            bills = [charge(row, device, specs[depth]) for row in group]
            support = 1000 + draws @ np.array([row['support_nj'] - 1000 for row in bills])
            samples[device] = (target + support) / totals
        for device, values in samples.items():
            low, high = np.quantile(values, [.025, .975])
            diff_low, diff_high = np.quantile(values - samples['wired_code'], [.025, .975])
            yield dict(depth=depth, device=device, low=low, high=high,
                       minus_wired_code_low=diff_low, minus_wired_code_high=diff_high)