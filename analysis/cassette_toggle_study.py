"""R77. Close the loop from one selected read to the next polarity and carry launch."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_gap_order import BASE as PRIOR, compare_electrical, screen
from analysis.cassette_gap_study import METHOD, READ, ROOT, assemble, gates, load, save
from analysis.cassette_reversal import reversal_sources
from analysis.cassette_winner import BITS, service
from analysis.cassette_execution_report import rows
from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_gap_order import GREATER, LESS, TRIPLES, target
from simulations.cassette_toggle import WIRINGS, digital_check, events


BASE = ROOT / 'data/results/coupled_cassette/toggle_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_TOGGLE_PROTOCOL.md'
SEEDS = (20268714, 20268715, 20268716)
FAULT_SEED = 20268814


def sources():
    return reversal_sources() + [PROTOCOL, Path(__file__), ROOT / 'analysis/cassette_winner.py',
                                 ROOT / 'simulations/cassette_toggle.py', PRIOR / 'order/cases.csv',
                                 PRIOR / 'order/pairs.csv', PRIOR / 'order/electrical.csv']


def experiment():
    bank, samples, methods, hashes, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    return bank, samples, methods, hashes, rate, clocks, gaps


def deadline(bank, methods, rate):
    clock = service(bank, 1)
    ticks = methods['plate'][METHOD].period
    frame = bank.timing['frame']
    gate = gates(bank, methods)['plate']
    start_c = frame - bank.timing['probe']
    start_g = start_c - bank.timing['wait'] + READ - 4
    sample = int(np.ceil(TICKS_PER_US * 1e6 / rate))
    make = gate['outer_ticks'] + gate['dead_ticks'] // 2 - int(np.ceil(gate['gate_us'] * TICKS_PER_US))
    polarity = (frame + start_g) * ticks - 2 * sample
    carry = (frame + start_c) * ticks + make - sample
    return dict(stage_cycles=clock['cycles'], stage_ticks=clock['counter_ticks'], byte_ms=clock['program_ms'],
                sample_ticks=sample, earliest_make_ticks=make, polarity_ticks=polarity, c_ticks=carry,
                polarity_us=polarity / TICKS_PER_US, c_us=carry / TICKS_PER_US, spare_ticks=gate['spare_ticks'],
                shared_ok=gate['shared_ok'], independent_ok=gate['independent_ok'],
                adequate=bool(gate['shared_ok'] and min(polarity, carry) >= 200 * TICKS_PER_US),
                launches=BITS * 3, gap_projections=BITS * 2, gap_thresholds=BITS * 3, flag_writes=BITS,
                state_bits=1, selector_inputs=1, extra_projections_per_tie=2)


def successors(pairs):
    for row in pairs:
        if row['operation'] not in ('greater', 'less'):
            continue
        first, second, carry = TRIPLES[row['current']]
        opposite = bool(carry) != (row['operation'] == 'greater')
        mode = GREATER if row['operation'] == 'greater' else LESS
        expected = int(carry) ^ int(events(first, second, opposite))
        if expected != int(target(mode, first, second, carry)):
            raise ValueError('unexpected toggle truth')
        yield dict(wiring=WIRINGS[int(opposite)], **row, output=expected, toggled=expected != carry)


def compare(bank, samples, methods, rate, clocks, gaps):
    cases, pairs = screen(bank, samples, methods, rate, clocks, gaps)
    controls = list(compare_electrical(bank, samples[0].lane.cutoff))
    for name, table, keys in (('cases', cases, ('path', 'edge', 'capture', 'tail')),
                              ('pairs', pairs, ('path', 'operation', 'previous', 'current')),
                              ('electrical', controls, ('path',))):
        previous = rows(PRIOR / f'order/{name}.csv')
        if len(table) != len(previous):
            raise ValueError('incomplete R71 control')
        for new, old in zip(table, previous):
            if any(str(new[key]) != old[key] for key in keys):
                raise ValueError('different R71 record')
            for field in new:
                if field.endswith('_mv'):
                    np.testing.assert_allclose(new[field], float(old[field]), atol=1e-8, rtol=0)
    results = list(successors(pairs))
    for path in ('plate', 'filter'):
        for wiring in WIRINGS:
            members = [item for item in results if item['wiring'] == wiring and item['path'] == path]
            if len({(item['previous'], item['current']) for item in members}) != 9 * 8:
                raise ValueError('missing transition')
    return cases, results, controls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'bounds')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, gaps = experiment()
    cases, pairs, controls = compare(bank, samples, methods, rate, clocks, gaps)
    timing = deadline(bank, methods, rate)
    verified = digital_check()
    files = {'cases.csv': cases, 'pairs.csv': pairs, 'electrical.csv': controls, 'timing.csv': [timing]}
    save(output, files, hashes, sources(), digital_words=verified, digital_prefixes=verified * BITS,
         wire_modes=WIRINGS, prior='R71', setup_allowance_us=200)
    print(verified, 'digital words', timing)
    for path in ('plate', 'filter'):
        selected = [row for row in cases if row['path'] == path]
        print(path, 'both signs', sum(row['passed'] and timing['adequate'] for row in selected), '/', len(selected),
              'minimum mV', min(row['minimum_mv'] for row in selected))
    print('split electrical', next(row['comparison_mv'] for row in controls if row['path'] == 'split'))


if __name__ == '__main__':
    main()