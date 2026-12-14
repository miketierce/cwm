"""R37-R38. Use the measured-derived response as a sequence of arithmetic and routing gates."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_execution_study import BASE, banks, carry_reference, evaluate, record, streams, summarize, truth
from simulations.cassette_execution import Condition, execute
from simulations.cassette_program import MATRIX


def product_depth(left, right):
    """Reference carry-chain lengths for the fixed four-row schedule, used only in scoring."""
    total = left * (right & 1)
    depth = np.zeros_like(left)
    for shift in range(1, 4):
        partial = left * (right >> shift & 1) << shift
        longest, _, _ = carry_reference(total, partial, np.zeros_like(left))
        depth = np.maximum(depth, longest)
        total += partial
    return depth


def carry_depth(task, operands):
    left, right = operands[:, :2].T
    if task == 'multiply':
        return product_depth(left, right)
    if task == 'matrix':
        longest = np.zeros_like(left)
        for first, second in MATRIX:
            total = carry_reference(first * left, second * right, np.zeros_like(left))[0]
            longest = np.maximum.reduce([longest, product_depth(left, first), product_depth(right, second), total])
        return longest
    if task == 'subtract':
        return carry_reference(left, 255 - right, np.ones_like(left))[0]
    raise ValueError('not a fixed arithmetic task')


def run_arithmetic(bank, task):
    conditions = [Condition(name) for name in ('startup', 'no_early', 'no_carry')]
    for plan, seed, stream in streams(bank, task):
        result = execute(plan, [stream], bank.lanes, bank.drives, conditions, bank.frequency, bank.timing)
        depth = carry_depth(task, stream.operands)
        correct = (result.words[:, :, 0] == truth(task, stream.operands)[:, :, None, None]).all(axis=1)
        strata = np.unique(depth)
        minimum = np.minimum.reduce([correct[depth == length].mean(axis=0) for length in strata
                                     if np.count_nonzero(depth == length) >= 16])
        scores = evaluate(bank, plan, task, seed, stream, conditions, result)
        for index, row in enumerate(scores):
            variant, path = divmod(index, len(bank.labels))
            value = minimum[variant, path]
            row.update(worst_depth=value, passed=bool(row['passed'] and value >= .95))
            yield row


def run_branch(bank):
    trials = list(streams(bank, 'branch'))
    selectors = []
    for plan, _, stream in trials:
        result = execute(plan, [stream], bank.lanes, bank.drives, [Condition('startup')],
                         bank.frequency, bank.timing)
        selectors.append(result.selector[:, :, 0])
    conditions = [Condition(name) for name in ('startup', 'always_add', 'always_subtract', 'replay')]
    for index, (plan, seed, stream) in enumerate(trials):
        result = execute(plan, [stream], bank.lanes, bank.drives, conditions, bank.frequency, bank.timing,
                         replay=selectors[(index + 1) % len(trials)])
        np.testing.assert_array_equal(result.selector[:, :, 0], selectors[index])
        yield from evaluate(bank, plan, 'branch', seed, stream, conditions, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'programs')
    output = parser.parse_args().output
    paths, hashes = banks()
    rows, timing = [], []
    for bank in paths:
        for task in ('subtract', 'multiply', 'matrix', 'branch'):
            group = list(run_branch(bank) if task == 'branch' else run_arithmetic(bank, task))
            rows.extend(group)
            plan, _, _ = next(streams(bank, task))
            period = 1e6 * bank.timing['frame'] / bank.frequency
            deadline = plan.deadline(period, period - 1e6 * bank.timing['probe'] / bank.frequency)
            timing.append(dict(window=bank.window, task=task, frames=len(plan.gates),
                               period_ms=period * len(plan.gates) / 1000, feedback_us=deadline))
            print(bank.window, task, 'cases', len(group), flush=True)
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary, 'timing.csv': timing}, hashes,
           extra=[Path(__file__)], matrix=MATRIX)
    print('window, task, arm, path, passed, cases, errors, worst exact')
    for row in summary:
        if row['arm'] == 'startup' or row['path'] == 'plate':
            print(*[row[key] for key in ('window', 'task', 'arm', 'path', 'passes', 'cases', 'errors')],
                  round(row['worst_exact'], 6))


if __name__ == '__main__':
    main()