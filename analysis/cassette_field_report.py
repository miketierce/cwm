"""Audit the carry histories, compare the same feedback streams and publish R55-R62."""

import argparse
import json
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import MIXER, ROOT, load
from analysis.cassette_difference import BASE, BITS, SHORT, WEIGHTS, literal, original
from analysis.cassette_difference_programs import ARMS, SEEDS, cascade, inputs, reference
from analysis.cassette_execution_report import FAST, PRIMARY, rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_timed_programs import JITTER, SEEDS as PREVIOUS, cascade as plain_program
from simulations.cassette_field_carry import METHOD, OFFSET
from simulations.cassette_gate import HISTORY
from simulations.cassette_timed_logic import MAJORITY, TRIPLES


STAGES = ('pairs', 'quiet', 'programs', 'unread', 'cascade', 'timing', 'instructions', 'nomination',
          'window', 'difference', 'feedback')


def paired(bank, samples, clocks, base):
    plate = np.array([sample.edge != 'filter' for sample in samples])
    for stage, seeds in (('instructions', PREVIOUS), ('feedback', SEEDS)):
        totals = defaultdict(lambda: np.zeros((2, 2, len(ARMS)), int))
        for seed in seeds:
            _, *work = inputs(seed)
            before = plain_program(bank, clocks, work, 2, seed)
            after = cascade(bank, clocks, work, seed)
            np.testing.assert_array_equal(before[:, :, :, 0], after[:, :, :, ARMS.index('plain')])
            expected = reference(*work)
            wrong = (after != expected[:, :, None, None, None])[..., plate]
            totals['stages'][0] += wrong.sum(axis=(0, 1, 4))
            totals['words'][0] += wrong.any(axis=1).sum(axis=(0, 3))
            totals['final'][0] += wrong[:, -1].sum(axis=(0, 3))
            totals['stages'][1] += expected.size * plate.sum()
            totals['words'][1] += len(expected) * plate.sum()
            totals['final'][1] += len(expected) * plate.sum()
        for jitter, rms in enumerate(JITTER):
            original_rows = rows(base / stage / 'summary.csv', window=FAST, path='plate', idle=1, task='program', rms_us=rms)
            for arm in ('plain', 'opposite', 'mean', 'low', 'high'):
                index = ARMS.index(arm)
                result = dict(stream=stage, rms_us=rms, arm=arm)
                for name, counts in totals.items():
                    result[name], result[name + '_wrong'] = counts[1, jitter, index], counts[0, jitter, index]
                if stage == 'feedback' or arm == 'plain':
                    tag = 'timed' if stage == 'instructions' else arm
                    saved, = [row for row in original_rows if row['arm'] == tag]
                    for src, dst in (('errors', 'stages_wrong'), ('final_errors', 'final_wrong'), ('wrong_words', 'words_wrong')):
                        if int(saved[src]) != result[dst]:
                            raise ValueError(f'paired replay mismatch: {stage} {tag} {src}')
                yield result


