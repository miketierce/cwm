"""R82-R83. Fixed state routing, no new commands between initialization and readout."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_exchange_bits import JITTER, exchange_sources, experiment, prepare, save, summarize
from analysis.cassette_toggle_study import BASE, ROOT, deadline
from simulations.cassette_phase_ring import CYCLE, MODES, PHASE, Ring, pack, permutations_table, step, successor, unpack


SEEDS = (20269014, 20269015, 20269016)
STEPS = 128
PROTOCOL = ROOT / 'docs/CASSETTE_PHASE_RING_PROTOCOL.md'


def sources():
    return exchange_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_phase_ring.py']


def rings(bank, samples, rate, clocks, gaps, length, seed, bounded):
    args = bank, rate, clocks, gaps, length, seed, samples[0].lane.cutoff
    plate = np.array([sample.edge != 'filter' for sample in samples])
    yield Ring(*args, bounded=bounded), {'plate': plate, 'filter': ~plate}
    yield Ring(*args, bounded=bounded, split=True), {'split': np.ones(1, bool)}


def walk(receiver, state, length, mode='ring', fault=None):
    states = np.empty((length + 1, *receiver.shape), int)
    branch = np.empty((length, 2, *receiver.shape), bool)
    states[0] = pack(state)
    for index in range(length):
        state, branch[index] = step(receiver, state, mode, fault if index == 0 else None)
        states[index + 1] = pack(state)
    return states, branch


def score(start, states, branch):
    count = len(branch)
    expected = CYCLE[(PHASE[start] + np.arange(count + 1)) % 8]
    off = states != expected[:, None, None]
    relative = (PHASE[states] - PHASE[expected][:, None, None]) % 8
    slips = relative[1:] != relative[:-1]
    np.testing.assert_array_equal(slips, states[1:] != successor(states[:-1]))
    blocks = off[1:].reshape(-1, 8, *off.shape[1:])
    return dict(prep_errors=off[0], branch_errors=(branch != (states[:-1, None] >= 4)).sum(axis=(0, 1)),
                delayed=(~branch).sum(axis=(0, 1)), slips=slips.sum(axis=0), off_phase=off[1:].sum(axis=0),
                failed_returns=(states[8::8] != states[:-1:8]).sum(axis=0),
                hidden=(blocks.any(axis=1) & ~blocks[:, -1]).sum(axis=0), bad_final=off[-1],
                perfect=~off.any(axis=0))


def trace(seed, start, states, branch, samples, receiver, bounded):
    mask = np.array([sample.edge != 'filter' for sample in samples])
    expected = CYCLE[(PHASE[start] + np.arange(len(states))) % 8]
    for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
        errors = (states[:, jitter] != expected[:, None]) & mask
        index = int(np.flatnonzero(mask)[0])
        if errors.any():
            index = int(np.argwhere(errors)[0, 1])
        sample = samples[index]
        first_tick = receiver.field.tick - 2 * len(branch)
        for position in range(1, len(states)):
            state = states[position, jitter, index]
            before = states[position - 1, jitter, index]
            tick = first_tick + 2 * (position - 1)
            phases = np.angle(receiver.field.drive[tick:tick + 2, :, jitter]).ravel()
            yield dict(seed=seed, start=start, regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                       edge=sample.edge, capture=sample.capture, tail=sample.tail, step=position, before=before,
                       state=state, expected=expected[position], slip=state != successor(before),
                       phase_error=(PHASE[state] - PHASE[expected[position]]) % 8,
                       mixed_first=branch[position - 1, 0, jitter, index], mixed_second=branch[position - 1, 1, jitter, index],
                       **{f'phase_{slot}': value for slot, value in enumerate(phases)})


def campaign(bank, samples, rate, clocks, gaps, seed, bounded):
    starts = np.random.default_rng(seed).permutation(8)
    length = len(starts) * (3 + 2 * STEPS)
    data, examples = [], []
    for receiver, paths in rings(bank, samples, rate, clocks, gaps, length, seed, bounded):
        for start in starts:
            prepared = prepare(receiver, unpack(start))
            origin = receiver.fork()
            for mode in MODES:
                lane = receiver if mode == 'ring' else origin.fork()
                states, branch = walk(lane, prepared, STEPS, mode)
                if mode == 'ring' and 'plate' in paths:
                    examples.extend(trace(seed, start, states, branch, samples, receiver, bounded))
                counts = score(start, states, branch)
                for path, subset in paths.items():
                    for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
                        totals = {key: values[jitter, subset].sum() for key, values in counts.items()}
                        runs = int(subset.sum())
                        data.append(dict(seed=seed, start=start, path=path, regime='bounded' if bounded else 'rms',
                                         rms_us=None if bounded else rms, mode=mode, runs=runs, steps=runs * STEPS,
                                         cycles=runs * (STEPS // 8), **totals))
    return data, examples


def ledger(bank, methods, rate):
    from analysis.cassette_winner import ledger as winner_ledger

    previous = deadline(bank, methods, rate)
    timing = winner_ledger(bank, methods, rate)
    cycles = previous['stage_cycles']
    first = timing['first_slot_us']
    return dict(transition_cycles=2 * cycles, transition_ms=2e3 * cycles / bank.frequency,
                revolution_ms=16e3 * cycles / bank.frequency, transitions_hz=bank.frequency / (2 * cycles),
                prepare_cycles=3 * cycles, first_slot_us=first, first_slot_ticks=timing['first_slot_ticks'],
                gap_us=previous['polarity_us'], carry_us=previous['c_us'], shared_ok=timing['shared_ok'],
                adequate=bool(first >= 200 and previous['adequate']), state_bits=3, temporary_bits=1,
                launches=6, gap_projections=4, extra_projections_if_k_zero=4, polarity_choices=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'ring')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, gaps = experiment()
    layouts = list(permutations_table())
    timing = ledger(bank, methods, rate)
    cases, examples = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        records, traces = campaign(bank, samples, rate, clocks, gaps, seed, bounded)
        cases.extend(records)
        examples.extend(traces)
    totals = list(summarize([{key: value for key, value in row.items() if key != 'start'} for row in cases],
                            ('path', 'regime', 'rms_us', 'mode')))
    files = {'layouts.csv': layouts, 'cases.csv': cases, 'summary.csv': totals, 'timing.csv': [timing], 'traces.csv': examples}
    save(output, files, hashes, sources(), seeds=SEEDS, steps=STEPS, cycle=CYCLE.tolist(), arm='joint')
    print(timing)
    for row in totals:
        if row['path'] == 'plate' or row['mode'] == 'ring':
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'perfect/runs/branch/slips/off/returns/hidden/end',
                  *[row[key] for key in ('perfect', 'runs', 'branch_errors', 'slips', 'off_phase', 'failed_returns', 'hidden', 'bad_final')])


if __name__ == '__main__':
    main()