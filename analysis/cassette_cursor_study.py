"""R143-R146. Online suggestions on externally advanced text, not generated continuations."""

import argparse
import json
import platform
from pathlib import Path

import numpy as np

from analysis.cassette_cursor import policies, serve
from analysis.cassette_cursor_cost import costs, envelope, intervals
from analysis.cassette_cursor_host import benchmark
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import FROZEN, OUTPUT as TEXT, ROOT, SIZE, frozen
from analysis.cassette_exception_holdout import BLOCK, fresh, identities, resample
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_phrase import DEPTHS
from analysis.cassette_phrase_decode import base_words, replay_target
from analysis.cassette_reuse_study import OUTPUT as PRIOR, selectors, sources as prior_sources
from analysis.cassette_rom_service import address


OUTPUT = PRIOR.parent / 'cursor_20261214'


def stream(alphabet):
    visible, groups, _ = fresh(alphabet)
    length = BLOCK - CONTEXT + 1
    np.testing.assert_array_equal(groups, np.repeat(np.arange(72), length))
    contexts = visible.reshape(-1, length, CONTEXT).astype(int)
    np.testing.assert_array_equal(contexts[:, :-1, 1:], contexts[:, 1:, :-1])
    pairs = np.load(TEXT / 'service/greedy_pairs.npy', allow_pickle=False).astype(int)
    return contexts, pairs[:, 0].reshape(contexts.shape[:2])


