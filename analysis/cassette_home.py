"""R87-R88. An open-loop command string using closed-loop decisions to synchronize the state."""

import argparse
from collections import deque
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_phase_read import advance, digital, read_phase, vote
from analysis.cassette_phase_read import PROTOCOL as READ_PROTOCOL
from analysis.cassette_phase_study import (
    BASE, CYCLE, JITTER, PHASE, ROOT, experiment, pack, prepare, rings, save, sources, summarize, unpack, walk,
)
from simulations.cassette_phase_ring import FAULTS, step


PROTOCOL = ROOT / 'docs/CASSETTE_HOME_PROTOCOL.md'
SEEDS = (20269314, 20269315, 20269316)
COMMANDS = dict(N='counter', O='odd', A='always', E='opposite', S='selector')
HOME = 'OSNOSNOSO'
PROGRAMS = {'home': HOME, 'no_s': HOME.replace('S', 'N'), 'no_o': HOME.replace('O', 'N'), 'advance': 'N' * len(HOME)}
DESTINATION = 3
SLOTS = len(HOME) * 3 + 3 + 8 * 2 + 3


def maps():
    return {symbol: np.array([digital(code, mode)[1] for code in CYCLE]) for symbol, mode in COMMANDS.items()}


def graph(mapping, alphabet):
    """Breadth-first paths to every reachable subset, including non-synchronizing controls."""
    initial = tuple(range(8))
    paths = {initial: ''}
    pending = deque([initial])
    while pending:
        subset = pending.popleft()
        links = {}
        for symbol in alphabet:
            after = tuple(sorted(set(mapping[symbol][list(subset)])))
            links[symbol] = ''.join(map(str, after))
            if after not in paths:
                paths[after] = paths[subset] + symbol
                pending.append(after)
        yield dict(alphabet=alphabet, subset=''.join(map(str, subset)), size=len(subset), path=paths[subset],
                   length=len(paths[subset]), **{name: links.get(name) for name in COMMANDS})


def trajectory(mapping, start, program):
    result = [start]
    for command in program:
        result.append(mapping[command][result[-1]])
    return np.array(result)


def synchronize(receiver, state, program=HOME, invert=-1, final_bit=None):
    """Only the actual gap decision and a fixed command can steer a slot."""
    states, lows, branches = [pack(state)], [], []
    for index, symbol in enumerate(program):
        control, first, second = state
        low, mixed = vote(receiver, first, control, second, second)
        steer = low ^ (index == invert)
        if final_bit is not None and index + 1 == len(program):
            steer = steer ^ final_bit
        state, selected = advance(receiver, state, steer, COMMANDS[symbol], index)
        states.append(pack(state))
        lows.append(low)
        branches.append(np.concatenate((mixed[None], selected)))
    return state, np.stack(states), np.stack(lows), np.stack(branches)


def checks(receiver, initial, program, mapping):
    state, history, lows, mixed = synchronize(receiver, initial, program)
    output, reads = read_phase(receiver, state)
    resumed, continued = walk(receiver, state, 8)
    after, read_again = read_phase(receiver, unpack(resumed[-1]))
    actual = PHASE[history]
    expected = trajectory(mapping, actual[0], program)
    control, first, _ = unpack(history[:-1])
    wanted = np.stack((first ^ control, control, control), axis=1)
    branch = (mixed != wanted).sum(axis=(0, 1))
    for code, signals in ((history[-1], reads), (resumed[-1], read_again)):
        key, left, right = unpack(code)
        branch += (signals != np.stack((right ^ left, right, left ^ key))).sum(axis=0)
    branch += (continued != (resumed[:-1, None] >= 4)).sum(axis=(0, 1))
    wrong = actual != expected
    endpoint = actual[-1]
    selected = pack(output)
    returned = PHASE[resumed[-1]]
    return dict(branch_errors=branch, low_errors=(lows != (actual[:-1] & 1)).sum(axis=0),
                state_errors=wrong.sum(axis=0), hidden=wrong.any(axis=0) & ~wrong[-1],
                wrong_target=endpoint != DESTINATION, wrong_read=selected != endpoint,
                false_agreement=(selected == DESTINATION) & (endpoint != DESTINATION),
                wrong_output=selected != DESTINATION, failed_return=returned != endpoint,
                resume_slips=(PHASE[resumed[1:]] != (PHASE[resumed[:-1]] + 1) % 8).sum(axis=0),
                wrong_after=returned != DESTINATION, wrong_reread=pack(after) != returned), actual, lows


