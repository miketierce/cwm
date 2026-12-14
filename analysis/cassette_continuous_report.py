"""R46-R51: audit the serialized decisions and the proposed counter, then plot the decision."""

import argparse
import json
from itertools import groupby, product
from operator import itemgetter
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import BASE, MIXER, ROOT, load
from analysis.cassette_execution_report import FAST, PRIMARY, rows
from analysis.cassette_execution_study import BASE as EXECUTION
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from simulations.cassette_clock import TICKS_PER_US


STAGES = ('margins', 'programs', 'recovery', 'switch', 'gap')
METHOD = 'center_periodic'
TIMING = EXECUTION / 'four/timing.csv'


def counters(base):
    """Preload one rising edge per turn and one width per slot. No restarted phase counter."""
    carriers = rows(base / 'margins/carriers.csv', method=METHOD)
    phase_bits = max(int(row['ticks']) - 1 for row in carriers).bit_length()
    width_bits = max(int(row['high']) for row in carriers).bit_length()
    for window, path in product((PRIMARY, FAST), ('plate', 'filter')):
        timing = rows(TIMING, window=window, path=path)
        frame = int(timing[0]['frame'])
        cycles = {int(row['slot']): int(row['cycles']) for row in timing}
        commands = [row for row in carriers if row['window'] == window and row['path'] == path]
        ticks, = {int(row['ticks']) for row in commands}
        edges = {(int(row['turn']), int(row['slot'])): int(row['delay']) for row in commands if row['bit'] == '1'}
        widths = {int(row['slot']): int(row['high']) for row in commands}
        if len(edges) != 12 or len(commands) != 24 or set(widths) != set(cycles):
            raise ValueError('incomplete counter program')
        counter = np.arange(ticks)
        for row in commands:
            slot = int(row['slot'])
            turn = (int(row['turn']) + 2 * (1 - int(row['bit']))) % 4
            start = edges[turn, slot]
            active = (counter >= start) & (counter < start + widths[slot])
            direct = (counter - int(row['delay'])) % ticks < int(row['high'])
            np.testing.assert_array_equal(active, direct)
        for cost in rows(base / 'recovery/costs.csv', window=window, path=path, method=METHOD):
            frames, reads = float(cost['frames']), float(cost['windows'])
            high = reads * sum(cycles[slot] * widths[slot] for slot in cycles)
            source = frames * frame * sum(widths[slot] for _, slot in edges)
            np.testing.assert_allclose([high, source], TICKS_PER_US * np.array(
                [float(cost['drive_high_us']), float(cost['all_source_high_us'])]))
            yield dict(window=window, path=path, policy=cost['policy'], ticks_per_cycle=ticks,
                       phase_bits=phase_bits, width_bits=width_bits, delay_words=len(edges), width_words=len(widths),
                       table_bits=len(edges) * phase_bits + len(widths) * width_bits,
                       counter_ticks_per_byte=frames * frame * ticks, selections_per_byte=reads * len(cycles),
                       selected_edges_per_byte=2 * reads * sum(cycles.values()),
                       bank_edges_per_byte=2 * frames * frame * len(edges),
                       selected_high_us=high / TICKS_PER_US, bank_high_us=source / TICKS_PER_US)


