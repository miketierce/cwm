"""R159-R163. Can a history of incoming waveform decisions replace model calls?"""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_cursor_study import stream
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import FROZEN, HOLDOUT, OUTPUT as TEXT, ROOT, SIZE, frozen
from analysis.cassette_exception_holdout import BOOTSTRAPS, SEED as BOOTSTRAP_SEED
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_native import SEED, Frames, receive
from analysis.cassette_native_service import answer_plan
from analysis.cassette_native_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_run_gate import (
    LAYOUTS, ROWS, WIDTH, WORDS, address, compress, enumerate_answers, expand, frozen_predictor, run_codes,
)
from analysis.cassette_run_service import (
    check_penalty, compare, comparisons, dispatch, price, receiver_penalty, select,
)
from simulations.cassette_delay_compare import solution
from simulations.cassette_lifetimes import SLOW
from simulations.cassette_native import EARLY, guard


OUTPUT = PRIOR.parent / 'run_gate_20261215'
PATHS = ('counter', 'early_counter')


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R158 dependency: {name}')
    return [manifest, PRIOR / 'service.csv', PRIOR / 'blocks.csv', HOLDOUT, FROZEN / 'target/weights.npz',
            TEXT / 'service/greedy_pairs.npy', ROOT / 'analysis/cassette_draft_target.py', Path(__file__),
            ROOT / 'analysis/cassette_run_gate.py', ROOT / 'analysis/cassette_run_service.py',
            ROOT / 'tests/test_cassette_run_gate.py', ROOT / 'docs/CASSETTE_RUN_GATE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_RUN_ROM_PROTOCOL.md', ROOT / 'docs/CASSETTE_RUN_SERVICE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_RUN_BOUND_PROTOCOL.md']


def catalogue(predict):
    dense = enumerate_answers(predict)
    np.testing.assert_array_equal(dense, enumerate_answers(predict, batch=73, reverse=True))
    image = compress(dense)
    keys = np.arange(WORDS)
    inputs = expand(keys)
    equal = comparisons(inputs)
    codes = run_codes(equal)[:, 0]
    np.testing.assert_array_equal(address(inputs[:, 0], inputs[:, -1], codes), keys)
    layouts = []
    for layout in LAYOUTS:
        result = select(inputs, equal, layout, image, dense).answers[:, 0]
        valid = result >= 0
        np.testing.assert_array_equal(result[valid], dense[valid])
        if layout in ('dense', 'patched') and not valid.all():
            raise ValueError('incomplete image')
        layouts.append(dict(layout=layout, bytes=image.sizes()[layout], words=WORDS, supplied=valid.sum(),
                            rejected=(~valid).sum(), errors=(result[valid] != dense[valid]).sum(),
                            compile_windows=SIZE if layout == 'constant' else WORDS))
    errors = (dense[SIZE:].reshape(ROWS, WIDTH) != image.default[:, None]).sum(axis=1)
    ages = [dict(trailing=age, rows=SIZE, words=SIZE * WIDTH, invariant=(group == 0).sum(),
                 vetoes=group.sum(), most_vetoes=group.max())
            for age, group in enumerate(errors.reshape(-1, SIZE), 1)]
    return dense, image, dict(layouts=layouts, ages=ages)


def opportunities(ids, equal, first, dense, image):
    """Retrospective decomposition of the full family, not an input to the compiler."""
    codes = run_codes(equal)
    keys = address(ids[:, :codes.shape[1]], ids[:, CONTEXT - 1:], codes)
    seen = set()
    for block, cursor in zip(*np.nonzero(codes)):
        key = keys[block, cursor]
        constant = key < SIZE
        row = (key - SIZE) // WIDTH
        default = image.constants[key] if constant else image.default[row]
        yield dict(block=block, cursor=cursor, key=key, first_id=ids[block, cursor],
                   last_id=ids[block, cursor + CONTEXT - 1], trailing=codes[block, cursor],
                   constant=constant, invariant=constant or image.mask[row] == 0, default=default,
                   veto=default != dense[key], answer=dense[key], new_block=first[block, cursor], new_global=key not in seen)
        seen.add(key)


def variants(path, layout):
    for fused in ((False,) if layout == 'memo' else (False, True)):
        for drive in ((1., 0.) if path == 'early_counter' else (1.,)):
            yield fused, drive


