"""R213-R224. Which windows need recomputing after a change?"""

import argparse
import json
import platform
from math import comb
from pathlib import Path

import numpy as np

from analysis.cassette_draft import CONTEXT, CORPUS, ROOT
from analysis.cassette_exception import FROZEN, HOLDOUT, OUTPUT as TEXT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_service import SEED as EDIT_SEED
from analysis.cassette_expiry_study import sources as prior_sources, verify
from analysis.cassette_history_study import write_table
from analysis.cassette_invalidation import PRIOR, flanks
from analysis.cassette_invalidation_anchor import STEPS, audit, reverse_audit
from analysis.cassette_invalidation_cost import comparison, floors, guard_costs, ledger
from analysis.cassette_invalidation_history import DOCUMENTS, PARENT, git, revisions
from analysis.cassette_invalidation_host import benchmark, prepare, summary
from analysis.cassette_invalidation_reader import (
    FRAMES, SEED, challenge, compile_plans, envelope, local_challenge, perturb, replay,
)
from analysis.cassette_invalidation_wave import POSITIONS, domain, incompatible
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_run_gate import frozen_predictor


OUTPUT = PRIOR.parent / 'invalidation_20261215'
TIMING = PRIOR.parent / 'invalidation_host_20261215'
PROTOCOLS = ('', '_SPLICE', '_ANCHOR', '_WAVE', '_READER', '_GUARD', '_CHALLENGE', '_ENVELOPE', '_REVERSE', '_HOST')