def rescue(bank, samples, clocks, base):
    """Replay every R59 limiting drive under the fixed correction, not just R62's own extrema."""
    from simulations.cassette_timed_logic import witness

    cases = rows(base / 'timing/cases.csv', window=FAST, path='plate', idle=1, model='recorded', limit_us=.25)
    observations = {(sample.edge, sample.capture, sample.tail): (sample, clock)
                    for sample, clock in zip(samples, clocks) if sample.edge != 'filter'}
    if len(cases) != len(observations):
        raise ValueError('incomplete hard-corner control')
    for row in cases:
        sample, clock = observations[row['edge'], int(row['capture']), float(row['tail'])]
        delay, turn, code = (int(row[name]) for name in ('read_cycles', 'turn', 'triple'))
        target = int(TRIPLES[code, 2] if delay else MAJORITY[code])
        bits, drives, _, _ = witness(clock, bank.frequency, .25, bank.quiet, sample.lane.cutoff,
                                     delay // SHORT, turn, code, target)
        first, second = literal(clock, turn, bits, drives)
        sign = 2 * target - 1
        shift = sign * (3 * bank.quiet + OFFSET * sample.lane.cutoff)
        plain = (second if delay else first) - shift
        np.testing.assert_allclose(plain * sign, float(row['realized_mv']), atol=1e-8)
        corrected = plain - WEIGHTS['mean'] * (first + sign * 3 * bank.quiet) if delay else plain
        yield dict(edge=sample.edge, capture=sample.capture, tail=sample.tail, cycles=delay, turn=turn,
                   triple=code, expected=target, early_mv=first, late_mv=second, plain_mv=plain,
                   corrected_mv=corrected, plain_wrong=bool((plain > 0) != target),
                   corrected_wrong=bool((corrected > 0) != target))


def verify_bytes(base):
    records = rows(base / 'pairs/bytes.csv')
    schedules = rows(base / 'pairs/summary.csv')
    if len(records) != len(schedules) * (BITS + 1):
        raise ValueError('missing byte witnesses')
    for index, row in enumerate(schedules):
        group = records[index * (BITS + 1):(index + 1) * (BITS + 1)]
        carry = int(group[0]['first'])
        if carry != int(group[0]['second']):
            raise ValueError('illegal carry preset')
        for frame, item in enumerate(group):
            if frame:
                carry = (carry + int(item['first']) + int(item['second'])) >> 1
            if carry != int(item['expected']) or int(item['frame']) != frame:
                raise ValueError('bad byte history')
        signal = float(item['raw_mv']) + float(item['shift_mv'])
        np.testing.assert_allclose((2 * carry - 1) * signal, float(row['realized_mv']), atol=1e-8)
    return len(schedules)


def audit(base):
    bank, samples, _, _, groups = original()
    clocks = [clock for clock, _ in groups[1, BITS * SHORT]]
    comparisons = list(paired(bank, samples, clocks, base))
    challenge = list(rescue(bank, samples, clocks, base))
    details = dict(legal_bytes=verify_bytes(base), histories=len(challenge), history_length=HISTORY + 1,
                   wrong_before=sum(row['plain_wrong'] for row in challenge),
                   wrong_after=sum(row['corrected_wrong'] for row in challenge))
    return comparisons, challenge, details


def ablations():
    """Remove the earlier or current pair from a single legal transition, from rest."""
    for bank, samples, _ in load()[0]:
        for item in samples:
            terms = item.maps[METHOD]
            for slots, step in product(((0, 1), (0, 2), (1, 2)), range(4)):
                errors = np.zeros(3, int)
                for turn, (first, second, initial) in product(range(4), TRIPLES):
                    prior = terms[1, (turn - step) % 4, list(slots), initial].sum()
                    now = terms[0, turn, list(slots), [first, second]].sum()
                    axis = item.lane.axis * (-1j) ** turn
                    output = (axis * np.array([prior + now, now, prior])).real > 0
                    errors += output != (first + second + initial >= 2)
                if min(errors[1:]) == 0:
                    raise ValueError('a necessary carry input was not exercised')
                yield dict(window=bank.window, edge=item.edge, capture=item.capture, tail=item.tail,
                           pair='-'.join(map(str, slots)), step=step, transitions=32,
                           intact=errors[0], no_history=errors[1], no_current=errors[2])


def inventory(base):
    inputs_map, outputs = {}, {}
    nomination = file_hash(base / 'nomination/manifest.json')
    for stage in STAGES:
        manifest = base / stage / 'manifest.json'
        data = json.loads(manifest.read_text())
        if stage in ('window', 'difference') and data['nomination_sha256'] != nomination:
            raise ValueError('nomination changed after scoring')
        expected = {**data['hashes'], **data['captures']}
        if stage != 'nomination':
            expected[str((MIXER / 'tail/timing.csv').relative_to(ROOT))] = data['schedule_sha256']
        for name, digest in expected.items():
            if name not in inputs_map:
                inputs_map[name] = file_hash(ROOT / name)
            if inputs_map[name] != digest:
                raise ValueError(f'changed source for {stage}: {name}')
        for name, count in data['files'].items():
            table = base / stage / name
            if len(rows(table)) != count:
                raise ValueError(f'wrong record count: {name}')
            outputs[str(table.relative_to(base))] = file_hash(table)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), ROOT / 'analysis/cassette_execution_report.py',
                   ROOT / 'analysis/cassette_history_study.py', ROOT / 'analysis/cassette_continuous_report.py',
                   ROOT / 'tests/test_cassette_field_carry.py'):
        inputs_map[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs_map, outputs=outputs)


