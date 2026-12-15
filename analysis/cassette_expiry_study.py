"""R202-R212. Exception lifetimes and exact incremental annotation of registered passages."""

import argparse
import json
import platform
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_draft import CONTEXT, CORPUS, contexts, corpus
from analysis.cassette_exception import FROZEN, HOLDOUT, OUTPUT as TEXT, ROOT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry import (
    BITS, EDIT, PASSAGES, by_age, census, edits_summary, evaluate, flank_challenge, passages, select_paths,
)
from analysis.cassette_expiry_alarm import WIDTH, catalogue, comparisons, distinct, unpack
from analysis.cassette_expiry_columns import columns
from analysis.cassette_expiry_complete import LAYOUTS, complete
from analysis.cassette_expiry_host import REQUESTS, benchmark, sessions, summary
from analysis.cassette_expiry_lazy import CAP, SEEN, audit_cache, codec_service, lazy_service, switching, zip_image
from analysis.cassette_expiry_service import HORIZONS, SEED, schedules, service
from analysis.cassette_expiry_transfer import challenge, gaps
from analysis.cassette_first_veto_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_run_gate import frozen_predictor


OUTPUT = PRIOR.parent / 'expiry_20261215'
TIMING = PRIOR.parent / 'expiry_host_20261215'
PROTOCOLS = ('', '_EDIT', '_TRANSFER', '_ALARM', '_COLUMN', '_SERVICE', '_COMPLETE', '_LAZY', '_CODEC',
             '_SWITCH', '_HOST')


def verify(folder):
    manifest = json.loads((folder / 'inventory.json').read_text())
    for base, section in ((ROOT, 'inputs'), (folder, 'outputs')):
        for name, digest in manifest[section].items():
            if file_hash(base / name) != digest:
                raise ValueError(f'changed dependency: {name}')
    return manifest


