"""R43: post-hoc composition of the frozen R42 gate, specified before this run.

Accumulate weighted bit columns with one three-input operation per reduction.
Use the R40 product and fixed matrix, a carry-controlled branch, and subtraction.
Use new operand sequences, four-level clocks and calibrations unchanged. Score
the R37 depth strata, both matrix outputs jointly and the R38 branch controls.
Compare 0.5 and 0.25 us jitter, and keep direct, two-slot reduced results on
the same operands. Charge the constant-zero third launch for half additions.
"""

from __future__ import annotations

import argparse
from collections import deque
from copy import deepcopy
from pathlib import Path

import numpy as np

from analysis.cassette_columns import PROTOCOL, compact
from analysis.cassette_composition import carry_depth
from analysis.cassette_execution_study import BASE, ROOT, banks as two_banks, operands, record, truth
from analysis.cassette_four_slots import banks
from analysis.cassette_four_study import four_sources
from simulations.cassette_execution import Condition, execute, stimulus
from simulations.cassette_four_level import FourLevel, Mode, simulate
from simulations.cassette_program import MATRIX, compile_task


START = {'subtract': 20266114, 'multiply': 20266214, 'matrix': 20266314, 'branch': 20266414}
MODES = (Mode('rotating'), Mode('rotating', jitter=.25), Mode('fixed', False), Mode('no_early'))


def reduce_columns(plan, columns):
    outputs = []
    for index, column in enumerate(columns):
        while len(column) > 1:
            sources = [column.popleft() for _ in range(min(len(column), 3))]
            inputs = sorted(sources + [0] * (3 - len(sources)))
            total, carry = plan.gate(*inputs)
            if index + 1 == len(columns):
                raise ValueError('insufficient result bits')
            column.append(total)
            columns[index + 1].append(carry)
        outputs.append(column[0] if column else 0)
    return outputs


def ripple(plan, left, right, carry):
    output = []
    for first, second in zip(left, right):
        total, carry = plan.gate(first, second, carry)
        output.append(total)
    return output + [carry]


def compile_four(task):
    if task == 'multiply':
        plan = FourLevel(4, 4)
        columns = [deque() for _ in range(8)]
        for shift, right in enumerate(plan.inputs[1]):
            for bit, left in enumerate(plan.inputs[0]):
                _, high = plan.gate(left, right, 0)
                columns[shift + bit].append(high)
        plan.outputs = [reduce_columns(plan, columns)]
    elif task == 'matrix':
        plan = FourLevel(4, 4)
        for row in MATRIX:
            columns = [deque() for _ in range(9)]
            for coefficient, vector in zip(row, plan.inputs):
                for shift in range(coefficient.bit_length()):
                    if coefficient >> shift & 1:
                        for bit, register in enumerate(vector):
                            columns[bit + shift].append(register)
            plan.outputs.append(reduce_columns(plan, columns))
    elif task == 'subtract':
        plan = FourLevel(8, 8)
        left, right = plan.inputs
        inverted = [plan.gate(source, 1, 0)[0] for source in right]
        plan.outputs = [ripple(plan, left, inverted, 1)]
    elif task == 'branch':
        plan = FourLevel(8, 8, 8, 8)
        left, right, first, second = plan.inputs
        select = ripple(plan, left, right, 0)[-1]
        signed = [plan.gate(source, 0, select)[0] for source in second]
        plan.outputs = [ripple(plan, first, signed, select)]
    else:
        raise ValueError('unknown program')
    return plan


def pinned(plan, value):
    result = deepcopy(plan)
    selector = plan.start + 15
    result.gates = [tuple(value if source == selector else source for source in inputs) for inputs in plan.gates]
    return result


