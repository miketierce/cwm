"""R80. A delayed write exchanges two votes; an immediate write broadcasts one of them."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gap_programs import summarize
from analysis.cassette_toggle_programs import JITTER, experiment, program_sources, receivers, save
from analysis.cassette_toggle_study import BASE, ROOT


PROTOCOL = ROOT / 'docs/CASSETTE_EXCHANGE_BITS_PROTOCOL.md'
SEEDS = (20268914, 20268915, 20268916)
MODES = ('buffer', 'live', 'bad_c')


def read(receiver, command, carry, selector):
    mixed, positive, negative = receiver.alternatives(command >> 1, command & 1, carry)
    return np.where(selector, positive, negative), mixed


def prepare(receiver, initial):
    """Obtain the two (or three) operands via the same signed gap read used in operation."""
    empty = np.zeros(receiver.shape, bool)
    return np.stack([read(receiver, 1 + int(bit), empty, True)[0] for bit in initial])


def route(receiver, command, state, mode='buffer', invert=False):
    first, second = state
    head, mixed_first = read(receiver, command, first, second ^ invert)
    tail, mixed_second = read(receiver, command, second ^ (mode == 'bad_c'), head if mode == 'live' else first)
    return np.stack((head, tail)), np.stack((mixed_first, mixed_second))


def ideal(command, state, live=False):
    """Direct register permutation, independent of either receiver read."""
    first, second = state
    if command == 2:
        return np.stack((second, second if live else first))
    if command == 1:
        return np.stack((~second, second if live else ~first))
    return state.copy()


def inputs(seed):
    random = np.random.default_rng(seed)
    return np.stack([random.permutation(16) for _ in range(16)]).ravel()


def compare(receiver, trials):
    shape = len(trials), *receiver.shape
    prepared = np.empty((2, *shape), bool)
    outputs = np.empty((len(MODES), 2, 2, *shape), bool)
    branches = np.empty_like(outputs)
    for index, code in enumerate(trials):
        state = prepare(receiver, (code >> 1 & 1, code & 1))
        prepared[:, index] = state
        control = receiver.fork()
        for position, mode in enumerate(MODES):
            lane = receiver if mode == 'buffer' else control.fork()
            values = state
            for repeat in range(2):
                values, mixed = route(lane, code >> 2, values, mode)
                outputs[position, repeat, :, index] = values
                branches[position, repeat, :, index] = mixed
    np.testing.assert_array_equal(outputs[0, 0, 0], outputs[1, 0, 0])
    np.testing.assert_array_equal(outputs[0, 0, 0], outputs[2, 0, 0])
    return prepared, outputs, branches


def score(trials, result, paths, seed, bounded):
    prepared, outputs, branches = result
    for code, (position, mode) in product(range(16), enumerate(MODES)):
        command = code >> 2
        initial = np.array([code >> 1 & 1, code & 1], bool)
        first = ideal(command, initial, mode == 'live')
        expected = np.stack((first, ideal(command, first, mode == 'live')))
        correct = ideal(command, initial)
        for path, subset in paths.items():
            for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                active = trials == code
                source = prepared[:, active, jitter][..., subset]
                values = outputs[position][:, :, active, jitter][..., subset]
                mixed = branches[position][:, :, active, jitter][..., subset]
                wrong = values != expected[:, :, None, None]
                observed = 2 * values[0, 0].astype(int) + values[0, 1]
                yield dict(seed=seed, path=path, regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                           mode=mode, command=command, initial=code & 3, goal=int(first @ [2, 1]), pairs=observed.size,
                           prepared_errors=(source != initial[:, None, None]).sum(),
                           branch_errors=(mixed != (command in (1, 2))).sum(), bit_errors=wrong.sum(),
                           first_errors=wrong[0].any(axis=0).sum(), second_errors=wrong[1].any(axis=0).sum(),
                           swap_errors=(values[0] != correct[:, None, None]).any(axis=0).sum(),
                           not_restored=(values[1] != initial[:, None, None]).any(axis=0).sum(),
                           **{f'out_{number}': int((observed == number).sum()) for number in range(4)})


def exchange_sources():
    return program_sources() + [Path(__file__), PROTOCOL]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'pairs')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases = []
    for seed, bounded in product(SEEDS, (True, False)):
        trials = inputs(seed)
        for receiver, paths in receivers(bank, samples, rate, clocks, gaps, len(trials) * 6, seed, bounded):
            cases.extend(score(trials, compare(receiver, trials), paths, seed, bounded))
    truth = list(summarize(cases, ('path', 'regime', 'rms_us', 'mode', 'command', 'initial', 'goal')))
    summary = list(summarize([{key: value for key, value in row.items() if key not in ('command', 'initial', 'goal')}
                              for row in cases], ('path', 'regime', 'rms_us', 'mode')))
    files = {'cases.csv': cases, 'truth.csv': truth, 'summary.csv': summary}
    save(output, files, hashes, exchange_sources(), seeds=SEEDS, modes=MODES, preparations=2, slots_per_command=2)
    for row in summary:
        if row['path'] == 'plate' or row['rms_us'] == .25:
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'pairs/prep/branch/bits/first/second/swap/not restored',
                  *[row[key] for key in ('pairs', 'prepared_errors', 'branch_errors', 'bit_errors', 'first_errors',
                                        'second_errors', 'swap_errors', 'not_restored')])


if __name__ == '__main__':
    main()