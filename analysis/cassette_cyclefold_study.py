"""R366-R384. What does an aligned return remember? Offline simulation only."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis import cassette_cyclefold as fold
from analysis import cassette_cyclefold_age as age
from analysis import cassette_cyclefold_challenge as challenge
from analysis import cassette_cyclefold_coincidence as coincidence
from analysis import cassette_cyclefold_reader as sampler
from analysis import cassette_cyclefold_repeat as repetition
from analysis import cassette_cyclefold_running as running
from analysis import cassette_cyclefold_select as selection
from analysis import cassette_cyclefold_threshold as threshold
from analysis import cassette_cyclefold_validation as validation
from analysis import cassette_cyclefold_windows as windows
from analysis.cassette_cyclefold_control import EVENTS, LAMBDA, PRECISION, RATIO_CODE
from analysis.cassette_cyclefold_cost import budget
from analysis.cassette_cyclefold_integer import compile_bank, positive
from analysis.cassette_draft import ROOT
from analysis.cassette_expiry_study import verify
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_stencil_echo import TARGET
from analysis.cassette_stencil_study import OUTPUT as PRIOR, archive_fits, sources as upstream
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, WINDOW, response, slots
from simulations.cassette_flight import END, RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


OUTPUT = PRIOR.parent / 'cyclefold_20261217'
MODULES = ('', '_age', '_challenge', '_coincidence', '_control', '_cost', '_integer', '_reader', '_repeat',
           '_running', '_select', '_study', '_threshold', '_validation', '_windows')
PROTOCOLS = ('', '_age', '_challenge', '_coincidence', '_control', '_copy', '_cost', '_integer', '_reader',
             '_repeat', '_running', '_select', '_tail', '_threshold', '_validation', '_windows')
EXPECTED = dict(finite=138, ambiguity=15, fading=46, pairs=812, age=90, tail=3, running=58, profile=1536,
                ideal=1, choices=4210, readers=9, clock=153, background=9, service=3456, digital=96, services=36,
                fine=8, repeat=360, poles=2, subsets=870, twopole=182, rules=8, thresholds=6148, one=4,
                challenge=3264, sign=192, decisions=34, decision_fine=16, splits=62, mechanisms=18,
                windows=384, copies=1152, window_control=192, window_summary=4, copy_summary=12, window_fine=8,
                integer=2, inequalities=7, cost=84)


def sources():
    previous = upstream()
    verify(PRIOR)
    return [*previous, PRIOR / 'inventory.json', ROOT / 'simulations/cassette_cyclefold.py',
            ROOT / 'tests/test_cassette_cyclefold.py',
            *(ROOT / f'analysis/cassette_cyclefold{suffix}.py' for suffix in MODULES),
            *(ROOT / f'docs/CASSETTE_CYCLEFOLD{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def initial(files):
    model = dict(slots=INDICES, local=TARGET, previous=fold.OLDER, mean=fold.MEAN, examples=fold.histories())
    archive_fits(files, model, 'finite', fold.limits())
    for index, (row, codes) in enumerate(fold.ambiguity()):
        files['ambiguity'].append(dict(index=index, **row))
        model[f'example_{index}'] = codes
    archive_fits(files, model, 'fading', age.fading())
    archive_fits(files, model, 'age', age.resolve(files['pairs']))
    return model


def continuous(files, wave):
    model = dict(slots=slots(), level=sampler.LEVEL, turns=sampler.HISTORY, samples=SAMPLES,
                 schedule=running.SCHEDULE)
    files['tail'] = list(running.commission())
    files['ideal'] = [running.ideal_reference()]
    entries = list(running.history())
    for index, (row, matrix, target, fit) in enumerate(entries):
        files['running'].append(dict(index=index, **row))
        model[f"{row['pattern']}_{row['reads']}_matrix"] = matrix
        model[f'target_{index}'] = target
        model[f'inverse_{index}'] = fit.inverse
        model[f'witness_{index}'] = fit.witnesses
    files['profile'] = list(running.diagnostics(entries))
    files['choices'], readers, winners, model['single'] = sampler.design(wave)
    np.testing.assert_allclose(model['single'], model['single_29_matrix'], rtol=0., atol=1e-8)
    for row, reader, actual, witness in winners:
        files['readers'].append(row)
        key = f"reader_{row['reads']}_"
        model[key + 'indices'] = reader.indices
        model[key + 'inverse'] = reader.inverse
        model[key + 'ages'] = actual
        model[key + 'witness'] = witness
    files['clock'] = list(sampler.detuning(wave, readers))
    for index, ppm in enumerate(sampler.RATES):
        model[f'clock_{index}'] = wave.sample(-sampler.HISTORY * (PERIOD * (1 + ppm * 1e-6))) / readers[3].span
    files['background'] = list(sampler.background(wave, readers))
    return model, readers


def detection(files, wave, reader):
    model = {}
    for index, (row, matrix, example) in enumerate(repetition.screen(reader, wave)):
        files['repeat'].append(dict(index=index, **row))
        model[row['plan'] + '_matrix'] = matrix
        for label, data in example.items():
            model[f'repeat_{index}_{label}'] = data
    files['poles'] = [selection.single_pole(length) for length in selection.LENGTHS]
    files['subsets'], files['twopole'], files['rules'], rules = selection.select(wave, reader)
    files['thresholds'], files['one'], singles, kernels = threshold.design(wave)
    for (name, length), kernel in kernels.items():
        model[f'{name}_{length}_kernel'] = kernel
    for (length, name), rule in rules.items():
        for field, data in rule._asdict().items():
            model[f'{name}_{length}_{field}'] = np.asarray(data)
    files['splits'], program = windows.design(wave)
    if (singles['beam', 32].threshold, singles['cascade', 32].threshold) != (74, 195):
        raise ValueError('changed frozen R378 reader')
    if not np.array_equal(program.thresholds, [98, 33]) or not np.array_equal(reader.indices, [8, 16, 19]):
        raise ValueError('unexpected measurement design')
    for field, data in program._asdict().items():
        model[f'windows_{field}'] = data
    for index, (row, values) in enumerate(windows.mechanisms(program)):
        files['mechanisms'].append(dict(index=index, **row))
        model[f'mechanism_{index}'] = values
    for name in ('beam2', 'dual'):
        summary, bank = compile_bank(name, rules[32, name])
        files['integer'].append(summary)
        files['inequalities'].extend(bank)
    return model, rules, singles, program


def design(files):
    wave = response(fold.DEVICE)
    binaries = {'finite.npz': packed(**initial(files))}
    model, readers = continuous(files, wave)
    binaries['running.npz'] = packed(**model)
    events, rules, singles, program = detection(files, wave, readers[3])
    binaries['detection.npz'] = packed(**events)
    for name, rows in files.items():
        if rows and len(rows) != EXPECTED[name]:
            raise ValueError(f'unexpected number of {name} records: {len(rows)}')
    return binaries, readers, rules, singles, program


def store(binaries, label, records, arrays, evidence, second=None):
    inputs = validation.inputs(records)
    if second is not None:
        inputs['second_pole'] = second
    inputs.update({f'proof_{key}': value for key, value in evidence.items()})
    binaries[f'{label}.npz'] = packed(**inputs)
    for level, values in arrays.items():
        binaries[f'{label}_{level}.npz'] = packed(**values)


def levels(files, binaries, readers):
    records = list(validation.cases())
    files['service'], files['digital'], raw, evidence = validation.validate(records, readers)
    files['services'] = list(validation.summarize(files['service']))
    files['fine'] = list(validation.refine(records, files['service'], raw, readers[3]))
    store(binaries, 'level', records, raw, evidence)


def discriminate(files, binaries, rules, singles):
    records, second = challenge.cohort()
    files['challenge'], files['sign'], raw, evidence = challenge.challenge(records, second, rules, singles)
    files['decisions'] = list(challenge.summary(files['challenge']))
    files['decision_fine'] = list(challenge.refine(records, files['challenge'], raw, rules, singles))
    store(binaries, 'repeat', records, raw, evidence, second)


def simplify(files, binaries, rules, singles, program):
    records, second = challenge.cohort(seeds=coincidence.SEEDS, second=coincidence.SECOND)
    bank, analog = rules[32, 'beam2'], singles['cascade', 32]
    trials = coincidence.challenge(records, second, program, bank, analog)
    files['windows'], files['copies'], files['window_control'], raw, evidence = trials
    files['window_summary'] = list(coincidence.summary(files['windows']))
    files['copy_summary'] = list(coincidence.copy_counts(files['copies']))
    files['window_fine'] = list(coincidence.refine(records, files['windows'], raw, program))
    store(binaries, 'window', records, raw, evidence, second)


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected table set')
    dimensions = ('model', 'pattern', 'background', 'request', 'phase', 'reads', 'event', 'ratio', 'steps', 'window', 'plan',
                  'fixture', 'level', 'scale', 'pilot_turns', 'period_ppm', 'length', 'first', 'last', 'second',
                  'slow', 'fast', 'alternative', 'sample', 'split', 'alternate', 'bend', 'mass', 'drag', 'kind',
                  'test', 'reason', 'study', 'lap', 'indices')
    for name, count in EXPECTED.items():
        entries = files[name]
        if len(entries) != count:
            raise ValueError(f'incomplete {name}: {len(entries)}/{count}')
        keys = [key for key in dimensions if key in entries[0]]
        if len({tuple(row[key] for key in keys) for row in entries}) != count:
            raise ValueError(f'duplicate {name} condition')
        for row in entries:
            if row.keys() != entries[0].keys() or any(isinstance(value, (float, np.floating)) and not np.isfinite(value)
                                                      for value in row.values()):
                raise ValueError(f'invalid {name} record')
            if 'fixtures' in row:
                if (row['fixtures'] != validation.COUNT or row.get('passed', 0) + row.get('overload', 0)
                        + row.get('failed', 0) > row['fixtures']):
                    raise ValueError(f'inconsistent {name} summary')
            elif row.get('passed') and (row.get('overload') or row.get('failed') or row.get('impossible')
                                       or row.get('latest_us', 0.) > 1000. or row.get('upper', 0.) > TOLERANCE):
                raise ValueError(f'unsupported {name} credit')
            if 'lower' in row and row['lower'] > row['upper'] + 1e-6:
                raise ValueError(f'inverted {name} certificate')
    for key in ('fine', 'decision_fine', 'window_fine'):
        if max(row['aggregate'] for row in files[key]) >= running.ALLOWANCE:
            raise ValueError('physical resolution exceeds allowance')
    if any(row['inputs'] != (2 * threshold.CODES + 1) ** 2 for row in files['integer']):
        raise ValueError('unverified integer implementation')


def study():
    files = {key: [] for key in EXPECTED}
    binaries, readers, rules, singles, program = design(files)
    print('nominal readers frozen', flush=True)
    levels(files, binaries, readers)
    discriminate(files, binaries, rules, singles)
    simplify(files, binaries, rules, singles, program)
    files['cost'] = list(budget(files, readers, rules, singles))
    reconcile(files)
    return files, binaries


def plot(path, files, binaries):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    green, blue, rust, ink = '#00756b', '#275f9a', '#b04120', '#192f39'
    figure, axes = plt.subplots(2, 2, figsize=(14.6, 9.), layout='constrained')
    (ages, plane), (inputs, records) = axes
    with np.load(BytesIO(binaries['running.npz']), allow_pickle=False) as nominal:
        weights = nominal['single'][windows.PICKS]
    for row, color, label in zip(weights, (blue, green), ('Early sample', 'Late sample')):
        peak = abs(row).argmax()
        ages.plot(row[:40] / abs(row[peak]), color=color, marker='o', ms=3, label=f'{label}: peak at {peak}')
    ages.axhline(0., lw=.7, color=ink)
    ages.set(title='One pickup, two different views of the past', xlabel='Turns ago (0 = most recent)',
             ylabel='Contribution / own peak', xlim=(-1, 39), ylim=(-.19, 1.13))
    ages.legend(frameon=False, loc='upper right')
    points = np.mgrid[-34:211, -13:94].reshape(2, -1).T
    bank = [row for row in files['inequalities'] if row['plan'] == 'beam2']
    accepted = positive(points, bank).reshape(245, 107)
    plane.contourf(np.arange(-34, 211), np.arange(-13, 94), accepted.T, levels=[.5, 1.5], colors=['#dceee7'])
    for index, point in enumerate(weights[:, :32].T):
        plane.plot([0., point[0] * threshold.CODES], [0., point[1] * threshold.CODES], lw=1.4, c=blue,
                   label='One pulse' if not index else None)
    center = threshold.CODES * weights @ challenge.typical(32)[0]
    plane.scatter(*center, color=rust, zorder=4, s=42, label='32 weak pulses')
    plane.text(195, 83, 'Accept positive train', color=green, ha='right', va='center', weight='bold')
    plane.set(xlim=(-34, 210), ylim=(-13, 93), xlabel='Early ADC code', ylabel='Late ADC code',
              title='Nominal example  |  positive pulses, no older activity')
    plane.legend(frameon=False, loc='upper left', fontsize=9)
    copy, = [row for row in files['copies'] if row['fixture'] == 0 and row['level'] == row['scale'] == 1
             and row['kind'] == 'triple']
    indices = np.fromstring(copy['positions'], sep=' ', dtype=int)
    strengths = np.fromstring(copy['strengths'], sep=' ')
    inputs.bar(np.arange(32), np.full(32, repetition.amplitude(32)), color=green, width=.62, label='32 pulses')
    inputs.vlines(indices, 0., strengths, color=rust, lw=2.5, label='3 pulses')
    inputs.scatter(indices, strengths, color=rust, s=29, zorder=4)
    inputs.set(xlim=(-1, 32), ylim=(0, 1.04), xlabel='Turns ago', ylabel='Input amplitude',
               title=f"R382 fixture 0  |  both give codes {copy['first_code']}, {copy['second_code']}")
    inputs.legend(frameon=False, loc='upper right')
    labels = ['Beam, 1 read', 'Beam, 2 reads', 'Beam, 29 reads', 'Cascade, 1 read']
    for level, offset, color, legend in ((1, .18, green, 'Stiffer'), (8, -.18, rust, 'Softer')):
        counts = [next(row['passed'] for row in files['decisions'] if row['plan'] == name and row['scale'] == 1
                       and row['length'] == 32 and row['level'] == (0 if name == 'cascade' else level))
                  for name in ('beam1', 'beam2', 'beam29', 'cascade')]
        bars = records.barh(np.arange(4) + offset, counts, height=.31, color=color, label=legend)
        records.bar_label(bars, padding=3, fontsize=9)
    records.set(yticks=np.arange(4), yticklabels=labels, xlim=(0, 106), xticks=[0, 24, 48, 72, 96],
                xlabel='Certified out of 96 (cascade is one shared control)',
                title='R379  |  train vs isolated or alternating, base timing')
    records.legend(frameon=False, ncol=2, loc='lower right', fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is records else 'y', alpha=.15)
    figure.suptitle('When a reflection remembers age   |   Simulated 213.12 mm guide, not a hardware result', fontsize=15)
    figure.savefig(path, dpi=140)
    plt.close(figure)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files, binaries = study()
    folder.mkdir(parents=True, exist_ok=False)
    for key, entries in files.items():
        write_table(folder / f'{key}.csv', entries)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'cyclefold.png', files, binaries)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={key: len(rows) for key, rows in files.items()}, simulated_only=True, measured_host=False,
                    seeds=dict(level=validation.SEEDS, repeat=(*challenge.SEEDS, challenge.SECOND),
                               window=(*coincidence.SEEDS, coincidence.SECOND)),
                    rate_hz=RATE, filter_hz=LOWPASS, slot_s=SLOT, cue_s=END, wake_s=WAKE, deadline_s=.001,
                    period_s=PERIOD, turns=LAPS, steps=STEPS, window=WINDOW, allowance=running.ALLOWANCE,
                    segment_m=list(fold.DEVICE[1:4]), line=fold.DEVICE.line._asdict(), pilot_turns=EVENTS,
                    ratio=age.THROUGH, analog_rate=LAMBDA, direct_scale=PRECISION, direct_ratio=RATIO_CODE,
                    bits=BITS, noise=NOISE, tolerance=TOLERANCE, python=platform.python_version(), numpy=np.__version__,
                    scipy=scipy.__version__, matplotlib=matplotlib.__version__, zlib=zlib.ZLIB_RUNTIME_VERSION,
                    system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R365; input/output hashes', len(inputs), len(manifest['outputs']),
          'rows', sum(manifest['counts'].values()), folder)


if __name__ == '__main__':
    main()