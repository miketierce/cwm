"""R69. Let the unfinished wave select the final projection on KEEP."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_gap_study import BASE, READ, ROOT, SEEDS, assemble, load, save, sources
from analysis.cassette_receiver_programs import ARMS, JITTER, WEIGHT, digital, inputs, receivers
from analysis.cassette_timed_programs import service
from simulations.cassette_gap_read import branch
from simulations.cassette_relational import phasor_noise


POLICIES = ('wave', 'no_gap', 'always_early', 'inverted', 'xor', 'sum')


class Field:
    """Independent trials share the disturbance draws, never the running carry."""

    def __init__(self, bank, rate, clocks, gaps, length, seed):
        if len(gaps) != len(clocks) or any(np.any(gap.current[..., 2, :]) for gap in gaps):
            raise ValueError('gap bank must precede the carry launch')
        self.shape = (len(ARMS), len(JITTER), len(clocks))
        self.ratio = np.array([clock.ratio for clock in clocks])
        self.terms = []
        for name in ('current', 'fitted'):
            gap = np.stack([getattr(item, name)[:, 0] for item in gaps], axis=-1)
            pair = np.stack([getattr(item, name)[:, :, 0] for item in clocks], axis=-1)
            self.terms.append(np.concatenate((gap[:, None], pair), axis=1))
        self.terms = np.stack(self.terms).transpose(3, 4, 0, 1, 2, 5)
        self.state = np.zeros((3, 3, *self.shape), complex)
        self.tick = 0
        random = np.random.default_rng(seed + 10000)
        size = (length, 3, 1)
        gains = random.uniform(.9, 1.1, size)
        jitter = random.standard_normal(size) * np.array(JITTER)
        self.drive = gains * np.exp(2j * np.pi * bank.frequency * 1e-6 * jitter)
        noise = phasor_noise(random, (length, 2), bank.quiet).real
        positions, rotations, self.retain, self.errors = receivers(length, bank.frequency, rate, seed)
        random = np.random.default_rng([seed + 10000, 68])
        moving = np.array([arm not in ('nominal', 'center') for arm in ARMS])
        impaired = np.array([arm not in ('nominal', 'aperture') for arm in ARMS])
        place = random.integers(-1, 2, (length, 1)) * moving + 1
        slip = random.choice([-1., 1.], (length, 1)) * impaired
        reference = rotations[:, 0] * np.exp(1j * np.deg2rad(slip))
        self.positions = np.concatenate((place[:, None], positions), axis=1)
        self.axes = np.concatenate((reference[:, None], rotations), axis=1)
        self.noise = np.column_stack((phasor_noise(random, length, bank.quiet), noise))

    def launch(self, first, second, carry):
        tick = self.tick
        drive = self.drive[tick]
        pair = (self.terms[0, int(first), ..., None, None, :] * drive[0, :, None]
                + self.terms[1, int(second), ..., None, None, :] * drive[1, :, None])
        third = np.where(carry, self.terms[2, 1, ..., None, None, :], self.terms[2, 0, ..., None, None, :])
        current, older = pair + third * drive[2, :, None]
        field = self.state + current
        self.state = self.state * self.ratio + older
        chosen = field[self.positions[tick], np.arange(3)[:, None], np.arange(len(ARMS))]
        gap, early, late = chosen * self.axes[tick, :, :, None, None] + self.noise[tick, :, None, None, None]
        stored = self.retain[tick, :, None, None] * early.real + self.errors[tick, :, None, None]
        self.tick += 1
        return gap, early.real, late.real - WEIGHT[:, None, None] * stored


def control(policy, field, first, second, gap, level):
    if policy == 'wave':
        return branch(gap.real, level)
    if policy == 'inverted':
        return ~branch(gap.real, level)
    if policy == 'sum':
        tick = field.tick - 1
        pair = (2 * first - 1) * field.drive[tick, 0] + (2 * second - 1) * field.drive[tick, 1]
        total = level * field.axes[tick, 0, :, None] * pair + field.noise[tick, 0]
        return np.broadcast_to(branch(total.real, level)[..., None], field.shape)
    fixed = {'no_gap': False, 'always_early': True, 'xor': first != second}
    return np.full(field.shape, fixed[policy], bool)


def tables(triples):
    return triples[:, :1], triples[:, 1:2], np.zeros((len(triples), 1), bool), triples[:, 2]


def trial(field, workload, level, policy, table):
    first, second, enabled, initial = workload
    result = np.empty((4, *enabled.shape, *field.shape), bool)
    incoming, selected, updates, decisions = result
    for word, preset in enumerate(initial):
        carry = np.full(field.shape, preset, bool)
        for bit in range(enabled.shape[1]):
            left, right = first[word, bit], second[word, bit]
            gap, early, late = field.launch(left, right, carry)
            choose = control(policy, field, left, right, gap, level)
            incoming[word, bit] = carry
            selected[word, bit] = choose
            updates[word, bit] = early > 0
            carry = np.where(enabled[word, bit] | choose, early, late) > 0
            decisions[word, bit] = carry
    relation = (first != second)[:, :, None, None, None]
    active = enabled[:, :, None, None, None]
    reference = initial[:, None] if table else digital(workload)
    target = reference[:, :, None, None, None]
    local = np.where(active & ~relation, first[:, :, None, None, None], incoming)
    wrong = decisions != target
    branch_wrong = ~active & (selected != relation)
    local_wrong = decisions != local
    counts = dict(branches=np.full(field.shape, (~enabled).sum()), branch_errors=branch_wrong.sum(axis=(0, 1)),
                  wrong_choice_and_local=(branch_wrong & local_wrong).sum(axis=(0, 1)),
                  delayed=(~active & ~selected).sum(axis=(0, 1)), local_errors=local_wrong.sum(axis=(0, 1)),
                  inherited=(wrong & ~local_wrong).sum(axis=(0, 1)), errors=wrong.sum(axis=(0, 1)),
                  wrong_words=wrong.any(axis=1).sum(axis=0), final_errors=wrong[:, -1].sum(axis=0))
    if table:
        majority = (first + second + initial[:, None] >= 2)[:, :, None, None, None]
        update_errors = (updates != majority).sum(axis=(0, 1))
        counts['errors'] += update_errors
        counts['local_errors'] += update_errors
        counts['wrong_words'] = (wrong | (updates != majority)).any(axis=1).sum(axis=0)
    return counts


def summarize(cases, fields):
    groups = defaultdict(list)
    for row in cases:
        groups[tuple(row[name] for name in fields)].append(row)
    for key, group in groups.items():
        names = [name for name in group[0] if name not in (*fields, 'seed')]
        counts = {name: sum(row[name] for row in group) for name in names}
        yield dict(zip(fields, key), **counts)


def trials(bank, samples, rate, clocks, gaps, seed):
    triples, *program = inputs(seed)
    level = samples[0].lane.cutoff
    for task, data in (('table', tables(triples)), ('program', program)):
        length = data[2].size
        for policy in POLICIES:
            field = Field(bank, rate, clocks, gaps, length, seed)
            counts = trial(field, data, level, policy, task == 'table')
            for path in ('plate', 'filter'):
                subset = np.array([(item.edge == 'filter') == (path == 'filter') for item in samples])
                models = int(subset.sum())
                for arm, jitter in np.ndindex(len(ARMS), len(JITTER)):
                    totals = {key: values[arm, jitter, subset].sum() for key, values in counts.items()}
                    if task == 'table':
                        totals['final_errors'] = 0
                    yield dict(seed=seed, task=task, path=path, policy=policy, arm=ARMS[arm], rms_us=JITTER[jitter],
                               words=len(data[2]) * models, decisions=length * models * (2 if task == 'table' else 1),
                               **totals)


def program_sources():
    return sources() + [Path(__file__), ROOT / 'analysis/cassette_receiver_programs.py',
                        ROOT / 'analysis/cassette_difference_programs.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'feedback')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases = [row for seed in SEEDS for row in trials(bank, samples, rate, clocks, gaps, seed)]
    totals = list(summarize(cases, ('task', 'path', 'policy', 'arm', 'rms_us')))
    costs = []
    for seed in SEEDS:
        enabled = inputs(seed)[3]
        gap = int((~enabled).sum())
        costs.append(dict(service(bank, 1), seed=seed, stages=enabled.size, gap_reads=gap, gap_comparisons=2 * gap,
                          gap_latches=gap, to_c_us=(bank.timing['wait'] - READ) * 1e6 / bank.frequency - 1e6 / rate,
                          to_e_us=(bank.timing['probe'] + bank.timing['wait'] - READ) * 1e6 / bank.frequency - 2e6 / rate))
    save(output, {'cases.csv': cases, 'summary.csv': totals, 'costs.csv': costs}, hashes, program_sources(),
         arms=ARMS, policies=POLICIES, seeds=SEEDS, rms_us=JITTER)
    for row in totals:
        if row['arm'] == 'joint' and (row['path'] == 'plate' or row['policy'] == 'wave'):
            print(row['path'], row['rms_us'], row['task'], row['policy'], 'branch/local/inherited/all/final',
                  *[row[key] for key in ('branch_errors', 'local_errors', 'inherited', 'errors', 'final_errors')])


if __name__ == '__main__':
    main()