def novelty(contexts):
    blocks, requests, width = contexts.shape
    tags = identities(contexts.reshape(-1, width)).reshape(blocks, requests)
    within = np.zeros_like(tags, dtype=bool)
    first = np.zeros_like(within)
    for block, values in enumerate(tags):
        within[block, np.unique(values, return_index=True)[1]] = True
    first.flat[np.unique(tags, return_index=True)[1]] = True
    periodic = np.zeros_like(first)
    for period in range(1, width // 2 + 1):
        periodic |= (contexts[:, :, period:] == contexts[:, :, :-period]).all(axis=-1)
    return dict(all=np.ones_like(first), block_first=within, global_first=first, novel=first & ~periodic)


def proposals(plan, banks, base):
    if not plan.depth or plan.suffix:
        return None
    if plan.source == 'base':
        return lambda key, policy: (base[key % SIZE ** 2, :policy.depth], False)
    words = banks[plan.depth]

    def read(key, policy):
        word = words[key]
        return word, int(word[0]) != int(base[key % SIZE ** 2, 0])

    return read


def agreement(contexts, truth, words, base):
    """Retrospective census of every eligible origin, even those skipped in service."""
    keys = address(contexts[:, :-1, -3:])
    writer = contexts[:, 1:, -1]
    greedy = truth[:, :-1]
    for name, predicted in (('full', words[keys, 0]), ('base', base[keys % SIZE ** 2, 0])):
        correct = predicted == greedy
        typed = predicted == writer
        for label, mask in (('all', np.ones_like(correct)), ('override', words[keys, 0] != base[keys % SIZE ** 2, 0])):
            yield dict(source=name, subset=label, eligible=mask.sum(), both=(mask & typed & correct).sum(),
                       model_only=(mask & ~typed & correct).sum(), writer_only=(mask & typed & ~correct).sum(),
                       neither=(mask & ~typed & ~correct).sum(), model_typed=(mask & (greedy == writer)).sum())


def audit(trace, truth, contexts, plan):
    np.testing.assert_array_equal(trace['answer'], truth)
    block, position = np.nonzero(trace['used'])
    distance = trace['lane'][block, position]
    origin = position - distance
    if (origin < 0).any() or (trace['submitted'][block, origin] < distance).any():
        raise ValueError('a hit without an issued window')
    np.testing.assert_array_equal(trace['first'][block, origin], contexts[block, origin + 1, -1])
    np.testing.assert_array_equal(trace['rejected'][block, position], trace['accepted'][block, origin] < distance)
    if not plan.keep and trace['rejected'].any():
        raise ValueError('pruned branch was consumed')
    if (trace['used'] + trace['memo_hit'] + (trace['submitted'] > 0) > 1).any():
        raise ValueError('a hit issued a speculative call')
    used = trace['used']
    per_origin = np.zeros_like(used)
    np.add.at(per_origin, (block, origin), 1)
    if (per_origin > trace['submitted']).any():
        raise ValueError('reused the same window twice')
    trace['rounds'] = 1 - used - trace['memo_hit']
    trace['windows'] = trace['rounds'] + trace['submitted']
    trace['waste'] = trace['submitted'] - per_origin
    trace['on_override'] = np.zeros_like(used)
    trace['on_override'][block, position] = trace['override'][block, origin]


def witnesses(plan, trace, contexts, truth, masks):
    if not plan.keep:
        return
    for label, keep in (('first_rejected', trace['lane'] == 1), ('later_rejected', trace['lane'] > 1)):
        positions = np.argwhere(keep & (trace['rejected'] == 1) & masks['novel'])
        if len(positions):
            block, cursor = positions[0]
            origin = cursor - trace['lane'][block, cursor]
            yield dict(policy=plan.name, example=label, block=block, origin=origin, cursor=cursor,
                       accepted=trace['accepted'][block, origin], lane=cursor - origin,
                       context=' '.join(map(str, contexts[block, origin])), first=trace['first'][block, origin],
                       greedy=truth[block, origin], typed=' '.join(map(str, contexts[block, origin + 1:cursor + 1, -1])),
                       returned=trace['answer'][block, cursor], expected=truth[block, cursor])


def totals(trace, subset):
    fields = ('rounds', 'windows', 'submitted', 'used', 'rejected', 'memo_hit', 'loaded', 'override', 'on_override')
    return dict(requests=int(subset.sum()), **{name: int(trace[name][subset].sum()) for name in fields})


def replay(contexts, truth, plans, predict, banks, base, hardware, probes):
    masks = novelty(contexts)
    files = dict(agreement=list(agreement(contexts, truth, banks[1], base)), verification=[], subsets=[],
                 blocks=[], witnesses=[], costs=[])
    durations = {}
    for plan in plans:
        trace = serve(contexts, plan, predict, proposals(plan, banks, base))
        audit(trace, truth, contexts, plan)
        for label, mask in masks.items():
            files['subsets'].append(dict(policy=plan.name, subset=label, **totals(trace, mask)))
        summary = dict(policy=plan.name, depth=plan.depth, **totals(trace, masks['all']),
                       unused=int(trace['waste'].sum()), wrong=int((trace['answer'] != truth).sum()))
        if summary['windows'] + summary['memo_hit'] != summary['requests'] + summary['unused']:
            raise ValueError('unaccounted work')
        files['verification'].append(summary)
        for block in range(len(contexts)):
            fields = {key: int(trace[key][block].sum()) for key in ('rounds', 'windows', 'used', 'memo_hit', 'submitted',
                                                                      'rejected', 'loaded', 'override', 'on_override')}
            files['blocks'].append(dict(policy=plan.name, block=block, **fields))
        files['witnesses'].extend(witnesses(plan, trace, contexts, truth, masks))
        for record, by_block in costs(plan, trace, hardware, probes):
            files['costs'].append(record)
            if not record['cold']:
                durations[plan.name, record['device']] = by_block
    files['intervals'] = list(intervals(files['costs'], durations))
    files['envelope'] = envelope(files['costs'])
    return files


def comparisons(files):
    """An earlier useful rejection can change subsequent launches; count the actual net effect."""
    summaries = {row['policy']: row for row in files['verification']}
    novel = {row['policy']: row for row in files['subsets'] if row['subset'] == 'novel'}
    for name, kept in summaries.items():
        pruned = name + '_prune'
        if pruned not in summaries:
            continue
        counts = [[item['rounds'] for item in files['blocks'] if item['policy'] == policy] for policy in (name, pruned)]
        delta = np.subtract(counts[1], counts[0])
        _, draws = resample(np.arange(len(delta)))
        low, high = np.quantile(draws @ delta / kept['requests'], [.025, .975])
        yield dict(policy=name, kept_rounds=kept['rounds'], pruned_rounds=summaries[pruned]['rounds'],
                   useful_rejected=kept['rejected'], net_saved=delta.sum(), improved=(delta > 0).sum(),
                   tied=(delta == 0).sum(), worse=(delta < 0).sum(), novel_useful=novel[name]['rejected'],
                   novel_net=novel[pruned]['rounds'] - novel[name]['rounds'], fraction_low=low, fraction_high=high)


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R142 dependency: {name}')
    return [inventory, TEXT / 'service/greedy_pairs.npy', FROZEN / 'target/weights.npz', Path(__file__),
            ROOT / 'analysis/cassette_cursor.py', ROOT / 'analysis/cassette_cursor_cost.py',
            ROOT / 'analysis/cassette_cursor_host.py', ROOT / 'tests/test_cassette_cursor.py',
            ROOT / 'docs/CASSETTE_CURSOR_PROTOCOL.md', ROOT / 'docs/CASSETTE_CURSOR_SERVICE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_CURSOR_HOST_PROTOCOL.md']


def study():
    alphabet, rom, _ = frozen()
    contexts, truth = stream(alphabet)
    _, _, predict = replay_target(alphabet)
    banks, hardware, probes, _, _ = selectors(rom)
    files = replay(contexts, truth, list(policies()), predict, banks, base_words(rom['direct2']), hardware, probes)
    files['comparisons'] = list(comparisons(files))
    files.update(benchmark(contexts, truth, predict, rom, banks[8], files['blocks']))
    return files


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    records = {row['policy']: row for row in files['verification']}
    names = [f'{label}_{depth}' for label in ('word', 'echo8') for depth in DEPTHS]
    ticks = np.arange(len(names), dtype=float)
    ticks[4:] += .45
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 5.7), layout='constrained')
    used = np.array([records[name]['used'] for name in names])
    rejected = np.array([records[name]['rejected'] for name in names])
    submitted = np.array([records[name]['submitted'] for name in names])
    prefix = 100 * (used - rejected) / submitted
    left.barh(ticks, prefix, height=.62, color='#275982', label='On greedy path')
    left.barh(ticks, 100 * rejected / submitted, left=prefix, height=.62, color='#078564', label='Off greedy path')
    left.barh(ticks, 100 * (submitted - used) / submitted, left=100 * used / submitted,
              height=.62, color='#e0e4e6', label='Unused')
    left.axvline(50, color='#202934', ls='--', lw=1.2)
    left.set_yticks(ticks, [f'{label}, {depth}' for label in ('Frozen draft', 'Repeated suffix') for depth in DEPTHS])
    left.set(xlim=(0, 100), xlabel='Percent of shifted evaluations', title='Which answers were used?')
    pruned = np.array([records[name + '_prune']['rounds'] for name in names])
    total = records['single']['requests']
    for shift, values, label, color in ((-.17, total - pruned, 'Prune at model disagreement', '#9b4b23'),
                                         (.17, used, 'Wait for actual text', '#078564')):
        bars = right.barh(ticks + shift, values, height=.3, color=color, label=label)
        right.bar_label(bars, padding=3, fontsize=9)
    right.set_yticks([])
    right.set(xlabel='Calls avoided vs one per request', title='How many target calls did the policy save?')
    right.margins(x=.2)
    for axis in (left, right):
        axis.invert_yaxis()
        axis.spines[['top', 'right']].set_visible(False)
        axis.legend(loc='upper center', bbox_to_anchor=(.5, -.14), ncol=3, frameon=False, fontsize=9)
    fig.suptitle('Observed text, 34,632 suggestions   |   One path of 1, 2, 4 or 8 guesses', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    import matplotlib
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
    plot(folder / 'cursor.png', files)
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()},
                    numpy=np.__version__, torch=torch.__version__, matplotlib=matplotlib.__version__,
                    python=platform.python_version(), system=platform.system(), machine=platform.machine(),
                    torch_threads=torch.get_num_threads(), measured_host_only=['cpu_trials', 'cpu_summary'])
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R142; new hashes', len(inputs), len(manifest['outputs']))
    for item in files['comparisons']:
        print(item['policy'], 'useful off-path / net calls saved over pruning', item['useful_rejected'], item['net_saved'])
    for item in files['envelope']:
        print('fastest from', item['start_ms'], 'ms extra per trip', item['policy'], item['device'])
    for row in files['cpu_summary']:
        print(row['policy'], 'CPU ms per answer', round(row['ms_per_answer'], 6), 'ratio', round(row['speed_ratio'], 4))


if __name__ == '__main__':
    main()