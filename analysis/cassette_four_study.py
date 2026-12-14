"""R42. Single-read full addition, with predicted carries, validity and matched controls."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_execution_study import (
    BASE, ROOT, banks as original_banks, carry_reference, operands, record, truth,
)
from analysis.cassette_four_slots import banks
from simulations.cassette_execution import Condition, execute, stimulus
from simulations.cassette_four_level import Mode, adder, simulate
from simulations.cassette_program import compile_task


PROTOCOL = ROOT / 'docs/CASSETTE_FOUR_LEVEL_PROTOCOL.md'
START = {'add': 20265914, 'carry': 20266014}
MODES = tuple(Mode('rotating' if rotated else 'fixed', rotated, jitter)
              for jitter in (.5, .25, .1) for rotated in (True, False)) + (
    Mode('no_early'), Mode('no_carry'), Mode('reset'), Mode('lost'))


def compare(bank, task, digits, seed, words, carries, modes, flagged, invalid, frames):
    correct = words == truth(task, digits)[:, 0, None, None]
    depth, groups, totals = carry_reference(*digits.T)
    computed = ((words[:, None] >> np.arange(8)[None, :, None, None]) & 1) + 2 * carries
    hits = computed == totals[:, :, None, None]
    minimum = np.minimum.reduce([hits[groups == group].mean(axis=0) for group in np.unique(groups)])
    chain = np.minimum.reduce([correct[depth == length].mean(axis=0) for length in np.unique(depth)
                               if np.count_nonzero(depth == length) >= 16])
    exact = correct.mean(axis=0)
    carry_rate = correct[depth == 8].mean(axis=0) if np.any(depth == 8) else None
    warnings = flagged.sum(axis=0)
    faults = invalid.sum(axis=0)
    detected = (invalid & flagged).sum(axis=0)
    rejected = (correct & flagged & ~invalid).sum(axis=0)
    missed = (~correct & ~flagged).sum(axis=0)
    invalid_wrong = (~correct & invalid).sum(axis=0)
    for index, mode in enumerate(modes):
        for lane, label in enumerate(bank.labels):
            key = (index, lane)
            passed = exact[key] >= .99 and minimum[key] >= .95 and chain[key] >= .95
            yield dict(window=bank.window, task=task, seed=seed, arm=mode.name, rms_us=mode.jitter,
                       path=label['path'], capture=label['capture'], tail=label['tail'], frames=frames,
                       words=len(digits), exact=exact[key], errors=int(round((1 - exact[key]) * len(digits))),
                       worst_triple=minimum[key], worst_depth=chain[key],
                       depth8=None if carry_rate is None else carry_rate[key], warnings=warnings[key],
                       missing=faults[key], flagged_missing=detected[key], rejected_correct=rejected[key],
                       unflagged_wrong=missed[key], missing_wrong=invalid_wrong[key],
                       passed=bool(passed and faults[key] == 0))


def sweep(bank, previous):
    plan = compile_task('add')
    for task, start in START.items():
        for seed in range(start, start + 3):
            digits = operands(task, seed)
            result = simulate(adder(), digits, bank, MODES, seed + 10000)
            yield from compare(bank, task, digits, seed, result.words[:, 0], result.carries, MODES,
                               result.flagged, result.invalid, 8)
            stream = stimulus(digits, len(plan.gates), previous.frequency, previous.quiet, seed + 10000)
            baseline = execute(plan, [stream], previous.lanes, previous.drives, [Condition('startup')],
                               previous.frequency, previous.timing)
            empty = np.zeros_like(baseline.valid[:, 0])
            yield from compare(previous, task, digits, seed, baseline.words[:, 0, 0], baseline.carries[:, :, 0],
                               [Mode('three_frame')], empty, empty, len(plan.gates))


def summarize(rows):
    groups = {}
    for row in rows:
        key = tuple(row[field] for field in ('window', 'task', 'arm', 'rms_us', 'path'))
        groups.setdefault(key, []).append(row)
    for (window, task, arm, rms, path), group in groups.items():
        totals = {key: sum(row[key] for row in group) for key in ('words', 'errors', 'warnings', 'missing',
                  'flagged_missing', 'rejected_correct', 'unflagged_wrong', 'missing_wrong')}
        yield dict(window=window, task=task, arm=arm, rms_us=rms, path=path, frames=group[0]['frames'],
                   cases=len(group), passes=sum(row['passed'] for row in group),
                   worst_exact=min(row['exact'] for row in group), worst_triple=min(row['worst_triple'] for row in group),
                   worst_depth=min(row['worst_depth'] for row in group), **totals)


def four_sources():
    return [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_four_slots.py', ROOT / 'simulations/cassette_four_level.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'four')
    output = parser.parse_args().output
    paths, settings, hashes = banks()
    previous, old_hashes = original_banks()
    if old_hashes != hashes:
        raise ValueError('capture set changed between runs')
    old = {bank.window: bank for bank in previous}
    rows = [row for bank in paths for row in sweep(bank, old[bank.window])]
    summary = list(summarize(rows))
    record(output, {'cases.csv': rows, 'summary.csv': summary, 'timing.csv': settings,
                    'pulses.csv': [row for bank in paths for row in bank.commands]},
           hashes, extra=four_sources(), starts=START)
    print('band, task, program, jitter, passes, incorrect sums, worst exact, weakest triple, warnings, missed errors')
    for row in summary:
        if row['path'] == 'plate':
            print(row['window'], row['task'], row['arm'], row['rms_us'], row['passes'], row['errors'],
                  round(row['worst_exact'], 6), round(row['worst_triple'], 6), row['warnings'], row['unflagged_wrong'])


if __name__ == '__main__':
    main()