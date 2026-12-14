"""R36. Clock and carry tests on frozen R35 pulse coefficients, no instrument access."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from analysis.cassette_adder_echo import recorded, replace_old
from analysis.cassette_adder_study import configurations
from analysis.cassette_history_tail import estimate
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT as MIXER, ROOT, save_run
from analysis.cassette_tail_archive import archive
from analysis.cassette_tail_balance import program
from simulations.cassette_clock import budgets, pulse_program
from simulations.cassette_execution import Condition, execute, stimulus
from simulations.cassette_program import MATRIX, compile_task


BASE = ROOT / 'data/results/coupled_cassette/execution_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_EXECUTION_PROTOCOL.md'
WINDOWS = ('F2:73500', 'F2:105000')
SEED = 20264814
TASKS = ('add', 'carry', 'subtract', 'multiply', 'matrix', 'branch', 'parallel')


@dataclass(frozen=True)
class Bank:
    window: str
    frequency: float
    timing: dict
    quiet: float
    labels: list
    lanes: list
    drives: list
    commands: list


def banks():
    timings, templates, hashes, early, late = archive(MIXER)
    result = []
    for window in WINDOWS:
        timing, template = timings[window], templates[window]
        frequency = template['frequency']
        training = early[window]['down'].mean(axis=0)
        weights = program(training, 'both')[0]
        pole = estimate(template)[0][0] * 1e6 / frequency
        end = timing['wait'] + timing['probe']
        reference = np.array([np.exp(pole * end) - np.exp(pole * timing['frame']),
                              1 - np.exp(pole * timing['probe'])])
        electronics = program(reference, 'both')[0]
        drives, commands = {}, []
        for kind, alignment in [('plate', weights), ('filter', electronics)]:
            drives[kind], settings = pulse_program(frequency, timing, alignment)
            commands.extend(dict(window=window, path=kind, **row) for row in settings)
        previous = recorded(window, timing, late[window])
        lanes, labels, trains = [], [], []
        for label, lane in configurations(template, early[window], late[window], timing):
            if not label['rotate'] or label['arm'] not in ('electronic', 'live'):
                continue
            if label['arm'] == 'live':
                if label['edge'] != 'up':
                    continue
                kind = 'plate'
                lane = replace_old(lane, previous[label['capture']], weights)
            else:
                kind = 'filter'
            labels.append(dict(path=kind, capture=label['capture'], tail=label['tail']))
            lanes.append(lane)
            trains.append(drives[kind])
        if len(lanes) != 42 or len(previous) != 20:
            raise ValueError('the set of archived response estimates changed')
        result.append(Bank(window, frequency, timing, late[window]['quiet'], labels, lanes, trains, commands))
    return result, hashes


def operands(name, seed):
    random = np.random.default_rng(seed)
    if name in ('add', 'parallel'):
        return random.integers([256, 256, 2], size=(512, 3))
    if name == 'carry':
        left = np.repeat(np.arange(256), 2)
        return random.permutation(np.column_stack((left, 255 - left, np.tile([0, 1], 256))))
    if name == 'subtract':
        return random.integers(256, size=(512, 2))
    if name in ('multiply', 'matrix'):
        return random.permutation(np.indices((16, 16)).reshape(2, -1).T)
    if name == 'branch':
        pairs = random.integers(256, size=(2048, 2))
        carry = pairs.sum(axis=1) >= 256
        first = random.permutation(np.vstack((pairs[carry][:256], pairs[~carry][:256])))
        return np.column_stack((first, random.integers(256, size=512),
                                random.choice(np.delete(np.arange(1, 256), 127), 512)))
    raise ValueError('unknown workload')


def streams(bank, name):
    plan = compile_task('add' if name in ('carry', 'parallel') else name)
    for repeat in range(3):
        seed = SEED + 100 * TASKS.index(name) + repeat
        digits = operands(name, seed)
        yield plan, seed, stimulus(digits, len(plan.gates), bank.frequency, bank.quiet, seed + 10000)


def truth(name, values):
    left, right = values[:, :2].T
    if name in ('add', 'carry', 'parallel'):
        return values.sum(axis=1, keepdims=True)
    if name == 'subtract':
        return (left + 256 - right)[:, None]
    if name == 'multiply':
        return (left * right)[:, None]
    if name == 'matrix':
        return values @ np.asarray(MATRIX).T
    if name == 'branch':
        first, second = values[:, 2:].T
        return np.where(left + right >= 256, first + 256 - second, first + second)[:, None]
    raise ValueError('unknown workload')


def carry_reference(left, right, incoming):
    """Reference-only labels, not available to the executor."""
    longest = np.zeros_like(left)
    depth = np.zeros_like(left)
    groups, totals = [], []
    for bit in range(8):
        first, second = (left >> bit) & 1, (right >> bit) & 1
        groups.append(4 * first + 2 * second + incoming)
        depth = np.where((first != second) & (incoming == 1), depth + 1, 0)
        longest = np.maximum(depth, longest)
        total = first + second + incoming
        totals.append(total)
        incoming = total >> 1
    return longest, np.array(groups).T, np.array(totals).T


def evaluate(bank, plan, name, seed, stream, conditions, result):
    digits = stream.operands
    target = truth(name, digits)
    correct = (result.words[:, :, 0] == target[:, :, None, None]).all(axis=1)
    exact = correct.mean(axis=0)
    minimum = np.ones_like(exact)
    propagation = np.ones_like(exact)
    longest_ok = np.full_like(exact, np.nan)
    if name in ('add', 'carry', 'subtract'):
        left, right = digits[:, :2].T
        carry = np.ones_like(left) if name == 'subtract' else digits[:, 2]
        depth, groups, totals = carry_reference(left, 255 - right if name == 'subtract' else right, carry)
        computed = ((result.words[:, 0, 0, None] >> np.arange(8)[None, :, None, None]) & 1)
        computed += 2 * result.carries[:, :, 0]
        bits = computed == totals[:, :, None, None]
        minimum = np.minimum.reduce([bits[groups == group].mean(axis=0) for group in np.unique(groups)])
        propagation = np.minimum.reduce([correct[depth == length].mean(axis=0) for length in np.unique(depth)
                                         if np.count_nonzero(depth == length) >= 16])
        if np.any(depth == 8):
            longest_ok = correct[depth == 8].mean(axis=0)
    chosen = (result.selector[:, 0] == (digits[:, :2].sum(axis=1) >= 256)[:, None, None]).mean(axis=0)
    valid = result.valid[:, 0]
    invalid = (~valid).sum(axis=0)
    invalid_errors = (~valid & ~correct).sum(axis=0)
    good_errors = (valid & ~correct).sum(axis=0)
    for variant, condition in enumerate(conditions):
        for index, label in enumerate(bank.labels):
            key = (variant, index)
            passed = exact[key] >= .99 and minimum[key] >= .95 and propagation[key] >= .95
            yield dict(window=bank.window, task=name, seed=seed, arm=condition.name, **label,
                       frames=len(plan.gates), words=len(correct), errors=good_errors[key] + invalid_errors[key],
                       exact=exact[key], worst_triple=minimum[key] if name in ('add', 'carry', 'subtract') else None,
                       worst_depth=propagation[key] if name in ('add', 'carry', 'subtract') else None,
                       depth8=None if np.isnan(longest_ok[key]) else longest_ok[key],
                       selector=chosen[key] if name == 'branch' else None,
                       min_clearance=result.clearance[0][key], invalid=invalid[key],
                       unflagged_wrong=good_errors[key], missing_wrong=invalid_errors[key],
                       passed=bool(passed and not invalid[key]))


def summarize(rows):
    groups = {}
    for row in rows:
        key = tuple(row[field] for field in ('window', 'task', 'arm', 'path'))
        groups.setdefault(key, []).append(row)
    for (window, task, arm, path), group in groups.items():
        def minimum(key):
            return min((row[key] for row in group if row[key] is not None), default=None)

        yield dict(window=window, task=task, arm=arm, path=path, frames=group[0]['frames'],
                   cases=len(group), passes=sum(row['passed'] for row in group),
                   words=sum(row['words'] for row in group), errors=sum(row['errors'] for row in group),
                   worst_exact=minimum('exact'), worst_triple=minimum('worst_triple'),
                   worst_depth=minimum('worst_depth'), depth8=minimum('depth8'),
                   min_clearance=minimum('min_clearance'), worst_selector=minimum('selector'),
                   invalid=sum(row['invalid'] for row in group), missing_wrong=sum(row['missing_wrong'] for row in group),
                   unflagged_wrong=sum(row['unflagged_wrong'] for row in group))


def sources():
    return [Path(__file__), PROTOCOL, ROOT / 'tools/pico_nco/main.py', ROOT / 'data/results/k_eff/termination_20261029/log.jsonl',
            ROOT / 'simulations/cassette_clock.py', ROOT / 'simulations/cassette_execution.py',
            ROOT / 'simulations/cassette_program.py', ROOT / 'simulations/cassette_adder.py',
            ROOT / 'simulations/cassette_relational.py', ROOT / 'simulations/cassette_gate.py',
            ROOT / 'analysis/cassette_adder_echo.py', ROOT / 'analysis/cassette_adder_study.py',
            ROOT / 'analysis/cassette_history_tail.py', ROOT / 'analysis/cassette_word_carriers.py',
            ROOT / 'analysis/cassette_tail_archive.py', ROOT / 'analysis/cassette_tail_balance.py',
            ROOT / 'analysis/cassette_mixer_study.py', ROOT / 'analysis/cassette_mixer_challenge.py']


def record(base, tables, hashes, extra=(), **metadata):
    save_run(base, tables, sources() + list(extra), captures=hashes, seed=SEED, **metadata,
             timing_sha256=file_hash(MIXER / 'tail/timing.csv'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'clock')
    output = parser.parse_args().output
    paths, hashes = banks()
    rows, timing, settings = [], [], []
    conditions = [Condition(name, name) for name in ('ideal', 'rounded', 'startup')]
    conditions.extend(Condition(f'skew_{delay}', skew_us=delay) for delay in (-1., -.5, -.25, .25, .5, 1.))
    conditions.extend(Condition(f'offset_{offset}', offset=offset) for offset in (-.1, -.05, .05, .1))
    conditions.append(Condition('lost'))
    for bank in paths:
        settings.extend(bank.commands)
        timing.extend(dict(window=bank.window, **row) for row in budgets(bank.frequency, bank.timing))
        for task in ('add', 'carry'):
            for plan, seed, stream in streams(bank, task):
                result = execute(plan, [stream], bank.lanes, bank.drives, conditions, bank.frequency, bank.timing)
                rows.extend(evaluate(bank, plan, task, seed, stream, conditions, result))
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary, 'timing.csv': timing, 'pulses.csv': settings}, hashes)
    print('Plate estimates: window, task, arm, passes, errors, worst exact, weakest triple')
    for row in summary:
        if row['path'] == 'plate':
            print(row['window'], row['task'], row['arm'], row['passes'], row['errors'],
                  round(row['worst_exact'], 5), round(row['worst_triple'], 5))


if __name__ == '__main__':
    main()