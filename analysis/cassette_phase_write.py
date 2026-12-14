"""R89. An earlier computed flag requests one of two synchronizing destinations."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_home import (
    BASE, CYCLE, HOME, JITTER, PHASE, ROOT, experiment, home_sources, maps, pack, prepare, rings, save, step,
    summarize, synchronize, totals, trajectory, unpack, vote,
)


PROTOCOL = ROOT / 'docs/CASSETTE_PHASE_WRITE_PROTOCOL.md'
SEEDS = (20269414, 20269415, 20269416)
MODES = ('write', 'always_three', 'always_zero', 'complement')
SLOTS = 4 + 3 * len(HOME) + 2 * 12 + 2


def compute(receiver, left, right):
    state = np.zeros(receiver.shape, bool)
    decisions, choices = [], []
    for bit in range(4):
        state, mixed = vote(receiver, left >> bit & 1, right >> bit & 1, state, state)
        decisions.append(state)
        choices.append(mixed)
    return np.stack(decisions), np.stack(choices)


def circulate(receiver, state):
    """The payload has no input port here. The read after four steps also leaves a field."""
    codes, branches, observed, read_mixed = [], [], [], []
    for position in range(1, 13):
        state, mixed = step(receiver, state)
        codes.append(pack(state))
        branches.append(mixed)
        if position in (4, 12):
            control, first, second = state
            value, chosen = vote(receiver, first, control, second, second)
            observed.append(value)
            read_mixed.append(chosen)
    return state, np.stack(codes), np.stack(branches), np.stack(observed), np.stack(read_mixed)


def evaluate(mapping, left, right, calculation, written, moving):
    votes, choices = calculation
    _, registers, lows, branches = written
    _, codes, motion, observed, selected = moving
    digits = np.arange(4)
    pairs = ((left ^ right) >> digits & 1).astype(bool)
    truth = np.cumsum((right & ~left) >> digits & 1) % 2
    value = int(truth[-1])
    path = trajectory(mapping, PHASE[registers[0]], HOME if value else HOME[:-1] + 'E')
    control, first, _ = unpack(registers[:-1])
    targets = np.stack((first ^ control, control, control), axis=1)
    positions = PHASE[codes]
    ideal = (3 * value + np.arange(1, 13)) % 8
    previous = np.concatenate((registers[-1:], codes[:-1]))
    at_reads = codes[[3, 11]]
    key, operand, raw = unpack(at_reads)
    bad_write = PHASE[registers[-1]] != 3 * value
    return dict(vote_errors=(votes != truth[:, None, None]).sum(axis=0), vote_final=votes[-1] != value,
                vote_branch=(choices != pairs[:, None, None]).sum(axis=0),
                command_branch=(branches != targets).sum(axis=(0, 1)), low_errors=(lows != (PHASE[registers[:-1]] & 1)).sum(axis=0),
                command_errors=(PHASE[registers[1:]] != path[1:]).sum(axis=0), write_errors=bad_write,
                versus_vote=PHASE[registers[-1]] != 3 * votes[-1],
                advance_branch=(motion != (previous[:, None] >= 4)).sum(axis=(0, 1)),
                slips=(positions != (PHASE[previous] + 1) % 8).sum(axis=0),
                off_position=(positions != ideal[:, None, None]).sum(axis=0),
                read_branch=(selected != (key ^ operand)).sum(axis=0),
                read_errors=(observed != (PHASE[at_reads] & 1)).sum(axis=0), raw_errors=(raw != value).sum(axis=0),
                after_four=observed[0] != value, after_twelve=observed[1] != value,
                failed_to_keep=observed[1] != votes[-1], hidden=bad_write & (observed[1] == value))


def campaign(receiver, paths, seed, bounded):
    mapping = maps()
    initial = seed % 8
    state = prepare(receiver, unpack(initial))
    start_errors = pack(state) != initial
    cases, traces = [], []
    previous = None
    for index, code in enumerate(np.random.default_rng(seed).permutation(256)):
        left, right = int(code >> 4), int(code & 15)
        calculation = compute(receiver, left, right)
        flag = calculation[0][-1]
        start, origin = state, receiver.fork()
        for mode, invert in zip(MODES, (~flag, False, True, flag)):
            lane = receiver if mode == 'write' else origin.fork()
            written = synchronize(lane, start, final_bit=invert)
            moving = circulate(lane, written[0])
            scores = evaluate(mapping, left, right, calculation, written, moving)
            actual = int(np.unpackbits(np.uint8([right & ~left])).sum() % 2)
            if index == 0:
                scores['prep_errors'] = start_errors
            else:
                scores['prep_errors'] = np.zeros_like(start_errors)
            link = 'start' if previous is None else f'{previous}{actual}'
            cases.extend(totals(scores, paths, bounded, seed=seed, mode=mode, link=link))
            if mode == 'write':
                state = moving[0]
                if 'plate' in paths and not bounded:
                    for jitter, rms in enumerate(JITTER):
                        subset = paths['plate']
                        misses = scores['after_twelve'][jitter] & subset
                        model = int(np.argmax(misses if misses.any() else subset))
                        point = jitter, model
                        traces.append(dict(seed=seed, index=index, rms_us=rms, model=model, left=left, right=right,
                                           previous=previous, expected=actual, vote=int(flag[point]),
                                           initial=int(pack(start)[point]), written=int(written[1][-1][point]),
                                           fourth=int(moving[1][3][point]), first_read=int(moving[3][0][point]),
                                           twelfth=int(moving[1][-1][point]), last_read=int(moving[3][1][point]),
                                           wrong_models=int(misses.sum())))
        previous = actual
    if receiver.field.tick != 3 + 256 * SLOTS:
        raise ValueError('incorrect paid timeline')
    return list(summarize(cases, ('mode', 'path', 'regime', 'rms_us', 'link'))), traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'write')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, traces = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        for receiver, paths in rings(bank, samples, rate, clocks, gaps, 3 + 256 * SLOTS, seed, bounded):
            data, examples = campaign(receiver, paths, seed, bounded)
            cases.extend(dict(row, seed=seed) for row in data)
            traces.extend(examples)
    summary = list(summarize([{key: value for key, value in row.items() if key != 'link'} for row in cases],
                             ('mode', 'path', 'regime', 'rms_us')))
    files = {'cases.csv': cases, 'summary.csv': summary, 'traces.csv': traces}
    save(output, files, hashes, home_sources() + [Path(__file__), PROTOCOL], seeds=SEEDS,
         stage_count=SLOTS, initializations=3, write_stages=27, read_after=(4, 12))
    for row in summary:
        if row['path'] == 'plate' or row['mode'] == 'write':
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'runs/vote/command/write/slips/read/4/12/raw',
                  *[row[key] for key in ('runs', 'vote_final', 'command_errors', 'write_errors', 'slips', 'read_errors',
                                         'after_four', 'after_twelve', 'raw_errors')])


if __name__ == '__main__':
    main()