"""R85-R86. Read all three position bits and let the low decision steer the next transition."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_phase_study import (
    BASE, CYCLE, JITTER, PHASE, ROOT, experiment, pack, prepare, rings, save, sources, summarize, unpack,
)
from simulations.cassette_gap_order import GREATER, LESS, target
from simulations.cassette_phase_ring import successor


PROTOCOL = ROOT / 'docs/CASSETTE_PHASE_READ_PROTOCOL.md'
SEEDS = (20269214, 20269215, 20269216)
STEPS = 32
INJECT = 8
MODES = ('counter', 'odd', 'always', 'opposite', 'selector', 'excursion')
READS = (('Y', 'X', 'K', 'K'), ('0', 'Y', 'K', 'X'), ('X', 'K', 'Y', 'Y'))


def search():
    states = np.arange(8)
    ports = dict(zip(('K', 'X', 'Y'), unpack(states).astype(int)))
    ports.update({f'!{name}': 1 - value for name, value in ports.items()})
    ports.update({'0': np.zeros(8, int), '1': np.ones(8, int)})
    for names in product(ports, repeat=4):
        first, second, carry, sign = (ports[name] for name in names)
        result = target(np.where(sign, GREATER, LESS), first, second, carry)
        for bit in range(3):
            if np.array_equal(result, PHASE >> bit & 1):
                yield dict(bit=bit, first=names[0], second=names[1], carry=names[2], positive=names[3],
                           selected=names == READS[2 - bit])


def vote(receiver, left, right, carry, sign):
    mixed, positive, negative = receiver.alternatives(left, right, carry)
    return np.where(sign, positive, negative), mixed


def read_phase(receiver, state):
    control, first, second = state
    high, high_mixed = vote(receiver, second, first, control, control)
    middle, mid_mixed = vote(receiver, 0, second, control, first)
    low, low_mixed = vote(receiver, first, control, second, second)
    return np.stack((high, middle, low)), np.stack((high_mixed, mid_mixed, low_mixed))


def advance(receiver, state, low, mode, tick):
    control, first, second = state
    if mode == 'counter':
        steer = False
    elif mode == 'always':
        steer = True
    elif mode in ('odd', 'selector', 'opposite', 'excursion'):
        steer = low ^ (mode == 'opposite' or (mode == 'excursion' and tick == INJECT))
    else:
        raise ValueError('unknown phase connection')
    head, branch_one = vote(receiver, control, 0, first, second)
    drive = ~second if mode == 'selector' else ~second ^ steer
    tail, branch_two = vote(receiver, control, 0, drive, first ^ steer)
    return np.stack((head, ~control, tail)), np.stack((branch_one, branch_two))


def run(receiver, initial, mode):
    state = initial
    states, reads, choices = [], [], []
    for tick in range(STEPS + 1):
        bits, mixed = read_phase(receiver, state)
        states.append(pack(state))
        reads.append(pack(bits))
        choices.extend(mixed)
        if tick != STEPS:
            state, selected = advance(receiver, state, bits[2], mode, tick)
            choices.extend(selected)
    return np.stack(states), np.stack(reads), np.stack(choices)


def digital(start, mode):
    position = int(PHASE[start])
    result = [position]
    changes = PHASE[successor(CYCLE, fault=(1, 'selector' if mode == 'selector' else 'both'))]
    for tick in range(STEPS):
        flip = position % 2 == 1
        if mode == 'counter':
            flip = False
        if mode == 'always':
            flip = True
        if mode == 'opposite' or (mode == 'excursion' and tick == INJECT):
            flip = not flip
        position = int(changes[position]) if flip else (position + 1) % 8
        result.append(position)
    return np.array(result)


def score(result, start, mode):
    states, reads, branches = result
    actual = PHASE[states]
    expected = digital(start, mode)[:, None, None]
    ordinary = digital(start, 'odd')[:, None, None]
    control, first, second = unpack(states)
    reference = np.stack((second ^ first, second, first ^ control, control, control), axis=1)
    mismatch = branches != reference.reshape(-1, *states.shape[1:])[:-2]
    return dict(prep_errors=states[0] != start, measured_ties=(~branches).sum(axis=0),
                branch_errors=mismatch.sum(axis=0), wrong_state=(actual != expected).sum(axis=0),
                wrong_reads=(reads != actual).sum(axis=0), wrong_output=(reads != expected).sum(axis=0),
                raw_wrong=(states != expected).sum(axis=0), wrong_final=reads[-1] != expected[-1],
                outside_odd=(actual[1:] % 2 == 0).sum(axis=0), even_after=actual[INJECT + 1] % 2 == 0,
                odd_again=actual[INJECT + 2] % 2 == 1, phase_back=actual[INJECT + 2] == ordinary[INJECT + 2],
                still_back=actual[-1] == ordinary[-1])


def campaign(bank, samples, rate, clocks, gaps, seed, bounded):
    length = 8 * (3 + STEPS * 5 + 3)
    cases, records = [], []
    for receiver, paths in rings(bank, samples, rate, clocks, gaps, length, seed, bounded):
        for start in np.random.default_rng(seed).permutation(8):
            initial = prepare(receiver, unpack(start))
            root = receiver.fork()
            for mode in MODES:
                result = run(receiver if mode == 'counter' else root.fork(), initial, mode)
                counts = score(result, start, mode)
                states, reads, _ = result
                for path, subset in paths.items():
                    for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                        total = {key: values[jitter, subset].sum() for key, values in counts.items()}
                        runs = int(subset.sum())
                        cases.append(dict(seed=seed, start=start, path=path, mode=mode, regime='bounded' if bounded else 'rms',
                                          rms_us=None if bounded else rms, runs=runs, transitions=runs * STEPS,
                                          positions=runs * (STEPS + 1), slots=runs * (STEPS * 5 + 3), **total))
                if 'plate' in paths and seed == SEEDS[0] and not bounded and mode in ('counter', 'odd', 'excursion'):
                    expected = digital(start, mode)
                    for tick, desired in enumerate(expected):
                        records.append(dict(mode=mode, start=start, step=tick, state=states[tick, 0, 0],
                                            actual_phase=PHASE[states[tick, 0, 0]], read=reads[tick, 0, 0],
                                            expected=desired, low=reads[tick, 0, 0] & 1,
                                            inverted=mode == 'excursion' and tick == INJECT))
    return cases, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'readout')
    output = parser.parse_args().output
    matches = list(search())
    if sorted(row['bit'] for row in matches if row['selected']) != [0, 1, 2]:
        raise ValueError('incomplete phase decoder')
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, records = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        data, examples = campaign(bank, samples, rate, clocks, gaps, seed, bounded)
        cases.extend(data)
        records.extend(examples)
    totals = list(summarize([{key: value for key, value in row.items() if key != 'start'} for row in cases],
                            ('path', 'regime', 'rms_us', 'mode')))
    files = {'search.csv': matches, 'cases.csv': cases, 'summary.csv': totals, 'traces.csv': records}
    save(output, files, hashes, sources() + [Path(__file__), PROTOCOL], seeds=SEEDS, steps=STEPS,
         layouts=8 ** 4, intervention=INJECT, trace='first seed, first model, 0.25 us RMS')
    for row in totals:
        if row['path'] == 'plate' or (row['mode'] == 'odd' and row['rms_us'] == .25):
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'prep/branches/state/read/output/final/even/odd again/phase back',
                  *[row[key] for key in ('prep_errors', 'branch_errors', 'wrong_state', 'wrong_reads', 'wrong_output',
                                         'wrong_final', 'even_after', 'odd_again', 'phase_back')])


if __name__ == '__main__':
    main()