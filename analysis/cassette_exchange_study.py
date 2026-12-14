"""Offline R9-R11 study: stored transfer, driven exchange and causal choices."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from analysis.cassette_relational_study import median, paired
from simulations.cassette_exchange import (
    AFTER, COUPLINGS, DELAYS_US, GAIN_PAIRS, MISMATCH, OPTIONS, PHASES, REPEATS,
    SEED, STEP, TIMES, decision_sweep, packet_sweep, powered_sweep,
)
from simulations.cassette_preflight import ROOT, native, select
from simulations.coupled_cassette import TERM_DIRECTORY, load_evidence


OUTPUT = ROOT / 'data/results/coupled_cassette/exchange_20261212'
PROTOCOL = ROOT / 'docs/CASSETTE_EXCHANGE_PROTOCOL.md'
GEOMETRY = ('window', 'coupling', 'mismatch', 'left_gain', 'right_gain')


def group_key(row, fields):
    return tuple(row[field] for field in fields)


def packet_pairs(rows):
    index = {group_key(row, (*GEOMETRY, 'floor', 'delay_us', 'policy', 'reverse')): row for row in rows}
    if len(index) != len(rows):
        raise ValueError('duplicate exchange scenario')
    pairs = []
    for row in rows:
        if row['reverse'] or row['policy'] not in ('staged', 'simultaneous'):
            continue
        geometry = group_key(row, GEOMETRY)
        settings = (*geometry, row['floor'], row['delay_us'])
        packet = [index[(*settings, row['policy'], reverse)] for reverse in (False, True)]
        opened = [index[(*geometry, 0., 0, 'open', reverse)] for reverse in (False, True)]
        simultaneous = [index[(*settings, 'simultaneous', reverse)] for reverse in (False, True)]
        floor = min(item['received'] for item in packet)
        same = min(item['gain'] for item in packet)
        peak = min(item['received'] - ref['received'] for item, ref in zip(packet, opened))
        stage = min(item['received'] - ref['received'] for item, ref in zip(packet, simultaneous))
        labels = {key: row[key] for key in (*GEOMETRY, 'floor', 'delay_us', 'policy')}
        pairs.append(dict(**labels, command_tau=row['command_tau'], elapsed_tau=row['elapsed_tau'],
                          worst_received=floor, worst_gain=same, worst_over_peak=peak, worst_over_simultaneous=stage,
                          delivered=floor >= .1, closure=floor >= .1 and same >= .05,
                          beats_peak=floor >= .1 and peak >= .05, staging=floor >= .1 and stage >= .05))
    return pairs


def packet_summary(pairs):
    result = {}
    for policy in ('simultaneous', 'staged'):
        arm = select(pairs, policy=policy)
        groups = {'all': arm}
        for field in ('delay_us', 'coupling', 'floor'):
            for value in sorted({row[field] for row in arm}):
                groups[f'{field}={value}'] = select(arm, **{field: value})
        for delay in DELAYS_US:
            groups[f'ideal/{delay}'] = select(arm, left_gain=1., right_gain=1., floor=0., delay_us=delay)
        for key, group in groups.items():
            result[f'{policy}/{key}'] = dict(cases=len(group), median_received=median(group, 'worst_received'),
                                            max_received=max(row['worst_received'] for row in group),
                                            **{field: sum(int(row[field]) for row in group)
                                               for field in ('delivered', 'closure', 'beats_peak', 'staging')})
    return result


def powered_summary(rows):
    arms = ('unchanged', 'door_only', 'cycle_only', *OPTIONS)
    groups = paired(rows, 'policy', arms, (*GEOMETRY, 'floor', 'phase'))
    baseline = groups[arms.index('drive_swap')]
    result = {}
    for name, arm in zip(arms, groups):
        gain = np.median([1 - row['early_mae'] / ref['early_mae'] for row, ref in zip(arm, baseline)])
        held = sum(int(row['held']) for row in arm)
        effort = median(arm, 'effort')
        ok = gain >= .2 and effort <= median(baseline, 'effort') + 1e-10 and held >= sum(int(row['held']) for row in baseline)
        result[name] = dict(cases=len(arm), prepared=sum(int(row['prepared']) for row in arm), held=held,
                            prepared_and_held=sum(int(row['prepared'] and row['held']) for row in arm),
                            median_error=median(arm, 'early_mae'), paired_reduction=gain, effort=effort,
                            median_forcing=median(arm, 'forcing'), credit=bool(ok),
                            net_into_right=sum(int(row['into_receiver'] > 1e-10) for row in arm),
                            net_out_of_right=sum(int(row['into_receiver'] < -1e-10) for row in arm))
    return result


def decision_summary(rows):
    controls = ('never', 'command', 'replay', 'self')
    error = {name: np.array([row[name + '_error'] for row in rows]) for name in (*controls, 'wire')}
    held = {name: sum(int(row[name + '_hold']) for row in rows) for name in error}
    best = np.minimum.reduce([error[name] for name in controls])
    relative = 1 - error['wire'] / np.maximum(best, 1e-12)
    return dict(cases=len(rows), prepared=sum(int(row['prepared']) for row in rows),
                median_error={name: np.median(values) for name, values in error.items()}, held=held,
                reduction={name: np.median(1 - error['wire'] / np.maximum(error[name], 1e-12)) for name in controls},
                choices=Counter(row['wire_choice'] for row in rows),
                paired_best_reduction=np.median(relative), count_10pct=int(np.sum(relative >= .1)),
                oracle_over_never=np.median(1 - np.array([row['oracle_error'] for row in rows]) / error['never']),
                credit=bool(np.median(relative) >= .1 and held['wire'] >= max(held.values())))


def save_rows(output, name, records):
    path = output / (name + ('.csv.gz' if name == 'decisions' else '.csv'))
    stream = gzip.open(path, 'wt', newline='') if path.suffix == '.gz' else path.open('w', newline='')
    with stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


def run(output):
    anchors = load_evidence(ROOT)['termination']['gates']
    if len(anchors) != 4:
        raise ValueError('expected four originally accepted termination anchors')
    inputs = [PROTOCOL, Path(__file__), Path(__file__).with_name('cassette_relational_study.py'),
              ROOT / TERM_DIRECTORY / 'term_result.json', ROOT / TERM_DIRECTORY / 'confirm_result.json']
    inputs.extend(ROOT / 'simulations' / (name + '.py') for name in
                  ('coupled_cassette', 'cassette_preflight', 'cassette_relational', 'cassette_exchange'))
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    metadata = dict(protocol=PROTOCOL.read_text(), hashes=hashes, python=platform.python_version(),
                    scipy=scipy.__version__, numpy=np.__version__, seed=SEED, anchors=anchors,
                    couplings=COUPLINGS, mismatch=MISMATCH, gains=GAIN_PAIRS, delay_us=DELAYS_US,
                    times=TIMES.tolist(), coast=AFTER, phases=PHASES, step=STEP, observer_repeats=REPEATS)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    print('R9: charging one end, then muting both drives.', flush=True)
    packets = packet_sweep(anchors)
    pairs = packet_pairs(packets)
    packet_stats = packet_summary(pairs)
    print('R10: reversing the driven levels.', flush=True)
    powered, traces = powered_sweep(anchors)
    power_stats = {'all': powered_summary(powered)}
    for floor in (0., .1):
        power_stats[f'floor={floor}'] = powered_summary(select(powered, floor=floor))
    for phase in PHASES:
        power_stats[f'phase={phase}'] = powered_summary(select(powered, phase=phase))
    print('R11: choosing a pulse from one sample and testing replay controls.', flush=True)
    decisions = list(decision_sweep(anchors))
    groups = defaultdict(list)
    for row in decisions:
        key = 'perturbed' if row['disturbed'] else 'stable'
        groups[key].append(row)
        groups[f"{key}/{row['delay_us']}"] .append(row)
        groups[f"{key}/{row['scenario']}"] .append(row)
    decision_stats = {key: decision_summary(group) for key, group in groups.items()}
    tables = dict(packets=packets, pairs=pairs, powered=powered, traces=traces, decisions=decisions)
    for name, records in tables.items():
        save_rows(output, name, records)
    counts = {name: len(rows) for name, rows in tables.items()}
    report = dict(counts=counts, packets=packet_stats, powered=power_stats, decisions=decision_stats)
    (output / 'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False, default=native) + '\n')
    print(json.dumps(dict(counts=counts, packets={key: item for key, item in packet_stats.items() if key.endswith('/all')},
                          powered=power_stats['all'], decisions=decision_stats['perturbed']), indent=2, default=native))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    run(parser.parse_args().output)