def replay(case, source, symbols, truth, model, predict, dense, image, files):
    digital = {}
    sizes = image.sizes()
    for path in PATHS:
        ids, reuse, acquired, weak = receive(source, path, model)
        equal = reuse if path == 'early_counter' else comparisons(ids)
        np.testing.assert_array_equal(ids, symbols)
        np.testing.assert_array_equal(equal, comparisons(symbols))
        if weak.any():
            raise ValueError('unexpected abstention inside the early certificate')
        _, owners = answer_plan(ids, 'memo')
        first = owners == np.arange(owners.shape[1])
        if case == 'stressed' and path == 'early_counter':
            files['opportunities'] = list(opportunities(ids, equal, first, dense, image))
        for layout in ('memo',) + LAYOUTS:
            choice = select(ids, equal, layout, image, dense)
            answers, paid = dispatch(ids, choice, predict)
            np.testing.assert_array_equal(answers, truth)
            np.testing.assert_array_equal(paid, first & ~choice.hit)
            saved = first & choice.hit
            windows = 0 if layout == 'memo' else SIZE if layout == 'constant' else WORDS
            for fused, drive in variants(path, layout):
                summary, work = price(path, layout, reuse, acquired, choice, paid, sizes.get(layout, 0), fused, drive)
                if path == 'counter':
                    digital[layout, fused] = work
                matched = digital[layout, fused]
                if path == 'early_counter':
                    penalty = receiver_penalty(equal.sum(axis=1), drive, ids.shape[1])
                    if layout == 'memo':
                        penalty += .007 * (ids.shape[1] - 1)
                    np.testing.assert_allclose(work - matched, penalty, atol=1e-8, rtol=0)
                baseline = compare(work, digital['memo', False], paid.size, windows)
                paired = compare(work, matched, paid.size, 0)
                files['service'].append(dict(case=case, **summary, errors=(answers != truth).sum(),
                                             saved=saved.sum(), saved_pairs=(saved & choice.pairs).sum(),
                                             saved_blocks=saved.any(axis=1).sum(), overlap=(choice.hit & ~first).sum(),
                                             **baseline, matched_nj=paired['extra_nj'], matched_low=paired['low_nj'],
                                             matched_high=paired['high_nj']))
                if not fused and drive == 1.:
                    for block in range(len(ids)):
                        files['blocks'].append(dict(case=case, path=path, layout=layout, block=block,
                                                   equal=equal[block].sum(), captures=acquired[block].sum(),
                                                   calls=paid[block].sum(), rom_hits=choice.hit[block].sum(),
                                                   repairs=choice.repaired[block].sum(), saved=saved[block].sum(),
                                                   work_nj=work[block]))


def reconcile(files):
    prior = {(row['case'], row['path']): row for row in rows(PRIOR / 'service.csv', policy='memo')}
    blocks = {(row['case'], row['path'], int(row['block'])): row for row in rows(PRIOR / 'blocks.csv')}
    for row in files['blocks']:
        expected = blocks[row['case'], row['path'], row['block']]
        if row['calls'] + row['saved'] != int(expected['memo_calls']) or row['equal'] != int(expected['equal']):
            raise ValueError('changed R158 block')
    for row in files['service']:
        expected = prior[row['case'], row['path']]
        if row['calls'] + row['saved'] != int(expected['target_calls']) or row['captures'] != int(expected['captures']):
            raise ValueError('changed R158 service')
        if row['layout'] == 'memo' and row['drive_uw'] == 1.:
            for field in ('storage_bytes', 'total_nj', 'mean_ms', 'worst_ms'):
                np.testing.assert_allclose(row[field], float(expected[field]), rtol=0, atol=1e-7)


