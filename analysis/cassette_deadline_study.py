"""R12-R14 reproducible fixed-tick sweeps. No acquisition, file overwrite or fit on test RX."""

import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from simulations.cassette_deadline import (
    CORNERS, DEADLINES, FLOORS, GAP_US, GRID_US, GUARD_US, MIN_GAIN, MIN_LEVEL,
    NOISE, OFFSET_US, SEED, STRENGTHS, SYMBOLS, WAIT_US, WARMUP, calibrate_reader,
    choose_plans, packet_train, propagators, qualify, score_deadline, score_stream, slot,
)
from simulations.cassette_exchange import GAIN_PAIRS, MISMATCH
from simulations.cassette_preflight import ROOT, native
from simulations.coupled_cassette import TERM_DIRECTORY, load_evidence


OUTPUT = ROOT / 'data/results/coupled_cassette/deadline_20261213'
PROTOCOL = ROOT / 'docs/CASSETTE_DEADLINE_PROTOCOL.md'
REGIMES = tuple(product((False, True), (0., OFFSET_US)))


def evaluate(anchor, coupling, mismatch, floor, seed):
    """Batch all four deadlines. The only fit uses the nominal, unshifted model."""
    frequency = anchor['frequency_hz']
    design = dict(window=anchor['window'], coupling=coupling, mismatch=mismatch, floor=floor, seed=seed)
    base = propagators(anchor, coupling, mismatch, floor)
    schedules = [(deadline, name, plan) for deadline in DEADLINES
                 for name, plan in choose_plans(base, deadline).items()]
    nominal = np.stack([slot(base, plan, deadline, CORNERS[:1]) for deadline, _, plan in schedules])
    fit = calibrate_reader(nominal, packet_train(seed), frequency)
    timing, tested = [], []
    for gains in GAIN_PAIRS:
        maps = propagators(anchor, coupling, mismatch, floor, gains)
        for deadline in DEADLINES:
            plans = {name: rule for tick, name, rule in schedules if tick == deadline}
            operators = {name: slot(maps, rule, deadline) for name, rule in plans.items()}
            scores = score_deadline(operators)
            for name, plan in plans.items():
                timing.append(dict(**design, deadline_us=deadline, policy=name, start_us=plan.start,
                                   width_us=plan.width, read_us=plan.tap or deadline,
                                   left_gain=gains[0], right_gain=gains[1], **scores[name]))
                tested.append(operators[name])
    copies = len(GAIN_PAIRS) * len(REGIMES)
    calibration = [(np.tile(threshold, (copies, 1)), np.tile(polarity, (copies, 1)))
                   for threshold, polarity in fit]
    edges, offset = np.repeat(np.asarray(REGIMES), len(timing), axis=0).T
    metrics = score_stream(np.tile(np.stack(tested), (len(REGIMES), 1, 1, 1, 1, 1)),
                           packet_train(seed + 1), frequency, np.tile(nominal, (copies, 1, 1, 1, 1, 1)),
                           calibration, edges.astype(int), offset)
    packets = []
    for index, labels in enumerate(timing * len(REGIMES)):
        records = {key: values[index] for key, values in metrics.items()}
        packets.append(dict(**{key: labels[key] for key in (*design, 'deadline_us', 'policy', 'left_gain', 'right_gain')},
                            edges=bool(edges[index]), offset_us=offset[index], delivered=labels['delivered'],
                            threshold_lr=calibration[0][0][index, 0], high_lr=calibration[0][1][index, 0],
                            threshold_rl=calibration[1][0][index, 0], high_rl=calibration[1][1][index, 0],
                            clock_ba=.5, **records))
    keys = ('deadline_us', 'left_gain', 'right_gain', 'edges', 'offset_us')
    lookup = {tuple(row[key] for key in keys): row for row in packets if row['policy'] == 'retained'}
    for row in packets:
        row.update(qualify(row, lookup[tuple(row[key] for key in keys)]))
    return timing, packets


def group(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in keys)].append(row)
    return groups


