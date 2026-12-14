"""R60. Select a projection time and feed its actual sign into the next three launches."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_timed_study import timed_sources
from analysis.cassette_unread import (
    BASE, BITS, JITTER, PAIRS, SHORT, TRIPLES, all_slots, labels, load, save,
)
from simulations.cassette_relational import phasor_noise
from simulations.cassette_timed_logic import timing


SEEDS = (20267814, 20267815, 20267816)
ARMS = ('timed', 'early', 'late', 'carry_off', 'dead')
WORDS = 256


def inputs(seed):
    random = np.random.default_rng(seed)
    order = np.stack([random.permutation(8) for _ in range(16)])
    patterns = np.stack((order, order, 7 - order, 7 - order), axis=-1).ravel()
    first, second, enable = random.integers(2, size=(3, WORDS, BITS))
    initial = random.integers(2, size=WORDS)
    return TRIPLES[patterns], first, second, enable.astype(bool), initial


class TimedField:
    """The two receiver windows share a physical drive and see the same launch history."""

    def __init__(self, bank, clocks, lanes, length, seed, turn=0):
        selected = [0, BITS]
        self.terms = np.stack([np.stack((clock.current, clock.first, clock.fitted))[:, selected, turn]
                               for clock in clocks], axis=-1)
        self.ratio = np.array([clock.ratio for clock in clocks])
        self.shape = (len(JITTER), lanes, len(clocks))
        self.state = np.zeros((2, *self.shape), complex)
        self.correction = np.zeros_like(self.state)
        random = np.random.default_rng(seed + 10000)
        size = (length, 3, 1)
        gain = random.uniform(.9, 1.1, size)
        self.drive = gain * np.exp(2j * np.pi * bank.frequency * 1e-6 * random.standard_normal(size) * np.array(JITTER))
        self.noise = phasor_noise(random, (length, 2), bank.quiet).real
        self.tick = 0

    def launch(self, bits):
        terms = np.zeros((3, 2, *self.shape), complex)
        for slot, bit in enumerate(bits):
            choices = self.terms[:, :, slot, :, None, None, :]
            terms += np.where(bit, choices[:, :, 1], choices[:, :, 0]) * self.drive[self.tick, slot, :, None, None]
        current, first, fitted = terms
        value = current + self.state + self.correction
        self.state = self.state * self.ratio + fitted
        self.correction = first - fitted
        noise = self.noise[self.tick, :, None, None, None]
        self.tick += 1
        return value.real + noise


def check_table(bank, clocks, triples, slot, seed):
    field = TimedField(bank, clocks, 1, len(triples), seed)
    readings = np.stack([field.launch(bits)[:, :, 0] for bits in triples])
    expected = np.stack((triples.sum(axis=1) >= 2, triples[:, slot] > 0), axis=1)
    invalid = (readings > 0) != expected[:, :, None, None]
    return invalid, readings


def reference(first, second, enable, initial):
    result = np.empty_like(enable)
    carry = initial
    for bit in range(BITS):
        carry = np.where(enable[:, bit], first[:, bit] + second[:, bit] + carry >= 2, carry)
        result[:, bit] = carry
    return result


def cascade(bank, clocks, workload, slot, seed):
    first, second, enable, initial = workload
    field = TimedField(bank, clocks, len(ARMS), len(initial) * BITS, seed)
    stages = np.empty((len(initial), BITS, *field.shape), bool)
    for word, preset in enumerate(initial):
        carry = np.full(field.shape, preset, bool)
        for bit in range(BITS):
            if bit:
                carry[:, ARMS.index('carry_off')] = False
            triple = [first[word, bit], second[word, bit]]
            triple.insert(slot, carry)
            early, late = field.launch(triple)
            update = enable[word, bit]
            carry = (early if update else late) > 0
            carry[:, ARMS.index('early')] = early[:, ARMS.index('early')] > 0
            carry[:, ARMS.index('late')] = late[:, ARMS.index('late')] > 0
            carry[:, ARMS.index('dead')] = field.noise[field.tick - 1, int(not update)] > 0
            stages[word, bit] = carry
    return stages


def trials(bank, samples, clocks, seed, idle):
    slot = PAIRS[bank.window][1]
    triples, *workload = inputs(seed)
    invalid, readings = check_table(bank, clocks, triples, slot, seed)
    bad = invalid.sum(axis=0)
    joint = invalid.any(axis=1).sum(axis=0)
    reversed_sign = ((readings[:, 0] > 0) != (readings[:, 1] > 0)).sum(axis=0)
    stages = cascade(bank, clocks, workload, slot, seed)
    target = reference(*workload)
    wrong = stages != target[:, :, None, None, None]
    final = wrong[:, -1].sum(axis=0)
    any_wrong = wrong.any(axis=1).sum(axis=0)
    errors = wrong.sum(axis=(0, 1))
    for jitter, arm, index in np.ndindex(final.shape):
        sample = samples[index]
        path = 'filter' if sample.edge == 'filter' else 'plate'
        point = jitter, arm, index
        identity = dict(window=bank.window, path=path, **labels(sample), idle=idle, seed=seed, rms_us=JITTER[jitter])
        if arm == 0:
            yield dict(**identity, task='table', arm='timed', words=len(triples), decisions=2 * len(triples),
                       errors=bad[:, jitter, index].sum(), wrong_words=joint[jitter, index],
                       early_errors=bad[0, jitter, index], late_errors=bad[1, jitter, index],
                       changes=reversed_sign[jitter, index], final_errors=None)
        yield dict(**identity, task='program', arm=ARMS[arm], words=len(target), decisions=target.size,
                   errors=errors[point], wrong_words=any_wrong[point], early_errors=None, late_errors=None,
                   changes=None, final_errors=final[point])


def summarize(cases):
    keys = ('window', 'path', 'idle', 'rms_us', 'task', 'arm')
    groups = defaultdict(list)
    for row in cases:
        groups[tuple(row[name] for name in keys)].append(row)
    for key, group in groups.items():
        counts = {name: sum(row[name] for row in group) if group[0][name] is not None else None
                  for name in ('words', 'decisions', 'errors', 'wrong_words', 'early_errors', 'late_errors', 'changes', 'final_errors')}
        yield dict(zip(keys, key), cases=len(group), passed=sum(row['errors'] == 0 for row in group), **counts)


def service(bank, idle):
    slot = PAIRS[bank.window][1]
    widths = [next(row['cycles'] for row in bank.commands if row['path'] == 'plate' and row['slot'] == index)
              for index in range(3)]
    frame = bank.timing['frame']
    cycles = frame * (1 + idle) + BITS * SHORT
    deadline = (sum(widths[:slot]) + slot * bank.timing['wait'] + idle * frame) * 1e6 / bank.frequency
    if deadline < 200:
        raise ValueError('late decision cannot select the next carry slot')
    return dict(window=bank.window, idle=idle, carry_slot=slot, cycles=cycles, late_to_slot_us=deadline,
                counter_ticks=int(round(126e6 / bank.frequency)) * cycles, drive_cycles=sum(widths), selections=3,
                projections=1, comparisons=1, carry_latches=1, stage_ms=cycles * 1000 / bank.frequency,
                program_ms=BITS * cycles * 1000 / bank.frequency)


def execution_sources():
    return timed_sources() + [Path(__file__)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'instructions')
    output = parser.parse_args().output
    paths, hashes = load()
    cases, costs = [], []
    for bank, samples, methods in paths:
        taps = list(all_slots(bank, samples, methods))
        for idle in (0, 1):
            costs.append(service(bank, idle))
            clocks = [timing(item, idle) for item in taps]
            for seed in SEEDS:
                cases.extend(trials(bank, samples, clocks, seed, idle))
    summary = list(summarize(cases))
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'costs.csv': costs}, hashes, execution_sources(),
         seeds=SEEDS, words=WORDS, jitter_us=JITTER, arms=ARMS)
    for row in summary:
        if row['arm'] == 'timed' and row['rms_us'] == .25:
            print(row['window'], row['path'], row['idle'], row['task'], row['passed'], '/', row['cases'],
                  'decision errors', row['errors'], '/', row['decisions'], 'final errors', row['final_errors'])


if __name__ == '__main__':
    main()