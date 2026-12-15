"""R139-R142. One-shot selection, electronic reuse, and exact greedy-state returns."""

import argparse
import json
import platform
from dataclasses import asdict
from pathlib import Path

import numpy as np

from analysis.cassette_event_bank import ports
from analysis.cassette_exception import COUNT, OUTPUT as TEXT, ROOT, SIZE, frozen
from analysis.cassette_exception_holdout import LENGTH, fresh, identities
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_opposed import CASES, Detector
from analysis.cassette_phase_plane import layout_rows
from analysis.cassette_phrase import (
    DEPTHS, assembly, compile_words, indexed_words, resolve, select_words, wire_words, wiring,
)
from analysis.cassette_phrase_decode import replay_target
from analysis.cassette_phrase_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_reuse import CAPACITY, POLICIES, DraftStore, Route, generate, previous, repeat
from analysis.cassette_reuse_cost import crossovers, ledger, paired
from analysis.cassette_reuse_host import benchmark
from analysis.cassette_rom_service import address, direct
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT
from simulations.cassette_reuse import coast_bound


OUTPUT = PRIOR.parent / 'reuse_20261214'
SEARCH = ('serial', 'parallel', 'lag9')


def routes():
    for depth in DEPTHS:
        for policy in POLICIES:
            yield Route(depth, store=policy)
    yield Route(0, bank=False)
    for state in SEARCH:
        yield Route(0, state=state, bank=False)
        yield Route(8, store='last', state=state)
    for search in SEARCH[:2]:
        for state in ('none', search):
            for bank in (False, True):
                yield Route(8, state=state, recent=search, bank=bank)


def quiet_rows(layout, detector):
    loss, bias = CASES['guarded']
    waits = np.array([0.] + [(1 + .5 * depth) * .001 for depth in DEPTHS]) + SLOT - DRIVE
    limits = np.stack([coast_bound(parts, *ports(parts), waits, loss) for parts, _ in layout])
    held = .9 * (1 - bias) * detector.threshold
    ratios = (limits + ALLOWANCE) / held[:, None]
    for count, wait, column in zip((0, *DEPTHS), waits, ratios.T):
        peak = column.argmax()
        yield dict(submitted=count, quiet_ms=wait * 1000, rows=len(column), below=(column < 1).sum(),
                   row=peak, held_min=held[peak], upper=column[peak] * held[peak], max_ratio=column[peak])


def selectors(rom):
    """Build simulation caches from one signed read. Check each alternative independently."""
    layout = layout_rows()
    model = Detector(layout)
    branch, counts = resolve(model)
    guard = model.screen(layout, CASES['guarded'])
    if guard['passed'] != len(layout) or counts.max() > 1:
        raise ValueError('unqualified selector')
    ordinary, special = compile_words(rom, max(DEPTHS))
    outputs = wire_words(rom, layout, special)
    hardware = {item['depth']: item for item in wiring(layout, ordinary, special, outputs)}
    keys = np.arange(COUNT)
    triples = np.column_stack(np.unravel_index(keys, (SIZE,) * 3))
    indexed, probes = indexed_words(rom, ordinary, special).query(triples)
    dense, _ = direct(rom)
    current = keys
    for lane in indexed.T:
        np.testing.assert_array_equal(lane, dense[current])
        current = (current % SIZE ** 2) * SIZE + lane
    banks = {}
    for depth in DEPTHS:
        image = assembly(layout, ordinary[:, :depth], outputs[:, :depth])
        if depth == max(DEPTHS):
            with np.load(PRIOR / 'image.npz', allow_pickle=False) as saved:
                for name, values in image.items():
                    np.testing.assert_array_equal(values, saved[name])
        straps = image['line_codes'][image['branch_to_line']]
        codes = select_words(branch, image['default_codes'], straps)[:, 0]
        banks[depth] = image['vocabulary'][codes]
        np.testing.assert_array_equal(banks[depth], indexed[:, :depth])
    entries = rom['sparse'][:, 0]
    serial_probes = np.full(COUNT, len(entries), dtype=int)
    serial_probes[entries] = np.arange(1, len(entries) + 1)
    return banks, hardware, probes, serial_probes, list(quiet_rows(layout, model))


