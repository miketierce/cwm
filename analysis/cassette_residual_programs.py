"""R94. Change the first released pulse without changing the present pulse or any read settings."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_residual_study import BASE, LIMIT, ROOT, SEEDS, packet_sources, save, setup
from simulations.cassette_relational import phasor_noise
from simulations.cassette_residual import PAIRS, SAME, ResidualField, decide


ARMS = ('intact', 'reverse_first', 'no_first', 'no_second', 'neither')
PACKETS = 512


def draws(bank, seed, bounded):
    random = np.random.default_rng(seed + 10000)
    gains = random.uniform(.9, 1.1, size=(PACKETS, 2, 1))
    jitter = random.standard_normal(gains.shape) * np.array(JITTER)
    noise = phasor_noise(random, PACKETS, bank.quiet).real
    if bounded:
        jitter = jitter.clip(-LIMIT, LIMIT)
        noise = noise.clip(-3 * bank.quiet, 3 * bank.quiet)
    drive = gains * np.exp(2j * np.pi * bank.frequency * 1e-6 * jitter)
    axis = np.exp(1j * np.deg2rad(random.choice([-2., 0., 0., 2.], size=PACKETS)))
    place = random.integers(3, size=PACKETS)
    order = np.stack([np.random.default_rng([seed, index]).permutation(4) for index in range(PACKETS // 4)]).ravel()
    return drive, noise, axis, place, order


def execute(models, draws_set, jitter):
    """Each row sees all four counterfactuals, then advances with just the scheduled pair."""
    drive, noise, axis, place, order = draws_set
    field = ResidualField(models, len(PAIRS) * len(ARMS))
    first = np.tile(PAIRS[:, 0], len(ARMS))
    first[4:8] ^= 1
    second = np.tile(PAIRS[:, 1], len(ARMS))
    send_first = np.repeat([1, 1, 0, 1, 0], 4)
    send_second = np.repeat([1, 1, 1, 0, 0], 4)
    signals = np.empty((len(order), len(ARMS), len(PAIRS), len(models)))
    for tick, code in enumerate(order):
        field.start(first[:, None], send_first[:, None] * drive[tick, 0, jitter])
        value = field.finish(second[:, None], send_second[:, None] * drive[tick, 1, jitter], place[tick])
        signals[tick] = ((axis[tick] * value).real + noise[tick]).reshape(signals.shape[1:])
        field.memory[:] = field.memory[:, code:code + 1].copy()
    np.testing.assert_array_equal(signals[:, 1], signals[:, 0, [2, 3, 0, 1]])
    np.testing.assert_array_equal(signals[:, 2, :2], signals[:, 2, 2:])
    np.testing.assert_array_equal(signals[:, 3, ::2], signals[:, 3, 1::2])
    return signals


def trials(bank, samples, models, seed, bounded):
    draws_set = draws(bank, seed, bounded)
    order = draws_set[-1]
    level = samples[0].lane.cutoff
    for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
        signals = execute(models, draws_set, jitter)
        for path in ('plate', 'filter'):
            subset = np.array([(sample.edge == 'filter') == (path == 'filter') for sample in samples])
            for factor, arm in product((.95, 1., 1.05), range(len(ARMS))):
                values = signals[:, arm][:, :, subset]
                results = decide(values, level * factor)
                wrong = results != SAME[None, :, None]
                first_effect = results[:, :2] != results[:, 2:]
                both_right = ~(wrong[:, :2] | wrong[:, 2:])
                yield dict(seed=seed, path=path, regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                           factor=factor, arm=ARMS[arm], decisions=wrong.size, errors=wrong.sum(),
                           same_errors=wrong[:, SAME].sum(), different_errors=wrong[:, ~SAME].sum(),
                           scheduled=PACKETS * subset.sum(), scheduled_errors=wrong[np.arange(PACKETS), order].sum(),
                           comparisons=first_effect.size, flipped=first_effect.sum(), both_right=both_right.sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'streams')
    output = parser.parse_args().output
    bank, samples, _, hashes, _, models = setup()
    cases = [row for seed, bounded in product(SEEDS, (True, False)) for row in trials(bank, samples, models, seed, bounded)]
    summary = list(summarize(cases, ('path', 'regime', 'rms_us', 'factor', 'arm')))
    files = {'cases.csv': cases, 'summary.csv': summary}
    save(output, files, hashes, packet_sources() + [Path(__file__), ROOT / 'analysis/cassette_gap_programs.py'],
         seeds=SEEDS, packets=PACKETS, matched_pairs=4, rms_us=JITTER, arms=ARMS)
    for row in summary:
        if row['factor'] == 1. and (row['path'] == 'plate' or row['arm'] == 'intact'):
            print(row['path'], row['rms_us'] or 'bounded', row['arm'], 'scheduled/all/both-right',
                  row['scheduled_errors'], '/', row['scheduled'], row['errors'], '/', row['decisions'],
                  row['both_right'], '/', row['comparisons'])


if __name__ == '__main__':
    main()