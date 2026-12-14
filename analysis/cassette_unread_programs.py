"""R58. Carry the first three-input superposition forward without decoding it."""

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_field_carry import labels
from analysis.cassette_unread import (
    BASE, BITS, HOLD, JITTER, SEEDS, TRIPLES, WRITES, all_slots, encode, load, masks, save, unread_sources,
)
from simulations.cassette_relational import phasor_noise


WORDS = 512


def streams(seed):
    random = np.random.default_rng(seed)
    first, second = random.integers(512, size=(2, WORDS))
    yield 'add', first, second, random.integers(2, size=WORDS)
    yield 'compare', first, 511 - second, np.ones(WORDS, int)
    triple = np.tile(TRIPLES, (WORDS // len(TRIPLES), 1))
    upper = random.integers(256, size=WORDS)
    left = 2 * upper + triple[:, 0]
    right = 2 * (255 - upper) + triple[:, 1]
    yield 'tie', left, right, triple[:, 2]
    yield 'overwrite', left, right ^ 256, triple[:, 2]


def events(left, right, initial):
    commands = encode(left >> 1, right >> 1, 0)[:, 1:]
    pattern = 4 * (left & 1) + 2 * (right & 1) + initial
    for word, codes in enumerate(commands):
        yield word, 0, TRIPLES[pattern[word]]
        for position in np.flatnonzero(codes != HOLD):
            yield word, position + 1, np.full(3, codes[position])


def execute(bank, taps, digits, seed):
    """Batch both spacings, three overwrite masks, both jitters and the first-frame removal."""
    random = np.random.default_rng(seed + 10000)
    count = len(digits[0])
    shape = (count, BITS + 1, 1, 3)
    gain = random.uniform(.9, 1.1, shape)
    drive = gain * np.exp(2j * np.pi * bank.frequency * 1e-6 * random.standard_normal(shape) * np.array(JITTER)[:, None])
    noise = phasor_noise(random, count, bank.quiet).real
    decay = np.array([item.decay for item in taps])
    coast = np.array([item.coast for item in taps]) ** np.arange(2 * BITS + 1)[:, None]
    last = np.stack([item.last[:, 0] for item in taps], axis=-1)
    echo = np.stack([item.echo[0] for item in taps], axis=-1)
    older = np.stack([item.older[:, 0] for item in taps], axis=-1)
    correction = older - echo * coast[:, None, None, :]
    layout = (len(WRITES), 2, len(JITTER))
    shape = (count, 2, *layout, len(taps))
    readings = np.empty(shape)
    state = np.zeros(shape[1:], complex)
    previous = np.zeros_like(state[0])
    slot_masks = masks(bank.window)[:, None, None, :]
    triple_masks = np.array([1., 0.])[None, :, None, None]
    slots = np.arange(3)
    records = list(events(*digits))
    for index, (word, position, bits) in enumerate(records):
        pulses = drive[word, position] * (triple_masks if not position else slot_masks)
        pulses = np.broadcast_to(pulses, (*layout, 3))
        if index:
            prior_word, prior_position, prior_bits = records[index - 1]
            pause = position - prior_position - 1 if position else BITS - prior_position
            state = (state * decay + previous) * coast[pause]
            if not position:
                state[1] *= decay
        if index + 1 == len(records) or records[index + 1][0] != word:
            suffix = BITS - position
            value = state * coast[suffix] + pulses @ last[suffix, slots, bits]
            if index:
                update = prior_pulses @ correction[pause + suffix, slots, prior_bits]
                value[0] += update
                if prior_word == word:
                    value[1] += update
            readings[word] = value.real + noise[word]
        previous = pulses @ echo[slots, bits]
        prior_pulses = pulses
    return readings


def trials(bank, samples, taps, seed, examples):
    for task, left, right, initial in streams(seed):
        values = execute(bank, taps, (left, right, initial), seed)
        target = (left + right + initial) >> 9
        errors = (values > 0) != target[:, None, None, None, None, None]
        counts = errors.sum(axis=0)
        patterns = 4 * (left & 1) + 2 * (right & 1) + initial
        losses = np.stack([errors[patterns == code].sum(axis=0) for code in range(8)])
        for point in np.ndindex(counts.shape):
            idle, write, removed, scatter, index = point
            sample = samples[index]
            path = 'filter' if sample.edge == 'filter' else 'plate'
            identity = dict(window=bank.window, path=path, task=task, idle=idle, write=WRITES[write],
                            arm='removed' if removed else 'unread', rms_us=JITTER[scatter])
            record = dict(**identity, **labels(sample), seed=seed, words=len(target), errors=counts[point])
            if task == 'tie' and counts[point] and not removed and write == 0:
                key = tuple(identity.values())
                if key not in examples:
                    first = int(np.flatnonzero(errors[(slice(None), *point)])[0])
                    examples[key] = dict(**record, index=first, left=left[first], right=right[first],
                                         initial=initial[first], triple=patterns[first], expected=target[first],
                                         value_mv=values[(first, *point)])
            yield dict(**record, **{f'errors_{code}': losses[(code, *point)] for code in range(8)})


def summarize(records):
    keys = ('window', 'path', 'task', 'idle', 'write', 'arm', 'rms_us')
    groups = defaultdict(list)
    for row in records:
        groups[tuple(row[name] for name in keys)].append(row)
    for key, group in groups.items():
        totals = {name: sum(row[name] for row in group) for name in ('words', 'errors', *(f'errors_{code}' for code in range(8)))}
        yield dict(zip(keys, key), cases=len(group), passed=sum(row['errors'] == 0 for row in group), **totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'cascade')
    output = parser.parse_args().output
    paths, hashes = load()
    examples, cases = {}, []
    for bank, samples, methods in paths:
        taps = list(all_slots(bank, samples, methods))
        for seed in SEEDS:
            cases.extend(trials(bank, samples, taps, seed, examples))
    summary = list(summarize(cases))
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'examples.csv': list(examples.values())},
         hashes, unread_sources() + [Path(__file__)], seeds=SEEDS, jitter_us=JITTER, words=WORDS)
    for row in summary:
        if row['rms_us'] == .25 and row['path'] == 'plate' and row['write'] == 'both' and row['arm'] == 'unread':
            print(row['window'], row['task'], row['idle'], row['errors'], '/', row['words'],
                  'losses', *[row[f'errors_{index}'] for index in range(8)])


if __name__ == '__main__':
    main()