def sources():
    prior_sources()
    verify(PRIOR)
    return [PRIOR / 'inventory.json', CORPUS, HOLDOUT, FROZEN / 'target/weights.npz',
            FROZEN / 'target/answers.npz', TEXT / 'service/greedy_pairs.npy', Path(__file__),
            *(ROOT / f'analysis/cassette_{name}.py' for name in (
                'draft', 'draft_target', 'exception', 'exception_holdout', 'cursor_study', 'run_gate',
                'execution_report', 'history_study', 'mixer_challenge', 'first_veto_study', 'expiry',
                'expiry_transfer', 'expiry_alarm', 'expiry_columns', 'expiry_service', 'expiry_complete',
                'expiry_lazy', 'expiry_host')),
            ROOT / 'tests/test_cassette_expiry.py',
            *(ROOT / f'docs/CASSETTE_EXPIRY{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def events(edits):
    longest, end = gaps(edits.changed)
    masks = np.sum(edits.changed * BITS, axis=2, dtype=np.uint32)
    for index, block in enumerate(edits.paths.blocks):
        for rank, replacement in enumerate(edits.paths.after[index]):
            value = int(masks[index, rank])
            if value.bit_length() != edits.expiry[index, rank]:
                raise ValueError('mask and expiry disagree')
            yield dict(block=block, rank=rank, before=edits.paths.before[index], after=replacement, mask=value,
                       expiry=value.bit_length(), changed=edits.changed[index, rank].sum(),
                       gap=longest[index, rank], relapse_at=end[index, rank] if longest[index, rank] else None)


def examples(edits):
    longest, end = gaps(edits.changed)
    relapse = np.unravel_index(longest.argmax(), longest.shape)
    recovered = np.argwhere((edits.expiry == 1) & edits.changed[..., 0])[0]
    for kind, (index, rank) in (('recovery', recovered), ('relapse', relapse)):
        for age in range(CONTEXT):
            yield dict(kind=kind, block=edits.paths.blocks[index], rank=rank, before=edits.paths.before[index],
                       after=edits.paths.after[index, rank], gap=longest[index, rank],
                       relapse_at=end[index, rank] if longest[index, rank] else None, age=age,
                       default=edits.paths.defaults[index, age], answer=edits.answers[index, rank, age],
                       changed=edits.changed[index, rank, age])


def cartridge(images):
    for name in LAYOUTS:
        items = [row for row in images if row['layout'] == name]
        sizes = [row['size'] for row in items]
        yield dict(layout=name, paths=len(items), minimum=min(sizes), median=np.median(sizes), maximum=max(sizes),
                   payload=sum(sizes), indexed=sum(row['stored'] for row in items), pitch=len(items) * max(sizes),
                   original_ids=len(items) * (2 * CONTEXT - 1),
                   annotations=CONTEXT * sum(row['defaults'] for row in items))


def accounts(edits, plans, audits):
    records = list(service(edits, plans)) + list(lazy_service(edits, audits))
    for stream in (codec_service(edits), switching(edits, audits)):
        for row in stream:
            records.append(dict(row, build=0, online=row['total'], windows=CONTEXT * row['requests'],
                                audited=row['total'], cold=row['total'] + CONTEXT))
    aggregate = defaultdict(list)
    per_path = defaultdict(dict)
    for row in records:
        key = row['block'], row['traffic'], row['requests']
        rule = row['rule']
        if rule in per_path[key] or row['online'] > row['windows'] or row['batches'] > row['requests']:
            raise ValueError('invalid dispatch counts')
        per_path[key][rule] = row
        aggregate[key[1], key[2], rule].append(row)
    traffic = []
    for (block, name, horizon), items in per_path.items():
        unique = items['memo']['edits']
        if len(items) != 20 or any(row['edits'] != unique for row in items.values()):
            raise ValueError('incomplete comparison')
        for rule in ('lazy', 'switch'):
            if items[rule]['total'] < unique * CONTEXT:
                raise ValueError('free first encounter')
        costs = {rule: row['total'] for rule, row in items.items()}
        traffic.append(dict(block=block, traffic=name, requests=horizon, edits=unique, **costs,
                            transition=items['switch']['transition'], zip_bypass=items['zip']['bypass'],
                            active_bypass=items['active_zip']['bypass'], switch_bypass=items['switch']['bypass']))
    totals = []
    for (name, horizon, rule), items in aggregate.items():
        if len(items) != PASSAGES or len({row['size'] for row in items}) != 1:
            raise ValueError('inconsistent service size')
        counts = {field: sum(row[field] for row in items) for field in (
            'edits', 'windows', 'build', 'online', 'batches', 'total', 'audited', 'cold')}
        totals.append(dict(traffic=name, requests=horizon, rule=rule, paths=len(items), size=items[0]['size'],
                           storage=items[0]['storage'], **counts,
                           bypass=sum(row.get('bypass', 0) for row in items),
                           affected=sum(row.get('bypass', 0) > 0 for row in items),
                           transitions=sum(row.get('transition', 0) > 0 for row in items)))
    return traffic, totals


def reconcile(files):
    for row in files['natural']:
        if row['exact'] + row['one'] + row['other'] != row['questions']:
            raise ValueError('overlapping input populations')
    for row in files['expiry']:
        sample = row['sample']
        records = [case for case in files['events'] if case['sample'] == sample]
        if (len(records) != row['edits'] or sum(case['changed'] for case in records) != row['changed']
                or sum(case['gap'] > 0 for case in records) != row['relapse']
                or sum(CONTEXT - case['expiry'] for case in records) != row['suffix']):
            raise ValueError('unmatched expiry events')
        counts = [case for case in files['plans'] if case['sample'] == sample]
        for rule, key in (('end', 'suffix'), ('mask', 'recoverable'), ('public', 'unanimous')):
            if sum(case[rule] for case in counts) != row[key]:
                raise ValueError('incorrect cold skip total')
        reference = {case['rule']: case['online'] for case in files['costs'] if case['sample'] == sample
                     and case['traffic'] == 'sweep' and case['requests'] == WIDTH}
        for rule in ('public', 'end', 'alarm', 'mask', 'sparse', 'list', 'ranked_copy', 'ranked'):
            if reference[rule] + sum(case[rule] for case in counts) != row['positions']:
                raise ValueError('sweep did not reproduce compiled program')
    for row in files['costs']:
        if row['total'] != row['build'] + row['online'] or row['cold'] != row['total'] + CONTEXT * PASSAGES:
            raise ValueError('inconsistent compilation charge')


def study():
    files = defaultdict(list)
    predict = frozen_predictor()
    library = contexts(corpus()[1][1])
    training = None
    for name, windows, truth in passages():
        def save(table, records):
            files[table].extend(dict(sample=name, **row) for row in records)

        if name != 'compilation':
            save('natural', census(library, windows))
        paths = select_paths(windows, truth)
        edits = evaluate(paths, predict)
        if name == 'compilation':
            training = edits
        cold = distinct(paths)
        if not cold.all():
            raise ValueError('overlapping edit windows need a common cold-input comparison')
        save('expiry', [dict(**edits_summary(edits), distinct=cold.sum())])
        save('events', events(edits))
        save('ages', by_age(edits))
        save('examples', examples(edits))
        save('transfer', challenge(training, edits))
        schedules_by_rule = list(catalogue(edits, cold))
        direct = list(columns(edits, cold))
        plans = list(comparisons(schedules_by_rule))
        for plan in plans:
            for record in direct:
                if record['block'] == plan['block']:
                    plan[record['rule']] = record['cold_skips']
        save('plans', plans)
        save('alarm', schedules_by_rule)
        save('columns', direct)
        images = list(complete(edits))
        save('complete', images)
        save('cartridge', cartridge(images))
        audits = list(audit_cache(edits))
        save('cache', audits)
        traffic, totals = accounts(edits, schedules_by_rule + direct, audits)
        save('traffic', traffic)
        save('costs', totals)
        ranks = [schedules(block)['sweep'][0] for block in paths.blocks]
        save('flanks', flank_challenge(edits, ranks, predict))
        print(name, 'tested', edits.expiry.size, 'edits; any-order maximum bytes including flag',
              1 + max(row['bound'] for row in audits), flush=True)
    reconcile(files)
    return files


def host_cases(folder):
    records = rows(folder / 'traffic.csv')
    expected = {}
    for row in records:
        if int(row['requests']) != REQUESTS:
            continue
        for rule in ('fresh', 'memo', 'literal256', 'lazy', 'active_zip', 'switch'):
            key = row['sample'], int(row['block']), row['traffic'], rule
            expected[key] = int(row[rule]), int(row['transition']) if rule == 'switch' else 0
    cases = []
    for name, windows, truth in passages():
        if name == 'compilation':
            continue
        paths = select_paths(windows, truth)
        data = rows(folder / 'complete.csv', sample=name, layout='dense')
        np.testing.assert_array_equal([int(row['block']) for row in data], paths.blocks)
        answers = np.stack([unpack(bytes.fromhex(row['image']), 7, WIDTH * CONTEXT).reshape(WIDTH, CONTEXT)
                            for row in data])
        overflow = []
        for index, labels in enumerate(answers):
            size = SEEN + len(zip_image(labels.astype(np.uint8), paths.defaults[index], 'active_zip'))
            if size > CAP:
                overflow.append(index)
        cases.extend(sessions(name, paths, answers, overflow))
    return cases, expected


def measure(folder):
    cases, expected = host_cases(folder)
    trials, traces = benchmark(cases, frozen_predictor(), expected)
    return dict(trials=trials, traces=traces, summary=list(summary(trials, traces)))


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5), layout='constrained')
    (ages, failures), (programs, storage) = axes
    teal, blue, rust, ink = '#007364', '#245e96', '#b34c22', '#22333b'
    sources = (('text', 'Shakespeare', blue), ('technical', 'Technical', teal))
    for sample, label, color in sources:
        records = [row for row in files['ages'] if row['sample'] == sample]
        ages.plot([row['age'] for row in records], [row['changed'] for row in records],
                  color=color, marker='o', ms=3.5, lw=1.8, label=label)
    ages.set_yscale('symlog', linthresh=1)
    ages.set(xlim=(-.5, 31.5), xticks=[0, 4, 8, 12, 16, 20, 24, 28, 31], yticks=[0, 1, 10, 100, 1000, 4608],
             yticklabels=['0', '1', '10', '100', '1,000', '4,608'], ylabel='Changed answers out of 4,608 edits',
             title='An old edit can change the answer again', xlabel='Age of substitution in the 32-character window')
    ages.legend(frameon=False)

    for shift, (sample, label, color) in zip((.16, -.16), sources):
        records = [row for row in files['transfer'] if row['sample'] == sample and row['rule'] == 'streak']
        counts = [row['failed_edits'] for row in records]
        failures.plot(np.arange(len(counts)) + shift, counts, lw=1.9, color=color, marker='o', label=label)
    failures.set_yscale('symlog', linthresh=1)
    failures.set(xticks=range(len(records)), xticklabels=[row['wait'] for row in records],
                 yticks=[0, 1, 10, 100, 1000], yticklabels=['0', '1', '10', '100', '1,000'],
                 ylim=(-.12, 5600), title='A streak of matches is not a guarantee',
                 xlabel='Consecutive matches required before copying', ylabel='Edits with a wrong copied answer')
    failures.legend(frameon=False)

    fields = ('end', 'alarm', 'sparse', 'ranked_copy', 'ranked')
    for shift, (sample, label, color) in zip((-.18, .18), sources):
        plans = [row for row in files['plans'] if row['sample'] == sample]
        values = [CONTEXT - sum(row[key] for row in plans) / (len(plans) * WIDTH) for key in fields]
        bars = programs.barh(np.arange(len(fields)) + shift, values, .33, label=label, color=color)
        programs.bar_label(bars, fmt='%.2f', padding=4, fontsize=9)
    programs.set(yticks=range(len(fields)), yticklabels=['Expiry', 'Expiry + wakes', 'Sparse tags',
                 'Column guards', 'Guards + new IDs'], title='48 bytes per passage, after compilation',
                 xlabel='Model windows still needed per 32-answer edit', xlim=(0, 7.5), ylim=(4.6, -1.35))
    programs.legend(frameon=False, loc='upper left', ncol=2, fontsize=9)

    for sample, label, color in (('compilation', 'Calibration', ink), *sources):
        bounds = sorted(row['bound'] + 1 for row in files['cache'] if row['sample'] == sample)
        storage.plot(np.arange(1, len(bounds) + 1), bounds, color=color, label=label, lw=2.)
    storage.axhline(CAP, color=rust, ls='--', lw=1.4)
    storage.text(2, CAP - 11, '256-byte slot', color=rust, fontsize=10)
    storage.set(xlim=(1, PASSAGES), ylim=(50, 266), xticks=[1, 12, 24, 36, 48, 60, 72],
                title='All edit orders fit for these 216 passages', ylabel='Upper bound, bytes including flag',
                xlabel='Passages sorted separately by storage bound')
    storage.legend(frameon=False, loc='lower right', fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y' if axis is not programs else 'x', alpha=.18)
    fig.suptitle('Single-character substitutions   |   Frozen model, controlled edit paths, no generated continuation',
                 fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--host-from', type=Path, help='measure CPU time separately using a verified study directory')
    args = parser.parse_args(argv)
    host = args.host_from is not None
    folder = args.output or (TIMING if host else OUTPUT)
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import torch

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    if host:
        previous = verify(args.host_from)
        if previous['inputs'] != inputs:
            raise ValueError('mismatched expiry study sources')
        files = measure(args.host_from)
    else:
        files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    if not host:
        plot(folder / 'expiry.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED,
                    edit=EDIT, horizons=HORIZONS, python=platform.python_version(), numpy=np.__version__,
                    torch=torch.__version__, torch_threads=torch.get_num_threads(), zlib=zlib.ZLIB_RUNTIME_VERSION,
                    matplotlib=matplotlib.__version__, system=platform.system(), machine=platform.machine(),
                    measured_host=host)
    if host:
        manifest['study_sha256'] = file_hash(args.host_from / 'inventory.json')
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R201; input/output hashes', len(inputs), len(manifest['outputs']),
          'table rows', sum(manifest['counts'].values()))
    if host:
        for row in files['summary']:
            print(row['cohort'], row['traffic'], row['reader'], 'mean / p95 us',
                  round(row['mean_us'], 2), round(row['p95_us'], 2))


if __name__ == '__main__':
    main()