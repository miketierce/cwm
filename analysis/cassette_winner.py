"""R75. The selected internal byte, not a correct reference index, drives the next comparison."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_gap_order import BASE, READ, assemble, load, save
from analysis.cassette_gap_programs import ARMS, JITTER, Field, service, summarize
from analysis.cassette_gap_study import METHOD, gates
from analysis.cassette_order_table import decoder, projections, skew
from analysis.cassette_reversal import SEEDS, reversal_sources
from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_gap_order import GREATER, LESS, RATIO, target


LISTS = 64
ITEMS = 8
BITS = 8
JOINT = ARMS.index('joint')


def lists(seed):
    random = np.random.default_rng(seed)
    values = random.integers(256, size=(LISTS, ITEMS))
    keys = random.integers(1, 256, size=LISTS)
    values[::4, 2] = values[::4, 6] = keys[::4]
    values[1::4, 1] = values[1::4, 5] = 0
    values[2::4, 3] = values[2::4, 7] = 128
    return values, {'unsigned': np.zeros(LISTS, int), 'signed': np.full(LISTS, 128), 'key': keys}


class WinnerField:
    """Only the joint arm; B and C can now be different in every response trial."""

    def __init__(self, field, rotation, level, split):
        self.field = field
        self.rotation = rotation[:, JOINT, 0, 0]
        self.level = level
        self.split = split
        self.tick = 0
        self.shape = (len(JITTER), 1 if split else len(field.ratio))
        self.state = np.zeros((3, 3, *self.shape), complex)

    def launch(self, first, second, carry, reverse):
        tick = self.tick
        self.tick += 1
        field = self.field
        drive = field.drive[tick]
        axes = field.axes[tick, :, JOINT]
        noise = field.noise[tick]
        if self.split:
            left = (2 * first - 1) * drive[0, :, None]
            right = (2 * second - 1) * drive[1, :, None]
            total = self.level * axes[0] * (left + right)
            diff = self.level * axes[0] * self.rotation[tick] * (left - right)
            mixed = abs(total.real + noise[0].real) < self.level * RATIO
            direction = (diff.real + noise[0].imag) * (1 if reverse else -1)
            return mixed, np.where(mixed, direction > 0, carry)

        launches = field.terms[0, int(first), ..., None, :] * drive[0, :, None]
        for slot, bits in ((1, second), (2, carry)):
            selected = np.where(bits, field.terms[slot, 1, ..., None, :], field.terms[slot, 0, ..., None, :])
            launches += selected * drive[slot, :, None]
        current, older = launches
        signals = (current + self.state)[field.positions[tick, :, JOINT], np.arange(3)]
        self.state = self.state * field.ratio + older
        gap, early, late = signals * axes[:, None, None] + noise[:, None, None]
        held = field.retain[tick, JOINT] * early.real + field.errors[tick, JOINT]
        reads = gap, early.real, late.real - 1 / 3 * held
        mixed, flags = decoder('center', self.level, projections(reads, noise[0], self.rotation[tick]))
        return mixed, flags[GREATER if reverse else LESS]


def tournament(receiver, candidates, keys):
    """Serial scan. A tie cannot displace an earlier candidate."""
    shape = len(candidates), candidates.shape[1] - 1
    winners = np.empty((*shape, *receiver.shape), int)
    stages = np.empty((2, *shape, BITS, *receiver.shape), bool)
    choices, decisions = stages
    for index, (values, mask) in enumerate(zip(candidates, keys)):
        winner = np.zeros(receiver.shape, int)
        for offset, challenger in enumerate(values[1:]):
            incumbent = values[winner]
            carry = np.zeros(receiver.shape, bool)
            for bit in range(BITS):
                mixed, carry = receiver.launch(challenger >> bit & 1, incumbent >> bit & 1, carry, mask >> bit & 1)
                choices[index, offset, bit] = mixed
                decisions[index, offset, bit] = carry
            winner = np.where(carry, offset + 1, winner)
            winners[index, offset] = winner
    return winners, choices, decisions


def score(candidates, keys, result):
    winners, choices, decisions = result
    incoming = np.zeros_like(winners)
    incoming[:, 1:] = winners[:, :-1]
    members = candidates[np.arange(len(candidates))[:, None, None, None], incoming]
    challengers = candidates[:, 1:, None, None]
    masks = keys[:, None, None, None]
    stable = np.stack([np.argmin(candidates[:, :count] ^ keys[:, None], axis=1)
                       for count in range(2, candidates.shape[1] + 1)], axis=1)
    selected = np.where(decisions[:, :, -1], np.arange(1, candidates.shape[1])[None, :, None, None], incoming)
    np.testing.assert_array_equal(selected, winners)
    branch_errors, stage_errors, inherited = (np.zeros_like(choices) for _ in range(3))
    for bit in range(BITS):
        left, right = challengers >> bit & 1, members >> bit & 1
        expected = ((challengers ^ masks) % (2 << bit)) < ((members ^ masks) % (2 << bit))
        local = target(np.where(masks >> bit & 1, GREATER, LESS), left, right, decisions[:, :, bit - 1] if bit else 0)
        branch_errors[:, :, bit] = choices[:, :, bit] != (left != right)
        stage_errors[:, :, bit] = decisions[:, :, bit] != expected
        inherited[:, :, bit] = stage_errors[:, :, bit] & (local == decisions[:, :, bit])
    wrong = winners != stable[:, :, None, None]
    chosen = candidates[np.arange(len(candidates))[:, None, None], winners[:, -1]]
    best = candidates[np.arange(len(candidates)), stable[:, -1]]
    return dict(branch_errors=branch_errors.sum(axis=(1, 2)), delayed=(~choices).sum(axis=(1, 2)),
                stage_errors=stage_errors.sum(axis=(1, 2)), inherited=inherited.sum(axis=(1, 2)),
                flag_errors=stage_errors[:, :, -1].sum(axis=1), wrong_incumbents=wrong[:, :-1].sum(axis=1),
                wrong_index=wrong[:, -1], wrong_value=chosen != best[:, None, None])


def trials(bank, rate, samples, clocks, gaps, seed):
    candidates, orders = lists(seed)
    length = LISTS * (ITEMS - 1) * BITS
    field = Field(bank, rate, clocks, gaps, length, seed)
    rotation = skew(seed, length)
    cases, examples = [], []
    for split in (False, True):
        paths = {'split': np.array([True])} if split else {
            name: np.array([(sample.edge == 'filter') == (name == 'filter') for sample in samples])
            for name in ('plate', 'filter')}
        unmasked = None
        for name, keys in orders.items():
            receiver = WinnerField(field, rotation, samples[0].lane.cutoff, split)
            result = tournament(receiver, candidates, keys)
            scores = score(candidates, keys, result)
            if name == 'unsigned':
                unmasked = result[0][:, -1].copy()
            best = np.argmin(candidates ^ keys[:, None], axis=1)
            if name == 'signed':
                np.testing.assert_array_equal(best, np.argmin(candidates.astype(np.int8), axis=1))
            scores['disabled_wrong'] = unmasked != best[:, None, None]
            for path, subset in paths.items():
                for jitter, rms in enumerate(JITTER):
                    runs = int(subset.sum()) * LISTS
                    totals = {key: values[:, jitter, subset].sum() for key, values in scores.items()}
                    cases.append(dict(seed=seed, path=path, task=name, rms_us=rms, lists=runs,
                                      comparisons=runs * (ITEMS - 1), stages=runs * (ITEMS - 1) * BITS, **totals))
                    if path != 'plate':
                        continue
                    for index, values in enumerate(candidates):
                        selected = result[0][index, -1, jitter, subset]
                        examples.append(dict(seed=seed, task=name, index=index, rms_us=rms, key=keys[index],
                                             candidates=' '.join(map(str, values)), expected=best[index],
                                             value=values[best[index]], wrong=(selected != best[index]).sum(),
                                             **{f'won_{slot}': (selected == slot).sum() for slot in range(ITEMS)}))
    return cases, examples


def ledger(bank, methods, rate):
    clock = service(bank, 1)
    gate = gates(bank, methods)['plate']
    earliest = gate['outer_ticks'] + gate['dead_ticks'] // 2 - int(np.ceil(gate['gate_us'] * TICKS_PER_US))
    read_late = int(np.ceil(TICKS_PER_US * 1e6 / rate))
    until_first = bank.timing['frame'] * methods['plate'][METHOD].period + earliest - read_late
    stages = (ITEMS - 1) * BITS
    return dict(items=ITEMS, stages=stages, launches=3 * stages, gap_projections=2 * stages,
                polarity_choices=stages, threshold_tests=3 * stages, key_bits=BITS, index_bits=3,
                presets=ITEMS - 1, winner_choices=ITEMS - 1, flag_latches=stages,
                cycles=clock['cycles'] * stages, ticks=clock['counter_ticks'] * stages,
                list_ms=clock['stage_ms'] * stages, latest_read_ticks=read_late, earliest_make_ticks=earliest,
                first_slot_ticks=until_first, first_slot_us=until_first / TICKS_PER_US, shared_ok=gate['shared_ok'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'winner')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases, examples = [], []
    for seed in SEEDS:
        counts, records = trials(bank, rate, samples, clocks, gaps, seed)
        cases.extend(counts)
        examples.extend(records)
    totals = list(summarize(cases, ('task', 'path', 'rms_us')))
    timing = ledger(bank, methods, rate)
    files = {'cases.csv': cases, 'summary.csv': totals, 'lists.csv': examples, 'costs.csv': [timing]}
    save(output, files, hashes, reversal_sources() + [Path(__file__)], seeds=SEEDS, rms_us=JITTER, arm='joint')
    print(timing)
    for row in totals:
        print(row['path'], row['rms_us'], row['task'], 'branch/stages/flags/index/value/disabled',
              *[row[key] for key in ('branch_errors', 'stage_errors', 'flag_errors', 'wrong_index', 'wrong_value', 'disabled_wrong')],
              '/', row['lists'])


if __name__ == '__main__':
    main()