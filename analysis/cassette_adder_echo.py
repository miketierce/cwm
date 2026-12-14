"""R35 post-hoc echo falsifier. Preserve R34 calibration and clock on new word streams.

Use every eligible later rise. Replace the first old tap independently per
operand only if BOTH step endpoints are supported. Continue the same fitted
pole from that tap. Keep the old prediction as a paired control. No zero fill,
retiming or calibration on the later edges. This is still not a burst test.
"""

import argparse
from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_adder_study import PROTOCOL, configurations
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_tail_archive import archive, fit, four_cycles
from analysis.cassette_tail_balance import program
from simulations.cassette_adder import add, margin, score, workload
from simulations.coupled_cassette import TERM_DIRECTORY, run_entries


SEEDS = (20264714, 20264715, 20264716)


def differences(received, drive, times, frequency, edge, frame, probe, wait):
    stable = times >= edge + .00035
    reference = fit(drive[stable], times[stable], frequency)
    if abs(reference) < 1:
        raise ValueError('missing clock')
    phase = np.exp(-1j * np.angle(reference))

    def step(cycles):
        return phase * four_cycles(received, times, frequency, edge + cycles / frequency)

    current = np.array([step(frame) - step(wait + probe), step(probe)])
    previous = {}
    if edge + (frame + probe) / frequency <= times[-1]:
        previous[1] = step(frame + probe) - step(frame)
    if edge + 2 * frame / frequency <= times[-1]:
        previous[0] = step(2 * frame) - step(frame + wait + probe)
    return current, previous


def recorded(anchor, timing, later):
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda item: item['run_id'])
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        keep = (meta['target'] == anchor) & (meta['kind'] == 'up') & (meta['status'] == 'ok')
        keep &= (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
        if np.count_nonzero(keep) != len(later['up']):
            raise ValueError('turn-on selection changed')

        def channel(key):
            values = raw['ring_' + key][keep]
            return values.astype(float) * (256 if values.dtype == np.int8 else 1) * float(raw['mv_per_count_' + key])

        received, drive = channel('A'), channel('B')
        times = np.arange(received.shape[1]) / entry['settings']['sample_rate_hz']
        edges, frequencies = meta['edge_s'][keep], meta['f_act'][keep]
    previous = []
    for index, edge in enumerate(edges):
        now, prior = differences(received[index], drive[index], times, frequencies[index], edge, **timing)
        np.testing.assert_allclose(now, later['up'][index, :2], atol=1e-9)
        previous.append(prior)
    return previous


def replace_old(lane, prior, weights):
    taps = lane.taps.copy()
    for column, value in prior.items():
        taps[1:, column] = weights[column] * value * lane.decay ** np.arange(len(taps) - 1)
    return replace(lane, taps=taps)


def sweep(base):
    timing, templates, hashes, early, late = archive(base)
    cases, taps, bounds = [], [], []
    for window, clock in timing.items():
        source = late[window]
        frequency, quiet = templates[window]['frequency'], source['quiet']
        previous = recorded(window, clock, source)
        weights, _, _ = program(early[window]['down'].mean(axis=0), 'both')
        lanes, labels = [], []
        for label, original in configurations(templates[window], early[window], source, clock):
            if label['edge'] != 'up' or label['arm'] != 'live':
                continue
            index = label['capture']
            prior = previous[index]
            if not prior:
                raise ValueError('no complete prior operand available')
            revised = replace_old(original, prior, weights)
            if not label['rotate']:
                for column, value in prior.items():
                    predicted = original.taps[1, column] / weights[column]
                    taps.append(dict(window=window, capture=index, tail=label['tail'], column=column,
                                     measured_re=value.real, measured_im=value.imag,
                                     predicted_re=predicted.real, predicted_im=predicted.imag))
            for name, lane in [('fit', original), ('edge', revised)]:
                data = dict(window=window, capture=index, tail=label['tail'], rotate=label['rotate'], source=name,
                            supported=len(prior))
                bounds.append(dict(**data, **margin(lane, frequency, quiet)))
                labels.append(data)
                lanes.append(lane)
        for seed in SEEDS:
            stream = workload(frequency, quiet, seed)
            cases.extend(dict(**label, seed=seed, **result)
                         for label, result in zip(labels, score(stream, add(stream, lanes))))
    return {'cases.csv': cases, 'taps.csv': taps, 'margins.csv': bounds}, hashes


def summarize(tables):
    for window in dict.fromkeys(row['window'] for row in tables['cases.csv']):
        for rotate, source in product((False, True), ('fit', 'edge')):
            def subset(table):
                return [row for row in tables[table] if (row['window'], row['rotate'], row['source']) ==
                        (window, rotate, source)]

            cases, bounds = subset('cases.csv'), subset('margins.csv')
            yield dict(window=window, rotate=rotate, source=source, both=sum(row['supported'] == 2 for row in cases),
                       cases=len(cases), passed=sum(row['passed'] for row in cases),
                       errors=sum(row['errors'] for row in cases), max_errors=max(row['errors'] for row in cases),
                       worst_exact=min(row['exact'] for row in cases), worst_triple=min(row['least'] for row in cases),
                       min_slack_mv=min(row['slack_mv'] for row in bounds))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    tables, hashes = sweep(base)
    tables['summary.csv'] = list(summarize(tables))
    sources = [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_adder_study.py', ROOT / 'simulations/cassette_adder.py',
               ROOT / 'analysis/cassette_tail_archive.py', ROOT / 'analysis/cassette_tail_balance.py']
    save_run(base / 'echo', tables, sources, seeds=SEEDS, protocol=__doc__, captures=hashes,
             timing_sha256=file_hash(base / 'tail/timing.csv'))
    print('window, rotate, source, fully supported cases, passes/total, word errors, minimum slack mV')
    for row in tables['summary.csv']:
        print(row['window'], row['rotate'], row['source'], row['both'], row['passed'], '/', row['cases'],
              row['errors'], round(row['min_slack_mv'], 2))


if __name__ == '__main__':
    main()