def verify_witnesses(base):
    """Use direct convolution of the original taps, including silent periods, with no rolling state."""
    paths, _ = load()
    cases = {(bank.window, sample.edge, sample.capture, sample.tail): (bank, sample)
             for bank, samples, _ in paths for sample in samples}
    records = rows(base / 'gap/witnesses.csv')
    key = itemgetter('window', 'edge', 'capture', 'tail', 'idle', 'method', 'limit_us')
    for labels, history in groupby(records, key):
        window, edge, capture, tail, idle, method, limit = labels
        bank, sample = cases[window, edge, int(capture), float(tail)]
        terms, lane = sample.maps[method], sample.lane
        older = []
        bound = 2 * np.pi * bank.frequency * float(limit) * 1e-6
        for index, row in enumerate(history):
            gains = np.array([float(row[f'gain_{slot}']) for slot in range(3)])
            angles = np.array([float(row[f'phase_{slot}']) for slot in range(3)])
            noise, offset = float(row['noise_mv']), float(row['offset'])
            if (max(abs(gains - 1)) > .1 + 1e-12 or max(abs(angles)) > bound + 1e-12
                    or abs(noise) > 3 * bank.quiet + 1e-12 or abs(offset) > .02):
                raise ValueError('adverse trace exceeded the declared uncertainty')
            if index % 8 == 0:
                carry = reference = int(row['input_carry'])
            if index != int(row['frame']) or carry != int(row['input_carry']):
                raise ValueError('noncausal carry in saved trace')
            first, second = int(row['first']), int(row['second'])
            slot_bits = [first, second, carry]
            turn = index % 4
            now, echo = terms[:, turn, np.arange(3), slot_bits] @ (gains * np.exp(1j * angles))
            ages = (1 + int(idle)) * np.arange(index, 0, -1) - 1
            field = now + np.dot(older, lane.decay ** ages)
            older.append(echo)
            reading = ((field * lane.axis * (-1j) ** turn).real + noise) / lane.cutoff + offset
            actual = int(np.searchsorted([-2., 0., 2.], reading))
            expected = first + second + reference
            if (abs(reading - float(row['normalized'])) > 1e-10 or actual != int(row['actual'])
                    or expected != int(row['expected']) or str(actual != expected) != row['wrong']):
                raise ValueError('literal history does not reproduce a saved decision')
            carry, reference = actual >> 1, expected >> 1
    return len(records)


