"""R74. Program a byte ordering by selecting the sign of the residual, not by changing A or B."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_gap_order import BASE, FACTORS, READ, SEEDS as PREVIOUS, assemble, load, save
from analysis.cassette_gap_programs import ARMS, Field
from analysis.cassette_gap_study import ROOT, labels
from analysis.cassette_order_programs import digits, reference, workloads
from analysis.cassette_order_table import decoder, projections, skew, table_sources
from simulations.cassette_gap_order import GREATER, LESS, target


PROTOCOL = ROOT / 'docs/CASSETTE_REVERSAL_PROTOCOL.md'
SEEDS = (20268514, 20268515, 20268516)


def digital_check():
    left, right = np.indices((256, 256))
    for mask in range(256):
        flag = np.zeros_like(left, bool)
        for bit in range(8):
            operation = GREATER if mask >> bit & 1 else LESS
            flag = target(operation, left >> bit & 1, right >> bit & 1, flag)
            prefix = (1 << (bit + 1)) - 1
            np.testing.assert_array_equal(flag, ((left ^ mask) & prefix) < ((right ^ mask) & prefix))
        if mask == 128:
            np.testing.assert_array_equal(flag, left.astype(np.int8) < right.astype(np.int8))
    return 256 * left.size


def trace(bank, samples, rate, clocks, gaps, data, seed, mode, arm, word):
    first, second, operations, initial = data
    field = Field(bank, rate, clocks, gaps, operations.size, seed)
    expected = reference(data)
    rotation = skew(seed, operations.size)
    level = samples[0].lane.cutoff
    for index in range(word + 1):
        carry = np.full(field.shape, initial[index], bool)
        for bit in range(8):
            tick = field.tick
            left, right = first[index, bit], second[index, bit]
            readings = field.launch(left, right, carry)
            values = projections(readings, field.noise[tick, 0], rotation[tick])
            mixed, flags = decoder(mode, level, values)
            operation = operations[index, bit]
            result = flags[operation]
            if index == word:
                for model, sample in enumerate(samples):
                    if sample.edge == 'filter':
                        continue
                    point = ARMS.index(arm), 0, model
                    timing = np.angle(field.drive[tick, :, 0]) * 1e6 / (2 * np.pi * bank.frequency)
                    yield dict(seed=seed, mode=mode, arm=arm, word=word, bit=bit, **labels(sample),
                               left=left, right=right, incoming=int(carry[point]), reverse=int(operation == GREATER),
                               **{name: value[point] for name, value in zip(('i_mv', 'q_mv', 'early_mv', 'delayed_mv'), values)},
                               mixed=bool(mixed[point]), threshold_mv=level * FACTORS[mode],
                               observed=int(result[point]), expected=int(expected[index, bit]),
                               wrong=bool(result[point] != expected[index, bit]),
                               **{f'launch_{slot}_us': value for slot, value in enumerate(timing)})
            carry = result


def comparison(bank, samples, rate, clocks, gaps):
    left, right = digits([255]), digits([1])
    examples = []
    for mask in (0, 128):
        operations = np.where(digits([mask]), GREATER, LESS)
        data = left, right, operations, np.zeros(1, int)
        records = list(trace(bank, samples, rate, clocks, gaps, data, SEEDS[0], 'center', 'joint', 0))
        examples.append([dict(mask=mask, **record) for record in records])
    for unsigned, signed in zip(*examples):
        for name in ('incoming', 'i_mv', 'q_mv', 'early_mv', 'delayed_mv'):
            if unsigned[name] != signed[name]:
                raise ValueError('different histories before the order choice')
    return examples[0] + examples[1]


def endpoint(bank, samples, rate, clocks, gaps):
    seed = PREVIOUS[-1]
    data = dict(workloads(seed))['lsb']
    records = list(trace(bank, samples, rate, clocks, gaps, data, seed, 'low', 'aperture', 223))
    failures = {(row['edge'], row['capture'], row['tail']) for row in records if row['wrong']}
    if len(failures) != 4 or sum(row['wrong'] for row in records) != 32:
        raise ValueError('R73 low-threshold failure changed')
    return [row for row in records if (row['edge'], row['capture'], row['tail']) in failures]


def reversal_sources():
    return table_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_order_programs.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'reversal')
    output = parser.parse_args().output
    verified = digital_check()
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    programs = comparison(bank, samples, rate, clocks, gaps)
    lost = endpoint(bank, samples, rate, clocks, gaps)
    save(output, {'polarity.csv': programs, 'endpoint.csv': lost}, hashes, reversal_sources(),
         digital_words=verified, digital_prefixes=verified * 8, seed=SEEDS[0], earlier_seed=PREVIOUS[-1])
    print('digital words', verified, 'same-wave stages', len(programs), 'wrong', sum(row['wrong'] for row in programs))
    for row in programs:
        if row['bit'] == 7 and row['edge'] == 'up' and row['capture'] == 13 and row['tail'] == 1.5:
            print(row['mask'], 'I/Q, incoming, outgoing', row['i_mv'], row['q_mv'], row['incoming'], row['observed'])
    print('low threshold first misses', [(row['capture'], row['i_mv'], row['q_mv'], row['threshold_mv'])
                                         for row in lost if row['bit'] == 0])


if __name__ == '__main__':
    main()