"""Run R0-R8 and preserve paired comparisons, case tables and input provenance."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from analysis.cassette_reference import replay_reference
from simulations.cassette_preflight import ROOT, native, select
from simulations.cassette_relational import (
    FILL, INTERVALS, NOISE, PAIRS, POLICIES, PROBES, SEED, SHIFTS, TARGETS, TICK,
    probe_sweep, regulation_sweep,
)
from simulations.coupled_cassette import input_manifest, load_evidence


OUTPUT = ROOT / 'data/results/coupled_cassette/relational_20261212'
PROTOCOL = ROOT / 'docs/CASSETTE_RELATIONAL_PROTOCOL.md'


def median(rows, field):
    return float(np.median([row[field] for row in rows]))


def paired(rows, field, arms, keys):
    """Align arms by actual trial keys and reject duplicates or missing matches."""
    groups = {}
    for row in rows:
        if row[field] not in arms:
            continue
        key = tuple(row[name] for name in keys)
        group = groups.setdefault(key, {})
        if row[field] in group:
            raise ValueError('duplicate arm')
        group[row[field]] = row
    if not groups or any(len(group) != len(arms) for group in groups.values()):
        raise ValueError('incomplete comparison')
    return [[group[arm] for group in groups.values()] for arm in arms]


def sensing(rows):
    fields = ('wire', 'receiver', 'self_reference', 'command_residual', 'first', 'paired', 'shuffled',
              'nominal_only', 'actions_only', 'broken', 'over_wire_pp', 'over_receiver_pp', 'over_first_pp')
    return dict(settings=len(rows), state_pass=sum(int(row['state_ok']) for row in rows),
                reference_pass=sum(int(row['reference_ok']) for row in rows),
                medians={key: median(rows, key) for key in fields})


def probe_summary(rows, anchors):
    probes = rows['probes']
    varied = select(probes, source_varies=True, repeated=True)
    primary = select(varied, shift='historical')
    comparisons = {name: sensing(select(varied, shift=name)) for name in SHIFTS}
    comparisons['stable_source'] = sensing(select(probes, source_varies=False, repeated=True, shift='historical'))
    for anchor in anchors:
        window = anchor['window']
        comparisons[window] = sensing(select(primary, window=window))
    for noise in NOISE:
        comparisons[f'noise_{noise}'] = sensing(select(primary, noise=noise))
    keys = ('window', 'coupling', 'mismatch', 'interval_tau', 'noise', 'seed')
    fixed, rotating, feedback, yoked = paired(rows['schedules'], 'policy',
                                              ('fixed', 'rotating', 'feedback', 'yoked'), keys)
    actions = {arm[0]['policy']: sensing(arm) for arm in (fixed, rotating, feedback, yoked)}
    actions['rotation_gain_pp'] = 100 * np.median([second['paired'] - first['paired']
                                                for first, second in zip(fixed, rotating)])
    actions['feedback_gain_pp'] = 100 * np.median([
        active['paired'] - max(first['paired'], second['paired'], replay['paired'])
        for first, second, active, replay in zip(fixed, rotating, feedback, yoked)])
    actions['decisions_above_75pct'] = sum(row['actions_only'] >= .75 for row in feedback)
    intervals = {}
    for interval in INTERVALS:
        subset = select(probes, source_varies=True, shift='historical', interval_tau=interval)
        repeated, once = paired(subset, 'repeated', (True, False), keys)
        intervals[interval] = dict(settings=len(once), repeated=median(repeated, 'paired'),
                                   once=median(once, 'paired'), first=median(repeated, 'first'),
                                   gain_pp=100 * np.median([left['paired'] - right['paired']
                                                            for left, right in zip(repeated, once)]))
    visibility = {}
    for policy in ('fixed', 'rotating'):
        group = select(rows['visibility'], policy=policy)
        visibility[policy] = dict(cases=len(group), resolved=sum(bool(row['resolvable']) for row in group),
                                  full_rank=sum(row['usable_rank'] == 3 for row in group),
                                  median_condition=median(group, 'condition'))
    return dict(sensing=comparisons, schedules=actions, intervals=intervals, visibility=visibility,
                oracle_max_error=max(row['oracle_error'] for row in probes),
                blind_median_error=median(primary, 'blind_model_error'),
                zero_perturbation=sensing(select(probes, shift='none')))


def control_summary(rows):
    metrics = {}
    for policy in POLICIES:
        subset = select(rows, policy=policy)
        settled = [row for row in subset if row['settled_tau'] is not None]
        metrics[policy] = dict(cases=len(subset), local=sum(int(row['local_ok']) for row in subset),
                               field=sum(int(row['field_ok']) for row in subset),
                               both=sum(int(row['local_ok'] and row['field_ok']) for row in subset),
                               local_mae=median(subset, 'local_mae'), field_mae=median(subset, 'field_mae'),
                               effort=median(subset, 'effort'), switches=median(subset, 'switches'),
                               settled=len(settled), median_settled_tau=median(settled, 'settled_tau') if settled else None)
    keys = ('window', 'coupling', 'mismatch', 'kind', 'disturbed', 'target', 'seed')
    drive, combined, direct = paired(rows, 'policy', ('drive_only', 'combined', 'direct_start'), keys)
    reduction = np.median([1 - both['local_mae'] / max(single['local_mae'], 1e-12)
                           for single, both in zip(drive, combined)])
    costs = metrics['combined']['effort'] <= metrics['drive_only']['effort']
    differences = [full['settled_tau'] - empty['settled_tau'] for full, empty in zip(drive, direct)
                   if full['settled_tau'] is not None and empty['settled_tau'] is not None]
    metrics['comparison'] = dict(fill_pass=sum(bool(row['fill_ok']) for row in drive),
                                 median_low_fraction=median(drive, 'low_fraction'),
                                 paired_error_reduction=reduction, door_credit=bool(reduction >= .2 and costs),
                                 both_settled=len(differences),
                                 fill_minus_direct_tau=np.median(differences) if differences else None,
                                 fill_cost_tau=FILL * TICK)
    return metrics


def run(output):
    manifest = input_manifest(ROOT)
    for path in (Path(__file__), Path(__file__).with_name('cassette_reference.py'), PROTOCOL,
                 ROOT / 'simulations/cassette_relational.py', ROOT / 'simulations/cassette_preflight.py'):
        manifest[str(path.relative_to(ROOT))] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    metadata = dict(inputs=manifest, protocol=PROTOCOL.read_text(), seed=SEED, train_pairs=PAIRS,
                    test_pairs=PAIRS, probes=PROBES, python=platform.python_version(),
                    numpy=np.__version__, scipy=scipy.__version__)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2) + '\n')
    anchors = load_evidence(ROOT)['termination']['gates']
    history, captures = replay_reference(ROOT, {entry['window'] for entry in anchors})
    print('Paired replay complete. Running R1-R7.', flush=True)
    rows = probe_sweep(anchors)
    rows['archive'] = captures
    summary = dict(archive=history, anchors=anchors, **probe_summary(rows, anchors))
    print('Running R8: fill, backoff and control.', flush=True)
    regulation, traces = regulation_sweep(anchors)
    rows.update(regulation=regulation, traces=traces)
    controls = {}
    for kind in ('historical', 'one_linewidth'):
        subset = select(regulation, kind=kind)
        controls[kind] = control_summary(subset)
        for target in TARGETS:
            controls[f'{kind}/{target}'] = control_summary(select(subset, target=target))
        for disturbed in (False, True):
            controls[f'{kind}/disturbed={disturbed}'] = control_summary(select(subset, disturbed=disturbed))
    summary.update(control=controls, counts={key: len(table) for key, table in rows.items()})
    for name, records in rows.items():
        with (output / f'{name}.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, default=native, allow_nan=False) + '\n')
    print(json.dumps(dict(counts=summary['counts'], primary=summary['sensing']['historical'],
                          zero=summary['zero_perturbation'], intervals=summary['intervals'],
                          visibility=summary['visibility'], door=controls['historical'],
                          stronger=controls['one_linewidth']['comparison']), indent=2, default=native))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    run(parser.parse_args().output)