def plot(base, challenge):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, grey, gold = '#163e40', '#00776c', '#af4226', '#637481', '#9a6311'
    figure, axes = plt.subplots(2, 2, figsize=(14, 8.9), layout='constrained')
    figure.suptitle('When the carry changes its mind   |   Offline plate response models', color=ink, fontsize=17)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.grid(axis='y', alpha=.18)
        axis.set_axisbelow(True)
        axis.tick_params(colors=ink)
    axis = axes[0, 0]
    results = rows(base / 'quiet/summary.csv', window=PRIMARY, path='plate', limit_us=.25)
    for record in results:
        short = int(record['cycles']) == SHORT
        values = [float(record[f'depth_{index}_mv']) for index in range(9)]
        axis.plot(range(9), values, 'o-', color=teal if short else rust,
                  label='4 cycles' if short else '187 cycles', linewidth=2.3)
    axis.axhline(0, color=ink, lw=.9)
    axis.set(xlabel='Consecutive quiet commands after a write', ylabel='Worst signed margin (mV)',
             xticks=range(9), ylim=(-45, 375))
    axis.legend(frameon=False, loc='center right', title='Per quiet command')
    axis.set_title('A   Short silence keeps the sign   |   73.73 kHz', loc='left', color=ink)

    axis = axes[0, 1]
    tie, = rows(base / 'cascade/summary.csv', window=FAST, path='plate', idle=1, write='both',
                arm='unread', task='tie', rms_us=.25)
    lost = [100 * int(tie[f'errors_{code}']) / (int(tie['words']) / 8) for code in range(8)]
    bars = axis.bar(range(8), lost, color=[rust if value else grey for value in lost])
    axis.bar_label(bars, labels=[f'{value:.0f}%' for value in lost], padding=3, color=ink)
    axis.set(xticks=range(8), xticklabels=[f'{index:03b}' for index in range(8)], ylim=(0, 118),
             xlabel='Original three inputs; all eight higher pairs propagate', ylabel='Wrong majority (%)')
    axis.set_title('B   Only two triples flip   |   105.09 kHz, 0.25 us RMS', loc='left', color=ink)

    axis = axes[1, 0]
    line = np.array([-400., 400.])
    axis.plot(line, line / 3, color=ink, label='KEEP boundary: L = E/3')
    axis.axhline(0, color=grey, linestyle='--', label='Plain boundary: L = 0')
    for target, color, marker in ((0, rust, 'x'), (1, teal, 'o')):
        group = [item for item in challenge if item['expected'] == target]
        early = [(item['plain_mv'] - item['corrected_mv']) / WEIGHTS['mean'] for item in group]
        axis.scatter(early, [item['plain_mv'] for item in group], s=31, marker=marker,
                     color=color, label=f'Carry {target}', zorder=4)
    axis.set(xlabel='Early projection E with adverse noise (mV)', ylabel='Late L including offset (mV)')
    axis.set_title('C   Same 60 adverse histories   |   46 errors to zero', loc='left', color=ink)
    axis.legend(frameon=False, ncol=2, fontsize=9, loc='upper left')

    axis = axes[1, 1]
    cases = rows(base / 'difference/summary.csv', path='plate', limit_us=.25, mode='mean')
    for index, (name, color) in enumerate((('No idle', rust), ('One paid idle', teal))):
        group = sorted((item for item in cases if int(item['idle']) == index), key=lambda item: int(item['delay']))
        values = [float(item['margin_mv']) for item in group]
        bars = axis.bar(np.arange(len(group)) + (index - .5) * .36, values, width=.35, color=color, label=name)
        axis.bar_label(bars, fmt='%.1f', fontsize=9, color=ink, padding=3)
    axis.axhline(0, color=ink, lw=1)
    axis.set(xticks=range(4), xticklabels=['32', '36', '40', '44'], ylim=(-109, 35),
             xlabel='Late projection end (cycles after drive)', ylabel='Joint worst margin (mV)')
    axis.legend(loc='upper right', frameon=False, ncol=2, fontsize=9)
    axis.set_title('D   Timing still matters   |   105.09 kHz, hard +/-0.25 us', loc='left', color=ink)
    figure.savefig(base / 'carry.png', dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    files = ('paired.csv', 'rescued.csv', 'ablations.csv', 'carry.png')
    for name in (*files, 'inventory.json'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    comparisons, challenge, details = audit(base)
    transitions = list(ablations())
    plot(base, challenge)
    for name, table in zip(files[:3], (comparisons, challenge, transitions)):
        write_table(base / name, table)
    for name in files:
        record['outputs'][name] = file_hash(base / name)
    record['audit'] = dict(**details, transition_controls=len(transitions))
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()