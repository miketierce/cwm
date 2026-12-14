"""R62. Run the weighted receiver without passing the requested answer into a decision."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_difference import BASE, BITS, SEEDS, SHORT, WEIGHTS, difference_sources, labels, original, save, service
from analysis.cassette_timed_programs import JITTER, TimedField, inputs, reference, summarize


ARMS = tuple(WEIGHTS) + ('early_lost', 'dead', 'early', 'late', 'carry_off')
SCALES = np.array([WEIGHTS.get(arm, WEIGHTS['mean']) for arm in ARMS])[:, None]


def project(early, late):
    update = early.copy()
    update[:, ARMS.index('early_lost')] = 0.
    return update, late - SCALES * update


def table(bank, clocks, triples, seed):
    field = TimedField(bank, clocks, 1, len(triples), seed)
    readings = np.stack([field.launch(bits)[:, :, 0] for bits in triples])
    early, late = readings[:, 0], readings[:, 1]
    expected = np.stack((triples.sum(axis=1) >= 2, triples[:, 2].astype(bool)), axis=1)
    for mode, scale in WEIGHTS.items():
        decisions = np.stack((early > 0, late - scale * early > 0), axis=1)
        failed = decisions != expected[:, :, None, None]
        yield mode, failed.sum(axis=0), failed.any(axis=1).sum(axis=0), (decisions[:, 0] != decisions[:, 1]).sum(axis=0)


def cascade(bank, clocks, workload, seed):
    first, second, enabled, initial = workload
    field = TimedField(bank, clocks, len(ARMS), enabled.size, seed)
    stages = np.empty((*enabled.shape, *field.shape), bool)
    for word, preset in enumerate(initial):
        carry = np.full(field.shape, preset, bool)
        for bit in range(BITS):
            if bit:
                carry[:, ARMS.index('carry_off')] = False
            early, late = field.launch((first[word, bit], second[word, bit], carry))
            update, keep = project(early, late)
            active = enabled[word, bit]
            carry = (update if active else keep) > 0
            carry[:, ARMS.index('early')] = update[:, ARMS.index('early')] > 0
            carry[:, ARMS.index('late')] = keep[:, ARMS.index('late')] > 0
            noise_e, noise_l = field.noise[field.tick - 1]
            carry[:, ARMS.index('dead')] = (noise_e if active else noise_l - WEIGHTS['mean'] * noise_e) > 0
            stages[word, bit] = carry
    return stages


def trials(bank, samples, clocks, seed, idle):
    triples, *workload = inputs(seed)

    def identity(index, jitter):
        sample = samples[index]
        path = 'filter' if sample.edge == 'filter' else 'plate'
        return dict(window=bank.window, path=path, **labels(sample), idle=idle, seed=seed, rms_us=JITTER[jitter])

    for mode, errors, invalid, changed in table(bank, clocks, triples, seed):
        for point in np.ndindex(invalid.shape):
            jitter, index = point
            yield dict(**identity(index, jitter), task='table', arm=mode, words=len(triples), decisions=2 * len(triples),
                       errors=errors[:, jitter, index].sum(), wrong_words=invalid[point],
                       early_errors=errors[0][point], late_errors=errors[1][point], changes=changed[point], final_errors=None)
    stages = cascade(bank, clocks, workload, seed)
    target = reference(*workload)
    wrong = stages != target[:, :, None, None, None]
    counts = wrong.sum(axis=(0, 1))
    invalid = wrong.any(axis=1).sum(axis=0)
    last = wrong[:, -1].sum(axis=0)
    for point in np.ndindex(counts.shape):
        jitter, arm, index = point
        yield dict(**identity(index, jitter), task='program', arm=ARMS[arm], words=len(target), decisions=target.size,
                   errors=counts[point], wrong_words=invalid[point], early_errors=None, late_errors=None,
                   changes=None, final_errors=last[point])


def cost(bank, idle, seed):
    base = service(bank, idle)
    enabled = inputs(seed)[3]
    keep = (~enabled).sum()
    return dict(base, seed=seed, words=len(enabled), stages=enabled.size, updates=int(enabled.sum()), holds=int(keep),
                projections=enabled.size + int(keep), subtractions=int(keep), comparisons=enabled.size,
                carry_latches=enabled.size, pulse_selections=3 * enabled.size,
                hold_us=BITS * SHORT * 1e6 / bank.frequency, receiver_values=1, digital_carry_bits=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'feedback')
    output = parser.parse_args().output
    bank, samples, _, hashes, groups = original()
    cases, ledger = [], []
    for (idle, _), pairs in groups.items():
        clocks = [clock for clock, _ in pairs]
        for seed in SEEDS:
            cases.extend(trials(bank, samples, clocks, seed, idle))
            ledger.append(cost(bank, idle, seed))
    summary = list(summarize(cases))
    save(output, {'cases.csv': cases, 'summary.csv': summary, 'costs.csv': ledger}, hashes,
         difference_sources() + [Path(__file__)], seeds=SEEDS, jitter_us=JITTER, arms=ARMS)
    for row in summary:
        if row['idle'] and (row['rms_us'] == .25 or row['arm'] == 'mean') and (row['path'] == 'plate' or row['arm'] == 'mean'):
            print(row['path'], row['rms_us'], row['task'], row['arm'], 'pass', row['passed'], '/', row['cases'],
                  'stage errors', row['errors'], '/', row['decisions'], 'final', row['final_errors'])


if __name__ == '__main__':
    main()