def study():
    predict = frozen_predictor()
    dense, image, files = catalogue(predict)
    alphabet, _, _ = frozen()
    contexts, truth = stream(alphabet)
    symbols = np.column_stack((contexts[:, 0], contexts[:, 1:, -1]))
    model = solution(quality=SLOW)
    settings, certified = guard(model, EARLY)
    if not certified.all():
        raise ValueError('early receiver cannot authorize every equality')
    files.update(guard=[settings], bounds=[check_penalty(load) for load in (1., 0.)], service=[], blocks=[])
    for case in ('nominal', 'stressed'):
        source = Frames(symbols, case == 'stressed')
        replay(case, source, symbols, truth, model, predict, dense, image, files)
    reconcile(files)
    return files, dict(dense=dense, **image._asdict())


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.6), layout='constrained')
    (domain, counts), (cost, bound) = axes
    green, orange, blue, grey = '#007563', '#bb5415', '#255890', '#cddee8'
    ages = files['ages']
    lengths = [row['trailing'] for row in ages]
    domain.plot(lengths, [100 * row['vetoes'] / row['words'] for row in ages], color=orange, lw=2.4,
                label='Wrong without veto (% of words)')
    domain.plot(lengths, [100 * row['invariant'] / row['rows'] for row in ages], color=green, lw=2.4,
                label='Unanimous across all 64 predecessors (% of rows)')
    domain.set(title='When does the earlier run still matter?', xlabel='Length of the final run in a two-run word',
               ylabel='Share of enumerated cases (%)', xlim=(1, 31), ylim=(0, 100), xticks=[1, 6, 11, 16, 21, 26, 31])
    domain.legend(frameon=False, fontsize=9, loc='upper left')

    cases = {(row['path'], row['layout'], row['fused']): row for row in files['service']
             if row['case'] == 'stressed' and row['drive_uw'] == 1.}
    direct = [cases['counter', layout, False] for layout in LAYOUTS]
    saved = np.array([row['saved'] for row in direct])
    overlap = np.array([row['overlap'] for row in direct])
    indices = np.arange(len(LAYOUTS))
    counts.barh(indices, saved, color=green, label='New skip')
    counts.barh(indices, overlap, left=saved, color=grey, label='Already cached')
    for index, row in enumerate(direct):
        counts.text(row['rom_hits'] + 7, index, f"{row['saved']} / {row['rom_hits']}", va='center', fontsize=9)
    counts.set(title='New model calls avoided / all table hits', xlabel='Lookups on 34,632 known requests',
               xlim=(0, 545), ylim=(len(LAYOUTS) + .45, -.65))
    counts.legend(frameon=False, ncol=2, loc='lower left', fontsize=9)

    for receiver, fused, name, color, marker in (
        ('early_counter', False, 'Physical', orange, 'o'), ('counter', False, 'Direct', blue, 's'),
        ('counter', True, 'Direct, fused updates', green, 'D'),
    ):
        values = [cases[receiver, layout, fused]['extra_nj'] for layout in LAYOUTS]
        cost.scatter(values, indices, color=color, marker=marker, s=42, label=name, zorder=3)
    cost.axvline(0., color='#4d4d4d', lw=1, ls='--')
    cost.set(title='Complete bill relative to direct memo alone', xlabel='Extra nJ per on-time suggestion',
             xlim=(-1.9, 15.5), ylim=(len(LAYOUTS) + .45, -.65))
    cost.legend(frameon=False, ncol=3, loc='lower right', fontsize=9)
    for axis in (counts, cost):
        axis.set(yticks=indices, yticklabels=[layout.title() for layout in LAYOUTS])

    length = files['bounds'][0]['frames']
    repeated = np.arange(length)
    for drive, color, name in ((1., orange, 'Paid drive'), (0., blue, 'Free drive')):
        bound.plot(100 * repeated / length, receiver_penalty(repeated, drive, length) / length,
                   color=color, lw=2.4, label=name)
    reference = cases['early_counter', 'veto', False]
    rate = 100 * (1 - reference['captures'] / reference['frames'])
    bound.axvline(rate, ls=':', color='#444444', label=f'Writer {rate:.1f}%')
    bound.set(title='Same IDs and change bits, any shared decision rule', xlabel='Repeated frames including cold starts (%)',
              ylabel='Physical minus direct (nJ/frame)', xlim=(0, 100), ylim=(0, 10))
    bound.legend(frameon=False, loc='upper right', fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis in (counts, cost) else 'y', alpha=.2)
    fig.suptitle('One change in 32 symbols   |   Frozen greedy model, simulated waveform receivers and prices', fontsize=15)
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
    import torch

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files, images = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    np.savez_compressed(folder / 'images.npz', **images)
    plot(folder / 'run_gate.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED,
                    bootstrap_seed=BOOTSTRAP_SEED, bootstraps=BOOTSTRAPS, numpy=np.__version__,
                    scipy=scipy.__version__, matplotlib=matplotlib.__version__, torch=torch.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R158; input/output hashes', len(inputs), len(manifest['outputs']))
    for row in files['service']:
        if row['case'] == 'stressed' and not row['fused'] and row['drive_uw'] == 1.:
            print(row['path'], row['layout'], 'table / saved / calls / nJ per answer', row['rom_hits'],
                  row['saved'], row['calls'], round(row['per_answer_nj'], 4))


if __name__ == '__main__':
    main()