def replay(alphabet, banks, probes, serial_probes, plans):
    prompts, serial, predict = replay_target(alphabet)
    previous = {int(item['depth']): item for item in rows(PRIOR / 'verification.csv', method='full')}
    summaries, details = [], []
    for plan in plans:
        issued = []

        def load(key, depth):
            issued.append(key)
            return banks[depth][key]

        tokens, records, requests = generate(prompts, LENGTH, predict, plan, load)
        np.testing.assert_array_equal(tokens, serial)
        np.testing.assert_array_equal(np.sort(issued), np.sort([key for group in requests for key in group]))
        for prompt, (record, keys) in enumerate(zip(records, requests)):
            record.update(indexed=int(probes[keys].sum()), scanned=int(serial_probes[keys].sum()))
            details.append(dict(route=plan.name, prompt=prompt, **record))
        sums = {field: int(sum(row[field] for row in records)) for field in records[0] if field != 'lag'}
        if plan.bank and plan.state == plan.recent == 'none':
            prior = previous[plan.depth]
            for field in ('rounds', 'windows', 'submitted', 'accepted', 'attempts', 'discarded'):
                if sums[field] != int(prior[field]):
                    raise ValueError(f'word reuse changed {field}')
        summaries.append(dict(route=plan.name, **asdict(plan), prompts=len(prompts),
                              cycles=sum(row['lag'] > 0 for row in records), wrong=int((tokens != serial).sum()), **sums))
    return summaries, details


def text_blocks(alphabet, bank, probes, serial_probes):
    """R118's adjacent known requests. Never copy a cycle across these independent calls."""
    visible, groups, _ = fresh(alphabet)
    pairs = np.load(TEXT / 'service/greedy_pairs.npy', allow_pickle=False).astype(int)
    states = np.column_stack((visible[:, 1:], pairs[:, 0]))
    keys = address(states[:, -3:])
    truth = pairs[:, 1]
    predictions = bank[keys, 0]
    blocks, aliases = [], []
    for block in np.unique(groups):
        ids = np.flatnonzero(groups == block)
        stores = {name: DraftStore(name) for name in POLICIES}
        facts = {name: dict(hits=0, tests=0, steps=0, loads=0, scanned=0, indexed=0, wrong_if_trusted=0)
                 for name in stores}
        exact = content = matched = bank_matched = 0
        for position, index in enumerate(ids):
            current = states[index]
            past = ids[max(0, position - CAPACITY):position]
            same = past[(states[past] == current).all(axis=1)]
            if len(same):
                exact += 1
                if (truth[same] != truth[index]).any():
                    raise ValueError('same complete state gave different greedy targets')
            lag, _, _ = previous(current, 3, 'parallel')
            if lag:
                content += 1
                matched += int(repeat(current, lag, 1)[0] == truth[index])
                bank_matched += int(predictions[index] == truth[index])
            key = int(keys[index])
            for name, store in stores.items():
                stats = facts[name]
                prior, tests, steps = store.lookup(key)
                stats['tests'] += tests
                stats['steps'] += steps
                if prior is None:
                    stats['loads'] += 1
                    stats['scanned'] += int(serial_probes[key])
                    stats['indexed'] += int(probes[key])
                else:
                    stats['hits'] += 1
                    earlier = int(prior[0])
                    if predictions[earlier] != predictions[index]:
                        raise ValueError('draft cache collision')
                    if truth[earlier] != truth[index]:
                        stats['wrong_if_trusted'] += 1
                        if name == 'parallel' and not len(same) and len(aliases) < 8:
                            aliases.append(dict(block=block, prior=earlier, request=index, key=key,
                                                previous_id=truth[earlier], target_id=truth[index], draft_id=predictions[index],
                                                different_positions=(states[earlier] != current).sum()))
                store.remember(key, [index])
        for name, stats in facts.items():
            blocks.append(dict(block=block, policy=name, requests=len(ids), exact=exact, content=content,
                               content_right=matched, word_right_on_content=bank_matched,
                               correct=(predictions[ids] == truth[ids]).sum(), **stats))
    summary = []
    for name in POLICIES:
        group = [record for record in blocks if record['policy'] == name]
        totals = {key: sum(row[key] for row in group) for key in group[0] if key not in ('block', 'policy')}
        summary.append(dict(policy=name, distinct_states=len(np.unique(identities(states))),
                            distinct_keys=len(np.unique(keys)), **totals))
    return dict(text=summary, text_blocks=blocks, aliases=aliases)


def check_search(plans, details, text):
    groups = {plan.name: [] for plan in plans}
    for item in details:
        groups[item['route']].append(item)
    old = {(int(row['depth']), int(row['prompt'])): row for row in rows(PRIOR / 'prompts.csv', method='full')}
    for plan in plans:
        group = groups[plan.name]
        if plan.bank and plan.state == plan.recent == 'none':
            for record in group:
                earlier = old[plan.depth, record['prompt']]
                if any(record[key] != int(earlier[key]) for key in ('singles', 'rounds', 'accepted', 'submitted', 'windows')):
                    raise ValueError('a draft cache changed individual target calls')
        if 'serial' in plan.name:
            parallel = groups[plan.name.replace('serial', 'parallel')]
            if len(group) != len(parallel):
                raise ValueError('unmatched searches')
            for left, right in zip(group, parallel):
                if any(left[key] != right[key] for key in left if key != 'route' and not key.endswith(('_steps', '_tests'))):
                    raise ValueError('serial and parallel searches disagree')
    serial, parallel = (next(row for row in text if row['policy'] == policy) for policy in ('serial', 'parallel'))
    if any(serial[key] != parallel[key] for key in serial if key not in ('policy', 'tests', 'steps')):
        raise ValueError('text cache search disagreement')
    if any(row['correct'] != 28521 or row['requests'] != row['hits'] + row['loads'] for row in text):
        raise ValueError('changed R118 text answers')


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R138 dependency: {name}')
    return [inventory, PRIOR / 'image.npz', TEXT / 'service/greedy_pairs.npy', Path(__file__),
            ROOT / 'analysis/cassette_reuse.py', ROOT / 'analysis/cassette_reuse_cost.py',
            ROOT / 'analysis/cassette_reuse_host.py', ROOT / 'simulations/cassette_reuse.py',
            ROOT / 'tests/test_cassette_reuse.py', ROOT / 'docs/CASSETTE_REUSE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_REUSE_TIMING_PROTOCOL.md', ROOT / 'docs/CASSETTE_REUSE_HOST_PROTOCOL.md']


