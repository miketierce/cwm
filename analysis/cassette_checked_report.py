"""R54. Audit checked phase updates and charge attempted work, including failed retries."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_checked_study import BASE, BLOCKS, COUNT, GROUP, LENGTH, METHOD, SEEDS
from analysis.cassette_continuous_study import BASE as PREVIOUS
from analysis.cassette_continuous_study import MIXER, ROOT, load
from analysis.cassette_execution_report import FAST, PRIMARY, rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from simulations.cassette_checked import BITS, MASK, POLICIES
from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


def verify_blocks(base):
    digital = rows(base / 'streams/digital.csv')
    starts = {}
    for number, row in enumerate(digital):
        index = int(row['index'])
        if not index % LENGTH:
            phase = int(row['initial'])
        expected = phase + int(row['step']) + int(row['fine'])
        if index != number % COUNT or expected != int(row['output']):
            raise ValueError('digital reference mismatch')
        starts[row['seed'], index] = row
        phase = expected & MASK
    if len(starts) != COUNT * len(SEEDS):
        raise ValueError('incomplete digital reference')

    records = rows(base / 'streams/blocks.csv')
    for number, row in enumerate(records):
        index, trigger = int(row['index']), int(row['trigger'])
        original = starts[row['seed'], index]
        if index != trigger // LENGTH * LENGTH + number % LENGTH:
            raise ValueError('incomplete example block')
        if not number % LENGTH:
            phase = int(original['initial'])
        if phase != int(row['phase']) or any(original[name] != row[name] for name in ('initial', 'step', 'fine')):
            raise ValueError('unexpected phase or command')
        scenario, policy = row['scenario'], row['policy']
        invalid = phase >= 0 and (scenario == 'broken' or (scenario != 'clean' and original['scheduled'] == 'True'))
        if str(invalid) != row['invalid'] or row['expected'] != original['output']:
            raise ValueError('incorrect fault or target annotation')
        enabled = phase >= 0
        output = -1
        for name, suffix in (('first', ''), ('second', '_again')):
            answer = int(row[name])
            check = (phase + int(row['step']) + int(row['fine']) - answer) % 5 if enabled else -1
            if (answer >= 0) != enabled or check != int(row['remainder' + suffix]):
                raise ValueError('attempt or remainder mismatch')
            if enabled:
                enabled = ((policy in ('level', 'both') and row['warned' + suffix] == 'True')
                           or (policy in ('residue', 'both') and check != 0))
                if not enabled:
                    output = answer
        if output != int(row['output']):
            raise ValueError('retry used an unavailable indication')
        if index == trigger:
            missed = invalid and (int(row['second']) < 0 or scenario in ('repeated', 'broken'))
            reasons = dict(rejected=phase >= 0 and output < 0, wrong=output >= 0 and output != int(row['expected']),
                           missed_right=missed and output == int(row['expected']))
            if not reasons[row['reason']]:
                raise ValueError('invalid example trigger')
        phase = output & MASK if output >= 0 else -1
    if not records or len(records) % LENGTH:
        raise ValueError('truncated example blocks')
    return len(records)


def direct_history(bank, sample, seed, rms):
    """Replay by age from a list of emitted echoes, not the batched rolling field."""
    size = HISTORY + 2 * BITS * COUNT
    random = np.random.default_rng(seed + 10000)
    gain = random.uniform(.9, 1.1, (size, 3))
    drive = gain * np.exp(2j * np.pi * bank.frequency * 1e-6 * random.standard_normal((size, 3)) * rms)
    noise = phasor_noise(random, size, bank.quiet)
    echo = np.empty(size, complex)
    powers = sample.lane.decay ** np.arange(size)
    frame = 0

    def read(bits, draw, late=False):
        nonlocal frame
        turn = frame % 4
        terms = sample.maps[METHOD][:, turn, np.arange(3), list(bits)]
        now, echo[frame] = terms @ (drive[draw] * [1, 1, int(not late)])
        value = now + np.dot(echo[:frame], powers[:frame][::-1]) + noise[draw]
        frame += 1
        return (value * (-1j) ** turn * sample.lane.axis).real / sample.lane.cutoff

    for index, bits in enumerate(random.integers(2, size=(HISTORY, 3))):
        read(bits, index)
    return read


def collisions(base):
    cases = rows(base / 'streams/cases.csv', path='plate', scenario='deadline', policy='residue')
    samples = {(bank.window, item.edge, item.capture, item.tail): (bank, item)
               for bank, observations, _ in load()[0] for item in observations}
    details = []
    frames = 0
    for case in cases:
        if not int(case['wrong']):
            continue
        key = case['window'], case['edge'], int(case['capture']), float(case['tail'])
        seed = int(case['seed'])
        read = direct_history(*samples[key], seed, float(case['rms_us']))
        labels = {name: case[name] for name in ('window', 'edge', 'capture', 'tail', 'seed', 'rms_us')}
        counts = dict(issued=0, retries=0, wrong=0, inherited=0, rejected=0, first_wrong=0, retry_wrong=0)
        for row in rows(base / 'streams/digital.csv', seed=seed):
            index = int(row['index'])
            if not index % LENGTH:
                phase = int(row['initial'])
            if phase < 0:
                continue
            step, fine = int(row['step']), int(row['fine'])
            event = (seed - SEEDS[0]) * BLOCKS + index // LENGTH
            history = []
            counts['issued'] += 1
            for trial in range(2):
                word, carry = 0, fine
                decisions = []
                for bit in range(BITS):
                    inputs = (phase >> bit & 1, step >> bit & 1, carry)
                    late = trial == 0 and row['scheduled'] == 'True' and bit == 1 + event % 7
                    draw = HISTORY + BITS * (2 * index + trial) + bit
                    reading = read(inputs, draw, late)
                    count = int(np.searchsorted([-2., 0., 2.], reading))
                    delta = (count - sum(inputs)) << bit
                    decisions.append(dict(bit=bit, carry=carry, late=late, reading=reading,
                                          required=sum(inputs), decoded=count, delta=delta))
                    word |= (count & 1) << bit
                    carry = count >> 1
                word |= carry << BITS
                frames += BITS
                error = word - (phase + step + fine)
                if sum(item['delta'] for item in decisions) != error:
                    raise ValueError('bit errors do not telescope to the word error')
                counts['retry_wrong' if trial else 'first_wrong'] += int(error != 0)
                reject = word % 5 != (phase % 5 + step % 5 + fine) % 5
                history.extend(dict(**labels, index=index, phase=phase, step=step, fine=fine, attempt=trial + 1,
                                    **item, word=word, error=error, reject=reject) for item in decisions)
                if not reject:
                    if error:
                        details.extend(history)
                    wrong = word != int(row['output'])
                    counts['wrong'] += int(wrong)
                    counts['inherited'] += int(wrong and not error)
                    phase = word & MASK
                    break
                if not trial:
                    counts['retries'] += 1
            else:
                counts['rejected'] += 1
                phase = -1
        if any(total != int(case[name]) for name, total in counts.items()):
            raise ValueError(f'direct reconstruction disagrees for {key}: {counts}')
    return details, frames


def timing():
    corners = rows(PREVIOUS / 'switch/corners.csv', method=METHOD, epochs='split', dead_ticks=32)
    bounds = rows(PREVIOUS / 'gap/bounds.csv', method=METHOD, idle=0)
    for corner in corners:
        window, path, limit = (corner[name] for name in ('window', 'path', 'source_us'))
        cases = [row for row in bounds if (row['window'], row['path'], row['limit_us']) == (window, path, limit)]
        gate = int(np.ceil(float(corner['gate_us']) * TICKS_PER_US))
        center = int(corner['outer_ticks']) - gate
        half = int(corner['dead_ticks']) // 2
        yield dict(window=window, path=path, bound_us=limit, models=len(cases),
                   separated=sum(row['separated'] == 'True' for row in cases),
                   worst_mv=min(float(row['slack_mv']) for row in cases), spare_ticks=corner['spare_ticks'],
                   shared_ok=corner['shared_ok'], independent_ok=corner['independent_ok'],
                   earliest_break_ticks=center - half, earliest_make_ticks=center + half,
                   residue_slack_ticks=center + half - (BITS + 1))


def charge(labels, requested, attempts, exact, clock=None):
    """Count commanded work. A missing pulse does not refund its scheduling cost."""
    policy = labels['policy']
    digital = policy == 'serial'
    level = policy in ('level', 'both')
    residue = policy in ('residue', 'both')
    checked = level or residue
    frames = 0 if digital else BITS * attempts
    counter = 0 if digital else int(float(clock['counter_ticks_per_byte']))
    check_ticks = BITS * int(residue) + int(checked)
    service_ticks = counter + check_ticks + BITS * int(digital)
    service_ms = service_ticks / (1000 * TICKS_PER_US)
    return dict(**labels, requested=requested, attempts=attempts, exact=exact,
                full_adder_steps=BITS * attempts if digital else 0,
                counter_ticks=counter * attempts, frames=frames, selections=3 * frames,
                projections=frames, integrated_cycles=4 * frames, level_comparisons=3 * frames,
                warning_comparisons=6 * frames * int(level), residue_steps=frames * int(residue),
                check_ticks=check_ticks * attempts, table_bits=0 if digital else int(clock['table_bits']),
                counter_bits=0 if digital else int(clock['phase_bits']),
                input_bits=17, result_bits=9, check_bits=3 * int(residue) + int(level) + 2 * int(checked),
                attempt_ms=service_ms, budgeted_ms=service_ms * (1 + int(checked)),
                total_ms=service_ms * attempts, ms_per_exact=service_ms * attempts / exact if exact else None)


def costs(base):
    total = len(SEEDS) * COUNT
    yield charge(dict(window='direct', path='digital', rms_us=None, scenario='clean', policy='serial'),
                 total, total, total)
    counters = {(row['window'], row['path']): row for row in rows(PREVIOUS / 'counter.csv', policy='clean')}
    for row in rows(base / 'streams/summary.csv'):
        labels = {name: row[name] for name in GROUP}
        clock = counters[row['window'], row['path']]
        attempts = int(row['issued']) + int(row['retries'])
        if int(row['requested']) != int(row['exact']) + int(row['wrong']) + int(row['inhibited']) + int(row['rejected']):
            raise ValueError('unaccounted request')
        yield charge(labels, int(row['requested']), attempts, int(row['exact']), clock)


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, gold, grey = '#143641', '#007869', '#b14420', '#ae7113', '#617785'
    summary = rows(base / 'streams/summary.csv', window=PRIMARY, path='plate', rms_us=.5)
    selected = {(row['scenario'], row['policy']): row for row in summary}
    labels = ('Blind', 'Level', 'Mod 5', 'Both')
    positions = np.arange(len(labels))
    figure, axes = plt.subplots(2, 2, figsize=(13.5, 8.4), layout='constrained')
    figure.suptitle('Checked phase updates  |  Archived response models, not hardware', fontsize=17, color=ink)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.grid(axis='y', alpha=.18)
        axis.set_axisbelow(True)
        axis.tick_params(colors=ink)
    for axis, numerator, denominator, title, maximum in (
            (axes[0, 0], 'wrong', 'requested', 'A   Wrong outputs / requests', 42),
            (axes[0, 1], 'missed', 'invalid', 'B   Invalid attempts accepted / injected', 118)):
        for column, (fault, name, color) in enumerate((('missing', 'Missing pulse', teal),
                                                       ('reference', 'Reference', gold),
                                                       ('deadline', 'Late carry', rust))):
            group = [selected[fault, policy] for policy in POLICIES]
            values = [100 * int(row[numerator]) / int(row[denominator]) for row in group]
            bars = axis.bar(positions + .26 * (column - 1), values, .24, color=color, label=name)
            axis.bar_label(bars, fmt='%.1f', fontsize=9, padding=3, color=ink)
        axis.set(xticks=positions, xticklabels=labels, ylabel='Percent', ylim=(0, maximum))
        axis.set_title(title + '  |  73.73 kHz, 0.5 us RMS', loc='left', color=ink, fontsize=12)
        axis.legend(frameon=False, fontsize=9, loc='upper right', ncol=3)

    repeat = [selected['repeated', policy] for policy in POLICIES]
    axis = axes[1, 0]
    bottom = np.zeros(len(labels))
    for name, fields, color in (('Exact', ('exact',), teal), ('Wrong', ('wrong',), rust),
                                ('Withheld', ('rejected', 'inhibited'), grey)):
        values = [100 * sum(int(row[key]) for key in fields) / int(row['requested']) for row in repeat]
        bars = axis.bar(positions, values, .65, bottom=bottom, label=name, color=color)
        axis.bar_label(bars, labels=[f'{value:.1f}' if value > 5 else '' for value in values],
                       label_type='center', color='white', fontsize=10)
        bottom += values
    axis.set(xticks=positions, xticklabels=labels, ylabel='Percent of requests', ylim=(0, 119))
    axis.set_title('C   Missing again on retry  |  73.73 kHz, 0.5 us RMS', loc='left', color=ink, fontsize=12)
    axis.legend(frameon=False, ncol=3, loc='upper right')

    block = rows(base / 'streams/blocks.csv', window=FAST, path='plate', rms_us=.5,
                 scenario='deadline', policy='residue', reason='wrong')
    indices = [int(row['index']) for row in block]
    errors = [(int(row['output']) - int(row['expected'])) & MASK for row in block]
    trigger = int(block[0]['trigger'])
    first = next(row for row in block if int(row['index']) == trigger)
    axis = axes[1, 1]
    axis.bar(indices, errors, color=[rust if index == trigger else grey for index in indices])
    axis.set(xticks=indices, xlabel='Update within stream', ylabel='Phase error (mod 256)', ylim=(0, 88))
    axis.set_title('D   A retry passes mod 5  |  105.09 kHz, 0.5 us RMS', loc='left', color=ink, fontsize=12)
    axis.text(.02, .91, f"{first['first']} rejected; {first['second']} accepted instead of {first['expected']}",
              color=ink, transform=axis.transAxes)
    axis.text(trigger + 1, 64, 'One wrong phase feeds 11 later updates', color=ink)
    figure.savefig(base / 'checked.png', dpi=150)
    plt.close(figure)


def inventory(base):
    manifest = base / 'streams/manifest.json'
    data = json.loads(manifest.read_text())
    inputs = {**data['hashes'], **data['captures'], str((MIXER / 'tail/timing.csv').relative_to(ROOT)): data['schedule_sha256']}
    previous = PREVIOUS / 'inventory.json'
    original = json.loads(previous.read_text())['outputs']
    for name in ('counter.csv', 'gap/bounds.csv', 'switch/corners.csv'):
        inputs[str((PREVIOUS / name).relative_to(ROOT))] = original[name]
    for name, expected in inputs.items():
        if file_hash(ROOT / name) != expected:
            raise ValueError(f'changed input: {name}')
    for source in (Path(__file__), previous, ROOT / 'analysis/cassette_execution_report.py',
                   ROOT / 'analysis/cassette_history_study.py', ROOT / 'tests/test_cassette_checked.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    outputs = {'streams/manifest.json': file_hash(manifest)}
    for name, count in data['files'].items():
        path = base / 'streams' / name
        if len(rows(path)) != count:
            raise ValueError(f'unexpected record count: {name}')
        outputs[str(path.relative_to(base))] = file_hash(path)
    return dict(inputs=inputs, outputs=outputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    for name in ('inventory.json', 'checked.png', 'timing.csv', 'costs.csv', 'collision.csv'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    examples = verify_blocks(base)
    decisions, frames = collisions(base)
    tables = {'costs.csv': list(costs(base)), 'timing.csv': list(timing()), 'collision.csv': decisions}
    plot(base)
    for name, records in tables.items():
        write_table(base / name, records)
    for name in (*tables, 'checked.png'):
        record['outputs'][name] = file_hash(base / name)
    record['audit'] = dict(example_updates=examples, reconstructed_frames=frames)
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()