"""R155-R158. Does a waveform already present at the terminal pay for a repeat gate?"""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_cursor_study import stream
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import FROZEN, OUTPUT as TEXT, ROOT, frozen
from analysis.cassette_exception_holdout import BOOTSTRAPS, SEED as BOOTSTRAP_SEED
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_lifetimes import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_native import (
    PATHS, SEED, Frames, challenges, count_edges, decode, error_limits, receive, sign_witness,
)
from analysis.cassette_native_service import POLICIES, bill, comparison, infer, readiness
from analysis.cassette_phrase_decode import replay_target
from analysis.cassette_two_cursor_study import OUTPUT as WRITER
from simulations.cassette_delay_compare import solution
from simulations.cassette_fixed_rom import SLOT, TONES, WINDOW
from simulations.cassette_lifetimes import CALL, SLOW
from simulations.cassette_native import EARLY, LATE, guard, norm


OUTPUT = PRIOR.parent / 'native_20261214'
WRITER_POLICIES = dict(fresh='none', adjacent='last_round', memo='memo')


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R154 dependency: {name}')
    return [manifest, PRIOR / 'writer.csv', WRITER / 'writer.csv', ROOT / 'paper/v19r.md',
            FROZEN / 'target/weights.npz', TEXT / 'service/greedy_pairs.npy', Path(__file__),
            ROOT / 'analysis/cassette_native.py', ROOT / 'analysis/cassette_native_service.py',
            ROOT / 'simulations/cassette_native.py', ROOT / 'tests/test_cassette_native.py',
            ROOT / 'docs/CASSETTE_NATIVE_PROTOCOL.md', ROOT / 'docs/CASSETTE_NATIVE_SERVICE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_NATIVE_LEDGER_PROTOCOL.md']


def observations(symbols, truth, recovered, certified):
    """Ground truth is used only for retrospective audits, never for a receiver decision."""
    ids, reuse, acquired, weak = recovered
    same = np.zeros_like(reuse)
    same[:, 1:] = symbols[:, 1:] == symbols[:, :-1]
    guaranteed = same & certified[symbols]
    if (guaranteed & ~reuse).any() or (reuse & (~same | weak)).any():
        raise ValueError('repeat outside the certificate or missed guaranteed repeat')
    np.testing.assert_array_equal(ids, symbols)
    opportunities = same[:, CONTEXT:]
    wrong = opportunities & (truth[:, 1:] != truth[:, :-1])
    return dict(equal=same.sum(axis=1), guaranteed=guaranteed.sum(axis=1), reused=reuse.sum(axis=1),
                weak=weak.sum(axis=1), decoded=(~reuse).sum(axis=1), captures=acquired.sum(axis=1),
                symbol_errors=(ids != symbols).sum(axis=1), unsafe=(reuse & ~same).sum(axis=1),
                equal_with_prior_answer=opportunities.sum(axis=1), wrong_if_symbol_only=wrong.sum(axis=1))


def prices(path, reuse, acquired, paid):
    charges = (1., 10., 100., 1000.) if path.endswith('fft') else (1.,)
    loads = (1., 0.) if path.startswith(('early_', 'late_')) else (1.,)
    for load in loads:
        for charge in charges:
            summary, _ = bill(path, 'adjacent', reuse, acquired, paid, charge, load)
            yield summary


def study():
    alphabet, _, _ = frozen()
    contexts, truth = stream(alphabet)
    symbols = np.column_stack((contexts[:, 0], contexts[:, 1:, -1]))
    _, _, predict = replay_target(alphabet)
    model = solution(quality=SLOW)
    early, early_mask = guard(model, EARLY)
    late, late_mask = guard(model, LATE)
    masks = dict(early_counter=early_mask, early_fft=early_mask, late_fft=late_mask,
                 bin_fft=np.ones(len(TONES), bool))
    clean, altered = sign_witness()
    witness = dict(before=clean[0], after=altered[0], previous=clean[-1], following=clean[1],
                   error=norm(altered - clean), clean_count_id=count_edges(clean),
                   noisy_count_id=count_edges(altered), noisy_fft_id=decode(altered, 'fft'))
    files = dict(limits=list(error_limits()), witness=[witness], challenges=list(challenges()),
                 guards=[early, late], receivers=[], blocks=[], service=[], sensitivity=[], budget=[])
    for case in ('nominal', 'stressed'):
        source = Frames(symbols, case == 'stressed')
        for path in PATHS:
            recovered = receive(source, path, model)
            ids, reuse, acquired, _ = recovered
            certified = masks.get(path, np.zeros(len(TONES), bool))
            fields = observations(symbols, truth, recovered, certified)
            label = dict(case=case, path=path)
            files['receivers'].append(dict(**label, frames=ids.size, certified_tones=certified.sum(),
                                           **{name: values.sum() for name, values in fields.items()}))
            for policy in POLICIES:
                answers, paid = infer(ids, policy, predict)
                np.testing.assert_array_equal(answers, truth)
                summary, work = bill(path, policy, reuse, acquired, paid)
                files['service'].append(dict(case=case, answer_errors=(answers != truth).sum(), **summary))
                fields[policy + '_calls'] = paid.sum(axis=1)
                if policy == 'adjacent':
                    fields['adjacent_work_nj'] = work
                    if case == 'stressed':
                        files['sensitivity'].extend(prices(path, reuse, acquired, paid))
                        if path.startswith('early_'):
                            files['budget'].append(comparison(path.split('_')[1], reuse, acquired, paid))
            for block in range(len(ids)):
                files['blocks'].append(dict(**label, block=block,
                                            **{name: values[block] for name, values in fields.items()}))
    return files