def scores(bank, task, seed, digits, name, jitter, frames, words, selector=None):
    correct = (words == truth(task, digits)[:, :, None]).all(axis=1)
    exact = correct.mean(axis=0)
    minimum = np.ones_like(exact)
    if task != 'branch':
        depth = carry_depth(task, digits)
        minimum = np.minimum.reduce([correct[depth == size].mean(axis=0) for size in np.unique(depth)
                                     if np.count_nonzero(depth == size) >= 16])
    else:
        branch = digits[:, :2].sum(axis=1) >= 256
        minimum = np.minimum(correct[branch].mean(axis=0), correct[~branch].mean(axis=0))
    for index, label in enumerate(bank.labels):
        yield dict(window=bank.window, task=task, seed=seed, arm=name, rms_us=jitter, path=label['path'],
                   capture=label['capture'], tail=label['tail'], frames=frames,
                   ms=1000 * frames * bank.timing['frame'] / bank.frequency, words=len(digits),
                   errors=np.count_nonzero(~correct[:, index]), exact=exact[index], stratum=minimum[index],
                   selector_errors=None if selector is None else np.count_nonzero(selector[:, index] != branch),
                   passed=bool(exact[index] >= .99 and minimum[index] >= .95))


def sweep(bank, previous, task):
    plan = compile_four(task)
    old = compact(task) if task in ('matrix', 'multiply') else compile_task(task)
    for seed in range(START[task], START[task] + 3):
        digits = operands(task, seed)
        result = simulate(plan, digits, bank, MODES, seed + 10000)
        for index, mode in enumerate(MODES):
            selector = result.carries[:, 7, index] if task == 'branch' else None
            yield from scores(bank, task, seed, digits, mode.name, mode.jitter, len(plan.gates),
                              result.words[:, :, index], selector)
        stream = stimulus(digits, len(old.gates), previous.frequency, previous.quiet, seed + 10000)
        reference = execute(old, [stream], previous.lanes, previous.drives, [Condition('startup')],
                            previous.frequency, previous.timing)
        yield from scores(previous, task, seed, digits, 'two_slot', .5, len(old.gates), reference.words[:, :, 0, 0])
        if task == 'branch':
            for value in (0, 1):
                locked = simulate(pinned(plan, value), digits, bank, MODES[:1], seed + 10000)
                yield from scores(bank, task, seed, digits, f'pinned_{value}', .5, len(plan.gates), locked.words[:, :, 0])
            replay = digits.copy()
            replay[:, :2] = operands(task, seed + 50)[:, :2]
            unrelated = simulate(plan, replay, bank, MODES[:1], seed + 10000)
            yield from scores(bank, task, seed, digits, 'replay', .5, len(plan.gates), unrelated.words[:, :, 0],
                              unrelated.carries[:, 7, 0])


def summarize(rows):
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[name] for name in ('window', 'task', 'path', 'arm', 'rms_us')), []).append(row)
    for (window, task, path, arm, rms), group in groups.items():
        yield dict(window=window, task=task, path=path, arm=arm, rms_us=rms, frames=group[0]['frames'],
                   ms=group[0]['ms'], cases=len(group), passes=sum(row['passed'] for row in group),
                   words=sum(row['words'] for row in group), errors=sum(row['errors'] for row in group),
                   worst_exact=min(row['exact'] for row in group), worst_stratum=min(row['stratum'] for row in group),
                   selector_errors=sum(row['selector_errors'] or 0 for row in group) if task == 'branch' else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'compressed')
    output = parser.parse_args().output
    paths, _, hashes = banks()
    old = {item.window: item for item in two_banks()[0]}
    rows = [row for bank in paths for task in START for row in sweep(bank, old[bank.window], task)]
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary}, hashes, starts=START, protocol=__doc__,
           extra=four_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_columns.py',
                                   ROOT / 'analysis/cassette_composition.py'])
    for row in summary:
        if row['path'] == 'plate' and row['arm'] != 'no_early':
            print(*[row[key] for key in ('window', 'task', 'arm', 'rms_us', 'frames', 'passes', 'errors')],
                  round(row['worst_exact'], 5))


if __name__ == '__main__':
    main()