def study():
    alphabet, rom, _ = frozen()
    banks, hardware, probes, serial_probes, quiet = selectors(rom)
    plans = list(routes())
    summaries, details = replay(alphabet, banks, probes, serial_probes, plans)
    text = text_blocks(alphabet, banks[8], probes, serial_probes)
    check_search(plans, details, text['text'])
    bills = list(ledger(summaries, hardware))
    files = dict(verification=summaries, prompts=details, coast=quiet, hardware=list(hardware.values()), **text,
                 costs=bills, limits=list(crossovers(summaries, bills)), uncertainty=list(paired(plans, details, hardware)))
    files.update(benchmark(alphabet, rom, banks[8], details))
    return files


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    focus = [('Greedy', 'local_0_none_none_none', 'local'),
             ('Greedy + exact state', 'local_0_none_parallel_none', 'local'),
             ('Eight guesses', 'word_8_none_none_none', 'aperture_code'),
             ('Last word', 'word_8_last_none_none', 'aperture_code'),
             ('Last word + exact state', 'word_8_last_parallel_none', 'aperture_code'),
             ('History only + exact state', 'local_8_none_parallel_parallel', 'local'),
             ('History + state + junction', 'word_8_none_parallel_parallel', 'aperture_code'),
             ('History + state + wired', 'word_8_none_parallel_parallel', 'wired_code')]
    work = {row['route']: row for row in files['verification']}
    warm = {(row['route'], row['device']): row for row in files['costs'] if not row['qualify']}
    records = [warm[name, device] for _, name, device in focus]
    rounds = [work[name]['rounds'] for _, name, _ in focus]
    totals = np.array([row['ms_per_id'] for row in records])
    slots = np.array([row['slot_ms'] / work[row['route']]['tokens'] for row in records])
    ticks = np.arange(len(focus))
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 5.9), width_ratios=(1, 1.45), layout='constrained')
    calls = left.barh(ticks, rounds, color='#36658b', height=.63)
    left.bar_label(calls, padding=4)
    left.set_yticks(ticks, [label for label, _, _ in focus])
    left.set(xlim=(0, 5350), title='Target round trips', xlabel='Dependent model calls')
    right.barh(ticks, totals - slots, height=.63, color='#007a66', label='Target and control')
    right.barh(ticks, slots, left=totals - slots, height=.63, color='#d87536', label='Physical slot')
    for tick, total, slot, row in zip(ticks, totals, slots, records):
        if slot > 0:
            right.text(total - slot / 2, tick, f"{row['slots']} slots", ha='center', va='center', fontsize=9)
        right.text(total + .02, tick, f'{total:.3f}', va='center')
    right.set_yticks([])
    right.set(xlim=(0, 1.42), title='Modeled time per verified ID', xlabel='ms / ID, no overlap')
    right.legend(loc='upper center', bbox_to_anchor=(.5, -.12), ncol=2, frameon=False)
    for axis in (left, right):
        axis.invert_yaxis()
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x', alpha=.15)
    fig.suptitle('Known 72-prompt replay   |   Same 4,608 IDs, different waits', fontsize=14)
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
    plot(folder / 'trips.png', files)
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()},
                    addresses=COUNT, numpy=np.__version__, torch=torch.__version__, matplotlib=matplotlib.__version__,
                    python=platform.python_version(), system=platform.system(), machine=platform.machine(),
                    torch_threads=torch.get_num_threads(), measured_host_only=[name for name in files if name.startswith('cpu_')])
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R138; hashes', len(inputs), len(manifest['outputs']))
    print('schedules / prices', len(files['verification']), len(files['costs']))
    for row in files['cpu_lookup']:
        if row['run'] == 0:
            print(row['method'], 'warm CPU median / p95 ns', row['median_ns'], row['p95_ns'])
    for row in files['cpu_summary']:
        print(row['route'], 'rounds / windows / CPU ms per ID', row['rounds'], row['windows'], round(row['ms_per_id'], 6))


if __name__ == '__main__':
    main()