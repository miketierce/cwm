"""R148-R150. Test actual meetings against the remaining service horizon."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_cursor_study import stream
from analysis.cassette_exception import ROOT, SIZE, frozen
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_exception_holdout import LENGTH, resample
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_joint_rom import STRESSES
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_nines import OUTPUT as PRIOR, PHRASE, REUSE, serial_traces, sources as prior_sources
from analysis.cassette_phrase import DEPTHS
from analysis.cassette_phrase_decode import replay_target
from analysis.cassette_reuse_cost import MECHANICAL, selector
from analysis.cassette_reuse_study import selectors
from analysis.cassette_two_cursor import (
    CAPACITY, CONTEXT, METHODS, TAGS, fast_stream, floyd_meeting, independent, paid_rounds, verified_batches,
    writer_stream,
)
from simulations.cassette_delay_compare import HIGH, LEVEL, LOW, integrals, screen, sequence, solution, witnesses
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW


OUTPUT = PRIOR.parent / 'two_cursor_20261214'


def generation(prompts, serial, predict, banks, probes):
    independent_ids, extra, meetings = independent(prompts, LENGTH, predict)
    np.testing.assert_array_equal(independent_ids, serial)
    prior = rows(PHRASE / 'cycles.csv')
    for depth in (0, *DEPTHS):
        if depth:
            verified, batches = verified_batches(prompts, LENGTH, predict, banks[depth])
            np.testing.assert_array_equal(verified, serial)
        else:
            batches = [[(1, 0, -1)] * LENGTH for _ in prompts]
        for method in METHODS:
            for inside in ((False, True) if depth == 8 and method not in ('none', 'last_round') else (False,)):
                for block, (prompt, output, calls) in enumerate(zip(prompts, serial, batches)):
                    entry, period = (int(prior[block][field]) for field in ('previous', 'period'))
                    projected = floyd_meeting(entry, period)
                    result = fast_stream(prompt, output, method, [call[0] for call in calls], inside)
                    if result['delay']:
                        end = result['meeting']
                        start = end - result['delay']
                        if start < entry or result['delay'] % period or end > result['paid_ids']:
                            raise ValueError('meeting is outside the committed orbit')
                        states = np.lib.stride_tricks.sliding_window_view(np.r_[prompt, output], CONTEXT)
                        np.testing.assert_array_equal(states[start], states[end])
                        np.testing.assert_array_equal(states[result['paid_ids']], states[result['paid_ids'] - result['delay']])
                    paid = paid_rounds(calls, result, probes)
                    record = dict(block=block, depth=depth, inside=inside, method=method, entry=entry, period=period,
                                  predicted_floyd=projected, slow=0, **result, **paid)
                    yield record
                    if not depth and method == 'floyd':
                        if (result['meeting'] or 0) != (projected if projected < LENGTH else 0):
                            raise ValueError('Floyd meeting disagrees with the actual preperiod')
                        if meetings[block] != (result['meeting'] or 0) or extra[block] != result['comparisons']:
                            raise ValueError('independent and history-based Floyd disagree')
                        yield dict(record, method='independent', slow=int(extra[block]))


def summarize(records, writer=False):
    groups = {}
    for item in records:
        key = item['method'], item.get('depth', 0), item.get('inside', False)
        groups.setdefault(key, []).append(item)
    for (method, depth, inside), items in groups.items():
        fields = ('queries', 'comparisons', 'candidates', 'aliases', 'writes', 'rounds')
        if writer:
            fields += ('hits', 'next_available', 'changed_input', 'wrong_if_extended')
        else:
            fields += ('slow', 'paid_ids', 'copied', 'submitted', 'attempts', 'loads', 'indexed', 'discarded')
        sums = {name: sum(item[name] for item in items) for name in fields}
        total = sums['rounds'] + sums['hits'] if writer else len(items) * LENGTH
        summary = dict(method=method, depth=depth, inside=inside, blocks=len(items), tokens=total,
                       most_entries=max(item['entries'] for item in items), **sums)
        if not writer:
            summary['hits'] = sum(item['meeting'] is not None for item in items)
            summary['first_loads'] = sum(item['attempts'] > 0 for item in items)
            summary['calls'] = sums['rounds'] + sums['slow']
            summary['windows'] = summary['calls'] + sums['submitted']
            if summary['windows'] - sums['slow'] - sums['discarded'] + sums['copied'] != total:
                raise ValueError('generated output ledger does not close')
        yield summary


def saved_calls(records):
    groups = {}
    for item in records:
        key = item['method'], item['depth'], item['inside']
        groups.setdefault(key, []).append(item['rounds'] + item['slow'])
    _, draws = resample(np.arange(len(groups['none', 0, False])))
    for (name, depth, inside), values in groups.items():
        delta = np.subtract(groups['none', depth, False], values)
        low, high = np.quantile(draws @ delta, [.025, .975])
        yield dict(method=name, depth=depth, inside=inside, saved=delta.sum(), low=low, high=high,
                   improved=(delta > 0).sum(), tied=(delta == 0).sum(), worse=(delta < 0).sum())


def retention(method, length, depth, writer):
    """One service at a time. Retain enough history to check and to replay the selected segment."""
    if method == 'none':
        return 0
    horizon = {'recent': CAPACITY, 'lag9': 9, 'last_round': depth + 1,
               'floyd': (length - 1) // 2, 'independent': (length - 1) // 2}
    span = horizon.get(method, length - 1)
    if method == 'brent':
        span = max(step + 1 - (1 << (step.bit_length() - 1)) for step in range(1, length))
    pointer = 1 if length < 256 else 2
    memory = span * (2 if writer else 1) + pointer
    if method == 'independent':
        memory += CONTEXT
    if method == 'tag1':
        memory += SIZE * pointer
    if method in ('tag3', 'memo'):
        memory += (1024 if writer else 128) * (TAGS[method] + pointer)
    return memory


def bill(summary, device, parts=None, writer=False):
    method, depth = summary['method'], summary['depth']
    count, blocks = summary['tokens'], summary['blocks']
    submitted = summary.get('submitted', 0)
    calls = summary['rounds'] + summary.get('slow', 0)
    visits = summary.get('loads', 0)
    reads = dict(depth=depth, loads=visits, indexed=summary.get('indexed', 0), bank=bool(depth))
    storage, lookup, longest, drive, receive, logic, routing = selector(reads, device, parts, False)
    extra = retention(method, count // blocks, depth, writer)
    overhead = 0
    bits = 7 * CONTEXT * summary['comparisons']
    if method != 'none':
        overhead = blocks + count + (summary['hits'] if writer else summary['copied'])
        if method in TAGS:
            overhead += summary['queries'] * (1 if method == 'tag1' else 2) + summary['writes'] + summary['comparisons']
            bits += 7 * TAGS[method] * summary['queries']
        else:
            overhead += summary['queries'] * (2 if method == 'recent' else 1)
    if depth:
        extra += 4 + depth
        overhead += blocks + 2 * summary['attempts']
        bits += 19 * (summary['attempts'] - summary['first_loads'])
    operations = 2 * count + 3 * submitted + summary.get('discarded', 0) + lookup + overhead
    slots = visits if device in MECHANICAL else 0
    target = calls + .5 * submitted
    elapsed = target + 1000 * SLOT * slots + operations * 1e-6
    idle = (1 + 8e-6 * (storage + extra)) * elapsed
    support = 1000 + idle + operations + .001 * bits + drive + receive + logic + routing
    proposal = (1000 * DRIVE if slots else 0.) + (6 * depth + 2 + longest + 6 * (depth + 1)) * 1e-6
    if proposal > DEADLINE_MS:
        raise ValueError('candidate deadline missed')
    return dict(method=method, depth=depth, inside=summary['inside'], writer=writer, device=device,
                slots=slots, calls=calls, submitted=submitted, stored_bytes=storage + extra, extra_bytes=extra,
                operations=operations, compared_bits=bits, target_ms=target, total_ms=elapsed,
                ms_per_id=elapsed / count, proposal_bound_ms=proposal, idle_nj=idle, drive_nj=drive,
                receiver_nj=receive, logic_nj=logic, routing_nj=routing, support_nj=support,
                per_id_1_5_nj=(1000 * target + support) / count,
                per_id_2_nj=(1000 * (calls + submitted) + support) / count)


def differential_bills(reference):
    """Equal-work sensitivity, not credit for uncertain mechanical comparisons."""
    prior, = rows(PRIOR / 'work.csv', mode='serial', lags=1)
    checks = int(prior['updates'])
    count, rounds = reference['tokens'], reference['calls']
    if checks != (CONTEXT - 9) * reference['blocks'] + rounds:
        raise ValueError('missing initialization checks')
    for device in ('digital', 'tone', 'native', 'amplified'):
        acoustic = device in ('native', 'amplified')
        analog = device != 'digital'
        reservation = SLOT if acoustic else WINDOW if analog else 0.
        driven = DRIVE if acoustic else WINDOW if analog else 0.
        operations = 3 * count + reference['blocks'] + reference['copied'] + checks * (5 if analog else 2)
        duration = rounds + 1000 * reservation * checks + operations * 1e-6
        idle = duration * (1 + 8e-6 * 11)
        drive = 2 * 1000 * driven * checks
        receive = 1000 * WINDOW * checks if analog else 0.
        switches = (2 * SIZE if acoustic else 2) + 3 + int(device == 'amplified')
        logic = .001 * checks * (switches if analog else 7)
        total = 1000 + rounds * 1000 + operations + idle + drive + receive + logic
        yield dict(device=device, conditional=acoustic, checks=checks, rounds=rounds, tokens=count,
                   operations=operations, stored_bytes=11, total_ms=duration, ms_per_id=duration / count,
                   idle_nj=idle, drive_nj=drive, receive_nj=receive, logic_nj=logic, per_id_nj=total / count)


def lag_trials(model, quality, prompts, serial):
    matrices = integrals(model[0])
    delays = np.exp(2j * np.pi * TONES * .25e-6)
    drives = [('nominal', np.ones(SIZE), np.ones(SIZE)),
              ('opposed_errors', LOW * delays, HIGH * delays.conjugate())]
    for label, first, second in drives:
        for block, (prompt, answers) in enumerate(zip(prompts, serial)):
            stop = fast_stream(prompt, answers, 'lag9')
            symbols = np.r_[prompt, answers[:stop['paid_ids']]]
            levels = SIZE * sequence(model, matrices, symbols, 9, CONTEXT, first, second)
            changed = symbols[9:] != symbols[:-9]
            error = ALLOWANCE if label != 'nominal' else 0.
            online = levels + np.where(changed, -error, error) > LEVEL
            runs = np.lib.stride_tricks.sliding_window_view(online, CONTEXT)
            matches = np.flatnonzero(~runs.any(axis=1)) + 9
            first_repeat = int(matches[0]) if len(matches) else None
            if quality == 150 and (not np.array_equal(online, changed) or first_repeat != stop['meeting']):
                raise ValueError('contradicted Q150 change certificate')
            yield dict(quality=quality, case=label, block=block, checks=len(levels),
                       equal_max=levels[~changed].max(), change_min=levels[changed].min(),
                       missed=(changed & ~online).sum(), false=(~changed & online).sum(),
                       first_repeat=first_repeat, expected=stop['meeting'])


def differential(reference, prompts, serial):
    base = solution()
    controls = list(screen('tone')) + list(screen('junction', base))
    trials = list(lag_trials(base, 300, prompts, serial))
    conditions = dict(uncoupled=dict(spring=0.))
    conditions.update({key: STRESSES[key] for key in ('q150', 'q600', 'smaller', 'larger', 'rotary', 'loaded')})
    for name, settings in conditions.items():
        model = solution(**settings)
        controls.extend(screen(name, model))
        if name == 'q150':
            trials.extend(lag_trials(model, 150, prompts, serial))
    return dict(change=controls, witnesses=list(witnesses(base)), change_costs=list(differential_bills(reference)),
                carry=trials)


def study():
    alphabet, rom, _ = frozen()
    contexts, truth = stream(alphabet)
    prompts, serial, predict = replay_target(alphabet)
    np.testing.assert_array_equal(prompts, contexts[:, 0])
    np.testing.assert_array_equal(serial, np.stack([answers for _, answers, _ in serial_traces(contexts)]))
    banks, hardware, probes, _, _ = selectors(rom)
    generated = list(generation(prompts, serial, predict, banks, probes))
    totals = list(summarize(generated))
    words, examples = [], []
    for method in METHODS:
        for block, (inputs, answers) in enumerate(zip(contexts, truth)):
            work, example = writer_stream(inputs, answers, method)
            words.append(dict(method=method, block=block, **work))
            if example:
                examples.append(dict(method=method, block=block, **example))
    writers = list(summarize(words, True))
    costs = [bill(row, 'local', writer=True) for row in writers]
    for row in totals:
        devices = ('aperture_code', 'wired_code', 'indexed') if row['depth'] else ('local',)
        costs.extend(bill(row, device, hardware.get(row['depth'])) for device in devices)
    for depth, route in ((0, 'local_0_none_parallel_none'), (8, 'word_8_last_parallel_none')):
        earlier, = rows(REUSE / 'verification.csv', route=route)
        result, = [row for row in totals if row['method'] == 'recent' and row['depth'] == depth and not row['inside']]
        if any(result[key] != int(earlier[key]) for key in ('rounds', 'windows', 'submitted', 'copied', 'loads')):
            raise ValueError('changed R141 verification work')
        for current in costs:
            if current['writer'] or current['method'] != 'recent' or current['depth'] != depth or current['inside']:
                continue
            old, = rows(REUSE / 'costs.csv', route=route, device=current['device'], qualify=False)
            np.testing.assert_allclose(current['support_nj'], float(old['support_nj']), rtol=0, atol=1e-7)
    known, = [item for item in totals if item['depth'] == 0 and item['method'] == 'lag9']
    return dict(generation=totals, prompts=generated, writer=writers, blocks=words, divergence=examples,
                costs=costs, uncertainty=list(saved_calls(generated)), **differential(known, prompts, serial))


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R147 dependency: {name}')
    return [manifest, PRIOR / 'work.csv', PHRASE / 'cycles.csv', PHRASE / 'image.npz',
            Path(__file__), ROOT / 'analysis/cassette_two_cursor.py', ROOT / 'simulations/cassette_delay_compare.py',
            ROOT / 'tests/test_cassette_two_cursor.py', ROOT / 'tests/test_cassette_delay_compare.py',
            ROOT / 'docs/CASSETTE_TWO_CURSOR_PROTOCOL.md', ROOT / 'docs/CASSETTE_TWO_CURSOR_SERVICE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_DELAY_COMPARE_PROTOCOL.md']


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5), layout='constrained')
    for method, name, color in (('tag3', 'Three-ID candidate + exact check', '#067762'),
                                ('brent', 'Brent checkpoints', '#365884'), ('floyd', 'Floyd (projected)', '#b14a25')):
        group = [row for row in files['prompts'] if row['depth'] == 0 and row['method'] == method]
        predicted = method == 'floyd'
        stops = np.array([row['predicted_floyd'] if predicted else row['meeting'] or np.inf for row in group])
        positions = np.arange(113 if predicted else LENGTH + 1)
        hits = (stops[:, None] <= positions).sum(axis=0)
        left.step(positions, hits, where='post', color=color, lw=2.2, ls='--' if predicted else '-', label=name)
    left.axvspan(LENGTH, 112, color='#eaedf2')
    left.axvline(LENGTH, color='#383f45', lw=1)
    left.text(92, 25, 'Past the 64-ID stop', ha='center', fontsize=10, color='#383f45')
    left.set(xlim=(0, 112), ylim=(-3, 77), xlabel='Fast cursor position (generated IDs)',
             ylabel='Prompts with a meeting', title='Serial generation: how soon do they meet?')
    left.set_xticks([0, 16, 32, 48, 64, 80, 96, 112])
    left.set_yticks([0, 19, 36, 54, 72])
    left.legend(loc='upper left', fontsize=9, frameon=False, bbox_to_anchor=(0., -.12), ncol=2)
    selected = [('none', False, 'No check'), ('floyd', False, 'Floyd'), ('brent', False, 'Brent'),
                ('brent', True, 'Brent, every ID'), ('recent', False, 'Last 16 states'),
                ('tag3', False, 'Three-ID candidate'), ('last_round', False, 'Last round only')]
    rows_by_key = {(row['method'], row['inside']): row for row in files['generation'] if row['depth'] == 8}
    ticks = np.arange(len(selected))
    entries = [rows_by_key[method, inside] for method, inside, _ in selected]
    calls = [row['calls'] for row in entries]
    bars = right.barh(ticks, calls, color=['#66737d' if count == calls[0] else '#067762' for count in calls], height=.62)
    right.bar_label(bars, color='#ffffff', padding=-31, fontsize=10)
    for tick, entry in zip(ticks, entries):
        right.text(710, tick, f"{entry['comparisons']:,} checks", va='center', fontsize=9)
    right.set_yticks(ticks, [label for _, _, label in selected])
    right.set(xlim=(0, 925), xlabel='Paid target calls across all 72 prompts', title='Eight guesses: what changes the workload?')
    right.set_xticks([0, 200, 400, 600])
    right.invert_yaxis()
    for axis in (left, right):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x', alpha=.16)
    fig.suptitle('Frozen greedy replay   |   A useful meeting must precede the last paid round', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    import matplotlib
    import scipy
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'meetings.png', files)
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, numpy=np.__version__,
                    scipy=scipy.__version__, torch=torch.__version__, matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R147; new hashes', len(inputs), len(manifest['outputs']))
    for row in files['generation']:
        if row['depth'] in (0, 8) and not row['inside']:
            print(row['depth'], row['method'], 'calls / copies / full tests', row['calls'], row['copied'], row['comparisons'])
    for row in files['change_costs']:
        print(row['device'], 'conditional ms / nJ per ID', round(row['ms_per_id'], 5), round(row['per_id_nj'], 4))


if __name__ == '__main__':
    main()