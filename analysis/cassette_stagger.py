"""R101. Read the newer bit, then the older bit after five quiet cycles between drives."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_commutation import check
from analysis.cassette_return import (
    BASE, LIMIT, METHOD, OFFSET, PAIRS, ROOT, WINDOWS, archives, clearance, experiment, labels, replay, responses, save,
)
from analysis.cassette_return_programs import JITTER, PACKETS, draws, scores, stream_sources, streams, summarize
from simulations.cassette_relational import phasor_noise


PROTOCOL = ROOT / 'docs/CASSETTE_STAGGER_PROTOCOL.md'
SPACING = 44
SEEDS = (20269814, 20269815, 20269816)


def bounds(bank, samples, methods, models, name):
    wait = SPACING - bank.timing['probe']
    switches = {path: check(table[METHOD], wait, True, 32, LIMIT) for path, table in methods.items()}
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    for sample, model in zip(samples, models):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        if name == 'earlier' and path == 'filter':
            continue
        gate = switches[path]
        guard = 3 * bank.quiet + OFFSET * sample.lane.cutoff
        for index, (target, (delay, port)) in enumerate(WINDOWS.items()):
            values = clearance(model, angle, guard, port)[:, index]
            example = replay(model, index, port, angle, guard)
            if example['replay_mv'] < values.min() - 1e-8:
                raise ValueError('replay exceeded the two-sign budget')
            yield dict(archive=name, path=path, **labels(sample), read=target, delay=delay,
                       minimum_mv=values.min(), rest_mv=values[..., -1, :].min(),
                       shared_ok=gate['shared_ok'], spare_ticks=gate['spare_ticks'], gap_ticks=gate['min_gap_ticks'],
                       passed=bool(gate['shared_ok'] and values.min() > 0), **example)


def late_only(bank, models, seed, jitter):
    """Direct convolution with only the second window. No earlier sample or stored label."""
    drive, _, _, _, order = draws(bank, seed, False)
    random = np.random.default_rng([seed + 10000, 100])
    noise = phasor_noise(random, PACKETS, bank.quiet).real
    axes = np.exp(1j * np.deg2rad(random.choice([-2., 0., 0., 2.], PACKETS)))
    places = random.integers(3, size=PACKETS)
    current = np.stack([item.current[1, :, 0] for item in models], axis=-1)
    older = np.stack([item.previous[1, :, 0] for item in models], axis=-1)
    ratios = np.array([item.ratio for item in models])
    signals = np.empty((PACKETS, len(models)))
    for tick, code in enumerate(order):
        place = places[tick]
        bits = PAIRS[code]
        raw = drive[tick, :, jitter] @ current[place, np.arange(2), bits]
        indices = np.arange(max(0, tick - 64), tick)
        if len(indices):
            previous = older[place, np.arange(2), PAIRS[order[indices]]]
            terms = (previous * drive[indices, :, jitter, None]).sum(axis=1)
            raw += (terms * ratios ** (tick - indices - 1)[:, None]).sum(axis=0)
        signals[tick] = (raw * axes[tick]).real + noise[tick]
    return signals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'stagger')
    output = parser.parse_args().output
    bank, samples, methods, hashes, _, clocks, _ = experiment()
    delays = [delay for delay, _ in WINDOWS.values()]
    hard, cases = [], []
    verified = 0
    for name, entry in archives().items():
        models = list(responses(bank, samples, methods, clocks, entry, delays, SPACING))
        hard.extend(bounds(bank, samples, methods, models, name))
        for seed, bounded in product(SEEDS, (True, False)):
            for row in scores(bank, samples, models, seed, bounded):
                if name == 'later' or row['path'] == 'plate':
                    cases.append(dict(archive=name, **row))
            if not bounded:
                for jitter in range(len(JITTER)):
                    observed, order = streams(bank, models, seed, bounded, jitter)
                    direct = late_only(bank, models, seed, jitter)
                    np.testing.assert_allclose(observed[np.arange(PACKETS), 1, 0, order], direct, rtol=0, atol=1e-8)
                    verified += direct.size
    totals = list(summarize(cases, ('archive', 'path', 'regime', 'rms_us', 'arm')))
    files = {'bounds.csv': hard, 'cases.csv': cases, 'summary.csv': totals}
    save(output, files, hashes, stream_sources() + [Path(__file__), PROTOCOL], seeds=SEEDS, spacing=SPACING,
         projections=delays, late_only=verified, rms_us=JITTER)
    print('late-only voltages matched', verified)
    for name, path in (('earlier', 'plate'), ('later', 'plate'), ('later', 'filter')):
        for window in WINDOWS:
            group = [row for row in hard if (row['archive'], row['path'], row['read']) == (name, path, window)]
            print(name, path, window, sum(row['passed'] for row in group), '/', len(group),
                  'min mV', min(row['minimum_mv'] for row in group))
    for row in totals:
        if row['arm'] == 'intact' or row['rms_us'] == .25 and row['path'] == 'plate' and row['archive'] == 'later':
            print(row['archive'], row['path'], row['rms_us'] or 'bounded', row['arm'], 'new/old/bad packets/scheduled',
                  *[row[key] for key in ('newer', 'older', 'wrong_pairs', 'wrong_scheduled')])


if __name__ == '__main__':
    main()