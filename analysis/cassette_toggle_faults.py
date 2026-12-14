"""R79. Reverse one control wire at a time from the same live prefix field."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gap_programs import summarize
from analysis.cassette_order_programs import digits
from analysis.cassette_toggle_programs import BITS, JITTER, experiment, program_sources, receivers, save, word
from analysis.cassette_toggle_study import BASE, FAULT_SEED


FAULTS = ('selector', 'carry', 'both')


def stimuli():
    patterns = np.repeat(np.arange(256), 2)
    preset = np.arange(len(patterns)) & 1
    first = np.random.default_rng(FAULT_SEED).integers(256, size=len(patterns))
    return digits(first), digits(first ^ patterns), preset


def predicted(mixed, slot, fault, fixed):
    """An intervention is visible on one wire only, then lives until overwrite or word end."""
    gate = {'selector': mixed[:, slot], 'carry': ~mixed[:, slot], 'both': np.ones(len(mixed), bool)}[fault]
    after = np.arange(BITS) >= slot
    changed = gate[:, None] & after
    if fixed:
        changed &= ~np.maximum.accumulate(mixed & (np.arange(BITS) > slot), axis=1)
    return changed


def intervention(receiver, data, wiring, slot, fault):
    first, second, preset = data
    selector = slot if fault != 'carry' else -1
    launch = slot if fault != 'selector' else -1
    baseline, changed = np.empty((2, *first.shape, *receiver.shape), bool)
    for index, (left, right, initial) in enumerate(zip(first, second, preset)):
        alternate = receiver.fork()
        normal = word(receiver, left, right, initial, wiring)
        modified = word(alternate, left, right, initial, wiring, selector, launch)
        if not np.array_equal(normal[:, :slot], modified[:, :slot]):
            raise ValueError('intervention leaked into prefix')
        if fault == 'selector' and not np.array_equal(normal[5, slot], modified[4, slot]):
            raise ValueError('changed pre-intervention drives')
        baseline[index] = normal[4]
        changed[index] = modified[4] != normal[4]
    return baseline, changed


def campaign(bank, samples, rate, clocks, gaps):
    data = stimuli()
    first, second, preset = data
    mixed = first != second
    cases, traces = [], []
    for wiring, bounded in product(('forward', 'high'), (True, False)):
        for setup, paths in receivers(bank, samples, rate, clocks, gaps, first.size, FAULT_SEED, bounded):
            control = None
            for slot, fault in product(range(BITS), FAULTS):
                expected = predicted(mixed, slot, fault, wiring == 'high')
                normal, observed = intervention(setup.fork(), data, wiring, slot, fault)
                if control is None:
                    control = normal
                elif not np.array_equal(control, normal):
                    raise ValueError('unmatched control stream')
                for path, subset in paths.items():
                    for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                        changes = observed[:, :, jitter, subset]
                        misses = changes != expected[:, :, None]
                        models = int(subset.sum())
                        cases.append(dict(wiring=wiring, path=path, slot=slot, fault=fault,
                                          regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                                          words=models * len(preset), stages=changes.size, at_slot=changes[:, slot].sum(),
                                          slot_misses=misses[:, slot].sum(), flips=changes.sum(), misses=misses.sum(),
                                          expected=expected[:, -1].sum() * models, finals=changes[:, -1].sum(),
                                          final_misses=misses[:, -1].sum()))
                if bounded and 'plate' in paths:
                    model = int(np.flatnonzero(paths['plate'])[0])
                    index = 2 * 0x25
                    for bit in range(BITS):
                        traces.append(dict(wiring=wiring, fault=fault, slot=slot, pattern=index // 2, bit=bit,
                                           first=first[index, bit], second=second[index, bit], preset=preset[index],
                                           baseline=normal[index, bit, 0, model], change=observed[index, bit, 0, model],
                                           predicted=expected[index, bit]))
    return cases, traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'faults')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, traces = campaign(bank, samples, rate, clocks, gaps)
    totals = list(summarize([{key: value for key, value in row.items() if key != 'slot'} for row in cases],
                            ('wiring', 'path', 'regime', 'rms_us', 'fault')))
    save(output, {'cases.csv': cases, 'summary.csv': totals, 'pattern.csv': traces}, hashes,
         program_sources() + [Path(__file__)], seed=FAULT_SEED, fork='before each word from the matching live control')
    for row in totals:
        if row['path'] == 'plate':
            print(row['wiring'], row['rms_us'] or 'bounded', row['fault'], 'slot/expected/final/mismatch',
                  *[row[key] for key in ('at_slot', 'expected', 'finals', 'final_misses')])


if __name__ == '__main__':
    main()