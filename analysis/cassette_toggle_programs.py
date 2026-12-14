"""R78. Prefix and final parity on a moving field, including control-path failures."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_gap_programs import inputs, summarize
from analysis.cassette_toggle_study import BASE, BITS, SEEDS, experiment, save, sources
from simulations.cassette_toggle import CONTROLS, JITTER, WIRINGS, Votes, events, reference, word


def workloads(seed, opposite=False):
    _, first, second, _, _ = inputs(seed)
    preset = np.tile([0, 1], len(first))
    yield 'random', np.repeat(first, 2, axis=0), np.repeat(second, 2, axis=0), preset
    tied = np.repeat(first[:len(first) // 2], 2, axis=0)
    initial = preset[:len(tied)]
    position = np.arange(BITS)
    for name, mask in (('first', position == 0), ('last', position == BITS - 1),
                       ('repeat', position >= 0), ('alternate', position % 2 == 0), ('ties', position < 0)):
        left = np.where(mask, int(opposite), tied)
        right = np.where(mask, int(not opposite), tied)
        if name == 'alternate':
            left[:, ~mask], right[:, ~mask] = int(not opposite), int(opposite)
        yield name, left, right, initial


def run(receiver, data, wiring):
    first, second, preset = data
    records = [word(receiver, left, right, start, wiring) for left, right, start in zip(first, second, preset)]
    incoming, selected, launched, mixed, output, other = np.stack(records, axis=1)
    np.testing.assert_array_equal(incoming[:, 1:], output[:, :-1])
    np.testing.assert_array_equal(incoming[:, 0], np.broadcast_to(preset[:, None, None], incoming[:, 0].shape))
    np.testing.assert_array_equal(launched, incoming)
    if wiring in WIRINGS:
        np.testing.assert_array_equal(selected, incoming ^ (wiring == 'opposite'))
    return incoming, selected, mixed, output, other


def errors(data, observed, opposite):
    first, second, initial = data
    incoming, _, mixed, output, other = observed
    expected = reference(*data, opposite)[:, :, None, None]
    event = events(first, second, opposite)[:, :, None, None]
    wrong = output != expected
    local = output != (incoming ^ event)
    different = (first != second)[:, :, None, None]
    np.testing.assert_array_equal(np.logical_xor.accumulate(local, axis=1), wrong)
    if len(initial) != len(output):
        raise ValueError('incomplete program')
    return dict(branch_errors=mixed != different, sign_mismatch=(output ^ other) != different,
                delayed=~mixed, local_errors=local, inherited=wrong & ~local, cancelled=local & ~wrong,
                errors=wrong, wrong_words=wrong.any(axis=1), final_errors=wrong[:, -1], first_errors=wrong[:, 0])


def receivers(bank, samples, rate, clocks, gaps, length, seed, bounded, disconnect=False):
    args = bank, rate, clocks, gaps, length, seed, samples[0].lane.cutoff
    plate = np.array([sample.edge != 'filter' for sample in samples])
    yield Votes(*args, bounded=bounded, disconnect=disconnect), {'plate': plate, 'filter': ~plate}
    if not disconnect:
        yield Votes(*args, bounded=bounded, split=True), {'split': np.ones(1, bool)}


def trace(receiver, samples, data, observed, failures, info, jitter, subset):
    first, second, initial = data
    incoming, selected, mixed, output, other = observed
    wrong = failures['errors'][:, :, jitter] & subset
    for kind, mask in (('survives', wrong[:, -1]), ('recovers', wrong.any(axis=1) & ~wrong[:, -1])):
        if not mask.any():
            continue
        index, model = np.argwhere(mask)[0]
        sample = samples[model]
        for bit in range(BITS):
            location = index, bit, jitter, model
            tick = index * BITS + bit
            timing = np.angle(receiver.field.drive[tick, :, jitter]) * 1e6 / (2 * np.pi * receiver.frequency)
            yield dict(**info, kind=kind, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                       word=index, preset=initial[index], bit=bit, first=first[index, bit], second=second[index, bit],
                       incoming=int(incoming[location]), positive=selected[location], mixed=mixed[location],
                       output=int(output[location]), other=int(other[location]), local=failures['local_errors'][location],
                       wrong=wrong[index, bit, model], **{f'launch_{slot}_us': value for slot, value in enumerate(timing)})


def campaign(bank, samples, rate, clocks, gaps, seed):
    cases, examples = [], []
    for wiring in WIRINGS + CONTROLS:
        opposite = wiring == 'opposite'
        for task, first, second, initial in workloads(seed, opposite):
            if wiring in CONTROLS and task != 'random':
                continue
            data = first, second, initial
            for bounded in (False, True) if wiring in WIRINGS else (False,):
                trials = receivers(bank, samples, rate, clocks, gaps, first.size, seed, bounded, wiring == 'no_c')
                for receiver, paths in trials:
                    receiver.frequency = bank.frequency
                    observed = run(receiver, data, wiring)
                    failures = errors(data, observed, opposite)
                    for path, subset in paths.items():
                        for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                            info = dict(seed=seed, task=task, wiring=wiring, path=path, regime='bounded' if bounded else 'rms',
                                        rms_us=None if bounded else rms)
                            totals = {name: values[..., jitter, subset].sum() for name, values in failures.items()}
                            cases.append(dict(**info, words=len(initial) * subset.sum(), stages=first.size * subset.sum(), **totals))
                            if path == 'plate' and wiring in WIRINGS:
                                examples.extend(trace(receiver, samples, data, observed, failures, info, jitter, subset))
    return cases, examples


def program_sources():
    return sources() + [Path(__file__)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'programs')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases, examples = [], []
    for seed in SEEDS:
        records, mistakes = campaign(bank, samples, rate, clocks, gaps, seed)
        cases.extend(records)
        examples.extend(mistakes)
    summary = list(summarize(cases, ('task', 'wiring', 'path', 'regime', 'rms_us')))
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'examples.csv': examples}, hashes,
         program_sources(), seeds=SEEDS, rms_us=JITTER, controls=CONTROLS, arm='joint')
    for row in summary:
        if row['path'] == 'plate' or (row['task'] == 'random' and row['wiring'] == 'forward'):
            print(row['task'], row['path'], row['wiring'], row['rms_us'] or 'bounded', 'branch/local/inherited/cancel/stage/final',
                  *[row[key] for key in ('branch_errors', 'local_errors', 'inherited', 'cancelled', 'errors', 'final_errors')])


if __name__ == '__main__':
    main()