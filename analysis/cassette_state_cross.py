"""R91. Exchange the register and field donors after matched opposite writes."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_state_path import (
    BASE, GROUPS, JOINT, LENGTH, SEEDS, circulate, compute, erase, experiment, pack, prepare, rings,
    save, sources, summarize, synchronize, totals, unpack,
)
from simulations.cassette_phase_ring import CYCLE, PHASE


def crossed(receiver, state):
    twins = [receiver.fork(), receiver.fork()]
    registers = [synchronize(lane, state, final_bit=not value)[0] for value, lane in enumerate(twins)]
    if twins[0].field.tick != twins[1].field.tick:
        raise ValueError('unequal launch budgets')
    if receiver.split:
        separation = np.zeros(receiver.shape)
    else:
        separation = abs(twins[0].field.state[:, :, JOINT] - twins[1].field.state[:, :, JOINT]).max(axis=(0, 1))
    codes = np.stack([pack(item) for item in registers])
    correct = (codes[0] == CYCLE[0]) & (codes[1] == CYCLE[3])
    counts = dict(bad_load=~correct, same_register=codes[0] == codes[1],
                  only_y=(codes[0] ^ codes[1]) == 1, distinct_field=separation > 1e-8)
    trials = {}
    for label, source in (('zero', registers[0]), ('one', registers[1]), ('clamped', np.zeros_like(state))):
        for donor, twin in enumerate(twins):
            trials[label, donor] = circulate(twin.fork(), source)
        if label == 'clamped':
            continue
        blank = twins[int(label == 'one')].fork()
        erase(blank)
        trials[label, 'clear'] = circulate(blank, source)
    for label in ('zero', 'one', 'clamped'):
        left, right = trials[label, 0], trials[label, 1]
        difference = left[1] != right[1]
        counts[label + '_motion_diverged'] = difference.any(axis=0)
        counts[label + '_motion_first'] = difference[0]
        counts[label + '_motion_four'] = left[3][0] != right[3][0]
        counts[label + '_motion_twelve'] = left[3][1] != right[3][1]
        counts[label + '_hidden'] = difference.any(axis=0) & (left[3][1] == right[3][1])
        if label == 'clamped':
            counts['clamp_tracks_wave'] = ~left[3][1] & right[3][1]
            counts['clamp_correct_load_tracks_wave'] = correct & counts['clamp_tracks_wave']
            continue
        requested = int(label == 'one')
        counterpart = trials['zero' if requested else 'one', requested]
        counts[label + '_register_changed'] = trials[label, requested][3][1] != counterpart[3][1]
        for key, donor in (('own', requested), ('swap', 1 - requested), ('clear', 'clear')):
            read = trials[label, donor][3]
            prefix = f'{label}_{key}'
            counts[prefix + '_four'] = read[0] != requested
            counts[prefix + '_twelve'] = read[1] != requested
            counts[prefix + '_actual'] = read[1] != (PHASE[codes[requested]] & 1)
            counts[prefix + '_good_load_errors'] = correct & (read[1] != requested)
    return counts, codes, separation, trials


def campaign(receiver, paths, seed, bounded):
    cases, traces = [], []
    state = prepare(receiver, unpack(seed % 8))
    for index, code in enumerate(np.random.default_rng(seed).permutation(256)):
        calculated = compute(receiver, int(code >> 4), int(code & 15))
        counts, codes, separation, trials = crossed(receiver, state)
        written = synchronize(receiver, state, final_bit=~calculated[0][-1])
        state = circulate(receiver, written[0])[0]
        cases.extend(totals(counts, paths, bounded, seed=seed))
        if 'plate' in paths and not bounded:
            for jitter, rms in enumerate((.25, .5)):
                differs = counts['clamped_motion_twelve'][jitter] & paths['plate']
                model = int(np.argmax(differs if differs.any() else separation[jitter] * paths['plate']))
                point = jitter, model
                examples = {f'{name}_{donor}': int(moving[3][1][point]) for (name, donor), moving in trials.items()}
                traces.append(dict(seed=seed, index=index, rms_us=rms, model=model, max_delta_mv=separation[point],
                                   raw_zero=codes[0][point], raw_one=codes[1][point],
                                   clamped_differences=differs.sum(), **examples))
    if receiver.field.tick != LENGTH:
        raise ValueError('intervention changed the live timeline')
    return list(summarize(cases, GROUPS)), traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'crossed')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, traces = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        for receiver, paths in rings(bank, samples, rate, clocks, gaps, LENGTH, seed, bounded):
            records, examples = campaign(receiver, paths, seed, bounded)
            cases.extend(dict(seed=seed, **row) for row in records)
            traces.extend(examples)
    summary = list(summarize(cases, GROUPS))
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'examples.csv': traces}, hashes,
         sources() + [Path(__file__)], seeds=SEEDS, slots=LENGTH, clamped='000')
    for row in summary:
        print(row['path'], row['rms_us'] or 'bounded', 'pairs/bad loads/only Y/different fields/swapped errors/clamp follows',
              *[row[key] for key in ('runs', 'bad_load', 'only_y', 'distinct_field', 'zero_swap_twelve', 'one_swap_twelve',
                                    'clamp_tracks_wave')])


if __name__ == '__main__':
    main()