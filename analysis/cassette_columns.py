"""R40. Route both results of each wave gate into fixed arithmetic columns."""

import argparse
from collections import Counter, deque
from copy import deepcopy
from pathlib import Path

import numpy as np

from analysis.cassette_composition import carry_depth
from analysis.cassette_execution_study import BASE, ROOT, banks, evaluate, operands, record, summarize, truth
from simulations.cassette_execution import Condition, execute, stimulus
from simulations.cassette_program import MATRIX, Program, compile_task


PROTOCOL = ROOT / 'docs/CASSETTE_PACKING_PROTOCOL.md'
START = {'multiply': 20265614, 'matrix': 20265714}


def reduce_columns(plan, columns):
    output = []
    for number, column in enumerate(columns):
        while len(column) >= 2:
            pair = plan.gate(column.popleft(), column.popleft())
            if column:
                total = plan.gate(column.popleft(), pair.middle)
                carry = plan.gate(pair.high, total.high).not_low
                column.append(total.middle)
            else:
                carry = pair.high
                column.append(pair.middle)
            if number + 1 == len(columns):
                raise ValueError('column width would discard a carry')
            columns[number + 1].append(carry)
            plan.carries.append(carry)
        output.append(column[0] if column else 0)
    return output


def compact(task):
    plan = Program(4, 4)
    if task == 'multiply':
        columns = [deque() for _ in range(8)]
        for shift, right in enumerate(plan.inputs[1]):
            for bit, left in enumerate(plan.inputs[0]):
                columns[shift + bit].append(plan.gate(left, right).high)
        plan.outputs = [reduce_columns(plan, columns)]
    elif task == 'matrix':
        for row in MATRIX:
            columns = [deque() for _ in range(9)]
            for coefficient, vector in zip(row, plan.inputs):
                for shift in range(coefficient.bit_length()):
                    if coefficient >> shift & 1:
                        for bit, register in enumerate(vector):
                            columns[bit + shift].append(register)
            plan.outputs.append(reduce_columns(plan, columns))
    else:
        raise ValueError('requires product or matrix')
    return plan


def sever_columns(plan):
    disconnected = deepcopy(plan)
    carries = set(plan.carries)
    disconnected.gates = [tuple(0 if source in carries else source for source in pair) for pair in plan.gates]
    disconnected.outputs = [[0 if source in carries else source for source in word] for word in plan.outputs]
    return disconnected


def sweep(bank, task):
    reduced = compact(task)
    variants = [(compile_task(task), ['direct']), (reduced, ['reduced', 'no_early']),
                (sever_columns(reduced), ['no_column'])]
    for seed in range(START[task], START[task] + 3):
        inputs = operands(task, seed)
        for plan, names in variants:
            stream = stimulus(inputs, len(plan.gates), bank.frequency, bank.quiet, seed + 10000)
            conditions = [Condition(name) for name in names]
            result = execute(plan, [stream], bank.lanes, bank.drives, conditions, bank.frequency, bank.timing)
            correct = (result.words[:, :, 0] == truth(task, inputs)[:, :, None, None]).all(axis=1)
            depths = carry_depth(task, inputs)
            minimum = np.minimum.reduce([correct[depths == length].mean(axis=0) for length in np.unique(depths)
                                         if np.count_nonzero(depths == length) >= 16])
            for index, row in enumerate(evaluate(bank, plan, task, seed, stream, conditions, result)):
                depth_ok = minimum[divmod(index, len(bank.labels))]
                row.update(worst_depth=depth_ok, passed=bool(row['passed'] and depth_ok >= .95))
                yield row


def costs(bank, task):
    period = bank.timing['frame'] * 1e6 / bank.frequency
    late = period - 1e6 * bank.timing['probe'] / bank.frequency
    for name, plan in [('direct', compile_task(task)), ('reduced', compact(task))]:
        uses = Counter(source for pair in plan.gates for source in pair if 2 <= source < plan.start)
        yield dict(window=bank.window, task=task, plan=name, frames=len(plan.gates), input_fanout=max(uses.values()),
                   deadline_us=plan.deadline(period, late), time_ms=period * len(plan.gates) / 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'columns')
    output = parser.parse_args().output
    paths, hashes = banks()
    rows, times = [], []
    for bank in paths:
        for task in START:
            rows.extend(sweep(bank, task))
            times.extend(costs(bank, task))
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary, 'timing.csv': times}, hashes,
           extra=[Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_composition.py'], starts=START, matrix=MATRIX)
    for row in summary:
        if row['path'] == 'plate' or row['arm'] == 'reduced':
            print(*[row[key] for key in ('window', 'task', 'path', 'arm', 'frames', 'passes', 'cases', 'errors')],
                  round(row['worst_exact'], 5), round(row['worst_depth'], 5))


if __name__ == '__main__':
    main()