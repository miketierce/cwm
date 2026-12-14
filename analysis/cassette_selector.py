"""R67. On mixed pairs the early majority already performs KEEP, for either carry."""

import argparse
from itertools import groupby, product
from operator import itemgetter
from pathlib import Path

import numpy as np

from analysis.cassette_linked import LINKED, PROTOCOL as LINKED_PROTOCOL, hold_ms, transitions
from analysis.cassette_receiver_programs import ARMS, JITTER, cost, digital, execute, inputs, original
from analysis.cassette_receiver_replay import histories
from analysis.cassette_receiver_study import BASE, DELAY, ROOT, SHIFTS, labels, load, pair, rows, save, sources
from simulations.cassette_receiver import MAJORITY, OFFSET, SLOTS, TRIPLES


PROTOCOL = ROOT / 'docs/CASSETTE_SELECTOR_PROTOCOL.md'
SEEDS = (20268214, 20268215, 20268216)
POLICIES = ('original', 'boundary', 'mixed', 'always')


def select(policy, first, second, enable, start):
    if policy == 'original':
        return enable
    if policy == 'always':
        return np.ones_like(enable, dtype=bool)
    if policy not in ('boundary', 'mixed'):
        raise ValueError('unknown read selector')
    return enable | ((first != second) & (start | (policy == 'mixed')))


def requirements(policy, start):
    first, second, carry = TRIPLES.T
    early = select(policy, first, second, np.zeros(8, bool), start)
    np.testing.assert_array_equal(np.where(early, MAJORITY, carry), carry)
    return np.stack((np.ones(8, bool), ~early))


def separation(bank, samples, rate, clocks):
    masks = {policy: (requirements(policy, True), requirements(policy, False)) for policy in POLICIES[:-1]}
    for sample, clock in zip(samples, clocks):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        bounds = [transitions(pair(clock, early, late), bank.frequency, bank.quiet, sample.lane.cutoff,
                              hold_ms(bank.frequency, rate, early, late)) for early, late in product(SHIFTS, repeat=2)]
        start = np.min([value[0] for value in bounds], axis=0)
        absolute = np.min([value[1] for value in bounds], axis=0)
        for policy, (initial, inside) in masks.items():
            startup = start[initial].min()
            preset = np.where(initial[:, None], absolute, np.inf).min()
            continuation = np.where(inside[:, None] & LINKED, absolute, np.inf).min()
            yield dict(path=path, **labels(sample), policy=policy, startup_mv=startup, preset_mv=preset,
                       linked_mv=continuation, minimum_mv=min(startup, preset, continuation),
                       update_mv=absolute[0].min(), keep_mv=absolute[1, :, initial[1]].min())


def replay(base, bank, examples):
    """Roll both complex readings forward using only the selected bit and the two word presets."""
    stored = {record[0]['case']: record for record in examples}
    key = itemgetter('case', 'previous', 'inverted', 'shifted')
    for identity, group in groupby(rows(base / 'replay/words.csv'), key):
        case, previous, inverted, shifted = identity
        record, sample, clock, trace = stored[case]
        steps = list(group)
        if len(steps) != 16:
            raise ValueError('incomplete word pair')
        offsets = (int(record['early']), int(record['late'])) if shifted == 'True' else (0, 0)
        selected = pair(clock, *offsets)
        np.testing.assert_array_equal(selected.first, selected.fitted)
        turn = int(record['turn'])
        phase = np.cumsum([float(record[name]) for name in ('common_deg', 'slip_deg')])
        axes = np.exp(1j * np.deg2rad(phase))
        drives = np.vstack((trace[-9:], np.ones((7, 3), complex)))
        sign = 1 - 2 * int(inverted)
        for policy in POLICIES[:-1]:
            state = np.zeros(2, complex)
            wrong = []
            for index, step in enumerate(steps):
                if index % 8 == 0:
                    carry = int(step['incoming'])
                first, second = int(step['first']), int(step['second'])
                use_early = select(policy, first, second, step['update'] == 'True', index % 8 == 0)
                bits = np.array([first, second, carry])
                now = selected.current[:, turn][:, SLOTS, bits] @ drives[index]
                echo = selected.fitted[:, turn][:, SLOTS, bits] @ drives[index]
                early, late = ((now + state) * axes).real
                state = state * selected.ratio + echo
                noise = sign * 3 * bank.quiet if index == 8 else 0.
                stored_value = float(record['retained']) * (early + noise) + sign * abs(float(record['stored_error_mv']))
                result = early + noise if use_early else late - noise - float(record['weight']) * stored_value
                result -= sign * OFFSET * sample.lane.cutoff
                if policy == 'original':
                    np.testing.assert_allclose(result, float(step['decision_mv']), atol=1e-8, rtol=0)
                if index == 8:
                    crossing = result
                carry = int(result > 0)
                wrong.append(carry != int(step['expected']))
            yield dict(case=case, previous=previous, inverted=inverted, shifted=shifted, policy=policy,
                       crossing_mv=crossing, stage_errors=sum(wrong), final_error=int(wrong[-1]))


