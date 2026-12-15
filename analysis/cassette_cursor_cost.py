"""R144. End-to-end prices and cursor latency, including unused shifted evaluations."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_exception_holdout import BLOCK, resample
from analysis.cassette_reuse import CAPACITY
from analysis.cassette_reuse_cost import MECHANICAL, selector
from simulations.cassette_fixed_rom import DRIVE, SLOT


def controller(plan, trace):
    storage = 0
    ops = 2 + 5 * trace['submitted'] + trace['tested']
    tests = 7 * CONTEXT * (trace['tested'] + trace['memo_tests'])
    if plan.depth:
        storage += CONTEXT + 2 * plan.depth + 2
        ops[:, 0] += 1
    if plan.memo != 'none':
        recent = plan.memo == 'recent'
        storage += (CAPACITY if recent else BLOCK) * (CONTEXT + 2) + int(recent)
        ops += 2 * trace['memo_query'] + trace['memo_hit'] + 1
        ops[:, 0] += 1
    if plan.suffix:
        storage += BLOCK * (plan.suffix + 3) + BLOCK
        ops += 4 + trace['submitted']
        ops[:, 0] += CONTEXT
        tests += 7 * plan.suffix
    return storage, ops, tests


def bill(plan, trace, device, parts, probes, cold=False):
    mechanical = device in MECHANICAL
    if cold and not mechanical:
        raise ValueError('qualification requires a physical selector')
    memory, ops, tests = controller(plan, trace)
    demand = trace['loaded']
    loads = int(demand.sum())
    blocks, requests = demand.shape
    drive = receive = logic = routing = 0.
    startup = 0
    if plan.bank:
        counts = dict(depth=plan.depth, loads=1, indexed=0, scanned=0, bank=True)
        storage, read, _, _, _, _, _ = selector(counts, device, parts, False)
        read_ops = demand * read
        if device == 'indexed':
            read_ops += 2 * demand * probes[trace['key']]
        ops += read_ops
        counts.update(loads=loads, indexed=int((demand * probes[trace['key']]).sum()))
        _, all_ops, _, drive, receive, logic, routing = selector(counts, device, parts, cold)
        startup = int(all_ops - read_ops.sum())
        if startup < 0 or (not cold and startup):
            raise ValueError('readout ledger does not reconcile')
        memory += storage
    elif plan.source == 'base':
        memory += SIZE ** 2 * plan.depth
        ops += demand
    elif loads:
        raise ValueError('unpaid lookup')
    need = ops * 1e-6 + (1000 * DRIVE * demand if mechanical else 0.)
    if need.max() > DEADLINE_MS:
        raise ValueError('missed the proposal ceiling')
    target = trace['rounds'] + .5 * trace['submitted']
    elapsed = target + ops * 1e-6
    if mechanical:
        elapsed += 1000 * SLOT * demand
    setup = startup * 1e-6 + (1000 * SLOT * SIZE if cold else 0.)
    elapsed[0, 0] += setup
    per_block = elapsed.sum(axis=1)
    duration = float(per_block.sum())
    idle = duration * (1 + 8e-6 * memory)
    operations = int(ops.sum()) + startup
    support = 1000 + operations + .001 * tests.sum() + idle + drive + receive + logic + routing
    count = blocks * requests
    rounds = int(trace['rounds'].sum())
    submitted = int(trace['submitted'].sum())
    extra = (duration - count * (1 + 2e-6)) / (count - rounds) if rounds < count else None
    record = dict(policy=plan.name, device=device, cold=cold, requests=count, rounds=rounds, submitted=submitted,
                  slots=(loads + SIZE * int(cold)) if mechanical else 0, storage_bytes=memory, operations=operations,
                  compared_bits=tests.sum(), target_ms=target.sum(), setup_ms=setup, total_ms=duration,
                  ms_per_answer=duration / count, first_ms=elapsed[:, 0].mean(), p95_ms=np.quantile(elapsed, .95),
                  worst_ms=elapsed.max(), max_proposal_ms=need.max(), extra_trip_to_tie_ms=extra,
                  idle_nj=idle, drive_nj=drive, receive_nj=receive, logic_nj=logic, routing_nj=routing, support_nj=support,
                  per_answer_1_5_nj=(1000 * target.sum() + support) / count,
                  per_answer_2_nj=(1000 * (rounds + submitted) + support) / count)
    return record, per_block


def costs(plan, trace, hardware, probes):
    devices = ('aperture_code', 'awake_code', 'wired_code', 'dense', 'indexed') if plan.bank else ('local',)
    for device in devices:
        yield bill(plan, trace, device, hardware.get(plan.depth), probes)
        if device in MECHANICAL:
            yield bill(plan, trace, device, hardware.get(plan.depth), probes, True)


def intervals(bills, durations):
    """Pair by original block, without reselecting the winner in each resample."""
    warm = [row for row in bills if not row['cold']]
    best = min((row for row in warm if row['device'] not in MECHANICAL), key=lambda row: row['total_ms'])
    number = len(durations['single', 'local'])
    _, draws = resample(np.arange(number))
    averages = {key: draws @ values / best['requests'] for key, values in durations.items()}
    baseline = averages['single', 'local']
    alternative = averages[best['policy'], best['device']]
    for row in warm:
        samples = averages[row['policy'], row['device']]
        low, high = np.quantile(samples, [.025, .975])
        delta = np.quantile(samples - baseline, [.025, .975])
        gap = np.quantile(samples - alternative, [.025, .975])
        yield dict(policy=row['policy'], device=row['device'], low=low, high=high, vs_single_low=delta[0],
                   vs_single_high=delta[1], best=best['policy'], best_device=best['device'],
                   vs_best_low=gap[0], vs_best_high=gap[1])


def envelope(bills):
    """For which nonnegative common round toll is each warm policy fastest?"""
    warm = [row for row in bills if not row['cold']]
    winners = []
    for row in warm:
        start, end = 0., np.inf
        for other in warm:
            difference = row['rounds'] - other['rounds']
            room = other['total_ms'] - row['total_ms']
            if difference > 0:
                end = min(end, room / difference)
            elif difference < 0:
                start = max(start, room / difference)
            elif room < 0:
                end = -1.
        if start < end:
            winners.append(dict(policy=row['policy'], device=row['device'], start_ms=start,
                                end_ms=end if np.isfinite(end) else None, rounds=row['rounds'], total_ms=row['total_ms']))
    return sorted(winners, key=lambda item: item['start_ms'])