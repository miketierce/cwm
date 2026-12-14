"""R90-R102. Audit state deletion, two-sign interference and time-addressed commands."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import MIXER
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_time_table import (
    BASE, JITTER, PAIRS, ROOT, SEEDS, SPACING, WINDOWS, archives, disturbances, execute, experiment,
    programs, reference, responses,
)
from simulations.cassette_gate import HISTORY


STAGES = ('knockout', 'crossed', 'original', 'packet', 'streams', 'mixed', 'load', 'replay', 'coast',
          'return', 'two_reads', 'stagger', 'table')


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
                raise ValueError(f'{stage} changed input: {name}')
        for name, count in data['files'].items():
            if len(rows(folder / name)) != count:
                raise ValueError(f'wrong record count: {stage}/{name}')
            outputs[str((folder / name).relative_to(base))] = file_hash(folder / name)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), ROOT / 'tests/test_cassette_state_path.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs, outputs=outputs)


def audit(base):
    crossed, = rows(base / 'crossed/summary.csv', path='plate', regime='bounded')
    for name in ('only_y', 'distinct_field', 'zero_register_changed', 'one_register_changed'):
        if crossed[name] != crossed['runs']:
            raise ValueError('missing donor contrast')
    for name in ('bad_load', 'zero_motion_diverged', 'one_motion_diverged', 'clamped_motion_diverged'):
        if int(crossed[name]):
            raise ValueError('broken bounded control')
    for row in rows(base / 'knockout/summary.csv'):
        if int(row['live_after_twelve']) - int(row['fixed_final']) + int(row['broken_final']) != int(row['cleared_after_twelve']):
            raise ValueError('wrong knockout ledger')
    cases = rows(base / 'load/errors.csv')
    for row in rows(base / 'load/summary.csv', path='plate', regime='rms'):
        if row['mode'] not in ('equal', 'early_xor', 'late_xor'):
            continue
        affected = sum(int(item['affected']) for item in cases if (item['mode'], item['rms_us']) == (row['mode'], row['rms_us']))
        if affected != int(row['wrong_enable']):
            raise ValueError('unexplained enable errors')
    masked = rows(base / 'replay/masked.csv')
    if any(row['original'] != row['before'] or row['alternate'] != row['before'] or
           int(row['alternate_desired']) == (row['alternate'] == 'True') for row in masked):
        raise ValueError('candidate mismatch')
    for row in rows(base / 'stagger/summary.csv', path='plate', rms_us=.25):
        pairs = int(row['packets'])
        expected = {'intact': (0, 0), 'no_first': (0, pairs // 2), 'no_second': (pairs // 2, 0),
                    'reverse_first': (0, pairs), 'reverse_second': (pairs, 0)}
        if (int(row['newer']), int(row['older'])) != expected[row['arm']]:
            raise ValueError('inconsistent removal or sign inversion')
    hard = rows(base / 'stagger/bounds.csv', path='plate')
    if len(hard) != 240 or any(float(row['minimum_mv']) <= 0 or row['passed'] != 'True' for row in hard):
        raise ValueError('incomplete two-age bounds')
    return dict(donor_pairs=int(crossed['runs']), masked=len(masked), stagger_bounds=len(hard))


def literal(models, codes, draws):
    """Directly sum previous signed launches at both ages before checking selected results."""
    drive, positions, axes, noise = draws
    now, old = [np.stack([getattr(model, field)[:, :, 0] for model in models], axis=-1)
                for field in ('current', 'previous')]
    powers = np.array([model.ratio for model in models]) ** np.arange(HISTORY)[:, None]
    pairs = PAIRS[codes.ravel()]
    output = np.empty((len(pairs), 2, len(models)))
    for tick, bits in enumerate(pairs):
        prior = np.arange(tick - 1, max(-1, tick - HISTORY - 1), -1)
        for window in (0, 1):
            place = positions[tick, window]
            present = drive[tick] @ now[window, place, np.arange(2), bits]
            previous = old[window, place, np.arange(2), pairs[prior]]
            signal = (previous * drive[prior, :, None]).sum(axis=1)
            field = present + (powers[:len(prior)] * signal).sum(axis=0)
            output[tick, window] = (field * axes[tick, window]).real + noise[tick, window]
    return output


def check_table(base):
    bank, samples, methods, _, _, clocks, _ = experiment()
    windows = [value[0] for value in WINDOWS.values()]
    models = list(responses(bank, samples, methods, clocks, archives()['later'], windows, SPACING))
    subset = np.array([sample.edge != 'filter' for sample in samples])
    records = rows(base / 'table/cases.csv', mode='addressed', path='plate', regime='rms')
    checks, examples = 0, []
    for seed in SEEDS:
        codes, preset = programs(seed)
        for rms in JITTER:
            draws = disturbances(bank, seed, codes.size, rms, False)
            observed = execute(models, codes, preset, draws, 'addressed')
            voltages = literal(models, codes, draws)
            for arm, initial in enumerate((preset, 1 - preset)):
                expected = reference(codes, initial)
                wrong = observed[arm][:, :, subset] != expected[:, :, None]
                stored, = [row for row in records if row['seed'] == str(seed) and row['rms_us'] == str(rms)]
                if wrong.sum() != int(stored['twin_errors' if arm else 'errors']):
                    raise ValueError('changed table outcomes')
                for bit in range(codes.shape[1]):
                    incoming = np.broadcast_to(initial[:, None], (len(initial), len(models))) if not bit else observed[arm, :, bit - 1]
                    ticks = np.arange(len(codes)) * codes.shape[1] + bit
                    values = voltages[ticks[:, None], incoming.astype(int), np.arange(len(models))]
                    np.testing.assert_array_equal(values > 0, observed[arm, :, bit])
                    checks += values.size
                    for index, model in np.argwhere((observed[arm, :, bit] != expected[:, bit, None]) & subset):
                        tick = ticks[index]
                        sample = samples[model]
                        state = int(incoming[index, model])
                        timing = np.angle(draws[0][tick]) * 1e6 / (2 * np.pi * bank.frequency)
                        examples.append(dict(seed=seed, rms_us=rms, twin=arm, program=index, bit=bit, edge=sample.edge,
                                             capture=sample.capture, tail=sample.tail, preset=initial[index],
                                             instructions=''.join(map(str, codes[index])), incoming=state,
                                             early_mv=voltages[tick, 0, model], late_mv=voltages[tick, 1, model],
                                             chosen_mv=values[index, model], expected=int(expected[index, bit]),
                                             local=int(PAIRS[codes[index, bit], 1 - state]),
                                             first_us=timing[0], second_us=timing[1]))
    if len(examples) != sum(int(row['errors']) + int(row['twin_errors']) for row in records):
        raise ValueError('missing addressed read failures')
    return checks, examples


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, rust, pale, gold = '#173d40', '#00786b', '#ad4028', '#e2eeeb', '#9b6608'
    fig, panels = plt.subplots(2, 2, figsize=(14.4, 9), layout='constrained')
    fig.suptitle('What survived the first pulse?   |   105.09 kHz offline simulations', fontsize=17, color=ink)
    for axis in panels.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.tick_params(colors=ink)
        axis.grid(axis='y', color=pale)
        axis.set_axisbelow(True)
    axis = panels[0, 0]
    record, = rows(base / 'crossed/summary.csv', path='plate', regime='bounded')
    counts = [int(record[key]) for key in ('distinct_field', 'zero_motion_twelve', 'zero_register_changed')]
    bars = axis.bar(['Distinct waves', 'Swap wave only', 'Swap bits only'], counts, color=[gold, rust, teal], width=.6)
    axis.bar_label(bars, labels=[f'{count:,}' for count in counts], padding=4, color=ink)
    axis.set(ylabel='Pairs with a difference', ylim=(0, 55000), xlabel='Last two bars: changed answers at step 12')
    axis.set_title('A   R89 output followed the electronic register', loc='left', color=ink)

    axis = panels[0, 1]
    axis.axvspan(180, 192, color='#fae6df')
    axis.axvspan(212, 256, color=pale)
    for path, color, label in (('plate', teal, 'Plate'), ('filter', gold, 'Single pole')):
        curve = [row for row in rows(base / 'coast/summary.csv', path=path) if int(row['delay']) >= 120]
        axis.plot([int(row['delay']) for row in curve], [float(row['normal_mv']) for row in curve],
                  color=color, lw=2.2, label=label)
    axis.axhline(0, color=ink, lw=1.)
    axis.set(xlabel='Cycles after release of a single 39-cycle pulse', ylabel='Minimum signed margin (mV)')
    axis.set_title('B   The sign loses clearance, then returns', loc='left', color=ink)
    axis.legend(frameon=False)

    axis = panels[1, 0]
    for name, color in (('newer', teal), ('older', rust)):
        group = rows(base / 'stagger/bounds.csv', archive='later', path='plate', read=name)
        values = np.sort([float(row['minimum_mv']) for row in group])
        axis.plot(np.arange(1, len(values) + 1), values, color=color, lw=2.4,
                  label=f'{name.title()} at {group[0]["delay"]} cycles: min {values[0]:+.2f} mV')
        axis.scatter(1, values[0], color=color)
    axis.axhline(0, color=ink, lw=1.)
    axis.set(xlabel='Later response variants, sorted separately per read', ylabel='Worst margin (mV)')
    axis.set_title('C   Five quiet cycles between pulses: both reads pass', loc='left', color=ink)
    axis.legend(frameon=False, loc='upper left', title='Read time after second release', alignment='left')

    axis = panels[1, 1]
    data = rows(base / 'stagger/summary.csv', archive='later', path='plate', rms_us=.25)
    ordered = {row['arm']: row for row in data}
    modes = ('intact', 'no_first', 'no_second', 'reverse_first', 'reverse_second')
    for index, (field, color) in enumerate((('newer', teal), ('older', rust))):
        values = [100 * int(ordered[mode][field]) / int(ordered[mode]['packets']) for mode in modes]
        bars = axis.bar(np.arange(len(modes)) + (index - .5) * .36, values, width=.36, color=color, label=field.title())
        axis.bar_label(bars, fmt='%.0f', padding=3, color=ink)
    axis.set(xticks=range(len(modes)), xticklabels=('Intact', 'Drop first', 'Drop second', 'Flip first', 'Flip second'),
             ylim=(0, 120), ylabel='Wrong signs (%)', xlabel='Matched signs and disturbances, 0.25 us RMS')
    axis.set_title('D   Each pulse controls a different read time', loc='left', color=ink)
    axis.legend(frameon=False, ncol=2, loc='upper left')
    fig.savefig(base / 'state_path.png', dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    for name in ('inventory.json', 'state_path.png', 'table_errors.csv'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    record['audit'] = audit(base)
    checked, examples = check_table(base)
    record['audit'].update(direct_signs=checked, table_errors=len(examples))
    plot(base)
    write_table(base / 'table_errors.csv', examples)
    for name in ('state_path.png', 'table_errors.csv'):
        record['outputs'][name] = file_hash(base / name)
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()