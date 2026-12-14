"""R73. Drive an actual order bit through eight-stage comparison and logic streams."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_gap_order import BASE, FACTORS, READ, SEEDS, assemble, load, save
from analysis.cassette_gap_programs import ARMS, JITTER, Field, inputs, service, summarize
from analysis.cassette_order_table import decoder, projections, skew, table_sources
from simulations.cassette_gap_order import GREATER, KEEP, LESS, RATIO, UPDATE, target


def digits(values):
    return np.asarray(values)[:, None] >> np.arange(8) & 1


def workloads(seed):
    _, left, right, enabled, initial = inputs(seed)
    greater = np.full_like(left, GREATER)
    yield 'greater', (left, right, greater, initial)
    yield 'less', (left, right, np.full_like(left, LESS), initial)
    yield 'lsb', (left, left ^ (np.arange(8) == 0), greater, initial)
    yield 'equal', (left, left, greater, initial)
    alternate = digits(np.where(initial, 0xaa, 0x55))
    yield 'overwrite', (alternate, 1 - alternate, greater, initial)
    modes = enabled.astype(int) + 2 * np.random.default_rng([seed, 73]).integers(2, size=enabled.shape)
    yield 'program', (left, right, modes, initial)


def reference(data):
    """Check the independent majority recurrence against comparisons of the numeric prefixes."""
    left, right, modes, initial = data
    expected = np.empty_like(left, bool)
    carry = initial
    for bit in range(left.shape[1]):
        carry = target(modes[:, bit], left[:, bit], right[:, bit], carry)
        expected[:, bit] = carry
    if np.all(modes >= GREATER):
        mask = modes == LESS
        first = np.cumsum((left ^ mask) << np.arange(left.shape[1]), axis=1)
        second = np.cumsum((right ^ mask) << np.arange(left.shape[1]), axis=1)
        np.testing.assert_array_equal(expected, first + initial[:, None] > second)
    return expected


def execute(field, data, seed, level, mode):
    left, right, modes, initial = data
    rotation = skew(seed, modes.size)
    incoming, choice, output = np.empty((3, *modes.shape, *field.shape), bool)
    for word, preset in enumerate(initial):
        carry = np.full(field.shape, preset, bool)
        for bit in range(modes.shape[1]):
            tick = field.tick
            incoming[word, bit] = carry
            read = field.launch(left[word, bit], right[word, bit], carry)
            values = projections(read, field.noise[tick, 0], rotation[tick])
            mixed, flags = decoder(mode, level, values)
            choice[word, bit] = mixed
            carry = flags[modes[word, bit]]
            output[word, bit] = carry
    return incoming, choice, output


def electrical(field, data, seed, level, path):
    """A separate electrical comparison with an explicit digital latch for equal pairs."""
    left, right, modes, initial = data
    if np.any(modes < GREATER):
        raise ValueError('comparison only')
    first = (2 * left.ravel() - 1)[:, None] * field.drive[:, 0]
    second = (2 * right.ravel() - 1)[:, None] * field.drive[:, 1]
    axes = field.axes[:, 0, :, None]
    noise = field.noise[:, 0, None, None]
    total, difference = level * (first + second), level * (first - second)
    if path == 'split':
        real, other = total, 1j * difference
    elif path == 'coupled_iq':
        real = other = total + 1j * difference
    elif path == 'sum':
        real = other = total
    else:
        raise ValueError('unknown electrical control')
    in_phase = (axes * real[:, None]).real + noise.real
    order = (axes * skew(seed, modes.size)[..., 0] * other[:, None]).imag + noise.imag
    dims = (*modes.shape, len(ARMS), len(JITTER), 1)
    choice = (abs(in_phase) < RATIO * level).reshape(dims)
    bits = np.where(modes.ravel()[:, None, None] == GREATER, order, -order).reshape(dims) > 0
    incoming = np.empty_like(choice)
    output = np.empty_like(choice)
    carry = initial[:, None, None, None]
    for bit in range(modes.shape[1]):
        incoming[:, bit] = carry
        carry = np.where(choice[:, bit], bits[:, bit], carry)
        output[:, bit] = carry
    return incoming, choice, output


def counts(data, expected, result):
    left, right, modes, _ = data
    incoming, choice, output = result
    active = (modes != UPDATE)[:, :, None, None, None]
    local = target(modes[:, :, None, None, None], left[:, :, None, None, None], right[:, :, None, None, None], incoming)
    branch_wrong = active & (choice != (left != right)[:, :, None, None, None])
    failed = output != expected[:, :, None, None, None]
    local_wrong = output != local
    np.testing.assert_array_equal(incoming[:, 1:], output[:, :-1])

    def count(values):
        return values.sum(axis=(0, 1))

    return dict(branch_errors=count(branch_wrong), delayed=count(active & ~choice),
                local_errors=count(local_wrong), local_and_wrong=count(local_wrong & failed),
                inherited=count(failed & ~local_wrong), errors=count(failed), wrong_words=failed.any(axis=1).sum(axis=0),
                final_errors=failed[:, -1].sum(axis=0), first_errors=failed[:, 0].sum(axis=0))


def records(task, mode, path, seed, data, scores, subset):
    modes = data[2]
    models = int(subset.sum())
    for arm, jitter in np.ndindex(len(ARMS), len(JITTER)):
        totals = {key: values[arm, jitter, subset].sum() for key, values in scores.items()}
        yield dict(seed=seed, task=task, mode=mode, path=path, arm=ARMS[arm], rms_us=JITTER[jitter],
                   stages=modes.size * models, branches=int((modes != UPDATE).sum()) * models,
                   words=len(modes) * models, **totals)


def trials(bank, samples, rate, clocks, gaps, seed):
    level = samples[0].lane.cutoff
    for task, data in workloads(seed):
        expected = reference(data)
        controls = ('dead_q', 'reverse_q', 'dead_d') if task in ('greater', 'lsb', 'equal') else ()
        for mode in (*FACTORS, *controls):
            field = Field(bank, rate, clocks, gaps, data[2].size, seed)
            scores = counts(data, expected, execute(field, data, seed, level, mode))
            for path in ('plate', 'filter'):
                subset = np.array([(item.edge == 'filter') == (path == 'filter') for item in samples])
                yield from records(task, mode, path, seed, data, scores, subset)
        if task != 'program':
            for path in ('sum', 'coupled_iq', 'split'):
                scores = counts(data, expected, electrical(field, data, seed, level, path))
                yield from records(task, 'center', path, seed, data, scores, np.array([True]))


def costs(bank, seed):
    for task, data in workloads(seed):
        first, second, modes, _ = data
        gap = int((modes != UPDATE).sum())
        direction = int((modes >= GREATER).sum())
        ties = int(((modes != UPDATE) & (first == second)).sum())
        early = int((modes <= KEEP).sum()) + int(((modes >= GREATER) & (first == second)).sum())
        yield dict(service(bank, 1), task=task, seed=seed, words=len(modes), stages=modes.size,
                   gap_i=gap, gap_q=direction, gap_thresholds=2 * gap + direction, branch_bits=gap, order_bits=direction,
                   early=early, late=ties, holds=ties, projections=gap + direction + early + ties,
                   pulse_selections=3 * modes.size, ticks=service(bank, 1)['counter_ticks'] * modes.size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'programs')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases = [row for seed in SEEDS for row in trials(bank, samples, rate, clocks, gaps, seed)]
    totals = list(summarize(cases, ('task', 'mode', 'path', 'arm', 'rms_us')))
    for row in totals:
        if row['errors'] != row['local_and_wrong'] + row['inherited']:
            raise ValueError('incomplete error decomposition')
    ledger = [row for seed in SEEDS for row in costs(bank, seed)]
    files = {'cases.csv': cases, 'summary.csv': totals, 'costs.csv': ledger}
    save(output, files, hashes, table_sources() + [Path(__file__)], seeds=SEEDS, rms_us=JITTER, arms=ARMS,
         ledger='correct branch counts; pay all 480 cycles and three launches in every stage')
    for row in totals:
        if row['arm'] == 'joint' and row['mode'] == 'center' and (row['path'] == 'plate' or row['task'] == 'greater'):
            print(row['path'], row['rms_us'], row['task'], 'branch/local/inherited/stages/final',
                  *[row[key] for key in ('branch_errors', 'local_errors', 'inherited', 'errors', 'final_errors')])


if __name__ == '__main__':
    main()