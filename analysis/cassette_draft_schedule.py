"""R116. Treat a verified draft miss as a request for one ordinary target step."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_complement import OUTPUT as ENERGY
from analysis.cassette_draft import BASE, CONTEXT, traces
from analysis.cassette_draft_decode import propose
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_return_stress import ROOT


PROTOCOL = ROOT / 'docs/CASSETTE_DRAFT_RECOVERY_PROTOCOL.md'


def schedule(prompt, serial, rom, method, recover):
    """Replay from confirmed prefixes only; the speculative successor never enters this transcript."""
    size = len(rom['direct1'])
    late = method == 'difference'
    history = np.concatenate((prompt, serial)).astype(int)
    contexts = np.lib.stride_tricks.sliding_window_view(history, CONTEXT)
    guesses = propose(rom, method, contexts[:-1])
    cursor = attempts = accepted = singles = recoveries = 0
    prefetched = active = used = after_miss = missed_again = 0
    previous_miss = False
    prepared = set()

    def lanes(index):
        _, normal, exception = rom['late'][index]
        return bin(int(normal ^ exception)).count('1')

    while cursor < len(serial):
        remaining = len(serial) - cursor
        first, last, arriving = contexts[cursor, -3:]
        early = first * size + last
        rejected_key = last * size + arriving
        single = cursor == 0 or remaining == 1 or (recover and previous_miss)
        upcoming = set()
        if late:
            if not single:
                if early not in prepared:
                    raise ValueError('late guess was not prepared')
                used += lanes(early)
            if remaining >= 3 and (single or not recover):
                upcoming.add(rejected_key)
            if not single and remaining >= 4:
                upcoming.add(arriving * size + guesses[cursor])
            prefetched += len(upcoming)
            active += sum(lanes(index) for index in upcoming)
            prepared = upcoming
        if single:
            recoveries += int(previous_miss and remaining > 1)
            singles += 1
            cursor += 1
            previous_miss = False
        else:
            match = bool(guesses[cursor] == serial[cursor])
            after_miss += int(previous_miss)
            missed_again += int(previous_miss and not match)
            attempts += 1
            accepted += int(match)
            cursor += 1 + int(match)
            previous_miss = not match
    if singles + attempts + accepted != len(serial) or used > active:
        raise ValueError('inconsistent service schedule')
    return dict(method=method, policy='recover' if recover else 'continuous', tokens=len(serial),
                singles=singles, attempts=attempts, accepted=accepted, rejected=attempts - accepted,
                rounds=singles + attempts, windows=singles + 2 * attempts, recoveries=recoveries,
                after_miss=after_miss, missed_again=missed_again, prefetched=prefetched,
                active=active, used=used, wasted=active - used)


def schedules(base):
    baseline = {(row['method'], int(row['prompt'])): row for row in rows(base / 'draft/prompts.csv')}
    with np.load(base / 'target/answers.npz', allow_pickle=False) as saved:
        stream = dict(traces(saved))['rollout']
    with np.load(base / 'draft/rom.npz', allow_pickle=False) as saved:
        rom = dict(saved)
    prompts = stream.visible[::64]
    serial = np.column_stack((stream.arriving, stream.target)).reshape(len(prompts), -1)
    for method in ('difference', 'sparse'):
        for recover in (False, True):
            for index, prompt in enumerate(prompts):
                costs = schedule(prompt, serial[index], rom, method, recover)
                if not recover:
                    prior = baseline[method, index]
                    for field in costs.keys() & prior.keys() - {'method'}:
                        if costs[field] != int(prior[field]):
                            raise ValueError(f'changed {method} schedule: {index} {field}')
                yield dict(prompt=index, **costs)


def summarize(records):
    for method in ('difference', 'sparse'):
        for policy in ('continuous', 'recover'):
            selected = [row for row in records if (row['method'], row['policy']) == (method, policy)]
            numeric = [key for key in selected[0] if key not in ('prompt', 'method', 'policy')]
            counts = {name: sum(int(row[name]) for row in selected) for name in numeric}
            yield dict(method=method, policy=policy, **counts,
                       pair_cost_limit=(counts['tokens'] - counts['singles']) / counts['attempts'])


def incremental(summary, components, efficiency):
    """Input nJ additional to the identical table, match, output and verification schedule."""
    banks = 2 if summary['policy'] == 'continuous' else 1
    slots = summary['rounds']
    provisioned = slots * banks * 7
    driven = summary['active']
    observed = summary['used']
    if not 0 <= observed <= driven <= provisioned:
        raise ValueError('impossible lane occupancy')
    reference = slots * float(components['reference']['input_nj'])
    charges = {}
    for block in ('phase_gate', 'driver', 'acquisition', 'projection_decision'):
        events = driven if block in ('phase_gate', 'driver') else observed
        row = components[block]
        charges[block] = (float(row['static_nj']) * provisioned + float(row['dynamic_nj']) * events) / efficiency
    terminal = driven * float(components['terminal']['input_nj'])
    calibration = provisioned * float(components['calibration']['input_nj'])
    credit = slots * 7 * float(components['xor']['input_nj'])
    extra = reference + sum(charges.values()) + calibration + terminal - credit
    return dict(policy=summary['policy'], lanes=banks * 7, provisioned=provisioned, driven=driven,
                observed=observed, reference_nj=reference, **{name + '_nj': cost for name, cost in charges.items()},
                calibration_nj=calibration, terminal_nj=terminal, selector_credit_nj=credit,
                additional_nj=extra, extra_nj_per_token=extra / summary['tokens'],
                additional_rom_rows=summary['prefetched'] - summary['attempts'])


def inventory(base):
    inputs, outputs = {}, {}
    for stage in ('target', 'draft'):
        manifest = base / stage / 'manifest.json'
        record = json.loads(manifest.read_text())
        inputs.update(record['inputs'])
        outputs.update({stage + '/' + name: digest for name, digest in record['outputs'].items()})
        outputs[stage + '/manifest.json'] = file_hash(manifest)
        for name, digest in record.get('target', {}).items():
            if outputs['target/' + name] != digest:
                raise ValueError('target changed after scoring')
    for path in (Path(__file__), PROTOCOL, ROOT / 'tests/test_cassette_draft_schedule.py', ENERGY / 'inventory.json'):
        inputs[str(path.relative_to(ROOT))] = file_hash(path)
    prior = json.loads((ENERGY / 'inventory.json').read_text())
    for name in ('energy/components.csv', 'energy/manifest.json'):
        inputs[str((ENERGY / name).relative_to(ROOT))] = prior['outputs'][name]
    for root, files in ((ROOT, inputs), (base, outputs)):
        for name, digest in files.items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed input: {name}')
    return dict(inputs=inputs, outputs=outputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    folder = base / 'schedule'
    if folder.exists() or (base / 'inventory.json').exists():
        parser.error('use a fresh draft run')
    record = inventory(base)
    programs = list(schedules(base))
    totals = list(summarize(programs))
    energy = json.loads((ENERGY / 'energy/manifest.json').read_text())
    components = {row['block']: row for row in rows(ENERGY / 'energy/components.csv', workload='balanced')
                  if row['path'] in ('xor', 'packet')}
    costs = [incremental(row, components, energy['efficiency']) for row in totals if row['method'] == 'difference']
    files = dict(prompts=programs, totals=totals, differential=costs)
    folder.mkdir(parents=True, exist_ok=False)
    for name, table in files.items():
        path = folder / (name + '.csv')
        write_table(path, table)
        record['outputs'][str(path.relative_to(base))] = file_hash(path)
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print('inputs/outputs', len(record['inputs']), len(record['outputs']))
    for row in totals + costs:
        print(row)


if __name__ == '__main__':
    main()