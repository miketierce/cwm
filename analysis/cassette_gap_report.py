"""Audit R68-R76 and visualize the information left in a failed cancellation."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import MIXER
from analysis.cassette_execution_report import rows
from analysis.cassette_gap_study import BASE, LIMIT, READ, ROOT, assemble, load
from analysis.cassette_mixer_challenge import file_hash
from simulations.cassette_gap_order import MIXED, RATIO, TOLERANCE
from simulations.cassette_gap_read import OFFSET, SLOTS, TRIPLES, arc, extremes


STAGES = ('gap', 'feedback', 'overlap', 'replay', 'order', 'table', 'programs', 'reversal', 'winner', 'priority')


def inventory(base):
    inputs, outputs = {}, {}
    schedule = str((MIXER / 'tail/timing.csv').relative_to(ROOT))
    for stage in STAGES:
        folder = base / stage
        manifest = folder / 'manifest.json'
        data = json.loads(manifest.read_text())
        for name, digest in {**data['hashes'], **data['captures'], schedule: data['schedule_sha256']}.items():
            if name not in inputs:
                inputs[name] = file_hash(ROOT / name)
            if inputs[name] != digest:
                raise ValueError(f'{stage} input changed: {name}')
        for name, count in data['files'].items():
            if len(rows(folder / name)) != count:
                raise ValueError(f'{stage} count changed: {name}')
            outputs[str((folder / name).relative_to(base))] = file_hash(folder / name)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), ROOT / 'tests/test_cassette_gap_read.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs, outputs=outputs)


def projections(base):
    """Check the sign on equal pairs as well as their absolute distance from the threshold."""
    bank, samples, methods, _, rate, clocks = load()
    gaps = assemble(bank, samples, methods, rate, clocks, (READ,))[READ]
    cases = rows(base / 'order/cases.csv')
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    points = []
    for sample, gap, case in zip(samples, gaps, cases):
        level = sample.lane.cutoff
        guard = 3 * bank.quiet + OFFSET * level
        low, high = extremes(gap, angle, arc(2.), True)
        equal = np.where(TRIPLES[:, 0], low, -high)[..., ~MIXED].min() - guard - RATIO * (1 + TOLERANCE) * level
        mixed = RATIO * (1 - TOLERANCE) * level - guard - np.maximum(-low, high)[..., MIXED].max()
        np.testing.assert_allclose([equal, mixed], [float(case['equal_mv']), float(case['mixed_mv'])], atol=1e-8, rtol=0)
        raw = gap.current[..., SLOTS, TRIPLES].sum(axis=-1)
        np.testing.assert_array_equal(raw[..., ::2], raw[..., 1::2])
        if sample.edge != 'filter' and sample.tail == 1.:
            points.append(raw[..., ::2])
    if len(points) != 30 or len(cases) != len(gaps):
        raise ValueError('unexpected response bank')
    return np.asarray(points).reshape(-1, 4), RATIO * samples[0].lane.cutoff


def verify_winners(base):
    records = rows(base / 'winner/lists.csv')
    summary = rows(base / 'winner/summary.csv', path='plate')
    for group in summary:
        data = [row for row in records if (row['task'], row['rms_us']) == (group['task'], group['rms_us'])]
        lost = different = 0
        for row in data:
            values = list(map(int, row['candidates'].split()))
            best = min(range(8), key=lambda index: values[index] ^ int(row['key']))
            wins = [int(row[f'won_{index}']) for index in range(8)]
            if sum(wins) != 60 or best != int(row['expected']) or 60 - wins[best] != int(row['wrong']):
                raise ValueError('unstable tie or missing winner')
            lost += 60 - wins[best]
            different += sum(count for count, value in zip(wins, values) if value != values[best])
        if (lost, different, len(data) * 60) != tuple(int(group[key]) for key in ('wrong_index', 'wrong_value', 'lists')):
            raise ValueError('winner summary changed')
    recovery = rows(base / 'priority/recovery.csv')
    primary = sum(int(row['stage_errors']) for row in summary if row['rms_us'] == '0.25')
    if primary != len(recovery) or any(not row['restored'] or row['restored'] != row['next_mixed'] for row in recovery):
        raise ValueError('a reported error did not recover at the next differing pair')
    return len(records), primary


def verify_priority(base):
    records = rows(base / 'priority/summary.csv', path='plate')
    for row in records:
        slot = int(row['slot'])
        if row['rms_us'] == '0.5':
            continue
        expected = [0] if slot < 0 else [60 * 512 // (2 ** (bit - slot + 1)) for bit in range(slot, 8)]
        counts = int(row['changes']), int(row['changed_finals'])
        key = 'stage_errors' if row['write'] == 'A' else 'versus_b'
        if counts != (sum(expected), expected[-1]) or int(row['influence_errors']) or int(row[key]):
            raise ValueError('priority result or intervention map changed')
    pattern = rows(base / 'priority/pattern.csv')
    grid = np.zeros((8, 8), bool)
    for row in pattern:
        slot, bit = int(row['slot']), int(row['bit'])
        if slot >= 0:
            grid[slot, bit] = row['changed'] == 'True'
            prior = int(row['pattern']) & ((2 << bit) - 1)
            if grid[slot, bit] != (prior.bit_length() - 1 == slot):
                raise ValueError('wrong overwrite point')
    return grid


def audit(base):
    winners, recovered = verify_winners(base)
    primary = rows(base / 'table/summary.csv', path='plate', rms_us=.25)
    for row in primary:
        if row['mode'] == 'reverse_q':
            errors = [int(row[f'errors_{code:03b}']) for code in range(8)]
            np.testing.assert_array_equal(errors, MIXED * (int(row['triples']) // 4))
    pairs = rows(base / 'reversal/polarity.csv')
    if len(pairs) != 960:
        raise ValueError('missing polarity records')
    for first, second in zip(pairs[:480], pairs[480:]):
        if any(first[key] != second[key] for key in ('incoming', 'i_mv', 'q_mv', 'early_mv', 'delayed_mv')):
            raise ValueError('polarity changed an excitation')
        if (first['observed'] != second['observed']) != (first['bit'] == '7'):
            raise ValueError('wrong sign-bit reversal')
    endpoint = rows(base / 'reversal/endpoint.csv')
    if len(endpoint) != 32 or any(row['wrong'] != 'True' for row in endpoint):
        raise ValueError('lost the low-threshold failure')
    for row in rows(base / 'programs/summary.csv'):
        if int(row['local_and_wrong']) + int(row['inherited']) != int(row['errors']):
            raise ValueError('unexplained program errors')
    return dict(polarity_pairs=len(pairs) // 2, endpoint_failures=len(endpoint), winner_lists=winners,
                recovered_stages=recovered, request_patterns=256, presets=2)


def plot(base, points, threshold, grid):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    ink, teal, rust, pale, gold = '#183d40', '#007667', '#b33c23', '#e2ece9', '#a66908'
    figure, panels = plt.subplots(2, 2, figsize=(13.4, 9.2), layout='constrained')
    figure.suptitle('The direction left after cancellation   |   105.09 kHz offline simulations', color=ink, fontsize=17)
    for axis in panels.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.tick_params(colors=ink)
        axis.set_axisbelow(True)
    axis = panels[0, 0]
    axis.axhline(0, color=ink, lw=.8)
    axis.axvspan(-threshold, threshold, color=pale)
    for index, color in enumerate((ink, rust, teal, gold)):
        group = points[:, index]
        axis.scatter(group.real, group.imag, color=color, alpha=.5, s=11)
        axis.annotate(f'{index:02b}', (np.median(group.real), np.max(group.imag)), xytext=(0, 7),
                      textcoords='offset points', ha='center', color=color, weight='bold')
    axis.margins(y=.15)
    axis.set(xlabel='In phase I (mV); shaded band selects mixed pairs', ylabel='Perpendicular Q (mV)')
    axis.set_title('A   Before C: 10 and 01 leave opposite signs', loc='left', color=ink)

    axis = panels[0, 1]
    for mode, color, offset, label in (('dead_q', gold, -.18, 'Remove Q'), ('reverse_q', rust, .18, 'Reverse Q')):
        row, = rows(base / 'table/summary.csv', path='plate', mode=mode, arm='joint', rms_us=.25)
        percent = [400 * int(row[f'errors_{code:03b}']) / int(row['triples']) for code in range(8)]
        bars = axis.bar(np.arange(8) + offset, percent, .36, color=color, label=label)
        axis.bar_label(bars, labels=[f'{value:.0f}' if value else '' for value in percent], padding=3, color=ink)
    axis.set(xticks=range(8), xticklabels=[f'{code:03b}' for code in range(8)], ylim=(0, 124),
             xlabel='Input triple A B C', ylabel='Wrong comparison signs (%)')
    axis.legend(frameon=False, loc='upper center', ncol=2)
    axis.set_title('B   Reversal changes exactly the unequal pairs', loc='left', color=ink)

    axis = panels[1, 0]
    axis.imshow(grid, cmap=ListedColormap([pale, teal]), aspect='auto')
    axis.set(xticks=range(8), yticks=range(8), xlabel='Stage observed; dark = different result', ylabel='One reversed slot')
    axis.set_xticks(np.arange(-.5, 8, 1), minor=True)
    axis.set_yticks(np.arange(-.5, 8, 1), minor=True)
    axis.grid(which='minor', color='white', linewidth=1.6)
    axis.tick_params(which='minor', length=0)
    axis.set_title('C   Slots 0, 2 and 5 write; only 5 decides the final bit', loc='left', color=ink)

    axis = panels[1, 1]
    for rms, offset, color in ((.25, -.18, teal), (.5, .18, rust)):
        data = rows(base / 'winner/summary.csv', path='plate', rms_us=rms)
        errors = {row['task']: int(row['wrong_index']) for row in data}
        bars = axis.bar(np.arange(3) + offset, [errors[name] for name in ('unsigned', 'signed', 'key')], .36,
                        color=color, label=f'{rms} us RMS')
        axis.bar_label(bars, padding=4, color=ink)
    axis.set(xticks=range(3), xticklabels=['Unsigned', 'Signed', 'XOR key'], ylim=(0, 1380),
             xlabel='Ordering used on the same eight-byte lists', ylabel='Wrong winners per 11,520 replays')
    axis.legend(frameon=False, ncol=2, loc='upper right')
    axis.set_title('D   Correct winners can hide intermediate errors', loc='left', color=ink)
    figure.savefig(base / 'gap.png', dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    for name in ('inventory.json', 'gap.png'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    record['audit'] = audit(base)
    points, threshold = projections(base)
    grid = verify_priority(base)
    plot(base, points, threshold, grid)
    record['outputs']['gap.png'] = file_hash(base / 'gap.png')
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()