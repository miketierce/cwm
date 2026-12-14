"""R100. Read two signs at different times on a single packet trajectory."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_residual_programs import PACKETS, draws
from analysis.cassette_return import BASE, PAIRS, ROOT, SEEDS, WINDOWS, archives, experiment, responses, save, sources
from simulations.cassette_relational import phasor_noise
from simulations.cassette_residual import Packet, ResidualField


ARMS = ('intact', 'no_first', 'no_second', 'reverse_first', 'reverse_second')


def streams(bank, models, seed, bounded, jitter):
    drive, first_noise, first_axis, first_place, order = draws(bank, seed, bounded)
    random = np.random.default_rng([seed + 10000, 100])
    late_noise = phasor_noise(random, PACKETS, bank.quiet).real
    if bounded:
        late_noise = late_noise.clip(-3 * bank.quiet, 3 * bank.quiet)
    noise = np.stack((first_noise, late_noise), axis=1)
    late_axis = np.exp(1j * np.deg2rad(random.choice([-2., 0., 0., 2.], PACKETS)))
    axes = np.stack((first_axis, late_axis), axis=1)
    places = np.stack((first_place, random.integers(3, size=PACKETS)), axis=1)
    flattened = [Packet(item.current.reshape(6, 4, 2, 2), item.previous.reshape(6, 4, 2, 2), item.ratio) for item in models]
    field = ResidualField(flattened, len(ARMS) * 4)
    launch = np.tile(PAIRS, (len(ARMS), 1))
    launch[12:16, 0] ^= 1
    launch[16:, 1] ^= 1
    gains = np.repeat(np.array([[1, 1], [0, 1], [1, 0], [1, 1], [1, 1]]), 4, axis=0)
    observed = np.empty((PACKETS, 2, len(ARMS), 4, len(models)))
    for tick, code in enumerate(order):
        field.start(launch[:, 0, None], gains[:, 0, None] * drive[tick, 0, jitter])
        value = field.finish(launch[:, 1, None], gains[:, 1, None] * drive[tick, 1, jitter], places[tick] + [0, 3])
        read = (value * axes[tick, :, None, None]).real + noise[tick, :, None, None]
        observed[tick] = read.reshape(observed.shape[1:])
        field.memory[:] = field.memory[:, code:code + 1].copy()
    np.testing.assert_array_equal(observed[:, :, 1, :2], observed[:, :, 1, 2:])
    np.testing.assert_array_equal(observed[:, :, 2, ::2], observed[:, :, 2, 1::2])
    np.testing.assert_array_equal(observed[:, :, 3], np.take(observed[:, :, 0], [2, 3, 0, 1], axis=2))
    np.testing.assert_array_equal(observed[:, :, 4], np.take(observed[:, :, 0], [1, 0, 3, 2], axis=2))
    return observed, order


def scores(bank, samples, models, seed, bounded):
    for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
        observed, order = streams(bank, models, seed, bounded, jitter)
        for path in ('plate', 'filter'):
            subset = np.array([(item.edge == 'filter') == (path == 'filter') for item in samples])
            for index, arm in enumerate(ARMS):
                signals = observed[:, :, index][..., subset]
                wrong = (signals > 0) != PAIRS[:, ::-1].T[None, :, :, None]
                failed = wrong.any(axis=1)
                scheduled = failed[np.arange(len(order)), order]
                yield dict(seed=seed, path=path, regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                           arm=arm, packets=failed.size, newer=wrong[:, 0].sum(), older=wrong[:, 1].sum(),
                           wrong_pairs=failed.sum(), scheduled=scheduled.size, wrong_scheduled=scheduled.sum(),
                           same_wrong=failed[:, [0, 3]].sum(), different_wrong=failed[:, [1, 2]].sum())


def stream_sources():
    return sources() + [Path(__file__), ROOT / 'analysis/cassette_residual_programs.py', ROOT / 'analysis/cassette_gap_programs.py']


def run(bank, samples, methods, clocks, windows, spacing, seeds):
    cases = []
    for name, entry in archives().items():
        models = list(responses(bank, samples, methods, clocks, entry, windows, spacing))
        for seed, bounded in product(seeds, (False, True)):
            for row in scores(bank, samples, models, seed, bounded):
                if name == 'later' or row['path'] != 'filter':
                    cases.append(dict(archive=name, **row))
    return cases, list(summarize(cases, ('archive', 'path', 'regime', 'rms_us', 'arm')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'two_reads')
    output = parser.parse_args().output
    bank, samples, methods, hashes, _, clocks, _ = experiment()
    windows = [delay for delay, _ in WINDOWS.values()]
    cases, summary = run(bank, samples, methods, clocks, windows, 61, SEEDS)
    save(output, {'cases.csv': cases, 'summary.csv': summary}, hashes, stream_sources(),
         seeds=SEEDS, windows=windows, rms_us=JITTER, spacing=61)
    for row in summary:
        if row['arm'] == 'intact' or row['rms_us'] == .25 and row['path'] == 'plate' and row['archive'] == 'later':
            print(row['archive'], row['path'], row['rms_us'] or 'bounded', row['arm'], 'newer/older/bad packets/scheduled',
                  *[row[key] for key in ('newer', 'older', 'wrong_pairs', 'wrong_scheduled')])


if __name__ == '__main__':
    main()