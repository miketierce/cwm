"""R65. Paired feedback with moving apertures on one continuous field per trial."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_difference_programs import cost, original
from analysis.cassette_receiver_study import BASE, DELAY, HOLD, PHASE, ROOT, hold_ms, labels, load, save, sources
from analysis.cassette_timed_programs import JITTER, TimedField, inputs, reference, summarize


SEEDS = (20268114, 20268115, 20268116)
ARMS = ('nominal', 'aperture', 'center', 'joint', 'low', 'high', 'low_full', 'high_full')
WEIGHT = np.array([1., 1., 1., 1., .95, 1.05, .95, 1.05]) / 3


def receivers(length, frequency, rate, seed):
    """Shared per-stage displacements, axis signs and stored-error signs; fixed device gains."""
    random = np.random.default_rng([seed + 10000, 65])
    moving = np.array([arm not in ('nominal', 'center') for arm in ARMS])
    impaired = np.array([arm not in ('nominal', 'aperture') for arm in ARMS])
    leaks = impaired & np.array([not arm.endswith('_full') for arm in ARMS])
    positions = random.integers(-1, 2, size=(length, 2, 1)) * moving
    common, slip, error = random.choice([-1., 1.], size=(3, length, 1)) * impaired
    early = common * PHASE['common_deg']
    rotations = np.exp(1j * np.deg2rad(np.stack((early, early + slip * PHASE['slip_deg']), axis=1)))
    duration = hold_ms(frequency, rate, positions[:, 0], positions[:, 1])
    retain = np.exp(-duration * leaks / HOLD['tau_ms'])
    return positions + 1, rotations, retain, error * HOLD['error_mv']


def execute(bank, clocks, fixed, rate, seed, workload):
    """Read six possible ages of the same drives. Only the selected pair reaches the comparator."""
    first, second, enable, initial = workload
    control = TimedField(bank, fixed, 1, enable.size, seed)
    positions, rotations, retain, errors = receivers(enable.size, bank.frequency, rate, seed)
    terms = np.stack([np.stack((clock.current, clock.fitted))[:, :, :, 0] for clock in clocks], axis=-1)
    shape = len(ARMS), len(JITTER), len(clocks)
    state = np.zeros((3, 2, *shape), complex)
    decisions = np.empty((enable.size, 2, *shape), bool)
    for word, preset in enumerate(initial):
        carry = np.full(shape, preset, bool)
        for bit in range(enable.shape[1]):
            tick = control.tick
            left, right = first[word, bit], second[word, bit]
            launched = np.zeros((2, *state.shape), complex)
            for slot, value in enumerate((left, right, carry)):
                choices = terms[:, :, :, slot, :, None, None, :]
                launched += np.where(value, choices[:, :, :, 1], choices[:, :, :, 0]) * control.drive[tick, slot, :, None]
            current, echo = launched
            field = state + current
            state = state * control.ratio + echo
            selected = field[positions[tick], np.arange(2)[:, None], np.arange(len(ARMS))]
            read = (selected * rotations[tick, :, :, None, None]).real + control.noise[tick, :, None, None, None]
            nominal = control.launch((left, right, carry[0, :, None]))
            np.testing.assert_allclose(read[:, 0], nominal[:, :, 0], rtol=0, atol=1e-8)
            early, late = read
            stored = retain[tick, :, None, None] * early + errors[tick, :, None, None]
            decisions[tick, 0] = early > 0
            decisions[tick, 1] = late - WEIGHT[:, None, None] * stored > 0
            carry = decisions[tick, 0 if enable[word, bit] else 1]
    return decisions


def digital(workload):
    """Independent enable-and-carry control: the last enabled agreeing pair wins."""
    first, second, enable, initial = workload
    writes = enable & (first == second)
    source = np.maximum.accumulate(writes * np.arange(1, enable.shape[1] + 1), axis=1)
    output = np.take_along_axis(np.column_stack((initial, first)), source, axis=1)
    np.testing.assert_array_equal(output, reference(*workload))
    return output


def trials(bank, samples, clocks, fixed, rate, seed):
    triples, *workload = inputs(seed)
    table = (triples[:, :1], triples[:, 1:2], np.ones((len(triples), 1), bool), triples[:, 2])
    readings = execute(bank, clocks, fixed, rate, seed, table)
    target = np.stack((triples.sum(axis=1) >= 2, triples[:, 2]), axis=1)
    failed = readings != target[:, :, None, None, None]
    program = execute(bank, clocks, fixed, rate, seed, workload)
    enable = workload[2]
    stages = program[np.arange(enable.size), (~enable).ravel().astype(int)].reshape((*enable.shape, *program.shape[2:]))
    wrong = stages != digital(workload)[:, :, None, None, None]
    for arm, jitter, index in np.ndindex(wrong.shape[2:]):
        sample = samples[index]
        path = 'filter' if sample.edge == 'filter' else 'plate'
        identity = dict(window=bank.window, path=path, **labels(sample), idle=1, seed=seed, rms_us=JITTER[jitter],
                        arm=ARMS[arm])
        missed = failed[:, :, arm, jitter, index]
        observed = readings[:, :, arm, jitter, index]
        yield dict(**identity, task='table', words=len(triples), decisions=target.size, errors=missed.sum(),
                   wrong_words=missed.any(axis=1).sum(), early_errors=missed[:, 0].sum(), late_errors=missed[:, 1].sum(),
                   changes=(observed[:, 0] != observed[:, 1]).sum(), final_errors=None)
        missed = wrong[:, :, arm, jitter, index]
        yield dict(**identity, task='program', words=len(enable), decisions=enable.size, errors=missed.sum(),
                   wrong_words=missed.any(axis=1).sum(), early_errors=missed[enable].sum(), late_errors=missed[~enable].sum(),
                   changes=None, final_errors=missed[:, -1].sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'programs')
    output = parser.parse_args().output
    bank, samples, _, hashes, rate, clocks = load()
    _, _, _, original_hashes, groups = original()
    fixed = [clock for clock, _ in groups[1, DELAY]]
    if hashes != original_hashes or len(fixed) != len(clocks):
        raise ValueError('different control bank')
    cases, costs = [], []
    for seed in SEEDS:
        cases.extend(trials(bank, samples, clocks, fixed, rate, seed))
        ledger = cost(bank, 1, seed)
        costs.append(dict(ledger, min_hold_us=ledger['hold_us'] - 2e6 / rate,
                          max_hold_us=ledger['hold_us'] + 2e6 / rate, min_service_us=ledger['late_to_slot_us'] - 1e6 / rate))
    summary = list(summarize(cases))
    files = {'cases.csv': cases, 'summary.csv': summary, 'costs.csv': costs}
    save(output, files, hashes, sources() + [Path(__file__), ROOT / 'analysis/cassette_difference_programs.py'],
         seeds=SEEDS, jitter_us=JITTER, arms=ARMS, weights=WEIGHT.tolist(), hold=HOLD, phase=PHASE)
    for row in summary:
        if row['path'] == 'plate' or row['arm'] == 'joint':
            print(row['path'], row['rms_us'], row['arm'], row['task'], row['errors'], '/', row['decisions'],
                  'UPDATE/KEEP', row['early_errors'], row['late_errors'], 'final', row['final_errors'])


if __name__ == '__main__':
    main()