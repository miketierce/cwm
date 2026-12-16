"""R246-R252. Retained hidden rows, arithmetic replay and exact operator recovery."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import torch

from analysis.cassette_draft import ROOT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_service import SEED as EDIT_SEED
from analysis.cassette_expiry_study import verify
from analysis.cassette_factor import grid, packed
from analysis.cassette_factor_retry import LIMITS
from analysis.cassette_factor_service import BATCH, SEED as CHALLENGE_SEED, Job
from analysis.cassette_factor_study import sources as prior_sources
from analysis.cassette_history_study import write_table
from analysis.cassette_invalidation_history import PARENT, git
from analysis.cassette_logit import frozen_model
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_restore import PRIOR, SHAPES, attention_checks, disputed, projection_checks, shape_checks
from analysis.cassette_restore_host import PLANS, Engine, benchmark, summary
from analysis.cassette_restore_order import SEED, bias_checks, different, stress
from analysis.cassette_restore_residue import (
    BANKS, address_reuse, decode, diagnostics, images, restored_parts, retry, verified_retry,
)
from analysis.cassette_restore_service import READERS, assess, prepare, prices, registered_jobs, training_jobs
from analysis.cassette_restore_sideband import BLOCK, PRIMARY, SEED as SIDE_SEED, study as sideband


OUTPUT = PRIOR.parent / 'restore_20261215'
TIMING = PRIOR.parent / 'restore_host_20261215'
PROTOCOLS = ('', '_ATTENTION', '_ORDER', '_SERVICE', '_RESIDUE', '_SIDEBAND', '_HOST')


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, PRIOR / 'inventory.json', PRIOR / 'jobs.csv', PRIOR / 'failures.csv', PRIOR / 'retries.csv',
            Path(__file__), ROOT / 'tests/test_cassette_restore.py',
            *(ROOT / f'analysis/cassette_restore{suffix}.py' for suffix in (
                '', '_order', '_service', '_residue', '_sideband', '_host')),
            *(ROOT / f'docs/CASSETTE_RESTORE{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def probe_jobs(cases):
    for key, word, target in cases:
        for size in SHAPES:
            yield Job('shapes', key, size, word.repeat(size, 1), np.full(size, target))


def service(model, population, readers, cases, files):
    prior = {(row['suite'], row['source'], int(row['block']), row['reader']): row for row in rows(PRIOR / 'retries.csv')}
    for index, job in enumerate(population):
        assess(model, job, readers, files, prior)
        if index % 24 == 0:
            print('service', index, job.suite, flush=True)
    if prior:
        raise ValueError('incomplete R244 replay')
    if sum(row['cases'] for row in files['jobs']) != 893409:
        raise ValueError('unexpected population')
    for job in probe_jobs(cases):
        assess(model, job, readers, files)
    extra = {job.block: job for job in population if job.suite == 'training'}
    seen = {key for key, _, _ in cases}
    for row in files['witnesses']:
        key = row['sha256']
        if row['suite'] == 'training' and row['raw'] != row['reference'] and key not in seen:
            cases.append((key, extra[row['block']].tokens[row['offset']], row['reference']))
            seen.add(key)


def operators(model, population, readers, cases, files, binaries):
    ordered = packed(readers['ordered'].gather(grid()))
    for name in ('ordered', 'fused'):
        files['coverage'].extend(address_reuse(readers[name], population))
        print('address census', name, flush=True)
    for name in BANKS:
        reader = readers[name]
        files['estimate'].append(diagnostics(reader))
        for data, price in images(reader):
            parts = restored_parts(reader, decode(reader, data), grid())
            files['images'].append(dict(**price, grid_mismatch=different(packed(parts), ordered)))
            binaries[f"{name}_{price['codec']}.bin"] = data
        data = binaries[f'{name}_delta.bin']
        for index, job in enumerate(population):
            files['reloads'].append(verified_retry(job, reader, data))
            if index % 100 == 0:
                print('recovery', name, index, flush=True)
        for job in probe_jobs(cases):
            actual = retry(reader, data, job.tokens)
            expected = model(job.tokens)[:, -1]
            files['recovered'].append(dict(reader=name, sha256=job.source, batch=job.block,
                                           logits=different(actual, expected),
                                           errors=int(np.count_nonzero(actual.argmax(-1).numpy() != job.truth))))


def reconcile(files):
    lookup = {(row['suite'], row['source'], row['block'], row['reader']): row for row in files['service']}
    for row in files['reloads']:
        paired = lookup[row['suite'], row['source'], row['block'], row['reader']]
        if (row['raw'], row['selected'], row['cases']) != (paired['raw'], paired['flagged'], paired['cases']):
            raise ValueError('different selected batch')
        if row['restores'] > row['selected'] or (row['selected'] > 0 and not row['restores']):
            raise ValueError('unpaid reload')
    failures = Counter()
    for row in files['witnesses']:
        key = row['suite'], row['source'], row['block'], row['reader']
        for path in ('raw', 'tail', 'native', 'restart'):
            if row[path] != row['reference']:
                failures[key, path] += row['copies']
    for key, totals in lookup.items():
        for path in ('raw', 'tail', 'native', 'restart'):
            if failures.pop((key, path), 0) != totals[path if path == 'raw' else path + '_errors']:
                raise ValueError('missing failure witness')
    if failures:
        raise ValueError('unexpected failure witness')
    for price in files['images']:
        if price['codec'] == 'xor':
            continue
        suffix = 'deflate' if price['codec'] == 'direct' else 'delta'
        plan = price['reader'] + '_' + suffix
        prepared = next(entry for entry in files['plans'] if entry['plan'] == plan)
        if prepared['extra'] != price['stored'] or prepared['deployed'] != price['deployed']:
            raise ValueError('inconsistent image charge')


@torch.inference_mode()
def study():
    model = frozen_model()
    files, binaries = defaultdict(list), {}
    readers = {name: prepare(model, name) for name in READERS}
    registered = list(registered_jobs(model))
    cases = list(disputed(registered))
    compiled = [readers[name] for name in LIMITS if name != 'last32']
    files['shapes'] = list(shape_checks(model, cases))
    files['projections'] = list(projection_checks(model, compiled))
    files['attention'] = list(attention_checks(model, [*compiled, readers['ordered']], cases))
    files['bias'] = list(bias_checks(model, readers['ordered']))
    files['stress'] = list(stress(model, readers['ordered']))
    files['prices'] = [prices(reader) for reader in readers.values()]
    files['plans'] = [Engine(model, plan).inventory() for plan in PLANS]
    print('verified previous jobs', len(registered), 'shape cases', len(files['shapes']), flush=True)
    population = registered + list(training_jobs(model, registered))
    service(model, population, readers, cases, files)
    operators(model, population, readers, cases, files, binaries)
    files['sideband'], files['errors'], channels = sideband(readers['fused'])
    binaries.update(channels)
    reconcile(files)
    return files, binaries


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 8.6), layout='constrained')
    (matrix, coverage), (cost, loader) = axes
    teal, rust, ink, blue, pale = '#00756a', '#ad4421', '#20313a', '#255f91', '#d5e0e3'
    columns = ('raw', 'tail_errors', 'native_errors', 'restart_errors')
    failures = np.array([[sum(row[key] for row in files['service']
                              if row['reader'] == name and row['suite'] != 'shapes') for key in columns]
                         for name in READERS])
    colors = matplotlib.colors.ListedColormap(['#e4f3ee', '#f2c9a8', rust])
    matrix.imshow(np.minimum(2, failures), aspect='auto', cmap=colors, vmin=0, vmax=2)
    for position, value in np.ndenumerate(failures):
        matrix.text(position[1], position[0], str(value), va='center', ha='center',
                    color=ink if value < 2 else 'white', fontweight='bold')
    matrix.set(yticks=range(len(READERS)), yticklabels=READERS, xticks=range(len(columns)),
               xticklabels=['Fast alone', 'Full tail', 'First replay', 'Full restart'],
               title='Wrong greedy IDs after selective repair | 893,409 decisions')

    pairs = [row for row in files['coverage'] if row['reader'] == 'ordered']
    ticks = np.arange(len(pairs))
    new = np.array([row['new'] for row in pairs])
    total = np.array([row['cumulative'] for row in pairs])
    coverage.bar(ticks, total - new, color=pale, label='Already encountered')
    coverage.bar(ticks, new, bottom=total - new, color=teal, label='New pairs')
    for index, count in enumerate(total):
        coverage.text(index, count + 23, f'{count:,}', color=ink, ha='center')
    coverage.set(xticks=ticks, xticklabels=['Edits', 'Revisions', 'Runs', 'Challenge', 'Training'],
                 ylim=(0, 1360), ylabel='Cumulative token-position pairs', title='68 rare retries reach over half the 2,080 addresses')
    coverage.legend(frameon=False, loc='upper left', ncol=2, fontsize=9)

    options = ('direct', 'xor', 'delta')
    levels = np.arange(len(BANKS))
    for column, (codec, label, color) in enumerate(zip(options, ('Direct DEFLATE', 'XOR', 'Signed residue'), (pale, blue, teal))):
        values = [row['stored'] / 1000 for row in files['images'] if row['codec'] == codec]
        places = levels + (column - 1) * .24
        cost.barh(places, values, height=.21, label=label, color=color)
        for location, value in zip(places, values):
            cost.text(value + .55, location, f'{value:.1f}', color=ink, va='center', fontsize=9)
    cost.set(yticks=levels, yticklabels=BANKS, xlim=(0, 51), ylim=(2.55, -.95),
             xlabel='Extra persistent kB, on top of the active reader', title='Exact weight recovery from existing response banks')
    cost.legend(frameon=False, loc='upper left', ncol=3, fontsize=9)

    results = [row for row in files['sideband'] if row['block'] == BLOCK]
    bits = [row['bits'] for row in results]
    loader.axhline(results[0]['digital'] / 1000, color=ink, ls=':', lw=1.6, label='All digital')
    loader.plot(bits, [row['side'] / 1000 for row in results], marker='o', lw=2, color=rust, label='Response + side bits')
    loader.plot(bits, [row['remaining'] / 1000 for row in results], marker='s', lw=2, color=blue, label='Direct symbols')
    loader.set(xticks=bits, ylim=(0, 63), xlabel='Assumed error exponent p (bound 2^-p)', ylabel='Digital load image (kB)',
               title='Ideal 18,624-coordinate channel | not measured hardware')
    loader.legend(frameon=False, loc='upper left', ncol=3, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        if axis is not matrix:
            axis.set_axisbelow(True)
            axis.grid(axis='x' if axis is cost else 'y', alpha=.16)
    fig.suptitle('What must be stored for a rare retry?   |   Frozen first-ID model', fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--host-from', type=Path, help='measure CPU times from verified restore data')
    args = parser.parse_args(argv)
    host = args.host_from is not None
    folder = args.output or (TIMING if host else OUTPUT)
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    parent = git('rev-parse', PARENT + '^{commit}').decode().strip()
    if host:
        saved = verify(args.host_from)
        if saved['inputs'] != inputs or saved['parent'] != parent or saved['measured_host']:
            raise ValueError('changed restore registry')
        trials, setup = benchmark(rows(args.host_from / 'jobs.csv'))
        files = dict(trials=trials, setup=setup, summary=list(summary(trials, setup)))
        binaries = {}
    else:
        files, binaries = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    if not host:
        plot(folder / 'restore.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, parent=parent,
                    seeds=dict(edit=EDIT_SEED, challenge=CHALLENGE_SEED, stress=SEED, sideband=SIDE_SEED),
                    batch=BATCH, sideband_bits=PRIMARY, sideband_block=BLOCK, limits=LIMITS,
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, torch=torch.__version__, torch_threads=torch.get_num_threads(),
                    zlib=zlib.ZLIB_RUNTIME_VERSION, system=platform.system(), machine=platform.machine(), measured_host=host)
    if host:
        manifest['study_sha256'] = file_hash(args.host_from / 'inventory.json')
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R245; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()))
    if host:
        for row in files['summary']:
            print(row['mode'], row['plan'], round(row['with_setup_ms'], 3), 'ms; errors', row['errors'])


if __name__ == '__main__':
    main()