def inventory(base):
    inputs, outputs = {}, {}
    timing = str((MIXER / 'tail/timing.csv').relative_to(ROOT))
    for stage in STAGES:
        manifest = base / stage / 'manifest.json'
        data = json.loads(manifest.read_text())
        for key, digest in {**data['hashes'], **data['captures'], timing: data['schedule_sha256']}.items():
            if key not in inputs:
                inputs[key] = file_hash(ROOT / key)
            if inputs[key] != digest:
                raise ValueError(f'{stage} does not match {key}')
        for name, count in data['files'].items():
            table = base / stage / name
            if len(rows(table)) != count:
                raise ValueError(f'wrong record count for {table}')
            outputs[str(table.relative_to(base))] = file_hash(table)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), TIMING, ROOT / 'analysis/cassette_execution_report.py',
                   ROOT / 'analysis/cassette_history_study.py', ROOT / 'tests/test_cassette_continuous.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs, outputs=outputs)


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, grey = '#143641', '#007869', '#b14420', '#617785'
    chart, axes = plt.subplots(2, 2, figsize=(13.5, 8.2), layout='constrained')
    (margin, guard), (trace, errors) = axes
    for panel in axes.flat:
        panel.set_axisbelow(True)
        panel.spines[['top', 'right']].set_visible(False)
        panel.tick_params(labelsize=9, colors=ink)
        if panel is not trace:
            panel.grid(axis='y', color='#dfe7e6')
            panel.axhline(0, color=ink, lw=.9)

    for band, label, color, shift in ((PRIMARY, '73.73 kHz', teal, -.19), (FAST, '105.09 kHz', rust, .19)):
        cases = rows(base / 'gap/bounds.csv', window=band, limit_us=.25)
        conditions = (('plate', 'restart', '0'), ('plate', METHOD, '0'), ('plate', METHOD, '1'), ('filter', METHOD, '0'))
        distances = [min(float(row['slack_mv']) for row in cases
                         if (row['path'], row['method'], row['idle']) == condition) for condition in conditions]
        bars = margin.bar(np.arange(4) + shift, distances, width=.36, color=color, label=label)
        margin.bar_label(bars, fmt='%+.1f', padding=2, fontsize=9)
        switches = rows(base / 'switch/corners.csv', window=band, path='plate', method=METHOD, dead_ticks=32)
        spare = {(row['epochs'], float(row['source_us'])): int(row['spare_ticks']) for row in switches}
        bars = guard.bar(np.arange(3) + shift, [spare['common', .25], spare['split', .25], spare['split', .5]],
                         width=.36, color=color, label=label)
        guard.bar_label(bars, fmt='%+d', padding=2, fontsize=9)
    margin.set_title('A    Worst arithmetic margin at a hard +/-0.25 us', loc='left', color=ink)
    margin.set(ylabel='Distance to wrong decision (mV)', ylim=(-192, 150),
               xlabel='2% threshold offset included; filter uses no idle')
    margin.set_xticks(range(4), ['Restart', 'Periodic', 'Periodic + idle', 'Electrical filter'])
    guard.set_title('B    Time left after a shared 32-tick interlock', loc='left', color=ink)
    guard.set(ylabel='Spare ticks at 126 MHz', ylim=(-68, 22), xlabel='Source motion (us); gate motion fixed at +/-0.25 us')
    guard.set_xticks(range(3), ['Common, 0.25', 'Split, 0.25', 'Split, 0.50'])
    for panel in (margin, guard):
        panel.legend(loc='upper center', ncol=2, frameon=False, fontsize=9)

    example = rows(base / 'gap/witnesses.csv', window=FAST, path='plate', idle=0, method=METHOD, limit_us=.25)
    first = next(index for index, row in enumerate(example) if row['wrong'] == 'True')
    excerpt = example[first - 5:first + 7]
    frames = [int(row['frame']) for row in excerpt]
    ideal = [2 * int(row['expected']) - 3 for row in excerpt]
    readings = np.array([float(row['normalized']) for row in excerpt])
    wrong = np.array([row['wrong'] == 'True' for row in excerpt])
    for threshold in (-2, 0, 2):
        trace.axhline(threshold, color=grey, lw=.8, ls='--')
    trace.scatter(frames, ideal, edgecolors=grey, facecolors='none', s=75, label='Expected level')
    trace.plot(frames, readings, marker='o', ms=4, lw=1.1, color=ink, label='Actual read')
    trace.scatter(np.array(frames)[wrong], readings[wrong], color=rust, s=85, marker='X', zorder=3, label='Wrong bits')
    trace.set_title('C    One carry error changes the next gate', loc='left', color=ink)
    trace.set(xlabel='105.09 kHz, no idle, hard +/-0.25 us: active frame', ylabel='Read / calibrated level',
              xticks=frames, ylim=(-4.3, 5), yticks=range(-3, 4))
    trace.legend(loc='upper center', ncol=3, frameon=False, fontsize=9)

    for idle, label, color, shift in ((0, 'No idle', grey, -.19), (1, 'Idle: twice the time', teal, .19)):
        trials = rows(base / 'gap/summary.csv', window=FAST, path='plate', idle=idle, rms_us=.5)
        rates = {row['task']: 1000 * int(row['errors']) / int(row['words']) for row in trials}
        bars = errors.bar(np.arange(3) + shift, [rates[key] for key in ('add', 'carry', 'matrix')],
                          width=.36, label=label, color=color)
        errors.bar_label(bars, fmt='%.2f', padding=2, fontsize=9)
    errors.set_title('D    Waiting helps but does not eliminate errors', loc='left', color=ink)
    errors.set(ylabel='Errors per 1,000 words or vectors', ylim=(0, 22),
               xlabel='105.09 kHz, 0.5 us Gaussian RMS; arithmetic only')
    errors.set_xticks(range(3), ['Random add', 'Long carry', 'Matrix'])
    errors.legend(loc='upper center', ncol=2, frameon=False, fontsize=9)
    chart.suptitle('Running clock   /   Simulated arithmetic using archived Plate D responses',
                   color=ink, fontsize=16, weight='bold')
    chart.savefig(base / 'continuous.png', dpi=150)
    plt.close(chart)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    outputs = ('counter.csv', 'continuous.png')
    if any((base / filename).exists() for filename in (*outputs, 'inventory.json')):
        raise FileExistsError('use a fresh study directory')
    info = inventory(base)
    print(verify_witnesses(base), 'decisions reproduced by direct convolution')
    write_table(base / 'counter.csv', list(counters(base)))
    plot(base)
    for filename in outputs:
        info['outputs'][filename] = file_hash(base / filename)
    (base / 'inventory.json').write_text(json.dumps(info, indent=2, sort_keys=True) + '\n')
    print(len(info['inputs']), 'source and input hashes;', len(info['outputs']), 'verified outputs')


if __name__ == '__main__':
    main()