def totals(counts, paths, bounded, **identity):
    for path, subset in paths.items():
        for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
            values = {key: data[jitter, subset].sum() for key, data in counts.items()}
            yield dict(**identity, path=path, regime='bounded' if bounded else 'rms',
                       rms_us=None if bounded else rms, runs=int(subset.sum()), **values)


def campaign(receiver, paths, seed, bounded, mapping):
    cases, faults, traces = [], [], []
    for start in np.random.default_rng(seed).permutation(8):
        prepared = prepare(receiver, unpack(start))
        origin = receiver.fork()
        for fault in [None, *product((0, 1), FAULTS)]:
            before = receiver if fault is None else origin.fork()
            state, _ = step(before, prepared, fault=fault)
            control = before.fork()
            for name, program in PROGRAMS.items():
                lane = before if name == 'home' else control.fork()
                counts, actual, low = checks(lane, state, program, mapping)
                counts['prep_errors'] = pack(prepared) != start
                cases.extend(totals(counts, paths, bounded, seed=seed, mode=name,
                                    entry='plain' if fault is None else f'{fault[0]}_{fault[1]}'))
                if seed == SEEDS[0] and 'plate' in paths and bounded and fault is None:
                    for index, position in enumerate(actual[:, 0, 0]):
                        traces.append(dict(mode=name, start=actual[0, 0, 0], index=index, phase=position,
                                           state=CYCLE[position], command=program[index] if index < len(program) else None,
                                           low=int(low[index, 0, 0]) if index < len(program) else None))
            if fault is None:
                for index in range(len(HOME)):
                    twin = control.fork()
                    broken = synchronize(twin, state, invert=index)[0]
                    counts = dict(failed=pack(broken) != CYCLE[DESTINATION])
                    if index == len(HOME) - 1:
                        again = synchronize(twin, broken)[0]
                        counts.update(at_zero=pack(broken) == CYCLE[0], retried=pack(again) != CYCLE[DESTINATION])
                    faults.extend(totals(counts, paths, bounded, seed=seed, index=index))
    return cases, faults, traces


def home_sources():
    return sources() + [Path(__file__), PROTOCOL, READ_PROTOCOL, ROOT / 'analysis/cassette_phase_read.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'home')
    output = parser.parse_args().output
    mapping = maps()
    reachable = [row for alphabet in ('NOAES', 'NOAE', 'NOS') for row in graph(mapping, alphabet)]
    shortest = next(row for row in reachable if row['size'] == 1)
    if shortest['path'] != HOME or int(shortest['subset']) != DESTINATION:
        raise ValueError('nomination disagrees with graph')
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, faults, traces = [], [], []
    length = 8 * (3 + 2 + SLOTS) + max(0, 2 * len(HOME) * 3 - SLOTS)
    for seed, bounded in product(SEEDS, (True, False)):
        for receiver, paths in rings(bank, samples, rate, clocks, gaps, length, seed, bounded):
            records, failures, examples = campaign(receiver, paths, seed, bounded, mapping)
            cases.extend(records)
            faults.extend(failures)
            traces.extend(examples)
    summary = list(summarize([{key: value for key, value in row.items() if key != 'entry'} for row in cases],
                             ('path', 'regime', 'rms_us', 'mode')))
    interventions = list(summarize(faults, ('path', 'regime', 'rms_us', 'index')))
    files = {'graph.csv': reachable, 'cases.csv': cases, 'summary.csv': summary, 'traces.csv': traces,
             'faults.csv': [dict(at_zero=None, retried=None) | row for row in interventions]}
    save(output, files, hashes, home_sources(), seeds=SEEDS, destination=DESTINATION, home=HOME, stages=SLOTS, draws=length)
    print('first shortest', shortest)
    for row in summary:
        if row['path'] == 'plate' or row['mode'] == 'home':
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'runs/branch/low/state/hidden/target/read/after',
                  *[row[key] for key in ('runs', 'branch_errors', 'low_errors', 'state_errors', 'hidden',
                                        'wrong_target', 'wrong_read', 'wrong_after')])
    for row in interventions:
        if row['path'] == 'plate' and row['index'] == len(HOME) - 1:
            print(row)


if __name__ == '__main__':
    main()