def run(bank, samples, clocks, fixed, rate, seed):
    triples, *workload = inputs(seed)
    first, second, enable, initial = workload
    table = (triples[:, :1], triples[:, 1:2], np.ones((len(triples), 1), bool), triples[:, 2])
    readings = execute(bank, clocks, fixed, rate, seed, table)
    target = np.stack((triples.sum(axis=1) >= 2, triples[:, 2]), axis=1)
    start = np.arange(enable.shape[1]) == 0
    expected = digital(workload)
    for policy in POLICIES:
        early = select(policy, *triples[:, :2].T, np.zeros(len(triples), bool), True)
        keep = np.where(early[:, None, None, None], readings[:, 0], readings[:, 1])
        missed = np.stack((readings[:, 0], keep), axis=1) != target[:, :, None, None, None]
        mask = select(policy, first, second, enable, start)
        program = execute(bank, clocks, fixed, rate, seed, (first, second, mask, initial))
        actual = program[np.arange(mask.size), (~mask).ravel().astype(int)].reshape((*mask.shape, *program.shape[2:]))
        failed = actual != expected[:, :, None, None, None]
        for path in ('plate', 'filter'):
            subset = np.array([(sample.edge == 'filter') == (path == 'filter') for sample in samples])
            for arm, jitter in np.ndindex(len(ARMS), len(JITTER)):
                errors = failed[:, :, arm, jitter][..., subset]
                checks = missed[:, :, arm, jitter][..., subset]
                yield dict(seed=seed, path=path, policy=policy, arm=ARMS[arm], rms_us=JITTER[jitter],
                           table=checks.size, table_errors=checks.sum(), stages=errors.size, stage_errors=errors.sum(),
                           update_errors=errors[enable].sum(), keep_errors=errors[~enable].sum(),
                           words=errors[:, -1].size, wrong_words=errors.any(axis=1).sum(), final_errors=errors[:, -1].sum())


def costs(bank, seed):
    _, first, second, enable, _ = inputs(seed)
    ledger = cost(bank, 1, seed)
    start = np.arange(enable.shape[1]) == 0
    for policy in POLICIES:
        mask = select(policy, first, second, enable, start)
        holds = int((~mask).sum())
        checks = {'original': 0, 'boundary': len(first), 'mixed': enable.size, 'always': 0}
        yield dict(ledger, policy=policy, operand_xors=checks[policy], selector_gates=checks[policy],
                   holds=holds, projections=mask.size + holds, subtractions=holds, early_reads=int(mask.sum()),
                   rerouted=int((mask & ~enable).sum()), receiver_values=int(holds > 0))


def aggregate(cases):
    key = itemgetter('path', 'policy', 'arm', 'rms_us')
    for identity, group in groupby(sorted(cases, key=key), key):
        path, policy, arm, rms = identity
        data = list(group)
        if [row['seed'] for row in data] != list(SEEDS):
            raise ValueError('missing program seed')
        counts = {field: sum(row[field] for row in data) for field in list(data[0])[5:]}
        yield dict(path=path, policy=policy, arm=arm, rms_us=rms, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, _, hashes, rate, clocks = load()
    fixed = [clock for clock, _ in original()[-1][1, DELAY]]
    if not all(row['shared_ok'] == 'True' for row in rows(base / 'linked/cases.csv')):
        raise ValueError('failed shared gate')
    bounds = list(separation(bank, samples, rate, clocks))
    paired = list(replay(base, bank, histories(base, bank, samples, clocks)))
    cases = [row for seed in SEEDS for row in run(bank, samples, clocks, fixed, rate, seed)]
    summary = list(aggregate(cases))
    ledger = [row for seed in SEEDS for row in costs(bank, seed)]
    files = {'bounds.csv': bounds, 'replay.csv': paired, 'cases.csv': cases, 'summary.csv': summary, 'costs.csv': ledger}
    inputs_used = [Path(__file__), PROTOCOL, LINKED_PROTOCOL, ROOT / 'analysis/cassette_receiver_programs.py',
                   ROOT / 'analysis/cassette_receiver_replay.py', ROOT / 'analysis/cassette_linked.py',
                   ROOT / 'analysis/cassette_difference_programs.py']
    save(base / 'selector', files, hashes, sources() + inputs_used, seeds=SEEDS, arms=ARMS, policies=POLICIES)
    for policy in POLICIES[:-1]:
        group = [row for row in bounds if row['path'] == 'plate' and row['policy'] == policy]
        print(policy, sum(row['minimum_mv'] > 0 for row in group), '/', len(group), 'start/preset/linked/late mV',
              *[round(min(row[key] for row in group), 4) for key in ('startup_mv', 'preset_mv', 'linked_mv', 'keep_mv')])
        print('paired stage/final', *[sum(row[key] for row in paired if row['policy'] == policy)
                                        for key in ('stage_errors', 'final_error')])
    for row in summary:
        if row['arm'] == 'joint':
            print(row['path'], row['policy'], row['rms_us'], 'table/stage/final errors',
                  row['table_errors'], row['stage_errors'], row['final_errors'])


if __name__ == '__main__':
    main()