def reconcile(files):
    previous = rows(PRIOR / 'writer.csv', source='electrical', case='nominal', gated=True)
    expected = {int(row['block']): row for row in previous}
    for trial in files['blocks']:
        old = expected[trial['block']]
        if trial['equal'] != int(old['equal']) or trial['adjacent_calls'] != int(old['requests']) - int(old['expected']):
            raise ValueError('R154 received stream changed')
    for policy, method in WRITER_POLICIES.items():
        reference, = rows(WRITER / 'writer.csv', method=method)
        for row in files['service']:
            if row['policy'] != policy:
                continue
            if row['target_calls'] != int(reference['rounds']) or row['requests'] != int(reference['tokens']):
                raise ValueError('R149 target workload changed')
            late = row['target_calls'] if row['path'] == 'late_fft' else 0
            if row['late'] != late or row['relaxed_late']:
                raise ValueError('unexpected deadline result')


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, (clock, ledger, price) = plt.subplots(1, 3, figsize=(15.5, 5), layout='constrained')
    blue, orange, green, red = '#285b91', '#cc7927', '#047268', '#a83632'
    width = WINDOW * 1000
    scenarios = [('counter', False), ('early_counter', True), ('early_counter', False), ('late_fft', False)]
    for index, (route, hit) in enumerate(scenarios):
        ready = readiness(route, np.array([[False, hit]]))[0, 1]
        if not hit:
            opening = 1000 * (EARLY + WINDOW) if route.startswith('early_') else 0.
            clock.barh(index, width, left=opening, color=blue, label='Capture' if index == 0 else None)
        if route != 'counter':
            start = EARLY if route.startswith('early_') else LATE
            clock.barh(index, width, left=1000 * start, color=orange, label='Test' if index == 1 else None)
        clock.barh(index, CALL * 1000, left=ready, color=green, label='Model' if index == 0 else None)
    clock.axvline(SLOT * 1000, color=red, ls='--', lw=1.5, label='Deadline')
    clock.set(yticks=range(4), yticklabels=['Counter', 'Early repeat', 'Early change', 'Late change'],
              xlim=(0, 5.3), title='When a model call is required', xlabel='Time from frame opening (ms)')
    clock.invert_yaxis()
    clock.legend(loc='upper center', bbox_to_anchor=(.5, -.16), ncol=2, frameon=False)

    budgets = {row['decoder']: row for row in files['budget']}
    audit = budgets['counter']
    amounts = [audit['available_per_frame_nj'], audit['avoidable_per_decode_nj'] * audit['comparisons'] / audit['frames'],
               audit['free_drive_cost_nj'], audit['cost_per_frame_nj']]
    bars = ledger.barh(range(4), amounts, color=[green, green, orange, orange])
    ledger.bar_label(bars, fmt='%.2f', padding=4)
    ledger.set(yticks=range(4), yticklabels=['Text saves', 'Max saving', 'Gate, free drive', 'Gate, paid drive'],
               xlim=(0, 10.8), title='Can skipped counter reads pay?', xlabel='Energy per arriving frame (nJ)')
    ledger.invert_yaxis()

    cases = [row for row in files['sensitivity'] if row['drive_uw'] == 1.]
    baseline, = [row['per_on_time_nj'] for row in cases if row['path'] == 'counter']
    for route, name, color in (('counter', 'Counter', green), ('early_counter', 'Gate + counter', orange),
                               ('fft', 'FFT', blue), ('early_fft', 'Gate + FFT', red)):
        costs = [row for row in cases if row['path'] == route]
        values = [row['per_on_time_nj'] - baseline for row in costs]
        if len(values) == 1:
            price.axhline(values[0], label=name, color=color, lw=2)
        else:
            price.plot([row['adc_pj'] for row in costs], values, label=name, color=color, lw=2)
    point = budgets['fft']['break_even_adc_pj']
    price.axvline(point, color='#666666', ls=':', lw=1.2)
    price.text(point + 18, 144, f'FFT tie: {point:.0f} pJ')
    price.set(xlim=(0, 1000), ylim=(-5, 160), title='Only the 8-bit price changes',
              xlabel='Converter energy (pJ/sample)', ylabel='Extra nJ per on-time answer vs. counter')
    price.legend(loc='upper center', bbox_to_anchor=(.5, -.16), ncol=2, frameon=False)
    for axis in (clock, ledger, price):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis != price else 'y', alpha=.18)
    fig.suptitle('Simulated framed tones  |  4.568 ms arrivals, adjacent answer register, illustrative prices', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    import matplotlib
    import scipy
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files = study()
    reconcile(files)
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'native.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED,
                    bootstrap_seed=BOOTSTRAP_SEED, bootstraps=BOOTSTRAPS, numpy=np.__version__,
                    scipy=scipy.__version__, matplotlib=matplotlib.__version__, torch=torch.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R154; new input/output hashes', len(inputs), len(manifest['outputs']))
    for row in files['service']:
        if row['case'] == 'stressed' and row['policy'] == 'adjacent':
            print(row['path'], 'captures / calls / late / nJ per on-time answer', row['captures'],
                  row['target_calls'], row['late'], round(row['per_on_time_nj'], 4))


if __name__ == '__main__':
    main()