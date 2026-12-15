"""R194-R201. Pay for the first unsafe default, then test who can use the answer."""

import argparse
import json
import platform
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_chord import PRIOR as ROM
from analysis.cassette_chord_study import OUTPUT as CHORD
from analysis.cassette_draft import CORPUS
from analysis.cassette_exception import FROZEN, HOLDOUT, OUTPUT as TEXT, ROOT, SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_first_veto import (
    CLEAR, boundary_collision, compile_readers, dense_reference, domain, first_veto, groups, last_veto,
    lost_example, permission_counts, permissions, priorities, writer_audit,
)
from analysis.cassette_first_veto_cost import comparison, ledger
from analysis.cassette_first_veto_service import guaranteed, replay, tolerance
from analysis.cassette_history_study import write_table
from analysis.cassette_level_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_spatial import LENGTHS, columns, truth_columns
from analysis.cassette_spatial_replay import SEED, schedule
from analysis.cassette_spatial_study import OUTPUT as SPATIAL
from simulations.cassette_chord import LIMIT
from simulations.cassette_first_veto import star_response
from simulations.cassette_fixed_rom import SLOT
from simulations.cassette_spatial import hub


OUTPUT = PRIOR.parent / 'first_veto_20261215'
PROTOCOLS = ('', '_TIMING', '_SERVICE', '_CONTROL', '_DEMAND', '_SUFFIX', '_TOLERANCE')


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R193 dependency: {name}')
    return [manifest, ROM / 'images.npz', ROM / 'opportunities.csv', CHORD / 'domain.csv',
            SPATIAL / 'replay.csv', SPATIAL / 'costs.csv', CORPUS, HOLDOUT, TEXT / 'service/greedy_pairs.npy',
            FROZEN / 'target/answers.npz', FROZEN / 'draft/rom.npz', Path(__file__),
            *(ROOT / f'analysis/cassette_{name}.py' for name in (
                'first_veto', 'first_veto_service', 'first_veto_cost', 'run_gate', 'chord', 'chord_cost',
                'cursor_study', 'native_service', 'spatial', 'spatial_replay', 'spatial_cost')),
            *(ROOT / f'simulations/cassette_{name}.py' for name in (
                'first_veto', 'chord', 'level', 'spatial', 'fixed_rom', 'joint_rom', 'delay_compare')),
            ROOT / 'tests/test_cassette_first_veto.py',
            *(ROOT / f'docs/CASSETTE_FIRST_VETO{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def star_check(tables):
    for last, table in enumerate(tables):
        implicit, patches = groups(table, last)
        tile = hub(list(patches.values()))
        transfer = (tile[3] @ tile[4]).T / tile[1]
        electrical = star_response(tile[0])
        np.testing.assert_allclose(electrical, transfer, rtol=0., atol=1e-10)
        yield dict(last=last, implicit=implicit % CLEAR, classes=len(patches) + 1, leaves=tile[1],
                   transfers=transfer.size, max_error=abs(electrical - transfer).max())


def frequencies(records, queries):
    result = first_veto(queries.truth) % CLEAR
    for size in range(1, LIMIT + 1):
        active = (queries.size == size) & (queries.stage == 'balanced')
        counts = np.bincount(result[active], minlength=CLEAR)
        exact = np.zeros(CLEAR, np.int64)
        for row in records:
            if row['size'] == size:
                exact[row['result']] += row['sets']
        for code in range(CLEAR):
            yield dict(size=size, result=code, sets=exact[code], probes=counts[code])


def demand(records):
    for name in ('entered', 'strict', 'strict_suffix', 'prefix', 'unanimous', 'suffix', 'outside', 'position',
                 'next_safe', 'refresh'):
        selected = [row for row in records if row[name]]
        yield dict(rule=name, cases=len(selected), uncached=sum(row['new'] for row in selected),
                   beyond_unanimous=sum(row['new'] and not row['unanimous'] for row in selected),
                   blocks=len({row['block'] for row in selected}))


def stress_summary(records):
    groups_by_test = defaultdict(list)
    for row in records:
        groups_by_test[row['design'], row['policy'], row['condition'], row['offset']].append(row)
    for (design, policy, condition, offset), group in groups_by_test.items():
        counts = {key: sum(row[key] for row in group) for key in (
            'cases', 'first', 'true_stop', 'missed', 'false_stop', 'wrong')}
        yield dict(design=design, policy=policy, condition=condition, offset=offset,
                   affected=sum(row['wrong'] > 0 for row in group), **counts)


def reconcile(files):
    for reference in rows(CHORD / 'domain.csv'):
        size = int(reference['size'])
        outcomes = [row for row in files['frequencies'] if row['size'] == size]
        windows = [row for row in files['positions'] if row['size'] == size]
        if sum(row['sets'] for row in outcomes) * LENGTHS != int(reference['sets']):
            raise ValueError('different chord domain')
        if sum(row['safe'] for row in windows) != int(reference['clear']):
            raise ValueError('different number of safe positions')
        prefix = sum(row['sets'] * ((row['result'] or CLEAR) - 1) for row in outcomes)
        if prefix != sum(row['prefix'] for row in windows) or any(row['interior'] < 0 for row in windows):
            raise ValueError('inconsistent boundary counts')
    previous = rows(SPATIAL / 'replay.csv', reader='adaptive', offset_hz=0.)
    stages = {(row['stressed'], row['stage']): (int(row['words']), int(row['all_clear'])) for row in previous}
    if len(stages) != 6:
        raise ValueError('incomplete R179 comparison')
    for row in files['replay']:
        if (row['cases'], row['clear']) != stages[str(row['stressed']), row['stage']]:
            raise ValueError('wrong replay population')
        if row['errors'] or row['worst_us'] > round(SLOT * 1e6):
            raise ValueError('wrong or late priority')
    for row in files['costs']:
        total = 1000 + sum(row[key] for key in ('common_nj', 'control_nj', 'drive_nj', 'readout_nj',
                                               'acquisition_nj', 'conversion_nj', 'logic_nj', 'idle_nj'))
        np.testing.assert_allclose(total, row['total_nj'], atol=1e-7, rtol=0.)
    for row in files['stress_summary']:
        if row['cases'] != SIZE * (SIZE - 1) or (row['policy'] == 'hybrid' and row['wrong'] != row['false_stop']):
            raise ValueError('incomplete or incorrectly routed singleton test')


def study():
    words, tables = truth_columns(), priorities()
    np.testing.assert_array_equal(words, columns())
    np.testing.assert_array_equal(tables, dense_reference())
    queries = schedule(words)
    indices = queries.last[:, None], queries.ids
    first = np.where(queries.ids >= 0, tables[indices], CLEAR).min(axis=1)
    final = np.where(queries.ids >= 0, last_veto(words)[indices], 0).max(axis=1)
    np.testing.assert_array_equal(first, first_veto(queries.truth))
    np.testing.assert_array_equal(final, last_veto(queries.truth))
    writer = writer_audit(tables, words)
    counts = list(domain(tables))
    settings, channels = compile_readers(tables)
    bounds = list(guaranteed(tables, queries, channels))
    trials, activity = replay(tables, queries, settings, channels)
    bills = list(ledger(settings, trials, activity, bounds))
    stress = list(tolerance(tables, channels))
    files = dict(domain=counts, frequencies=list(frequencies(counts, queries)), star=list(star_check(tables)),
                 plans=settings, channels=channels, bounds=bounds, replay=trials, activity=activity,
                 costs=bills, matched=list(comparison(bills)), permissions=list(permissions(queries)),
                 positions=list(permission_counts(words)), first_collision=[lost_example(words)],
                 boundary_collision=[boundary_collision(words)], writer=writer, demand=list(demand(writer)),
                 stress=stress, stress_summary=list(stress_summary(stress)))
    reconcile(files)
    return files


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 9), layout='constrained')
    (work, price), (permissions_axis, writer) = axes
    teal, blue, amber, gray, ink = '#00756a', '#245f93', '#b34f19', '#d3dfe2', '#20313a'
    bills = [row for row in files['costs'] if row['drive_uw'] == 1. and row['policy'] != 'word']
    readers = ('glass', 'capped', 'current', 'wired')
    lookup = {(row['design'], row['side']): row for row in bills if row['policy'] == 'hybrid' and row['adc_pj'] == 1.}
    proof = np.array([lookup[name, 'bound']['stops'] for name in readers])
    stopped = np.array([lookup[name, 'low']['stops'] for name in readers])
    total = lookup['glass', 'low']['cases']
    work.barh(range(4), proof, color=teal, label='Guaranteed')
    work.barh(range(4), stopped - proof, left=proof, color=blue, label='Additional on replay')
    work.barh(range(4), total - stopped, left=stopped, color=gray, label='ADC needed')
    for index, value in enumerate(stopped):
        inside = value > total / 3
        work.text(value - 220 if inside else value + 220, index, f'{value:,} stops', va='center',
                  ha='right' if inside else 'left', color='white' if inside else ink, fontsize=10)
    work.set(yticks=range(4), yticklabels=['Glass', 'Glass, 65x cap', 'Switched RLC', 'Fixed RLC'],
             ylim=(3.6, -1.25), xlim=(0, total), title='A strong first hit cancels the later capture',
             xlabel='Decisions at 2.999 ms on 16,640 probes; fallback by 4.002 ms')
    work.legend(ncol=3, loc='upper left', frameon=False, fontsize=9)

    for adc, shift, color in ((1., -.18, teal), (100., .18, amber)):
        values = [min(row['per_result_nj'] for row in bills if row['design'] == name and row['adc_pj'] == adc
                      and row['side'] != 'bound') for name in ('direct', 'glass', 'current', 'wired')]
        bars = price.barh(np.arange(4) + shift, values, height=.33, color=color, label=f'{adc:g} pJ/sample')
        price.bar_label(bars, fmt='%.2f', padding=3, fontsize=9)
    price.set(yticks=range(4), yticklabels=['Shared ADC', 'Glass', 'Switched RLC', 'Fixed RLC'],
              ylim=(3.6, -1.25), xlim=(0, 34), title='Fixed wiring removes the apparent plate advantage',
              xlabel='Best modeled nJ per exact answer, stressed replay, 1 uW drive')
    price.legend(ncol=2, loc='upper left', frameon=False, fontsize=9)

    counts = sum(row['sets'] for row in files['domain'])
    lengths = range(1, CLEAR)
    for key, color, label, style in (('safe', ink, 'Full mask', '-'), ('suffix', teal, 'After last veto', '--'),
                                     ('prefix', amber, 'Before first veto', '-')):
        series = [sum(row[key] for row in files['positions'] if row['length'] == index) for index in lengths]
        permissions_axis.plot(lengths, 100 * np.array(series) / counts, lw=2.3, ls=style, color=color, label=label)
    permissions_axis.set(xlim=(1, LENGTHS), ylim=(0, 105), xticks=[1, 5, 10, 15, 20, 25, 31],
                         title='A veto can expire while the same run continues',
                         xlabel='Run length in the 32-symbol context', ylabel='Authorized sets (%)')
    permissions_axis.legend(loc='center right', frameon=False)

    demand = {row['rule']: row for row in files['demand']}
    rules = ('strict', 'strict_suffix', 'prefix', 'unanimous', 'suffix', 'position')
    new = np.array([demand[key]['uncached'] for key in rules])
    cached = np.array([demand[key]['cases'] for key in rules]) - new
    bars = writer.barh(range(len(rules)), new, color=teal, label='Uncached defaults')
    writer.barh(range(len(rules)), cached, left=new, color=gray, label='Already cached')
    writer.bar_label(bars, label_type='center', labels=[str(value) if value else '' for value in new],
                     fontsize=10, color='white')
    writer.text(.6, 0, '0', va='center', color=ink, fontsize=10)
    writer.set(yticks=range(len(rules)), yticklabels=['First, strict start', 'Last, strict start', 'First, any entry',
               'Unanimous rows', 'Last, any entry', 'Full position mask'], ylim=(5.6, -1.5), xlim=(0, 41),
               title='On the known writer text, the last veto is more useful',
               xlabel='Default answers supplied at 70 eligible cursors out of 34,632')
    writer.legend(ncol=2, loc='upper left', frameon=False, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x', alpha=.18)
    fig.suptitle('Which exception matters?   |   Simulated first-veto service and separate digital writer replay',
                 fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'first_veto.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED,
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R193; input/output hashes', len(inputs), len(manifest['outputs']))
    print('rows', sum(manifest['counts'].values()), 'bills', len(files['costs']))
    print('uncached writer defaults', {row['rule']: row['uncached'] for row in files['demand']
                                       if row['rule'] not in ('entered', 'refresh')})
    for row in files['costs']:
        if row['adc_pj'] == row['drive_uw'] == 1. and row['side'] != 'bound':
            print(row['design'], row['policy'], 'stops / captures / nJ per result', row['stops'], row['captures'],
                  round(row['per_result_nj'], 5))


if __name__ == '__main__':
    main()