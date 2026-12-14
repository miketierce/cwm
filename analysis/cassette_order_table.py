"""R72. Score all four read instructions on identical three-pulse histories."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_gap_order import BASE, FACTORS, READ, SEEDS, assemble, load, save, sources
from analysis.cassette_gap_programs import ARMS, JITTER, Field, inputs, program_sources, summarize
from simulations.cassette_gap_order import MIXED, OPERATIONS, TRIPLES, decode, target


MODES = (*FACTORS, 'dead_q', 'reverse_q', 'dead_d')


def skew(seed, length):
    random = np.random.default_rng([seed + 10000, 72])
    impaired = np.array([arm not in ('nominal', 'aperture') for arm in ARMS])
    angles = random.choice([-1., 1.], (length, 1)) * impaired
    return np.exp(1j * np.deg2rad(angles))[:, :, None, None]


def projections(readings, noise, rotation):
    gap, early, delayed = readings
    quadrature = ((gap - noise) * rotation).imag + noise.imag
    return gap.real, quadrature, early, delayed


def decoder(mode, level, values):
    in_phase, quadrature, early, delayed = values
    if mode == 'dead_q':
        quadrature = np.zeros_like(quadrature)
    elif mode == 'reverse_q':
        quadrature = -quadrature
    elif mode == 'dead_d':
        delayed = np.zeros_like(delayed)
    elif mode not in FACTORS:
        raise ValueError('unknown receiver mode')
    return decode(in_phase, quadrature, early, delayed, level * FACTORS.get(mode, FACTORS['center']))


def table(bank, rate, samples, clocks, gaps, seed):
    triples = inputs(seed)[0]
    codes = triples @ [4, 2, 1]
    np.testing.assert_array_equal(np.bincount(codes), np.full(8, len(codes) // 8))
    field = Field(bank, rate, clocks, gaps, len(triples), seed)
    rotation = skew(seed, len(triples))
    values = np.stack([projections(field.launch(*bits), field.noise[tick, 0], rotation[tick])
                       for tick, bits in enumerate(triples)], axis=1)
    expected = target(np.arange(4)[:, None], *triples.T)
    for mode in MODES:
        mixed, results = decoder(mode, samples[0].lane.cutoff, values)
        mistakes = results != expected[:, :, None, None, None]
        branch = mixed != MIXED[codes, None, None, None]
        for path in ('plate', 'filter'):
            subset = np.array([(item.edge == 'filter') == (path == 'filter') for item in samples])
            for arm, jitter in np.ndindex(len(ARMS), len(JITTER)):
                group = mistakes[:, :, arm, jitter][..., subset]
                misses = branch[:, arm, jitter][..., subset]
                yield dict(seed=seed, mode=mode, path=path, arm=ARMS[arm], rms_us=JITTER[jitter],
                           triples=misses.size, branch_errors=misses.sum(), decisions=group.size, errors=group.sum(),
                           **{name: group[index].sum() for index, name in enumerate(OPERATIONS)},
                           **{f'errors_{code:03b}': group[:, codes == code].sum() for code in range(len(TRIPLES))})


def table_sources():
    return sources() + program_sources() + [Path(__file__)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'table')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases = [row for seed in SEEDS for row in table(bank, rate, samples, clocks, gaps, seed)]
    totals = list(summarize(cases, ('mode', 'path', 'arm', 'rms_us')))
    save(output, {'cases.csv': cases, 'summary.csv': totals}, hashes, table_sources(), seeds=SEEDS,
         arms=ARMS, rms_us=JITTER, modes=MODES, quadrature_skew_deg=1.)
    for row in totals:
        if row['arm'] == 'joint' and (row['path'] == 'plate' or row['mode'] == 'center'):
            print(row['path'], row['mode'], row['rms_us'], 'branch', row['branch_errors'], '/', row['triples'],
                  'by operation', *[row[key] for key in OPERATIONS], 'all', row['errors'], '/', row['decisions'])


if __name__ == '__main__':
    main()