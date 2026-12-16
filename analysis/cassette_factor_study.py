"""R238-R245. Factorization, numerical exceptions, coherent correction and matched CPU cost."""

import argparse
import json
import platform
from collections import defaultdict
from itertools import chain
from pathlib import Path

import numpy as np
import torch

from analysis.cassette_draft import ROOT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_service import SEED as EDIT_SEED
from analysis.cassette_expiry_study import verify
from analysis.cassette_factor import RULES, Service, grid, packed
from analysis.cassette_factor_host import benchmark, digest, summary
from analysis.cassette_factor_live import Exceptions, compile_exceptions, validate
from analysis.cassette_factor_precision import PRIMARY, WIDTH, images
from analysis.cassette_factor_retry import LIMITS, resident, retry_counts
from analysis.cassette_factor_service import BATCH, PRIOR, RUNS, SEED, calculate, challenge, evaluate, jobs
from analysis.cassette_factor_tie import audit, comparisons, diagnostics
from analysis.cassette_factor_wave import experiment
from analysis.cassette_history_study import write_table
from analysis.cassette_invalidation_history import PARENT, git
from analysis.cassette_logit import frozen_model
from analysis.cassette_logit_study import sources as prior_sources
from analysis.cassette_logit_update import Reader, storage
from analysis.cassette_mixer_challenge import file_hash