def sources():
    prior_sources()
    verify(PRIOR)
    return [PRIOR / 'inventory.json', PRIOR / 'complete.csv', PRIOR / 'flanks.csv', CORPUS, HOLDOUT,
            TEXT / 'service/greedy_pairs.npy', FROZEN / 'target/weights.npz', FROZEN / 'target/answers.npz',
            Path(__file__), ROOT / 'tests/test_cassette_invalidation.py',
            *(ROOT / f'analysis/cassette_{name}.py' for name in (
                'invalidation', 'invalidation_splice', 'invalidation_history', 'invalidation_anchor',
                'invalidation_wave', 'invalidation_reader', 'invalidation_cost', 'invalidation_host',
                'expiry_study', 'expiry', 'expiry_complete', 'expiry_service', 'draft', 'draft_target', 'run_gate',
                'exception_holdout', 'chord', 'chord_cost', 'native', 'spatial', 'history_study', 'mixer_challenge')),
            *(ROOT / f'simulations/cassette_{name}.py' for name in (
                'first_veto', 'chord', 'level', 'spatial', 'delay_compare', 'fixed_rom', 'joint_rom')),
            *(ROOT / f'docs/CASSETTE_INVALIDATION{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def totals(records, fields):
    return {key: sum(int(row[key]) for row in records) for key in fields}


def documents(versions, updates):
    for document in (*DOCUMENTS, 'all'):
        group = [row for row in updates if document == 'all' or row['document'] == document]
        first = [row for row in versions if not row['version'] and (document == 'all' or row['document'] == document)]
        fields = [key for key in group[0] if key not in ('document', 'version')]
        yield dict(document=document, updates=len(group), initial=sum(row['windows'] for row in first),
                   initial_distinct=sum(row['distinct'] for row in first), **totals(group, fields),
                   splice_calls=sum(row['splice'] > 0 for row in group),
                   exact_calls=sum(row['previous_shared'] > 0 for row in group),
                   history_calls=sum(row['history'] > 0 for row in group))


def indices(records):
    for step in (0, *STEPS):
        group = [row for row in records if row['step'] == step]
        fields = ('text', 'labels', 'index', 'queries', 'hits', 'paid', 'probes')
        yield dict(step=step, length=group[0]['length'], peak=max(row['index'] for row in group),
                   **totals(group, fields), candidates=sum(row['candidates'] for row in group) if step else None,
                   comparisons=sum(row['comparisons'] for row in group) if step else None)


def reconcile(files):
    all_docs = files['documents'][-1]
    if all_docs['errors'] or all_docs['updates'] != len(files['versions']) - len(DOCUMENTS):
        raise ValueError('wrong or incomplete revision service')
    if all_docs['joins'] != len(files['splices']) or any(row['errors'] for row in files['flanks']):
        raise ValueError('inconsistent change records')
    if any(row['paid'] != all_docs['previous_shared'] for row in files['indices']):
        raise ValueError('inconsistent anchor service')
    for row in files['domain']:
        size, width = row['size'], row['width']
        if row['sets'] != comb(len(POSITIONS), size) or row['clean'] != CONTEXT * comb(CONTEXT - 1, size):
            raise ValueError('inconsistent clean-window count')
        if row['sets'] - row['all_dirty'] != (size + 1) * comb(CONTEXT - 1, size):
            raise ValueError('inconsistent saturation count')
        if width and row['extra'] != row['clean'] - CONTEXT * comb(CONTEXT - width, size):
            raise ValueError('incorrect cost of grouping windows')
    for row in files['costs']:
        total = sum(row[key] for key in ('base_nj', 'sensor_nj', 'route_nj', 'idle_nj', 'local_nj'))
        if abs(row['mask_nj'] - total) > 1e-9 or row['cases'] != FRAMES:
            raise ValueError('inconsistent mask bill')
    for row in files['envelope_replay']:
        if row['missing'] or row['extra'] > row['bound']:
            raise ValueError('outside conservative interval')


def study():
    predict = frozen_predictor()
    files = dict(flanks=list(flanks(predict)))
    versions, updates, changes = revisions(predict)
    files.update(versions=versions, revisions=updates, splices=changes, documents=list(documents(versions, updates)))
    print('verified local saved revisions', len(updates), flush=True)
    anchors = list(audit(updates))
    files.update(anchors=anchors, indices=list(indices(anchors)), reverse=list(reverse_audit(updates)))
    print('verified previous-key lookups', len(anchors), flush=True)
    plans, channels = compile_plans()
    trials = list(replay(plans, channels))
    bills = list(ledger(plans, trials))
    files.update(domain=list(domain()), witnesses=list(incompatible()), plans=plans, channels=channels,
                 replay=trials, singletons=list(perturb(plans, channels)), costs=bills,
                 matched=list(comparison(bills)), floors=list(floors()))
    common, mixed = challenge(plans, channels)
    bounds, guarded = envelope(plans, channels)
    files.update(common=common, mixed=mixed, local=list(local_challenge(plans, channels, common)),
                 envelope=bounds, envelope_replay=guarded, guard_prices=list(guard_costs(plans, mixed, guarded)))
    reconcile(files)
    return files


def measure(folder):
    predict = frozen_predictor()
    cases = prepare(rows(folder / 'versions.csv'), predict)
    trials = list(benchmark(cases, rows(folder / 'revisions.csv'), rows(folder / 'reverse.csv'), predict))
    return dict(trials=trials, summary=list(summary(trials)))


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5), layout='constrained')
    (geometry, updates), (energy, stress) = axes
    teal, blue, red, amber, ink = '#00766b', '#255f91', '#ae3825', '#aa6300', '#1e323d'
    for index, position in enumerate((0, 15, 30, 32, 47, 62)):
        left = max(0, position - CONTEXT + 1)
        right = min(CONTEXT, position + 1)
        geometry.barh(index, CONTEXT, color='#d3e7e3', height=.78)
        geometry.barh(index, right - left, left=left, color=blue, height=.78)
    geometry.set(yticks=range(6), yticklabels=['0', '15', '30', '32', '47', '62'], ylim=(5.6, -.6),
                 xlim=(0, 32), xticks=[0, 4, 8, 12, 16, 20, 24, 28, 32], ylabel='Changed flank position',
                 title='Only windows touching the change need repair',
                 xlabel='Window starts, 0 to 31   |   blue: recompute, pale: copy')

    record = files['documents'][-1]
    fields = ('splice', 'splice_distinct', 'splice_shared', 'previous_shared', 'history')
    values = [record[key] for key in fields]
    bars = updates.barh(range(len(fields)), values, color=[blue, blue, blue, teal, teal])
    updates.bar_label(bars, labels=[f'{value:,}' for value in values], padding=4, fontsize=10)
    updates.set(yticks=range(len(fields)), yticklabels=['Aligned runs', 'Group duplicates', 'Also share copies',
                'Exact previous', 'All earlier versions'], xlim=(0, max(values) * 1.18), ylim=(4.6, -.6),
                title=f'{record["updates"]} saved revisions, {record["windows"]:,} total windows',
                xlabel='Frozen model evaluations for full refreshes, after initial install')

    lookup = {(row['design'], row['policy']): row for row in files['costs']
              if row['adc_pj'] == row['drive_uw'] == 1. and row['exact'] and row['policy'] != 'safe'}
    values = [lookup[key]['mask_nj'] for key in (('glass', 'sites'), ('glass', 'windows'), ('wired', 'windows'))]
    values += [files['floors'][0]['floor_nj'], lookup['direct', 'fft']['mask_nj']]
    bars = energy.barh(range(5), values, color=[blue, blue, teal, '#778188', teal])
    energy.bar_label(bars, fmt='%.2f', padding=4, fontsize=10)
    energy.set(yticks=range(5), yticklabels=['62 plate sites', '32 plate windows', '32 electrical sums',
               'Binary lower bound', 'Shared samples'], xlim=(0, 102), ylim=(4.6, -.6),
               title='Separate hypothetical waveform input', xlabel='Modeled nJ per exact 32-bit mask at 1 pJ/sample')

    for shift, design, color, label in ((-.18, 'glass', blue, '32 windows'), (.18, 'capped', amber, '62 sites')):
        mixed = [row for row in files['mixed'] if row['design'] == design and row['offset'] < 0 and row['stage'] == 'balanced']
        local = [row for row in files['local'] if row['design'] == design and row['offset'] < 0]
        design_cases = [row for row in files['envelope_replay'] if row['design'] == design and row['offset'] < 0]
        subsets = [[row for row in mixed if row['mode'] == mode] for mode in ('original', 'guarded')]
        subsets.extend(([row for row in local if row['mass'] == 0], [row for row in local if row['mass']], design_cases))
        values = [max(row['unsafe'] for row in subset) for subset in subsets]
        bars = stress.barh(np.arange(5) + shift, values, height=.33, color=color, label=label)
        stress.bar_label(bars, padding=3, fontsize=9, color=ink)
    stress.set(yticks=range(5), yticklabels=['Original / 4', 'Revised / 4', 'Revised / 20 local',
               'Revised / 2 combined', 'Refit / all 26'], ylim=(4.7, -1.5),
               title='A missed change can cause a stale answer', xlim=(0, 570),
               xlabel='Worst unsafe masks per geometry, 3,968 probes at low offset')
    stress.legend(ncol=2, frameon=False, loc='upper left', fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x', alpha=.18)
    fig.suptitle('What needs recomputing?   |   Exact document reuse above, modeled change sensing below', fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--host-from', type=Path, help='time refreshes against a verified deterministic archive')
    args = parser.parse_args(argv)
    host = args.host_from is not None
    folder = args.output or (TIMING if host else OUTPUT)
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy
    import torch

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    parent = git('rev-parse', PARENT + '^{commit}').decode().strip()
    if host:
        previous = verify(args.host_from)
        if previous['inputs'] != inputs or previous['parent'] != parent or previous['measured_host']:
            raise ValueError('mismatched revision inputs')
        files = measure(args.host_from)
    else:
        files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    if not host:
        plot(folder / 'invalidation.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, parent=parent,
                    seeds=dict(edit=EDIT_SEED, waves=SEED, geometry=SEED + 1, independent=SEED + 2, envelope=SEED + 3),
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, torch=torch.__version__, torch_threads=torch.get_num_threads(),
                    system=platform.system(), machine=platform.machine(), measured_host=host)
    if host:
        manifest['study_sha256'] = file_hash(args.host_from / 'inventory.json')
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R212; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()))
    if host:
        for row in files['summary']:
            print(row['reader'], row['paid'], 'windows;', round(row['seconds'], 4), 'seconds')


if __name__ == '__main__':
    main()