"""R141. Separate loads, dependent search steps, target occupancy and return trips."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_exception_holdout import resample
from analysis.cassette_phrase_cost import charge
from analysis.cassette_reuse import CAPACITY
from simulations.cassette_fixed_rom import DRIVE, SLOT


DEVICES = ('aperture_code', 'awake_code', 'wired_code', 'indexed', 'dense', 'list')
MECHANICAL = ('aperture_code', 'awake_code')


def search_cost(row):
    """Steps are on the dependent path. Parallel tag tests still switch and cost energy."""
    storage = operations = maximum = 0
    prompts = row['prompts']
    if row['store'] != 'none':
        capacity = 1 if row['store'] == 'last' else CAPACITY
        storage += capacity * (4 + row['depth']) + int(row['store'] in ('serial', 'parallel'))
        operations += prompts + row['fills'] + row['hits']
        maximum += 2
    if row['state'] != 'none' or row['recent'] != 'none':
        storage += 1 + (9 if row['state'] == 'lag9' and row['recent'] == 'none' else CAPACITY)
        operations += prompts + row['tokens'] + row['copied'] + row['recent_lanes']
        maximum += 2 * row['depth'] + 2
    for stage in ('store', 'state', 'recent'):
        policy = row[stage]
        if policy == 'none':
            continue
        operations += row[stage + '_steps'] * (2 if policy == 'parallel' else 1)
        maximum += CAPACITY if policy == 'serial' else 1 + int(policy == 'parallel')
    bits = 19 * row['store_tests'] + 7 * (CONTEXT * row['state_tests'] + 3 * row['recent_tests'])
    return storage, operations, maximum, bits


def selector(row, device, parts, qualify):
    """Remove the common target/controller portion from one R138 unit-load bill."""
    loads = row['loads']
    if device == 'local':
        if loads or row['bank']:
            raise ValueError('missing lookup device')
        return 0, 0, 0, 0., 0., 0., 0.
    if device == 'list':
        storage = SIZE ** 2 * row['depth'] + parts['keys'] * (3 + row['depth'])
        return storage, row['scanned'] + loads, parts['keys'] + 1, 0., 0., 0., 0.
    unit = dict(method='full', depth=row['depth'], attempts=1, singles=0, tokens=2, submitted=1,
                rounds=1, windows=2, wrong=0, discarded=0, probes=0)
    warm = charge(unit, device, parts)
    shared = 2 * unit['tokens'] + 3 * unit['submitted']
    ops = (warm['operations'] - shared) * loads
    if device == 'indexed':
        ops += 2 * row['indexed']
    hardware = ('drive_nj', 'receive_nj', 'logic_nj', 'routing_nj')
    increments = {key: warm[key] * loads for key in hardware}
    if qualify:
        cold = charge(unit, device, parts, True)
        ops += cold['operations'] - warm['operations']
        for key in increments:
            increments[key] += cold[key] - warm[key]
    maximum = {'indexed': 4 + 2 * SIZE.bit_length(), 'dense': 1, 'wired_code': 5,
               'aperture_code': 12, 'awake_code': 12}[device]
    return warm['storage_bytes'], ops, maximum, *(increments[key] for key in hardware)


def bill(row, device, parts=None, qualify=False):
    mechanical = device in MECHANICAL
    if (qualify and not mechanical) or row['wrong'] or row['windows'] + row['copied'] != row['tokens'] + row['discarded']:
        raise ValueError('invalid service bill')
    local_bytes, extra, bound, bits = search_cost(row)
    storage, read_ops, longest, drive, receive, logic, routing = selector(row, device, parts, qualify)
    base_ops = 2 * row['tokens'] + 3 * row['submitted'] + row['discarded']
    ops = base_ops + extra + read_ops
    slots = row['loads'] + (SIZE if qualify else 0) if mechanical else 0
    target = row['rounds'] + .5 * row['submitted']
    service = 1000 * SLOT * slots
    total = target + service + ops * 1e-6
    idle = total * (1 + 8e-6 * (storage + local_bytes))
    support = 1000 + idle + ops + .001 * bits + drive + receive + logic + routing
    need = 1000 * DRIVE * int(mechanical) + (6 * row['depth'] + 2 + bound + longest) * 1e-6
    if need > DEADLINE_MS:
        raise ValueError('candidate deadline missed')
    tokens = row['tokens']
    return dict(route=row['route'], device=device, qualify=qualify, slots=slots, storage=storage,
                local_bytes=local_bytes, local_ops=extra, read_ops=read_ops, operations=ops, compared_bits=bits,
                target_ms=target, slot_ms=service, total_ms=total, required_ms=need, ms_per_id=total / tokens,
                plus_1ms_per_round=(total + row['rounds']) / tokens, idle_nj=idle, drive_nj=drive, receive_nj=receive,
                logic_nj=logic, routing_nj=routing, support_nj=support,
                per_id_1_5_nj=(1000 * target + support) / tokens,
                per_id_2_nj=(1000 * row['windows'] + support) / tokens)


def ledger(summaries, hardware):
    for row in summaries:
        for device in DEVICES if row['bank'] else ('local',):
            yield bill(row, device, hardware.get(row['depth']))
            if device in MECHANICAL:
                yield bill(row, device, hardware[row['depth']], qualify=True)


def crossovers(summaries, bills):
    """A common target stall cancels for the same schedule. Probe stalls are one-sided."""
    warm = {(row['route'], row['device']): row['total_ms'] for row in bills if not row['qualify']}
    reference = min((row for row in summaries if not row['bank']), key=lambda row: warm[row['route'], 'local'])
    for row in summaries:
        if not row['bank']:
            continue
        name = row['route']
        duration = warm[name, 'aperture_code']
        difference = duration - warm[reference['route'], 'local']
        avoided = reference['rounds'] - row['rounds']
        yield dict(route=name, local=reference['route'], delta_local_ms=difference, fewer_rounds=avoided,
                   common_stall_ms=difference / avoided if avoided > 0 and difference > 0 else None,
                   delta_matched_ms=duration - warm[name, 'wired_code'],
                   list_extra_us=1000 * (duration - warm[name, 'list']) / row['scanned'] if row['scanned'] else None,
                   indexed_extra_us=1000 * (duration - warm[name, 'indexed']) / row['indexed'] if row['indexed'] else None,
                   dense_extra_us=1000 * (duration - warm[name, 'dense']) / row['loads'] if row['loads'] else None)


def paired(plans, details, hardware):
    """Prompt-level latency deltas against serial generation and the same all-electronic route."""
    grouped = {plan.name: [] for plan in plans}
    for item in details:
        grouped[item['route']].append(item)
    number = len(grouped[plans[0].name])
    _, draws = resample(np.arange(number))
    samples = {}
    for plan in plans:
        group = grouped[plan.name]
        np.testing.assert_array_equal([item['prompt'] for item in group], np.arange(number))
        for device in ('aperture_code', 'wired_code', 'dense') if plan.bank else ('local',):
            values = []
            for item in group:
                row = dict(**item, depth=plan.depth, store=plan.store, state=plan.state, recent=plan.recent,
                           bank=plan.bank, prompts=1, wrong=0)
                values.append(bill(row, device, hardware.get(plan.depth))['ms_per_id'])
            samples[plan.name, device] = draws @ np.array(values) / number
    serial = samples['local_0_none_none_none', 'local']
    for (name, device), values in samples.items():
        direct = samples[name, 'wired_code'] if device == 'aperture_code' else values
        low, high = np.quantile(values, [.025, .975])
        cheaper, dearer = np.quantile(values - serial, [.025, .975])
        begin, end = np.quantile(values - direct, [.025, .975])
        yield dict(route=name, device=device, low=low, high=high, delta_serial_low=cheaper,
                   delta_serial_high=dearer, delta_wire_low=begin if device == 'aperture_code' else None,
                   delta_wire_high=end if device == 'aperture_code' else None)