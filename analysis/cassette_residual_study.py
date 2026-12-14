"""R93. Can the first released pulse be the missing operand of the next instruction?"""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_aperture import METHOD, SHIFTS, TERM_DIRECTORY, archived, run_entries
from analysis.cassette_gap_study import LIMIT, gates, labels
from analysis.cassette_last_pair import BASE, ROOT, experiment, pair_sources, save
from simulations.cassette_residual import Packet, SAME, bounds, witnesses


SEEDS = (20269514, 20269515, 20269516)
PERIOD = 480


def packets(bank, samples, methods, rate, clocks, wait=None):
    frame, width = bank.timing['frame'], bank.timing['probe']
    if wait is None:
        wait = bank.timing['wait']
    if wait < 4 or 2 * width + wait >= PERIOD:
        raise ValueError('unsupported pulse separation')
    spacing = width + wait
    ages = np.array([[[spacing + width, width], [spacing, 0]]])
    offsets = np.array(SHIFTS) / rate
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    records = archived(entry, bank, ages, offsets)
    nominal = next(sample.lane.decay for sample in samples if sample.tail == 1.)
    elapsed = np.array([spacing, 0]) / frame
    for sample, clock in zip(samples, clocks):
        if sample.edge == 'filter':
            last = clock.current[:, 0, :, 2]
            response = nominal ** ((spacing + offsets * bank.frequency) / frame)
            first = response[:, None, None] * clock.current[1, 0, :, 2]
            current = np.stack((first, last), axis=2)
        else:
            shift = sample.lane.axis * (-1j) ** np.arange(4)
            phasor = methods['plate'][METHOD].phasor[:, 2] * shift[:, None]
            raw = records[sample.edge, sample.capture][:, 0]
            current = raw[:, None, :, None] * phasor[None, :, None]
        np.testing.assert_allclose(current[:, :, 1], clock.current[:, 0, :, 2], rtol=0, atol=1e-8)
        np.testing.assert_allclose(clock.ratio, sample.lane.decay ** (PERIOD / frame), rtol=0, atol=1e-10)
        previous = clock.fitted[:, 0, :, 2, None, :] * (sample.lane.decay ** elapsed)[:, None]
        if not np.isfinite(current).all():
            raise ValueError('missing earlier launch projection')
        yield Packet(current, previous, clock.ratio)


def setup():
    bank, samples, methods, hashes, rate, clocks, _ = experiment()
    return bank, samples, methods, hashes, rate, list(packets(bank, samples, methods, rate, clocks))


def screen(bank, samples, methods, models, factor=1., axis=1.):
    switches = gates(bank, methods)
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    records, examples = [], []
    for sample, model in zip(samples, models):
        path = 'filter' if sample.edge == 'filter' else 'plate'
        level = sample.lane.cutoff
        group = dict(path=path, **labels(sample))
        args = model, angle, bank.quiet, level, level * factor, axis
        values = bounds(*args)
        previous, current = np.unravel_index(values.argmin(), values.shape)
        realized = []
        for record, drives in witnesses(*args):
            if record['realized_mv'] < values[record['previous'], record['current']] - 1e-8:
                raise ValueError('a physical replay exceeded the conservative bound')
            realized.append(record['realized_mv'])
            for index, drive in enumerate(drives):
                examples.append(dict(**group, **record, lag=len(drives) - 1 - index,
                                     **{f'gain_{slot}': abs(value) for slot, value in enumerate(drive)},
                                     **{f'phase_{slot}': np.angle(value) for slot, value in enumerate(drive)}))
        gate = switches[path]
        records.append(dict(**group, threshold_mv=level * factor, same_mv=values[:, SAME].min(),
                            different_mv=values[:, ~SAME].min(), from_rest_mv=values[-1].min(),
                            minimum_mv=values.min(), previous=previous, current=current, replay_mv=min(realized),
                            shared_ok=gate['shared_ok'], spare_ticks=gate['spare_ticks'],
                            passed=bool(gate['shared_ok'] and values.min() > 0)))
    return records, examples


def packet_sources():
    return pair_sources() + [Path(__file__), ROOT / 'simulations/cassette_residual.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'packet')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, models = setup()
    records, examples = screen(bank, samples, methods, models)
    clock = methods['plate'][METHOD]
    width, wait = bank.timing['probe'], bank.timing['wait']
    gap_ticks = wait * clock.period - 2 * int(np.ceil(.25 * 126))
    if gap_ticks <= 0 or PERIOD - 2 * width - wait < wait:
        raise ValueError('inadequate low interval')
    save(output, {'cases.csv': records, 'witnesses.csv': examples}, hashes, packet_sources(),
         width=int(width), wait=int(wait), gap_ticks=int(gap_ticks), period=PERIOD, sample_rate_hz=rate,
         launch_limit_us=LIMIT, threshold_factor=1., read_after_cycles=int(2 * width + wait))
    for path in ('plate', 'filter'):
        group = [row for row in records if row['path'] == path]
        print(path, 'pass', sum(row['passed'] for row in group), '/', len(group),
              'same/different/rest/replay mV', *[round(min(row[key] for row in group), 5)
                                                for key in ('same_mv', 'different_mv', 'from_rest_mv', 'replay_mv')],
              'wrong', sum(row['replay_mv'] < 0 for row in group))


if __name__ == '__main__':
    main()