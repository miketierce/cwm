"""R52-R54. Closed-loop digital phase updates with no externally supplied fault tags."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import ROOT, load, save
from analysis.cassette_running_programs import JITTER, RunningField, program_sources, tables
from analysis.cassette_running_recovery import attempt
from simulations.cassette_checked import BITS, MASK, POLICIES, near_threshold, residue, serial_add
from simulations.cassette_gate import HISTORY


BASE = ROOT / 'data/results/coupled_cassette/checked_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_CHECKED_PROTOCOL.md'
SEEDS = (20267514, 20267515, 20267516)
SCENARIOS = ('clean', 'missing', 'reference', 'deadline', 'repeated', 'broken')
BLOCKS, LENGTH = 32, 16
COUNT = BLOCKS * LENGTH
METHOD = 'center_periodic'
CHECK_LEVEL = np.isin(POLICIES, ('level', 'both'))[:, None]
CHECK_RESIDUE = np.isin(POLICIES, ('residue', 'both'))[:, None]
GROUP = ('window', 'path', 'rms_us', 'scenario', 'policy')


@dataclass(frozen=True)
class Commands:
    initial: np.ndarray
    step: np.ndarray
    fine: np.ndarray
    positions: np.ndarray


def commands(seed):
    random = np.random.default_rng(seed)
    return Commands(random.integers(256, size=BLOCKS), random.integers(256, size=COUNT),
                    random.integers(2, size=COUNT), random.permutation(np.arange(BLOCKS) % LENGTH))


def digital(inputs):
    phase = inputs.initial
    words = np.empty((BLOCKS, LENGTH), np.uint16)
    for offset in range(LENGTH):
        step, fine = inputs.step[offset::LENGTH], inputs.fine[offset::LENGTH]
        result = serial_add(phase, step, fine)
        np.testing.assert_array_equal(result, phase + step + fine)
        words[:, offset] = result
        phase = result & MASK
    return words.ravel()


class Monitor:
    def __init__(self, field):
        self.field = field
        self.shape = field.shape
        self.warning = np.zeros(field.shape, bool)

    def read(self, bits, missing, reference):
        reading = self.field.read(bits, missing, reference)
        self.warning |= near_threshold(reading)
        return reading


@dataclass(frozen=True)
class Trace:
    phase: np.ndarray
    first: np.ndarray
    second: np.ndarray
    output: np.ndarray
    warned: np.ndarray
    warned_again: np.ndarray
    invalid: np.ndarray


def issue(field, digits, enabled, fault, event):
    previous = field.state.copy()
    monitor = Monitor(field)
    word = attempt(monitor, digits, fault, event)
    field.state = np.where(enabled, field.state, previous)
    mismatch = residue(*digits, word) != 0
    level = monitor.warning
    reject = (CHECK_LEVEL & level) | (CHECK_RESIDUE & mismatch)
    return np.where(enabled, word.astype(np.int16), -1), enabled & reject, enabled & level


def replay(field, inputs, scenario, first_event=0):
    """Reserved draw slots never advance an unissued lane: each attempt spans two full turns."""
    if scenario not in SCENARIOS or field.shape[1] != len(POLICIES):
        raise ValueError('unknown scenario or policy layout')
    shape = (COUNT, *field.shape)
    trace = Trace(*(np.full(shape, -1, np.int16) for _ in range(4)),
                  np.zeros(shape, bool), np.zeros(shape, bool), np.zeros(COUNT, bool))
    for index, (step, fine) in enumerate(zip(inputs.step, inputs.fine)):
        block, position = divmod(index, LENGTH)
        if position == 0:
            active = np.ones(field.shape, bool)
            phase = np.full(field.shape, inputs.initial[block], np.int16)
        if not active.any():
            continue
        fault = None
        if position == inputs.positions[block] and scenario not in ('clean', 'broken'):
            fault = 'missing' if scenario == 'repeated' else scenario
        trace.invalid[index] = fault is not None or scenario == 'broken'
        event = first_event + block
        field.tick = HISTORY + 2 * BITS * index
        digits = phase, step, fine
        trace.phase[index] = np.where(active, phase, -1)
        first, retry, trace.warned[index] = issue(field, digits, active, fault, event)
        trace.first[index] = first
        result = first
        if retry.any():
            again = fault if scenario == 'repeated' else None
            second, failed, trace.warned_again[index] = issue(field, digits, retry, again, event)
            trace.second[index] = second
            active &= ~failed
            result = np.where(retry, second, first)
        trace.output[index] = np.where(active, result, -1)
        phase = result & MASK
    return trace


def simulate(bank, samples, inputs, scenario, seed):
    arm = 'broken' if scenario == 'broken' else METHOD
    terms = tables(samples, [arm] * len(POLICIES))
    field = RunningField(bank, samples, terms, 2 * BITS * COUNT, seed + 10000)
    return replay(field, inputs, scenario, (seed - SEEDS[0]) * BLOCKS)


def outcomes(trace, inputs, target, scenario):
    issued = trace.first >= 0
    retry = trace.second >= 0
    delivered = trace.output >= 0
    invalid = issued & trace.invalid[:, None, None, None]
    invalid_again = retry & invalid & (scenario in ('repeated', 'broken'))
    missed = delivered & np.where(retry, invalid_again, invalid)
    local = trace.phase + (inputs.step + inputs.fine)[:, None, None, None]
    wrong = delivered & (trace.output != target[:, None, None, None])
    return dict(issued=issued, retries=retry, rejected=issued & ~delivered, inhibited=~issued,
                invalid=invalid, invalid_again=invalid_again, flagged=invalid & retry,
                missed=missed, missed_right=missed & ~wrong,
                first_wrong=issued & (trace.first != local), retry_wrong=retry & (trace.second != local),
                unnecessary=retry & ~invalid & (trace.first == local),
                wrong=wrong, inherited=wrong & (trace.output == local), exact=delivered & ~wrong)


def block_rows(labels, trace, inputs, target, point, index, reason):
    block = index // LENGTH
    for offset in range(LENGTH):
        position = block * LENGTH + offset
        key = (position, *point)
        phase, first, second = trace.phase[key], trace.first[key], trace.second[key]
        step, fine = inputs.step[position], inputs.fine[position]
        yield dict(**labels, reason=reason, trigger=index, index=position, initial=inputs.initial[block],
                   phase=phase, step=step, fine=fine, invalid=bool(trace.invalid[position] and first >= 0),
                   first=first, warned=trace.warned[key], remainder=residue(phase, step, fine, first) if first >= 0 else -1,
                   second=second, warned_again=trace.warned_again[key],
                   remainder_again=residue(phase, step, fine, second) if second >= 0 else -1,
                   output=trace.output[key], expected=target[position])


def evaluate(bank, samples, seed, inputs, target, scenario, examples):
    trace = simulate(bank, samples, inputs, scenario, seed)
    events = outcomes(trace, inputs, target, scenario)
    counts = {name: mask.sum(axis=0) for name, mask in events.items()}
    duration = 1000 * BITS * bank.timing['frame'] / bank.frequency
    for point in np.ndindex(trace.first.shape[1:]):
        jitter, policy, index = point
        sample = samples[index]
        path = 'filter' if sample.edge == 'filter' else 'plate'
        labels = dict(window=bank.window, path=path, rms_us=JITTER[jitter], scenario=scenario, policy=POLICIES[policy],
                      edge=sample.edge, capture=sample.capture, tail=sample.tail, seed=seed)
        totals = {name: int(values[point]) for name, values in counts.items()}
        worst_ms = duration * (1 + int(totals['retries'] > 0))
        passed = not (totals['missed'] or totals['wrong']) and totals['exact'] >= .99 * COUNT and worst_ms <= 50
        for reason in ('missed_right', 'wrong', 'rejected'):
            key = tuple(labels[name] for name in GROUP) + (reason,)
            if totals[reason] and key not in examples:
                trigger = np.flatnonzero(events[reason][(slice(None), *point)])[0]
                examples[key] = list(block_rows(labels, trace, inputs, target, point, trigger, reason))
        yield dict(**labels, requested=COUNT, **totals, frame_time_ms=worst_ms, stream_pass=passed)


def summarize(cases):
    groups = defaultdict(list)
    for row in cases:
        groups[tuple(row[name] for name in GROUP)].append(row)
    for key, group in groups.items():
        counts = {name: sum(row[name] for row in group) for name in group[0]
                  if name not in GROUP + ('edge', 'capture', 'tail', 'seed', 'frame_time_ms', 'stream_pass')}
        yield dict(zip(GROUP, key), streams=len(group), passed=sum(row['stream_pass'] for row in group),
                   worst_exact=min(row['exact'] / row['requested'] for row in group),
                   frame_time_ms=max(row['frame_time_ms'] for row in group), **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'streams')
    output = parser.parse_args().output
    paths, hashes = load()
    cases, baseline, examples = [], [], {}
    for seed in SEEDS:
        inputs = commands(seed)
        target = digital(inputs)
        for index, word in enumerate(target):
            block, position = divmod(index, LENGTH)
            baseline.append(dict(seed=seed, index=index, initial=inputs.initial[block], step=inputs.step[index],
                                 fine=inputs.fine[index], scheduled=position == inputs.positions[block], output=word))
        for bank, samples, _ in paths:
            for scenario in SCENARIOS:
                cases.extend(evaluate(bank, samples, seed, inputs, target, scenario, examples))
    summary = list(summarize(cases))
    files = {'digital.csv': baseline, 'cases.csv': cases, 'summary.csv': summary,
             'blocks.csv': [row for block in examples.values() for row in block]}
    sources = program_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_checked.py',
                                   ROOT / 'analysis/cassette_running_recovery.py']
    save(output, files, hashes, sources, seeds=SEEDS, jitter_us=JITTER, policies=POLICIES, scenarios=SCENARIOS,
         blocks=BLOCKS, length=LENGTH, draw_seed_offset=10000)
    for row in summary:
        if row['window'] == 'F2:73500' and row['path'] == 'plate' and row['rms_us'] == .5:
            print(row['scenario'], row['policy'], 'pass', row['passed'], '/', row['streams'],
                  'wrong/inherited', row['wrong'], row['inherited'], 'invalid accepted', row['missed'],
                  'withheld', row['requested'] - row['wrong'] - row['exact'], 'retries', row['retries'])


if __name__ == '__main__':
    main()