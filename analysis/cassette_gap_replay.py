"""Replay the saved independent presets and a shared R70 counterexample through actual feedback."""

import argparse
from itertools import groupby, product
from operator import itemgetter
from pathlib import Path

import numpy as np

from analysis.cassette_gap_overlap import PROTOCOL, joint_drive, launch_values
from analysis.cassette_gap_study import BASE, LIMIT, PRIOR, READ, ROOT, assemble, load, save, sources
from analysis.cassette_receiver_replay import histories, pair, rows
from simulations.cassette_gap_read import OFFSET, branch


WORDS = PRIOR / 'replay/words.csv'


def programs(bank, samples, clocks, gaps):
    examples = {row['case']: (row, sample, clock, drives) for row, sample, clock, drives in histories(PRIOR, bank, samples, clocks)}
    by_sample = {(item.edge, item.capture, item.tail): gap for item, gap in zip(samples, gaps)}
    for identity, group in groupby(rows(WORDS), itemgetter('case', 'previous', 'inverted', 'shifted')):
        case, previous, inverted, shifted = identity
        record, sample, clock, trace = examples[case]
        gap = by_sample[sample.edge, sample.capture, sample.tail]
        steps = list(group)
        drives = np.vstack((trace[-9:], np.ones((7, 3), complex)))
        yield 'saved', record, sample, gap, clock, steps, drives
        if record['mode'] == 'joint' and shifted == 'True' and (int(previous), int(inverted)) in ((0, 0), (7, 1)):
            for turn in range(4):
                changed = drives.copy()
                changed[:9] = joint_drive(bank, clock, gap, turn)
                yield 'shared', dict(record, turn=turn), sample, gap, clock, steps, changed


def replay(bank, program, policy, factor=1.):
    source, record, sample, gap, clock, steps, drives = program
    turn = int(record['turn'])
    selected = pair(clock, -1, 1) if steps[0]['shifted'] == 'True' else pair(clock, 0, 0)
    common, slip = float(record['common_deg']), float(record['slip_deg'])
    axes = np.exp(1j * np.deg2rad([common - 1, common, common + slip]))
    level = sample.lane.cutoff
    sign = 1 - 2 * int(steps[0]['inverted'])
    state = np.zeros(3, complex)
    if np.max(abs(abs(drives) - 1)) > .1 + 1e-12 or np.max(abs(np.angle(drives))) > 2 * np.pi * bank.frequency * LIMIT * 1e-6 + 1e-12:
        raise ValueError('invalid launch history')
    for index, (step, drive) in enumerate(zip(steps, drives)):
        if index % 8 == 0:
            carry = int(step['incoming'])
        left, right = int(step['first']), int(step['second'])
        triple = 4 * left + 2 * right + carry

        def terms(key):
            pre = launch_values(getattr(gap, key), turn, triple, drive)[2]
            return np.r_[pre, launch_values(getattr(selected, key), turn, triple, drive)]

        probe, early, late = ((state + terms('current')) * axes).real
        state = state * gap.ratio + terms('fitted')
        noise = sign * 3 * bank.quiet if index == 8 else 0.
        limit = level * (factor - OFFSET)
        projection = probe - noise
        mixed = branch(projection, limit)
        active = step['update'] == 'True'
        use_early = active or (policy == 'wave' and mixed)
        held = float(record['retained']) * (early + noise) + sign * abs(float(record['stored_error_mv']))
        decision = early + noise if use_early else late - noise - float(record['weight']) * held
        decision -= sign * OFFSET * level
        if source == 'saved' and policy == 'no_gap':
            np.testing.assert_allclose(decision, float(step['decision_mv']), rtol=0, atol=1e-8)
        expected = int(step['expected'])
        yield dict(source=source, case=step['case'], previous=step['previous'], inverted=step['inverted'],
                   shifted=step['shifted'], policy=policy, turn=turn, step=index, code=triple,
                   gap_mv=projection, limit_mv=limit, inside_mv=limit - abs(projection), mixed=mixed,
                   branch_wrong=bool(not active and mixed != (left != right)), early=use_early, decision_mv=decision,
                   expected=expected, observed=int(decision > 0), wrong=bool((decision > 0) != expected),
                   **{f'gain_{slot}': abs(value) for slot, value in enumerate(drive)},
                   **{f'phase_{slot}': np.angle(value) for slot, value in enumerate(drive)})
        carry = int(decision > 0)


def replay_sources():
    return sources() + [PROTOCOL, Path(__file__), ROOT / 'analysis/cassette_gap_overlap.py',
                        ROOT / 'analysis/cassette_receiver_replay.py', ROOT / 'analysis/cassette_linked.py',
                        PRIOR / 'bounds/cases.csv', PRIOR / 'bounds/witnesses.csv', WORDS]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'replay')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    data = [row for program in programs(bank, samples, clocks, gaps) for policy in ('no_gap', 'wave')
            for row in replay(bank, program, policy)]
    save(output, {'words.csv': data}, hashes, replay_sources(), gap_shift=1, gap_slip_deg=-1., limit_us=LIMIT)
    for source, policy in product(('saved', 'shared'), ('no_gap', 'wave')):
        group = [row for row in data if row['source'] == source and row['policy'] == policy]
        print(source, policy, 'words', len(group) // 16, 'branch/stage/final', sum(row['branch_wrong'] for row in group),
              sum(row['wrong'] for row in group), sum(row['wrong'] for row in group if row['step'] == 15))
        if source == 'shared' and policy == 'wave':
            for row in group:
                if row['step'] == 8:
                    print(row['turn'], row['code'], 'gap and decision', round(row['inside_mv'], 4), round(row['decision_mv'], 4))


if __name__ == '__main__':
    main()