OUTPUT = PRIOR.parent / 'factor_20261215'
TIMING = PRIOR.parent / 'factor_host_20261215'
PROTOCOLS = ('', '_SERVICE', '_PRECISION', '_LIVE', '_TIE', '_WAVE', '_RETRY', '_HOST')


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, PRIOR / 'inventory.json', PRIOR / 'literal.csv', PRIOR / 'revision.csv',
            RUNS / 'inventory.json', RUNS / 'images.npz', ROOT / 'analysis/cassette_run_gate.py',
            ROOT / 'analysis/cassette_logit_study.py', Path(__file__), ROOT / 'tests/test_cassette_factor.py',
            *(ROOT / f'analysis/cassette_factor{suffix}.py' for suffix in (
                '', '_service', '_precision', '_live', '_tie', '_wave', '_retry', '_host')),
            *(ROOT / f'docs/CASSETTE_FACTOR{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def grid_checks(model, readers):
    tokens = grid()
    dense = Reader(model)
    reference = packed(dense.gather(tokens))
    bits = reference.element_size() * 8
    for reader in readers:
        if reader.name in ('original', 'last32'):
            continue
        delta = (packed(reader.gather(tokens)).double() - reference.double()).abs()
        if not torch.isfinite(delta).all():
            raise ValueError('invalid projection grid')
        if bits == 64 and reader.name in ('joint', 'scalar') and delta.max() >= 1e-10:
            raise ValueError('failed projection identity')
        yield dict(fp=bits, reader=reader.name, pairs=tokens.numel(), dense=storage(dense.table),
                   resident_first=reader.inventory()['first_bytes'], different=int(delta.any(dim=-1).sum()),
                   raw_peak=float(delta[..., :WIDTH].max()), peak=float(delta.max()), rms=float(delta.square().mean().sqrt()))


def replay(files, job, readers, names, dictionary, disputed):
    validate(job.tokens)
    scores, winners, records = evaluate(job, readers)
    files['scores'].extend(records)
    label = dict(suite=job.suite, source=job.source, block=job.block, cases=len(job.truth))
    files['jobs'].append(dict(**label, inputs=digest(job.tokens), answers=digest(job.truth),
                              original=digest(winners['original'])))
    for record in diagnostics(job, scores, winners, names):
        files['failures'].append(record)
        disputed.setdefault(record['sha256'], (job, record['offset']))
    for name in LIMITS:
        files['retries'].append(retry_counts(readers[0].model, job, scores[name], name))
    corrected, hits = dictionary.correct(job.tokens, winners['live16'])
    files['dictionary'].append(dict(**label, keys=len(dictionary), stored=len(dictionary.data), hits=hits,
                                    raw=np.count_nonzero(winners['live16'] != job.truth),
                                    errors=np.count_nonzero(corrected != job.truth)))


def reconcile(files):
    populations = defaultdict(int)
    for row in files['jobs']:
        populations[row['suite']] += row['cases']
    if [populations[key] for key in ('edits', 'revisions', 'runs')] != [214272, 65027, 129025]:
        raise ValueError('changed R239 workloads')
    for row in files['dictionary']:
        if row['suite'] == 'challenge' and row['hits']:
            raise ValueError('compilation leak')
        if row['suite'] != 'challenge' and row['errors']:
            raise ValueError('incomplete correction image')
    for row in files['retries']:
        if row['errors'] != row['raw'] - row['repaired'] + row['broken'] or row['repaired'] + row['broken'] > row['retries']:
            raise ValueError('incorrect retry accounting')


@torch.inference_mode()
def study():
    model, double = frozen_model(), frozen_model().double()
    files, binaries = defaultdict(list), {}
    core = comparisons(model)
    readers = [Service(model, 'original'), *core, Service(model, 'separate'), Service(model, 'fused')]
    names = ['original', *(reader.name for reader in core)]
    files['corners'], files['wave'], extra = experiment(model, double)
    files['prices'] = [reader.inventory() for reader in [*readers, extra[0]]]
    files['retry_prices'] = [resident(reader) for reader in readers if reader.name in LIMITS]
    for reader, record, data in images(model):
        binaries[reader.name + '.bin'] = data
        files['precision'].append(record)
        (readers if reader.name == f'int{PRIMARY}' else extra).append(reader)
    files['grid'].extend(grid_checks(double, [Service(double, rule) for rule in RULES]))
    files['grid'].extend(grid_checks(model, readers + extra))
    registered = list(jobs(model))
    live = next(reader for reader in readers if reader.name == 'live16')
    image = compile_exceptions(live, registered, calculate)
    binaries['exceptions.bin'] = image
    dictionary, disputed = Exceptions(image), {}
    print('registered jobs', len(registered), 'fixed exceptions', len(dictionary), flush=True)
    for index, job in enumerate(chain(registered, challenge(model, registered))):
        selected = readers if job.suite == 'challenge' else readers + extra
        replay(files, job, selected, names, dictionary, disputed)
        if index % 20 == 0:
            print('job', index, job.suite, job.source, flush=True)
    files['shapes'], files['natural'] = audit(model, double, disputed, core)
    reconcile(files)
    return files, binaries


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(13.6, 8.4), layout='constrained')
    (size, precision), (retry, wave) = axes
    teal, rust, ink, blue, pale = '#00756a', '#ad4421', '#20313a', '#255f91', '#d5e0e3'
    prices = {row['reader']: row for row in files['prices']}
    options = ('original', 'joint', 'scalar', 'packed32')
    first = np.array([prices[name]['first_bytes'] for name in options]) / 1000
    common = prices['original']['common_bytes'] / 1000
    size.barh(options, first, color=teal, label='First representation')
    size.barh(options, [common] * len(options), left=first, color=pale, label='Remaining weights')
    for index, total in enumerate(first + common):
        size.text(total + 32, index, f'{total:,.1f}', va='center', color=ink)
    size.set(xlim=(0, 2830), ylim=(3.65, -1.35), xlabel='Deployed numerical arrays (decimal kB)',
             title='97 FP32 records shrink the table, not the model')
    size.legend(frameon=False, loc='upper left', ncol=2, fontsize=9)

    errors = defaultdict(int)
    for row in files['scores']:
        if row['suite'] != 'challenge':
            errors[row['reader']] += row['archive_errors']
    bits = [row['reader'][3:] for row in files['precision'] if row['reader'] != 'half']
    counts = [errors['int' + value] for value in bits]
    precision.bar(bits, np.log10(1 + np.array(counts)), color=[rust if count else teal for count in counts])
    for index, count in enumerate(counts):
        precision.text(index, np.log10(count + 1) + .07, f'{count:,}', ha='center', color=ink if count else teal)
    precision.set(ylim=(0, 3.65), ylabel='log10(1 + wrong IDs)', xlabel='Signed bits per projected term',
                  title='20 bits pass the first 408,324 decisions')

    guards = {row['reader']: row for row in files['retry_prices']}
    labels = ('last32', 'live16', 'live20', 'fused')
    for index, name in enumerate(labels):
        raw, retained = [guards[name][key] / 1000 for key in ('bare', 'retained')]
        retry.plot([raw, retained], [index, index], lw=4, color=pale, zorder=0)
        retry.scatter(raw, index, color=blue, s=68, label='Bare' if not index else None)
        retry.scatter(retained, index, marker='D', color=rust, s=36, label='With full retry' if not index else None)
        attempts = sum(row['retries'] for row in files['retries'] if row['reader'] == name)
        retry.text(retained + 3, index, f'{attempts:,} retries', va='center', color=ink, fontsize=9)
    retry.axvline(prices['original']['original'] / 1000, lw=1.2, ls=':', color=ink, zorder=-1)
    retry.set(yticks=range(len(labels)), yticklabels=labels, ylim=(3.65, -1.4), xlim=(288, 458),
              xlabel='Numerical kB, including fallback when used', title='Retry repaired every tested miss across 762,337 decisions')
    retry.legend(frameon=False, ncol=2, loc='upper right', fontsize=9)

    positions = [str(row['delay_ns']) for row in files['wave']]
    failures = [errors[row['reader']] for row in files['wave']]
    wave.bar(positions, np.log10(1 + np.array(failures)), color=blue)
    for index, count in enumerate(failures):
        wave.text(index, np.log10(count + 1) + .08, f'{count:,}', color=ink, ha='center')
    wave.set(ylim=(0, 4.15), xlabel='Relative delay (ns), ideal steady 1 ms window', ylabel='log10(1 + wrong IDs)',
             title='Coherent energy supplies the missing cross term')
    for axis in axes.ravel():
        axis.spines[['right', 'top']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis in (size, retry) else 'y', alpha=.16)
    fig.suptitle('First-layer factorization  |  Frozen character model, numerical replay and ideal wave simulation', fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--host-from', type=Path, help='measure CPU costs using a verified factor study')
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
            raise ValueError('changed factor registry')
        trials, setup = benchmark(rows(args.host_from / 'jobs.csv'))
        files = dict(trials=trials, setup=setup, summary=list(summary(trials, setup)))
        binaries = {}
    else:
        files, binaries = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    for name, data in binaries.items():
        (folder / name).write_bytes(data)
    if not host:
        plot(folder / 'factor.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, parent=parent,
                    seeds=dict(edit=EDIT_SEED, challenge=SEED), primary_bits=PRIMARY, batch=BATCH,
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, torch=torch.__version__, torch_threads=torch.get_num_threads(),
                    system=platform.system(), machine=platform.machine(), measured_host=host)
    if host:
        manifest['study_sha256'] = file_hash(args.host_from / 'inventory.json')
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R237; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()))
    if host:
        for row in files['summary']:
            print(row['mode'], row['reader'], round(row['with_setup_ms'], 3), 'ms; errors', row['errors'])


if __name__ == '__main__':
    main()