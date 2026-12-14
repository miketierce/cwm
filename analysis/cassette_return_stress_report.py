"""Audit R103-R108 bounded margins, adverse histories and independently summed programs."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import MIXER
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_join_swap import SEEDS
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_modal_control import banks
from analysis.cassette_return_stress import BASE, ROOT, parameters, setup
from analysis.cassette_state_report import literal
from analysis.cassette_time_table import disturbances, programs
from simulations.cassette_gate import HISTORY
from simulations.cassette_residual import PAIRS, PORTS, Packet


STAGES = ('stress', 'programs', 'electrical', 'joins', 'swaps')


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
        dependencies = data.get('earlier', [])
        for name in [dependencies] if isinstance(dependencies, str) else dependencies:
            if name not in outputs:
                raise ValueError(f'{stage} missing prior output: {name}')
        for name, count in data['files'].items():
            if len(rows(folder / name)) != count:
                raise ValueError(f'wrong record count: {stage}/{name}')
            outputs[f'{stage}/{name}'] = file_hash(folder / name)
        outputs[str(manifest.relative_to(base))] = file_hash(manifest)
    for source in (Path(__file__), ROOT / 'analysis/cassette_state_report.py', ROOT / 'tests/test_cassette_return_stress.py'):
        inputs[str(source.relative_to(ROOT))] = file_hash(source)
    return dict(inputs=inputs, outputs=outputs)


def check_joins(base):
    bounds = defaultdict(lambda: np.full((2, 6, 4), np.nan))
    for row in rows(base / 'joins/bounds.csv'):
        index = tuple(int(row[key]) for key in ('read', 'previous', 'code'))
        bounds[row['archive'], row['index']][index] = float(row['minimum_mv'])
    if len(bounds) != 121 or not all(np.isfinite(matrix).all() for matrix in bounds.values()):
        raise ValueError('missing join')
    for row in rows(base / 'stress/cases.csv', stress='joint', linked=False):
        matrix = bounds[row['archive'], row['index']][int(row['read'])]
        np.testing.assert_allclose([matrix[:4].min(), matrix[5].min()], [float(row[key]) for key in ('minimum_mv', 'rest_mv')],
                                   rtol=0, atol=1e-8)
    failing = {tuple(index) for matrix in bounds.values() for index in np.argwhere(matrix <= 0.)}
    if failing != {(1, 3, 1), (1, 0, 2)}:
        raise ValueError('changed physical hazards')
    for row in rows(base / 'swaps/margins.csv', policy='paired'):
        group = np.stack([matrix for (archive, _), matrix in bounds.items() if archive == row['archive']])
        group[:, :, 3, 1] = group[:, :, 0, 2] = group[:, :, 4] = np.inf
        np.testing.assert_allclose(group.min(), float(row['minimum_mv']), rtol=0, atol=1e-8)
        if group.min() <= 0 or int(row['physical_joins']) != 36 or len(group) != int(row['physical_passed']):
            raise ValueError('unprotected physical sign')
    return len(bounds) * 48


def clock(model, params, turn, drift, delta):
    """Rebuild the complex coefficients from absolute times, with a fixed signed local disk."""
    seconds, frequency = params[:2]
    phase = 2j * np.pi * drift
    elapsed = seconds[:, :, None, :, None]
    present = model.current[:, :, turn:turn + 1]
    offset = np.exp(1j * np.angle(present[:, 1:2])) * delta[:, None, None, :, None]
    old = model.previous[:, :, turn:turn + 1] * np.exp(phase * (elapsed + 480 / frequency))
    return Packet((present + offset) * np.exp(phase * elapsed), old, model.ratio * np.exp(phase * 480 / frequency))


def settings(model, params, row):
    delta = np.zeros((2, 2), complex)
    delta[int(row['read'])] = [complex(float(row[f'delta_{port}_re']), float(row[f'delta_{port}_im'])) for port in PORTS]
    circuit = clock(model, params, int(row['turn']), float(row['drift_hz']), delta)
    return circuit, 1 + int(row['shift']), np.exp(1j * np.deg2rad(float(row['axis_deg'])))


def drives(row, length):
    gains, phases = (np.array([float(row[f'{key}_{port}']) for port in range(length)]) for key in ('gain', 'phase'))
    return gains * np.exp(1j * phases)


def check_witnesses(base, groups, controls, params):
    count = 0
    for row in rows(base / 'stress/cases.csv') + rows(base / 'electrical/bounds.csv'):
        model = controls[row['path']] if row['archive'] == 'electronic' else groups[row['archive']][int(row['index'])]
        circuit, place, axis = settings(model, params, row)
        prior, drive = drives(row, 4).reshape(2, 2)
        read, previous, code = [int(row[key]) for key in ('read', 'previous', 'code')]
        sign = 2 * PAIRS[code, 1 - read] - 1
        signal = circuit.current[read, place, 0, PORTS, PAIRS[code]] @ drive
        if previous < 4:
            signal += circuit.previous[read, place, 0, PORTS, PAIRS[previous]] @ prior
        value = (axis * signal).real - sign * params[3]
        np.testing.assert_allclose([value, sign * value], [float(row['value_mv']), float(row['replay_mv'])], rtol=0, atol=1e-8)
        if sign * value < float(row['minimum_mv']) - 1e-8 or (row['linked'] == 'True' and previous < 4 and read not in PAIRS[previous]):
            raise ValueError('inconsistent witness')
        count += 1
    return count


def check_histories(base, groups, params):
    cases = {(row['archive'], row['index']): row for row in rows(base / 'stress/cases.csv', linked=True, stress='joint', passed=False)}
    series = defaultdict(list)
    for stage in ('programs', 'joins', 'swaps'):
        for row in rows(base / stage / 'histories.csv'):
            series[stage, row.get('policy', 'plain'), row['archive'], row['index'], row['length']].append(row)
    count = 0
    for (stage, policy, archive, index, length), records in series.items():
        circuit, place, axis = settings(groups[archive][int(index)], params, cases[archive, index])
        inputs = records if stage == 'joins' else series['joins', 'plain', archive, index, length]
        launches = np.array([drives(row, 2) for row in inputs])
        noise = np.array([[float(row['noise_mv'] or 0.)] * 2 for row in inputs])
        codes = np.array([int(row.get('physical', row['code'])) % 4 for row in records])
        voltages = literal([circuit], codes, (launches, np.full(noise.shape, place), np.full(noise.shape, axis), noise))
        state = int(inputs[0]['preset'])
        for tick, row in enumerate(records):
            if row.get('role') == 'silent':
                if row['value_mv'] or int(row['observed']) != state or launches[tick].any():
                    raise ValueError('not a silent interval')
                continue
            flip = policy in ('paired', 'address') and row['triggered'] == 'True'
            read = state ^ int(flip)
            recorded = int(row['read']) if stage == 'swaps' else int(row['selected'] == 'older')
            if recorded != read or int(row.get('incoming', state)) != state:
                raise ValueError('feedback address changed')
            value = voltages[tick, read, 0]
            np.testing.assert_allclose(value, float(row['value_mv']), rtol=0, atol=1e-8)
            state = int(value > 0)
            if state != int(row['observed']) or (state != int(row['expected'])) != (row['wrong'] == 'True'):
                raise ValueError('inconsistent sign')
            count += 1
    return count


def aggregate(base):
    count = 0
    for stage in ('programs', 'electrical', 'joins', 'swaps'):
        folder = base / stage
        records = rows(folder / ('cases.csv' if stage == 'programs' else 'programs.csv'))
        totals = rows(folder / ('trials.csv' if stage == 'electrical' else 'summary.csv'))
        fields = ('archive', 'arm', 'mode', 'regime', 'rms_us') + (('policy',) if 'policy' in totals[0] else ())
        groups = defaultdict(list)
        for row in records:
            groups[tuple(row[key] for key in fields)].append(row)
        for total in totals:
            members = groups.pop(tuple(total[key] for key in fields))
            for key in total.keys() - set(fields):
                if int(total[key]) != sum(int(row[key]) for row in members):
                    raise ValueError(f'inconsistent {stage} total: {key}')
        if groups:
            raise ValueError(f'missing {stage} aggregates')
        count += len(totals)
    return count


def select(voltages, codes, preset, reverse):
    """Recover the two initial-state streams and an ideal two-input digital mux independently."""
    incoming = np.empty((2, codes.size, voltages.shape[2]), bool)
    output = np.empty_like(incoming)
    expected = np.empty((2, codes.size, 1), bool)
    state = actual = np.stack([preset, 1 - preset])[:, :, None]
    for position in range(codes.shape[1]):
        steps = slice(position, None, codes.shape[1])
        incoming[:, steps] = actual
        late = incoming[:, steps] ^ reverse[steps, None]
        actual = np.where(late, voltages[steps, 1], voltages[steps, 0]) > 0
        state = (codes[:, position, None] >> state) & 1
        output[:, steps] = actual
        expected[:, steps] = state
    return incoming, output, expected


def check_programs(base, bank, params, level, models):
    """Sum lags directly, independently reverse mixed signs, check all slow joint counts."""
    keys = ('seed', 'regime', 'rms_us', 'archive', 'arm', 'policy')
    stored = {tuple(row[key] for key in keys): row for row in rows(base / 'swaps/programs.csv', mode='slow_shape')}
    combined, sections = [], {}
    for name, group in models.items():
        sections[name] = slice(len(combined), len(combined) + len(group))
        combined.extend(group)
    remainder = max(2.2 * abs(model.previous).max() * abs(model.ratio) ** HISTORY / (1 - abs(model.ratio))
                    for model in combined)
    checked, failures = 0, []
    for seed in SEEDS:
        codes, preset = programs(seed)
        logical = codes.ravel()
        previous = np.r_[-1, logical[:-1]]
        marked = ((previous == 3) & (logical == 1)) | ((previous == 0) & (logical == 2))
        swapped = np.where(marked, (logical >> 1) + 2 * (logical & 1), logical)
        delta = .01 * level * np.exp(2j * np.pi * np.random.default_rng([seed, 104]).random((2, 2)))
        clocks = [clock(model, params, 0, -5., delta) for model in combined]
        for bounded, jitter in ((True, .25), (False, .25), (False, .5)):
            draws = disturbances(bank, seed, codes.size, jitter, bounded)
            regime, rms = ('clipped', '') if bounded else ('rms', str(jitter))
            for launch, policies in ((logical, ('plain', 'address')), (swapped, ('order', 'paired'))):
                voltages = literal(clocks, launch, draws)
                if abs(voltages).min() <= remainder + 1e-9:
                    raise ValueError('indeterminate sign from finite direct sum')
                for policy in policies:
                    reverse = marked & (policy in ('address', 'paired'))
                    incoming, output, expected = select(voltages, codes, preset, reverse)
                    wrong = output != expected
                    local = output != ((logical[:, None] >> incoming) & 1)
                    physical = output != ((launch[:, None] >> (incoming ^ reverse[:, None])) & 1)
                    if policy == 'plain':
                        baseline = wrong
                    for name, section in sections.items():
                        for arm, label in enumerate(('scheduled', 'twin')):
                            row = stored.pop((str(seed), regime, rms, name, label, policy))
                            bad = wrong[arm, :, section]
                            original = baseline[arm, :, section]
                            last = bad[codes.shape[1] - 1::codes.shape[1]]
                            counts = dict(stages=bad.size, errors=bad.sum(), at_join=bad[marked].sum(),
                                          marked=bad[marked].size, inverted=local[arm, :, section][marked].sum(),
                                          local=local[arm, :, section].sum(), physical_errors=physical[arm, :, section].sum(),
                                          programs=last.size, finals=last.sum(), newly_wrong=(bad & ~original).sum(),
                                          corrected=(~bad & original).sum())
                            for key, value in counts.items():
                                if int(row[key]) != value:
                                    raise ValueError(f'direct {key} mismatch: {name}, {seed}, {policy}, {label}')
                            checked += bad.size
                            if policy not in ('plain', 'paired'):
                                continue
                            for tick, variant in np.argwhere(bad):
                                channel = section.start + variant
                                state = int(incoming[arm, tick, channel])
                                read = state ^ int(reverse[tick])
                                failures.append(dict(archive=name, index=variant, arm=label, policy=policy, seed=seed,
                                                     regime=regime, rms_us=rms, program=tick // codes.shape[1],
                                                     bit=tick % codes.shape[1], marked=marked[tick], code=logical[tick],
                                                     physical=launch[tick], incoming=state, read=read,
                                                     expected=int(expected[arm, tick, 0]), local=(logical[tick] >> state) & 1,
                                                     value_mv=voltages[tick, read, channel], observed=int(output[arm, tick, channel])))
    if stored:
        raise ValueError('missing direct replay')
    return checked, failures, float(remainder)


def plot(base):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

    ink, teal, rust, pale, gray = '#183336', '#007368', '#b13723', '#dce9e6', '#627486'
    fig, axes = plt.subplots(2, 2, figsize=(14, 9), layout='constrained')
    fig.suptitle('Routing around a weak return   |   Offline simulations at 105.09 kHz', fontsize=17, color=ink)
    for axis in axes.flat:
        axis.spines[['top', 'right']].set_visible(False)
        axis.tick_params(colors=ink)
        axis.set_axisbelow(True)
    axis = axes[0, 0]
    matrix = np.full((4, 4), np.inf)
    for row in rows(base / 'joins/bounds.csv', archive='later', read=1):
        prior, code = int(row['previous']), int(row['code'])
        if prior < 4:
            matrix[prior, code] = min(matrix[prior, code], float(row['minimum_mv']))
    cmap = LinearSegmentedColormap.from_list('margin', [rust, '#f5f9f8', teal])
    axis.imshow(matrix, cmap=cmap, norm=TwoSlopeNorm(0., vmin=-3.5, vmax=17.), aspect='auto')
    for point in np.ndindex(matrix.shape):
        value = matrix[point]
        axis.text(*point[::-1], f'{value:+.2f}', ha='center', va='center', fontsize=12,
                  color='white' if value < 0 or value > 11 else ink)
    labels = ('Clear', 'Toggle', 'Hold', 'Set')
    axis.set(xticks=range(4), yticks=range(4), xticklabels=labels, yticklabels=labels,
             ylabel='Previous command', xlabel='Current command   |   Later archive, including new presets')
    axis.set_title('A   Worst late-read margin by join (mV)', loc='left', color=ink)

    axis = axes[0, 1]
    trace = rows(base / 'swaps/histories.csv', archive='later', edge='down', capture=6, length=2, triggered=True)
    values = {row['policy']: float(row['value_mv']) for row in trace}
    bars = axis.barh(['Original', 'Order only', 'Address only', 'Both'],
                     [values[key] for key in ('plain', 'order', 'address', 'paired')], color=[rust, gray, gray, teal], height=.6)
    axis.invert_yaxis()
    axis.axvline(0, color=ink, lw=1)
    axis.grid(axis='x', color=pale)
    axis.bar_label(bars, fmt='%+.2f', color=ink, padding=4)
    axis.set(xlim=(-112, 175), xlabel='Selected voltage (mV)   |   Correct zero is negative')
    axis.set_title('B   Set then Toggle, adverse release 6', loc='left', color=ink)

    for axis, labels, key, records, field, fmt in (
            (axes[1, 0], {'earlier': 'Earlier', 'later': 'Later', 'capped': 'Capped filter'}, 'archive',
             rows(base / 'swaps/margins.csv'), 'minimum_mv', '%+.2f'),
            (axes[1, 1], {'scheduled': 'Scheduled preset', 'twin': 'Opposite preset'}, 'arm',
             rows(base / 'swaps/summary.csv', archive='later', mode='slow_shape', rms_us=.5), 'errors', '%.0f')):
        axis.grid(axis='y', color=pale)
        for index, (policy, color) in enumerate((('plain', gray), ('paired', teal))):
            values = {row[key]: float(row[field]) for row in records if row['policy'] == policy}
            bars = axis.bar(np.arange(len(labels)) + (index - .5) * .35, [values[label] for label in labels],
                            width=.35, label=('Original', 'Paired')[index], color=color)
            axis.bar_label(bars, fmt=fmt, color=ink, padding=4)
        axis.set(xticks=range(len(labels)), xticklabels=list(labels.values()))
        axis.legend(ncol=2, frameon=False, loc='upper left')
    axis = axes[1, 0]
    axis.set_title('C   Both signs, no added packet', loc='left', color=ink)
    axis.axhline(0., color=ink, lw=1.)
    axis.set(ylim=(-4.1, 4.5), ylabel='Minimum signed margin (mV)', xlabel='Joint bound: +/-5 Hz and 1% response disks')
    axis = axes[1, 1]
    axis.set_title('D   Larger scatter still breaks the program', loc='left', color=ink)
    axis.set(ylim=(0, 455), ylabel='Wrong stages out of 368,640', xlabel='Later archive, -5 Hz and 1% disks, 0.5 us RMS')
    fig.savefig(base / 'return_stress.png', dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    for name in ('inventory.json', 'return_stress.png', 'swap_errors.csv'):
        if (base / name).exists():
            raise FileExistsError(base / name)
    record = inventory(base)
    bank, samples, methods, _, rate, groups = setup()
    level = samples[0].lane.cutoff
    params = parameters(bank, rate, level)
    controls, _, _ = banks(bank, samples, methods, rate, groups)
    models = {name: [model for sample, model in zip(samples, group) if sample.edge != 'filter']
              for name, group in groups.items()}
    models['capped'] = [controls['capped']]
    checked, failures, remainder = check_programs(base, bank, params, level, models)
    record['audit'] = dict(joins=check_joins(base), aggregates=aggregate(base),
                           witnesses=check_witnesses(base, groups, controls, params),
                           history_reads=check_histories(base, groups, params), direct_signs=checked,
                           history=HISTORY, truncation_bound_mv=remainder, slow_joint_errors=len(failures))
    plot(base)
    write_table(base / 'swap_errors.csv', failures)
    for name in ('return_stress.png', 'swap_errors.csv'):
        record['outputs'][name] = file_hash(base / name)
    (base / 'inventory.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    print(record['audit'], {kind: len(record[kind]) for kind in ('inputs', 'outputs')})


if __name__ == '__main__':
    main()