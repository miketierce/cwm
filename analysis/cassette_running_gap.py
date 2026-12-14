"""R51. Challenge negative intervals by legal operands and charge one coast frame."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_commutation import PROTOCOL, check
from analysis.cassette_continuous_study import BASE, ROOT, load, save
from analysis.cassette_execution_study import operands
from analysis.cassette_four_programs import compile_four
from analysis.cassette_running_programs import JITTER, RunningField, adder, execute, program_sources, score, tables
from simulations.cassette_carry_witness import idle_frame, replay, search
from simulations.cassette_continuous import bounds
from simulations.cassette_gate import HISTORY


START = {'add': 20267214, 'carry': 20267314, 'matrix': 20267414}
METHOD = 'center_periodic'
OFFSET = .02


def adversarial(bank, samples, clocks, gap):
    attempts, worst = [], {}
    for sample in samples:
        path = 'filter' if sample.edge == 'filter' else 'plate'
        for method in (METHOD, 'restart') if not gap else (METHOD,):
            for limit in JITTER:
                intervals = bounds(sample.lane, sample.maps[method], bank.frequency, bank.quiet,
                                   limit, offset=OFFSET)[2]
                trial = search(sample, method, bank.frequency, bank.quiet, limit, OFFSET)
                history = replay(sample, method, bank.quiet, OFFSET, trial)
                if trial[0] < intervals.min() - 1e-8:
                    raise ValueError('legal path exceeded the independent-sign envelope')
                eligible = method == METHOD and check(clocks[path][method], bank.timing['wait'],
                                                       True, 32, limit)['shared_ok']
                record = dict(window=bank.window, path=path, edge=sample.edge, capture=sample.capture,
                              tail=sample.tail, idle=gap, method=method, limit_us=limit, edge_ok=eligible,
                              slack_mv=intervals.min(), reachable_mv=trial[0], separated=bool(intervals.min() > 0),
                              incorrect=any(row['wrong'] for row in history),
                              eligible=bool(eligible and intervals.min() > 0))
                attempts.append(record)
                key = path, method, limit
                if key not in worst or trial[0] < worst[key][0]:
                    worst[key] = trial[0], record, history
    witnesses = [dict(**labels, **row) for _, labels, history in worst.values() for row in history]
    return attempts, witnesses


def trials(bank, samples, gap):
    model = tables(samples, [METHOD])
    for task, start in START.items():
        plan = compile_four(task) if task == 'matrix' else adder()
        for seed in range(start, start + 3):
            digits = operands(task, seed)
            size = len(digits) * len(plan.gates)
            field = RunningField(bank, samples, model, size, seed + 10000)
            words, carries = execute(plan, digits, field, [METHOD])
            if field.tick != size + HISTORY:
                raise ValueError('wrong number of active frames')
            exact, weakest = score(task, digits, words, carries)
            for jitter, _, index in np.ndindex(exact.shape):
                sample = samples[index]
                key = jitter, 0, index
                frames = len(plan.gates) * (1 + gap)
                yield dict(window=bank.window, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                           task=task, seed=seed, idle=gap, rms_us=JITTER[jitter], frames=frames,
                           ms=1000 * frames * bank.timing['frame'] / bank.frequency, words=len(digits),
                           errors=int(round((1 - exact[key]) * len(digits))), exact=exact[key],
                           weakest=weakest[key], passed=bool(exact[key] >= .99 and weakest[key] >= .95))


def summarize(cases):
    groups = defaultdict(list)
    for row in cases:
        path = 'filter' if row['edge'] == 'filter' else 'plate'
        groups[row['window'], path, row['task'], row['idle'], row['rms_us']].append(row)
    for (window, path, task, idle, rms), group in groups.items():
        yield dict(window=window, path=path, task=task, idle=idle, rms_us=rms, cases=len(group),
                   passes=sum(row['passed'] for row in group), words=sum(row['words'] for row in group),
                   errors=sum(row['errors'] for row in group), worst_exact=min(row['exact'] for row in group),
                   weakest=min(row['weakest'] for row in group), ms=group[0]['ms'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'gap')
    output = parser.parse_args().output
    paths, hashes = load()
    cases, checks, sequences = [], [], []
    for bank, observations, clocks in paths:
        for idle in (0, 1):
            samples = [idle_frame(sample) for sample in observations] if idle else observations
            rows, history = adversarial(bank, samples, clocks, idle)
            checks.extend(rows)
            sequences.extend(history)
            cases.extend(trials(bank, samples, idle))
            for limit in JITTER:
                subset = [row for row in rows if row['method'] == METHOD and row['path'] == 'plate'
                          and row['limit_us'] == limit]
                print(bank.window, 'idle', idle, 'limit', limit, 'separated, faults, min slack, reachable mV',
                      sum(row['separated'] for row in subset), sum(row['incorrect'] for row in subset),
                      round(min(row['slack_mv'] for row in subset), 4), round(min(row['reachable_mv'] for row in subset), 4))
    summary = list(summarize(cases))
    extra = program_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_commutation.py',
                                 ROOT / 'simulations/cassette_carry_witness.py']
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'bounds.csv': checks, 'witnesses.csv': sequences},
         hashes, extra, starts=START, comparator_offset=OFFSET)
    for row in summary:
        if row['path'] == 'plate':
            print(row['window'], row['task'], row['idle'], row['rms_us'], row['passes'], '/', row['cases'],
                  row['errors'], 'errors')


if __name__ == '__main__':
    main()