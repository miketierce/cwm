"""R55. Can unwanted inter-frame motion implement the carry recurrence?"""

import argparse
from itertools import combinations, product
from pathlib import Path

import numpy as np

from analysis.cassette_commutation import check
from analysis.cassette_continuous_study import ROOT, load, save
from simulations.cassette_checked import serial_add
from simulations.cassette_field_carry import BITS, METHOD, OFFSET, clearance, depth, witness


BASE = ROOT / 'data/results/coupled_cassette/field_carry_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_FIELD_CARRY_PROTOCOL.md'
LIMITS = (0., .25, .5)
PAIRS = tuple(combinations(range(3), 2))


def digital_check():
    cases = np.arange(1 << (2 * BITS + 1))
    left, right, initial = cases >> 9, cases >> 1 & 255, cases & 1
    carry = initial
    for position in range(BITS):
        first, second = left >> position & 1, right >> position & 1
        carry = np.where(first == second, first, carry)
    np.testing.assert_array_equal(carry, serial_add(left, right, initial) >> BITS)
    return len(cases)


def sources():
    return [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_commutation.py',
            ROOT / 'simulations/cassette_carry_witness.py', ROOT / 'simulations/cassette_checked.py',
            ROOT / 'simulations/cassette_field_carry.py']


def labels(sample):
    return dict(edge=sample.edge, capture=sample.capture, tail=sample.tail, supported_slots=sample.supported)


def margins(values):
    return {f'depth_{index}_mv': value for index, value in enumerate(values)}


def schedule(bank, samples, path, pair, step, limit, eligible):
    identity = dict(window=bank.window, path=path, pair='-'.join(map(str, pair)), step=step, limit_us=limit)
    bounds = [clearance(bank, sample, pair, step, limit) for sample in samples]
    minima = np.array([bound.slack.min(axis=(0, 1)) for bound in bounds])
    levels = np.array([depth(values) for values in minima])
    worst = minima.min(axis=0)
    rank = depth(worst)
    failure = min(rank + 1, BITS)
    details = [dict(**identity, **labels(sample), depth=level, **margins(values))
               for sample, level, values in zip(samples, levels, minima)]
    index = int(minima[:, failure].argmin())
    bound, sample = bounds[index], samples[index]
    turn, bit = np.unravel_index(bound.slack[..., failure].argmin(), (4, 2))
    key = turn, bit, failure
    rows = witness(bank, sample, pair, step, limit, turn, bit, failure)
    final = rows[-1]
    realized = (2 * bit - 1) * (final['raw_mv'] + final['shift_mv'])
    if realized < worst[failure] - 1e-8:
        raise ValueError('a legal byte exceeded the independent-history envelope')
    summary = dict(**identity, models=len(samples), depth=rank, handoffs=int((levels >= 1).sum()),
                   byte=int((levels == BITS).sum()), shared_ok=eligible, **margins(worst),
                   challenge=failure, decisive_mv=bound.decisive[key], ties_mv=bound.ties[key],
                   older_mv=bound.older[key], guard_mv=bound.guard, realized_mv=realized,
                   wrong=bool(final['positive'] != bit), **labels(sample))
    return details, summary, [dict(**identity, **labels(sample), length=failure, **row) for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'pairs')
    output = parser.parse_args().output
    verified = digital_check()
    paths, hashes = load()
    cases, summary, examples = [], [], []
    for bank, observations, methods in paths:
        for path, limit in product(('plate', 'filter'), LIMITS):
            samples = [item for item in observations if (item.edge == 'filter') == (path == 'filter')]
            eligible = check(methods[path][METHOD], bank.timing['wait'], True, 32, limit)['shared_ok']
            family = []
            for pair, step in product(PAIRS, range(4)):
                details, row, example = schedule(bank, samples, path, pair, step, limit, eligible)
                family.append(row)
                cases.extend(details)
                examples.extend(example)
            summary.extend(family)
            best = max(family, key=lambda row: (row['depth'], row[f"depth_{row['challenge']}_mv"]))
            if limit == .25:
                print(bank.window, path, 'best', best['pair'], best['step'], 'depth', best['depth'],
                      'handoffs', best['handoffs'], '/', best['models'], 'limiter', best['edge'], best['capture'],
                      best['tail'], {name: round(value, 3) for name, value in best.items()
                                     if name in ('depth_0_mv', 'depth_1_mv', 'decisive_mv', 'ties_mv',
                                                 'older_mv', 'guard_mv', 'realized_mv')})
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'bytes.csv': examples}, hashes,
         sources(), limits_us=LIMITS, comparator_offset=OFFSET, digital_cases=verified)


if __name__ == '__main__':
    main()