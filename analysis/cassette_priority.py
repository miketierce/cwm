"""R76. When a deliberate sign reversal survives, it identifies the winning priority slot."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_gap_study import LIMIT, ROOT, labels
from analysis.cassette_order_programs import digits
from analysis.cassette_reversal import reversal_sources
from analysis.cassette_winner import (
    BASE, BITS, ITEMS, JITTER, LISTS, READ, Field, WinnerField, assemble, lists, load, save, skew, summarize, tournament,
)


SEED = 20268614
PROTOCOL = ROOT / 'docs/CASSETTE_PRIORITY_PROTOCOL.md'


def stimuli():
    patterns = np.repeat(np.arange(256), 2)
    prespecified = np.arange(len(patterns)) & 1
    words = np.random.default_rng(SEED).integers(256, size=len(patterns))
    return digits(words), digits(words ^ patterns), prespecified


def predictions(first, second, initial):
    """Independent priority encoder: the most recent non-tied index supplies the state."""
    active = np.where(first != second, np.arange(1, BITS + 1), 0)
    source = np.maximum.accumulate(active, axis=1)
    state = np.take_along_axis(np.column_stack((initial, first)), source, axis=1)
    return state.astype(bool), source[None] == np.arange(1, BITS + 1)[:, None, None]


def play(receiver, first, second, initial, reverse, write_first=True):
    choices, decisions = np.empty((2, *first.shape, *receiver.shape), bool)
    for index, preset in enumerate(initial):
        state = np.full(receiver.shape, preset, bool)
        for bit in range(BITS):
            use_greater = write_first != (bit == reverse)
            mixed, state = receiver.launch(first[index, bit], second[index, bit], state, use_greater)
            choices[index, bit] = mixed
            decisions[index, bit] = state
    return choices, decisions


def campaign(bank, samples, rate, clocks, gaps, bounded):
    first, second, initial = stimuli()
    base, influence = predictions(first, second, initial)
    field = Field(bank, rate, clocks, gaps, first.size, SEED)
    rotation = skew(SEED, first.size)
    if bounded:
        limit = 2 * np.pi * bank.frequency * LIMIT * 1e-6
        phase = np.angle(field.drive[:, :, 0]).clip(-limit, limit)
        field.drive[:, :, 0] = abs(field.drive[:, :, 0]) * np.exp(1j * phase)
        field.noise *= 3 * bank.quiet / np.maximum(abs(field.noise), 3 * bank.quiet)
    cases, example = [], []
    trial = 2 * 0x25
    for write_first, slot in np.ndindex(2, BITS + 1):
        slot -= 1
        receiver = WinnerField(field, rotation, samples[0].lane.cutoff, False)
        mixed, observed = play(receiver, first, second, initial, slot, bool(write_first))
        if slot < 0:
            normal = observed
        change = influence[slot] if slot >= 0 else np.zeros_like(base)
        wrong = observed != (base ^ change)[:, :, None, None]
        other = observed != (predictions(second, first, initial)[0] ^ change)[:, :, None, None]
        changed = observed != normal
        missed = changed != change[:, :, None, None]
        branch = mixed != (first != second)[:, :, None, None]
        for index, sample in enumerate(samples):
            path = 'filter' if sample.edge == 'filter' else 'plate'
            for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                key = (slice(None), slice(None), jitter, index)
                last = (slice(None), -1, jitter, index)
                cases.append(dict(path=path, **labels(sample), write='A' if write_first else 'B', regime='bounded' if bounded else 'rms',
                                  rms_us=None if bounded else rms, slot=slot, words=len(initial), stages=first.size,
                                  branch_errors=branch[key].sum(), stage_errors=wrong[key].sum(), final_errors=wrong[last].sum(),
                                  versus_b=other[key].sum(), finals_versus_b=other[last].sum(),
                                  expected_changes=change.sum(), changes=changed[key].sum(), influence_errors=missed[key].sum(),
                                  expected_finals=change[:, -1].sum(), changed_finals=changed[last].sum(),
                                  influence_final_errors=missed[last].sum()))
            if bounded and write_first and sample.edge == 'up' and sample.capture == 13 and sample.tail == 1.5:
                for bit in range(BITS):
                    example.append(dict(pattern=0x25, preset=initial[trial], slot=slot, bit=bit, first=first[trial, bit],
                                        second=second[trial, bit], selected=mixed[trial, bit, 0, index],
                                        result=observed[trial, bit, 0, index], changed=changed[trial, bit, 0, index],
                                        expected_change=change[trial, bit]))
    return cases, example


def recoveries(base, bank, samples, rate, clocks, gaps):
    for record in rows(base / 'winner/cases.csv', path='plate', rms_us=.25):
        if not int(record['stage_errors']):
            continue
        seed, task = int(record['seed']), record['task']
        values, orders = lists(seed)
        keys = orders[task]
        length = LISTS * (ITEMS - 1) * BITS
        field = Field(bank, rate, clocks, gaps, length, seed)
        receiver = WinnerField(field, skew(seed, length), samples[0].lane.cutoff, False)
        winners, choices, result = tournament(receiver, values, keys)
        previous = np.zeros_like(winners)
        previous[:, 1:] = winners[:, :-1]
        left = values[:, 1:, None, None]
        right = values[np.arange(LISTS)[:, None, None, None], previous]
        key = keys[:, None, None, None]
        truth = np.stack([((left ^ key) % (2 << bit)) < ((right ^ key) % (2 << bit)) for bit in range(BITS)], axis=2)
        wrong = (truth != result)[:, :, :, 0]
        for model, sample in enumerate(samples):
            if sample.edge == 'filter':
                wrong[:, :, :, model] = False
        if wrong.sum() != int(record['stage_errors']):
            raise ValueError('changed R75 error count')
        for index, compare, bit, model in np.argwhere(wrong):
            challenger, incumbent = values[index, compare + 1], right[index, compare, 0, model]
            difference = challenger ^ incumbent
            higher = next((pos for pos in range(bit + 1, BITS) if difference >> pos & 1), None)
            restored = next((pos for pos in range(bit + 1, BITS) if not wrong[index, compare, pos, model]), None)
            tick = (index * (ITEMS - 1) + compare) * BITS + bit
            timing = np.angle(field.drive[tick, :, 0]) * 1e6 / (2 * np.pi * bank.frequency)
            yield dict(seed=seed, task=task, index=index, comparison=compare, tick=tick, **labels(samples[model]),
                       challenger=challenger, incumbent=incumbent, mask=keys[index], bit=bit,
                       mixed=bool(difference >> bit & 1), branch=choices[index, compare, bit, 0, model],
                       output=result[index, compare, bit, 0, model], target=truth[index, compare, bit, 0, model],
                       next_mixed=higher, restored=restored, **{f'launch_{slot}_us': amount for slot, amount in enumerate(timing)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases, examples = [], []
    for bounded in (True, False):
        records, trace = campaign(bank, samples, rate, clocks, gaps, bounded)
        cases.extend(records)
        examples.extend(trace)
    details = list(recoveries(base, bank, samples, rate, clocks, gaps))
    summary = list(summarize([{key: value for key, value in row.items() if key not in labels(samples[0])}
                              for row in cases], ('path', 'write', 'regime', 'rms_us', 'slot')))
    files = {'cases.csv': cases, 'summary.csv': summary, 'pattern.csv': examples, 'recovery.csv': details}
    save(base / 'priority', files, hashes, reversal_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_winner.py'],
         seed=SEED, patterns=256, presets=2, passes=9, earlier='winner/cases.csv')
    print('prior errors, recovered on next mixed', len(details), sum(row['next_mixed'] == row['restored'] for row in details))
    for path in ('plate', 'filter'):
        for regime, rms in (('bounded', None), ('rms', .25), ('rms', .5)):
            for write in ('A', 'B'):
                group = [row for row in summary if (row['path'], row['regime'], row['rms_us'], row['write']) == (path, regime, rms, write)]
                print(path, write, regime, rms, {key: sum(int(row[key]) for row in group) for key in
                    ('branch_errors', 'stage_errors', 'final_errors', 'versus_b', 'changes', 'influence_errors',
                     'changed_finals', 'influence_final_errors')})


if __name__ == '__main__':
    main()