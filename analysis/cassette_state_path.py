"""R90. Separate the previous slot's motion from current pulses and electronic feedback."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_gap_order import screen
from analysis.cassette_phase_write import (
    BASE as PRIOR, PROTOCOL as WRITE_PROTOCOL, ROOT, SEEDS, SLOTS, circulate, compute, evaluate,
    experiment, home_sources, maps, pack, prepare, rings, save, summarize, synchronize, totals, unpack,
)
from analysis.cassette_winner import JOINT
from simulations.cassette_phase_ring import Ring


BASE = ROOT / 'data/results/coupled_cassette/state_path_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_STATE_PATH_PROTOCOL.md'
LENGTH = 3 + 256 * SLOTS
GROUPS = ('path', 'regime', 'rms_us')


def sources():
    return home_sources() + [Path(__file__), PROTOCOL, WRITE_PROTOCOL, ROOT / 'analysis/cassette_phase_write.py',
                             PRIOR / 'write/summary.csv', PRIOR / 'failures.csv']


def erase(receiver):
    receiver.field.state.fill(0.)


class CurrentOnly(Ring):
    def alternatives(self, first, second, carry):
        erase(self)
        return super().alternatives(first, second, carry)


class Matched:
    """The shadow gets the intact trajectory's actual inputs, never its previous motion."""

    def __init__(self, receiver, seed, probes):
        self.live = receiver
        self.shape = receiver.shape
        self.shadow = receiver.fork()
        self.probes = probes
        self.seed = seed
        self.records = []
        self.differences = np.zeros((3, *self.shape), int)

    def alternatives(self, first, second, carry):
        field = self.live.field
        tick = field.tick
        erase(self.shadow)
        if tick in self.probes:
            selected = field.positions[tick, 0, JOINT]
            older = field.state[selected, 0, JOINT, 0] * field.axes[tick, 0, JOINT] * self.live.rotation[tick]
        intact = self.live.alternatives(first, second, carry)
        absent = self.shadow.alternatives(first, second, carry)
        self.differences += np.not_equal(intact, absent)
        for record in self.probes.get(tick, ()):
            model = int(record['model'])
            actual = int(record['code'])
            code = sum(weight * int(np.broadcast_to(bit, self.shape)[0, model])
                       for weight, bit in zip((4, 2, 1), (first, second, carry)))
            if code != actual:
                raise ValueError('R89 launch mismatch')
            q_mv = float(record['q_mv'])
            clean = q_mv - older[model].imag
            if bool(absent[0][0, model]) and bool(absent[1][0, model]) != (clean > 0):
                raise ValueError('current-only Q mismatch')
            self.records.append(dict(seed=self.seed, tick=tick, model=model, code=code, q_mv=q_mv,
                                     older_mv=older[model].imag, removed_mv=clean, mixed=intact[0][0, model],
                                     removed_mixed=absent[0][0, model], sign_changed=intact[1][0, model] != absent[1][0, model]))
        return intact


def transaction(receiver, state, left, right, mapping):
    calculation = compute(receiver, left, right)
    written = synchronize(receiver, state, final_bit=~calculation[0][-1])
    moving = circulate(receiver, written[0])
    scores = evaluate(mapping, left, right, calculation, written, moving)
    stages = dict(votes=calculation[0][-1], loads=written[1][-1], fourth=moving[3][0], twelfth=moving[3][1])
    return moving[0], scores, stages


def compare(bank, samples, rate, clocks, gaps, seed, bounded):
    mapping = maps()
    records, paired = [], []
    probes = {}
    if not bounded:
        for row in rows(PRIOR / 'failures.csv', seed=seed):
            probes.setdefault(int(row['tick']), []).append(row)
    for receiver, paths in rings(bank, samples, rate, clocks, gaps, LENGTH, seed, bounded):
        live = Matched(receiver, seed, {} if receiver.split else probes)
        cleared = CurrentOnly(bank, rate, clocks, gaps, LENGTH, seed, samples[0].lane.cutoff, bounded, receiver.split)
        np.testing.assert_array_equal(receiver.field.drive, cleared.field.drive)
        np.testing.assert_array_equal(receiver.field.noise, cleared.field.noise)
        initial = seed % 8
        states = [prepare(arm, unpack(initial)) for arm in (live, cleared)]
        counts = {f'{arm}_prep_errors': (pack(state) != initial).astype(int)
                  for arm, state in zip(('live', 'cleared'), states)}
        for code in np.random.default_rng(seed).permutation(256):
            left, right = int(code >> 4), int(code & 15)
            states[0], original, before = transaction(live, states[0], left, right, mapping)
            states[1], removed, after = transaction(cleared, states[1], left, right, mapping)
            terms = {f'live_{name}': value for name, value in original.items()}
            terms.update({f'cleared_{name}': value for name, value in removed.items()})
            terms.update({f'changed_{name}': before[name] != after[name] for name in before})
            terms['fixed_final'] = original['after_twelve'] & ~removed['after_twelve']
            terms['broken_final'] = removed['after_twelve'] & ~original['after_twelve']
            for name, value in terms.items():
                counts[name] = counts.get(name, 0) + value.astype(int)
        if any(arm.field.tick != LENGTH for arm in (receiver, cleared, live.shadow)):
            raise ValueError('unequal slot budgets')
        counts.update(dict(zip(('branch_changed', 'positive_changed', 'negative_changed'), live.differences)))
        counts['slots'] = np.full(live.shape, LENGTH)
        for row in totals(counts, paths, bounded, seed=seed):
            row['runs'] *= 256
            records.append(row)
        paired.extend(live.records)
    return records, paired


def verify(summary):
    checks = 0
    for row in summary:
        match, = rows(PRIOR / 'write/summary.csv', mode='write', path=row['path'], regime=row['regime'],
                      rms_us=row['rms_us'] or '')
        for name, value in row.items():
            if name.startswith('live_'):
                if int(match[name[5:]]) != value:
                    raise ValueError(f'R89 mismatch: {name}')
                checks += 1
        if int(match['runs']) != row['runs'] or row['fixed_final'] + row['broken_final'] != row['changed_twelfth']:
            raise ValueError('unmatched final accounting')
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'knockout')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, gaps = experiment()
    bounds, _ = screen(bank, samples, methods, rate, clocks, gaps)
    startup = min(row['from_rest_mv'] for row in bounds if row['path'] == 'plate')
    cases, probes = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        data, examples = compare(bank, samples, rate, clocks, gaps, seed, bounded)
        cases.extend(data)
        probes.extend(examples)
    summary = list(summarize(cases, GROUPS))
    checked = verify(summary)
    if len(probes) != len(rows(PRIOR / 'failures.csv')):
        raise ValueError('incomplete R89 challenges')
    files = {'cases.csv': cases, 'summary.csv': summary, 'probes.csv': probes}
    save(output, files, hashes, sources(), seeds=SEEDS, slots=LENGTH, matched=checked, from_rest_mv=float(startup))
    print('R89 aggregate checks', checked, 'startup mV', startup)
    for row in summary:
        print(row['path'], row['rms_us'] or 'bounded', 'same branch/+/- changes and final live/clear/fixed/broken',
              *[row[key] for key in ('branch_changed', 'positive_changed', 'negative_changed', 'live_after_twelve',
                                     'cleared_after_twelve', 'fixed_final', 'broken_final')])


if __name__ == '__main__':
    main()