def summarize_timing(rows):
    fields = ('no_jitter', 'delivered', 'no_jitter_timed', 'selective', 'over_open', 'over_retention')
    totals = {field: sum(int(row[field]) for row in rows) for field in fields}
    designs = group(rows, ('window', 'coupling', 'mismatch', 'floor', 'deadline_us'))
    if any(len(arms) != len(GAIN_PAIRS) for arms in designs.values()):
        raise ValueError('incomplete link-gain pairing')
    all_gains = {field: sum(all(row[field] for row in arms) for arms in designs.values()) for field in fields}
    return dict(cases=len(rows), counts=totals, designs=len(designs), every_gain=all_gains,
                best_worst_level=max(row['tick_worst'] for row in rows))


def summarize_stream(rows):
    flags = ('sign_ok', 'relation_ok', 'beats_stored', 'beats_both')
    counts = {name: sum(int(row[name]) for row in rows) for name in flags}
    joint = {name: sum(int(row[name] and row['delivered']) for row in rows) for name in flags}
    medians = {name: np.median([min(row['lr_' + name], row['rl_' + name]) for row in rows])
               for name in ('single', 'sign', 'intensity', 'two', 'stored', 'incoherent')}
    return dict(cases=len(rows), counts=counts, also_delivered=joint, weaker_direction_medians=medians)


def summary(timing, packets):
    stats = {'timing': {}, 'streams': {}}
    for (policy,), cases in group(timing, ('policy',)).items():
        stats['timing'][policy] = summarize_timing(cases)
        for (deadline,), subset in group(cases, ('deadline_us',)).items():
            stats['timing'][f'{policy}/{deadline}'] = summarize_timing(subset)
    for (policy, edges, offset), cases in group(packets, ('policy', 'edges', 'offset_us')).items():
        stats['streams'][f'{policy}/{int(edges)}/{offset}'] = summarize_stream(cases)
    return stats


def write_table(path, rows):
    with gzip.open(path, 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def run(output):
    anchors = load_evidence(ROOT)['termination']['gates']
    if len(anchors) != 4:
        raise ValueError('expected four historically accepted anchors')
    paths = [PROTOCOL, Path(__file__), ROOT / TERM_DIRECTORY / 'term_result.json',
             ROOT / TERM_DIRECTORY / 'confirm_result.json']
    paths.extend(ROOT / 'simulations' / (module + '.py') for module in
                 ('cassette_deadline', 'cassette_exchange', 'cassette_relational', 'cassette_preflight', 'coupled_cassette'))
    metadata = dict(protocol=PROTOCOL.read_text(), anchors=anchors, python=platform.python_version(),
                    numpy=np.__version__, scipy=scipy.__version__, seed=SEED, warmup=WARMUP, symbols=SYMBOLS,
                    receiver_noise_rms=NOISE, offset_rms_us=OFFSET_US, deadlines_us=DEADLINES, grid_us=GRID_US,
                    guard_us=GUARD_US, wait_us=WAIT_US, gap_us=GAP_US, edges_us=CORNERS, gains=GAIN_PAIRS,
                    min_level=MIN_LEVEL, min_gain=MIN_GAIN, couplings=STRENGTHS, floors=FLOORS, mismatch=MISMATCH,
                    hashes={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths})
    output.mkdir(parents=True, exist_ok=False)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    timing, packets = [], []
    for index, config in enumerate(product(anchors, STRENGTHS, MISMATCH, FLOORS)):
        if index % 36 == 0:
            print('Evaluating scheduled packets:', config[0]['window'], flush=True)
        clock, stream = evaluate(*config, SEED + 2 * index)
        timing.extend(clock)
        packets.extend(stream)
    results = summary(timing, packets)
    write_table(output / 'timing.csv.gz', timing)
    write_table(output / 'packets.csv.gz', packets)
    (output / 'summary.json').write_text(json.dumps(results, default=native, indent=2, allow_nan=False) + '\n')
    print('Timing and stream rows:', len(timing), len(packets))
    for name, stats in results['timing'].items():
        if '/' not in name:
            print(name, stats['counts'], 'all gains:', stats['every_gain'])
    for name, stats in results['streams'].items():
        if name.endswith('/0/0.0') or name.endswith('/1/0.5'):
            print(name, stats['counts'], 'and delivered:', stats['also_delivered'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    run(parser.parse_args().output)