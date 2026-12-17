"""R385-R403. Time selection, deliberately slipped arrivals and a four-marker readout."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis import cassette_thirdlook as look
from analysis import cassette_thirdlook_analog as analog
from analysis import cassette_thirdlook_clock as clock
from analysis import cassette_thirdlook_control as control
from analysis import cassette_thirdlook_cost as costs
from analysis import cassette_thirdlook_depth as depth
from analysis import cassette_thirdlook_design as physical
from analysis import cassette_thirdlook_live as live
from analysis import cassette_thirdlook_notch as notch
from analysis import cassette_thirdlook_register as register
from analysis import cassette_thirdlook_schedule as schedule
from analysis import cassette_thirdlook_symbol as symbol
from analysis import cassette_thirdlook_validation as validation
from analysis import cassette_thirdlook_walk as walk
from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_reader import GRID, RANGE
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_study import sources as upstream
from analysis.cassette_cyclefold_validation import COUNT, cases, inputs
from analysis.cassette_draft import ROOT
from analysis.cassette_expiry_study import verify
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_stencil_study import archive_fits
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, WINDOW
from simulations.cassette_flight import END, RATE, SLOT, WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


OUTPUT = look.PRIOR.parent / 'thirdlook_20261217'
MODULES = ('', '_analog', '_clock', '_control', '_cost', '_depth', '_design', '_live', '_notch', '_register',
           '_schedule', '_study', '_symbol', '_validation', '_walk')
PROTOCOLS = ('', '_analog', '_clock', '_control', '_cost', '_depth', '_design', '_forget', '_interference',
             '_notch', '_register', '_schedule', '_symbol', '_translate', '_validation', '_walk')
EXPECTED = dict(replay=96, legacy=29, screen=19848, critical=8, prune=1655, attempts=4, cover=29,
                clocks=10962, electrical=384, layouts=155, windows=620, frozen=4, retrieval=8, diagonal=16,
                square=47502, additions=192, forgetting=155, grid=450, offsets=50, selected=6,
                validation=1920, services=20, direct=576, direct_summary=6, fine=24,
                strengths=3456, strength_summary=36, peak=576, peak_summary=6, strength_fine=16,
                register_binary=384, register_binary_summary=4, symbols=2304, word_direct=1728, word_summary=42,
                word_fine=16, leakage=3072, breakdown=8, translated=1536, paired=16, moved_direct=576,
                moved_binary=1152, moved_binary_summary=12, moved_fine=12, cost=148)


def sources():
    previous = upstream()
    verify(look.PRIOR)
    accessed = ('inventory.json', 'running.npz', 'detection.npz', 'window_1.npz')
    return [*previous, *(look.PRIOR / name for name in accessed), ROOT / 'tests/test_cassette_thirdlook.py',
            *(ROOT / f'analysis/cassette_thirdlook{suffix}.py' for suffix in MODULES),
            *(ROOT / f'docs/CASSETTE_THIRDLOOK{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def stacked(values):
    return {name: np.stack(items) for name, items in values.items()}


def store_screen(files, arrays, name, matrix, extra, program, solutions):
    raw = defaultdict(list)
    for index, (row, proof) in enumerate(solutions):
        files['screen'].append(dict(plan=name, index=index, **row))
        for key, value in proof.items():
            raw[f'{name}_{key}'].append(value)
    arrays.update(stacked(raw))
    results, compact = schedule.cover(matrix, program, extra)
    files['cover'].extend(dict(plan=name, **item) for item in results)
    for key, value in compact._asdict().items():
        arrays[f'{name}_compact_{key}'] = value
    return compact


def clock_evidence(files, models, name, matrix, extra, picks=()):
    raw = defaultdict(list)
    for index, (row, proof) in enumerate(depth.triples(name, matrix, extra, picks)):
        if proof is None or row['slack'] <= extra:
            raise ValueError('unverified clock counterexample')
        files['clocks'].append(dict(index=index, **row))
        for key, array in proof.items():
            raw[f'clock_{name}_{key}'].append(array)
    models.update(stacked(raw))


def aligned_readers(files, binaries, models):
    matrix, extra = look.original()
    models.update(aligned=matrix, aligned_extra=extra, train=look.TRAIN.center, radius=look.TRAIN.radius)
    with np.load(look.PRIOR / 'detection.npz', allow_pickle=False) as archive:
        models['aligned_span'] = float(archive['windows_span'])
    results, signals = zip(*look.replay())
    files['replay'] = list(results)
    models['legacy'] = np.stack(signals)
    files['legacy'] = list(clock.legacy(models['legacy']))
    full = list(look.screen(matrix, extra))
    arrays = {}
    readers = {'full': store_screen(files, arrays, 'full', matrix, extra, schedule.bank(GRID, full), full)}
    files['critical'], files['prune'], files['attempts'], program, checked = schedule.select(matrix, extra, full, arrays)
    readers['short'] = store_screen(files, arrays, 'short', matrix, extra, program, checked)
    if not np.array_equal(readers['short'].picks, [5, 7, 12, 14, 16, 18, 19, 26]):
        raise ValueError('aligned schedule changed')
    binaries['aligned.npz'] = packed(**arrays)
    return readers


def electrical_readers(files, binaries, models):
    arrays, readers = {}, {}
    for index, (row, matrix, evidence) in enumerate(clock.electrical()):
        files['electrical'].append(dict(index=index, **row))
        arrays[f'control_{index}'] = matrix
        if evidence is not None:
            for label, value in evidence.items():
                arrays[f'control_{index}_{label}'] = value
    for row, matrix, evidence, spans in control.parallel():
        index = len(files['electrical'])
        files['electrical'].append(dict(index=index, **row))
        arrays[f'control_{index}'] = matrix
        arrays[f'control_{index}_spans'] = spans
        if evidence is not None:
            for label, value in evidence.items():
                arrays[f'control_{index}_{label}'] = value
        if not row['passed']:
            continue
        name, = [key for key, ratios in validation.FILTERS.items() if ' '.join(map(str, ratios)) == row['settings']]
        models[name + '_matrix'] = matrix
        results = list(look.screen(matrix, row['extra']))
        bank = schedule.bank(range(4), results)
        readers[name] = store_screen(files, arrays, name, matrix, row['extra'], bank, results)
    if readers.keys() != validation.FILTERS.keys():
        raise ValueError('voltage controls changed')
    binaries['electrical.npz'] = packed(**arrays)
    return readers


def layouts(files, binaries, designs, models):
    configurations = list(walk.survey())
    for index, (row, readings, _, _) in enumerate(configurations):
        files['layouts'].append(dict(index=index, **row))
        files['windows'].extend(dict(index=index, **detail) for detail in readings)
    for name, parameters in physical.NOMINATIONS.items():
        ranked = [entry[0] for entry in configurations if entry[0]['slip'] * parameters[0] > 0.]
        best = min(ranked, key=walk.rank)
        if (best['slip'], best['first'], best['loss']) != parameters:
            raise ValueError(f'different {name} design')
    raw = {}
    for row, matrix, fit in analog.forget(configurations):
        files['forgetting'].append(row)
        prefix = f"layout_{row['index']}_"
        raw[prefix + 'matrix'] = matrix
        raw[prefix + 'inverse'] = fit.inverse
        raw[prefix + 'witness'] = fit.witnesses
    selected = analog.nominate(files['forgetting'])
    if (selected['slip'], selected['first'], selected['loss']) != register.NOMINEE:
        raise ValueError('changed strength design')
    nominee, matrix, extra = register.nominated()
    chosen = np.fromstring(selected['indices'], sep=' ', dtype=int)
    np.testing.assert_array_equal(chosen, register.SCHEDULE)
    fixed = register.fixed(matrix, extra, chosen)
    models.update(register_matrix=matrix, register_extra=extra, register_indices=chosen, register_inverse=fixed.inverse)
    for field, value in nominee.program._asdict().items():
        models['register_' + field] = value
    binaries['layouts.npz'] = packed(**raw)
    raw = {}
    files['grid'], files['offsets'], files['selected'], moved, evidence = notch.design_grid(
        designs['reverse'], models['reverse_matrix'])
    for name, (design, limits) in moved.items():
        raw[name + '_limits'] = limits
        raw[name + '_sites'] = np.array([design.device.left, design.device.left + design.device.gap])
    binaries['offsets.npz'] = packed(**raw, **evidence)
    return nominee, fixed, moved


def retrieval(files, binaries, models, designs, readers):
    configurations = depth.strengths(models['aligned'], models['aligned_extra'], readers['short'],
                                     designs, models, files['frozen'])
    archive_fits(files, models, 'retrieval', depth.recover(configurations, files['diagonal']))
    recovery = {}
    for name in designs:
        extra = next(row['extra'] for row in files['frozen'] if row['plan'] == name)
        rows, witnesses, candidates = analog.search(models[name + '_matrix'], extra)
        files['square'].extend(dict(plan=name, index=index, **row) for index, row in enumerate(rows))
        binaries[f'square_{name}.npz'] = packed(witness=witnesses)
        recovery[name] = live.schedules(candidates)
        for index, (row, fit) in enumerate(candidates):
            files['additions'].append(dict(plan=name, index=index, **row))
            models[f'{name}_{index}_inverse'] = fit.inverse
            models[f'{name}_{index}_witness'] = fit.witnesses
    return recovery


def nominal(files, binaries):
    designs, files['frozen'], models = physical.freeze()
    aligned = aligned_readers(files, binaries, models)
    print('aligned readers verified', flush=True)
    filters = electrical_readers(files, binaries, models)
    print('voltage comparisons verified', flush=True)
    clocks = {}
    clock_evidence(files, clocks, 'aligned', models['aligned'], models['aligned_extra'])
    for name, design in designs.items():
        extra = next(row['extra'] for row in files['frozen'] if row['plan'] == name)
        clock_evidence(files, clocks, name, models[name + '_matrix'], extra, design.program.picks)
    binaries['clocks.npz'] = packed(**clocks)
    print('all three-time alternatives tested', flush=True)
    recovery = retrieval(files, binaries, models, designs, aligned)
    nominee, fixed, moved = layouts(files, binaries, designs, models)
    binaries['model.npz'] = packed(**models)
    for name, rows in files.items():
        if rows and len(rows) != EXPECTED[name]:
            raise ValueError(f'incomplete nominal table {name}: {len(rows)}/{EXPECTED[name]}')
    return designs, models, aligned, filters, recovery, nominee, fixed, moved


def detection(files, binaries, designs, models, aligned, filters):
    records, changes = validation.installations()
    span = models['aligned_span']
    files['validation'], files['direct'], raw = validation.validate(records, changes, designs, aligned, span, filters)
    files['services'] = list(validation.summary(files['validation']))
    files['direct_summary'] = list(costs.controls(files['direct']))
    files['fine'] = list(validation.refine(records, files['validation'], raw, designs, aligned, span))
    binaries['fixtures.npz'] = packed(**inputs(records), component_errors=changes)
    for key, values in raw.items():
        binaries[f'validation_{key}.npz'] = packed(**values)


def analog_trials(files, binaries, designs, recovery, nominee, fixed):
    records = list(cases(seeds=register.SEEDS))
    files['strengths'], files['peak'], files['register_binary'], raw = live.register(
        records, nominee, fixed, designs, recovery)
    files['strength_summary'] = list(live.summary(files['strengths']))
    files['peak_summary'] = list(costs.controls(files['peak']))
    files['register_binary_summary'] = list(validation.summary(files['register_binary']))
    files['strength_fine'] = list(live.refine(records, files['strengths'], raw, nominee, fixed))
    binaries['strength_fixtures.npz'] = packed(**inputs(records))
    for key, values in raw.items():
        binaries[f'strength_{key}.npz'] = packed(**values)


def ordered(files, binaries, designs, models, moved):
    records = list(cases(seeds=symbol.SEEDS))
    files['symbols'], files['word_direct'], raw = symbol.validate(records, designs, models)
    files['word_summary'] = list(symbol.summary([*files['symbols'], *files['word_direct']]))
    files['word_fine'] = list(symbol.refine(records, files['symbols'], designs, raw))
    files['leakage'] = list(symbol.interference(files['symbols'], designs, raw))
    files['breakdown'] = list(symbol.breakdown(files['leakage']))
    binaries['words.npz'] = packed(**inputs(records), **{f'word_{key}': value for key, value in raw.items()})
    records = list(cases(seeds=notch.SEEDS))
    files['translated'], files['moved_binary'], files['moved_direct'], raw = notch.challenge(records, moved)
    files['paired'] = list(notch.paired(files['translated']))
    files['moved_binary_summary'] = list(validation.summary(files['moved_binary']))
    files['moved_fine'] = list(notch.refine(records, files['translated'], moved, raw))
    binaries['translated.npz'] = packed(**inputs(records), **{f'word_{key}': value for key, value in raw.items()})


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected table set')
    dimensions = ('study', 'task', 'plan', 'guide', 'model', 'fixture', 'level', 'scale', 'phase', 'age', 'minimum',
                  'method', 'offset', 'factor', 'left_us', 'right_us', 'tau_ms', 'reads', 'sample', 'kind', 'step',
                  'positions', 'settings', 'indices', 'slip', 'first', 'loss', 'attempt', 'removed', 'reason', 'index')
    for key, count in EXPECTED.items():
        rows = files[key]
        if len(rows) != count:
            raise ValueError(f'incomplete {key}: {len(rows)}/{count}')
        labels = [name for name in dimensions if name in rows[0]]
        if len({tuple(row[name] for name in labels) for row in rows}) != count:
            raise ValueError(f'duplicate {key} identity')
        for row in rows:
            if row.keys() != rows[0].keys() or any(isinstance(value, (float, np.floating)) and not np.isfinite(value)
                                                  for value in row.values()):
                raise ValueError(f'inconsistent {key} fields')
            if 'fixtures' in row:
                classified = sum(row.get(label) or 0 for label in ('passed', 'failed', 'overload', 'unresolved'))
                if row['fixtures'] != COUNT or classified > COUNT:
                    raise ValueError(f'incomplete {key} settings')
            elif row.get('passed') and (row.get('collision') or row.get('impossible') or row.get('failed')
                                       or row.get('overload') or row.get('latest_us', 0.) > 1000.
                                       or row.get('upper', 0.) > TOLERANCE):
                raise ValueError(f'unsupported {key} service')
    for key in ('fine', 'strength_fine', 'word_fine', 'moved_fine'):
        if any(row['aggregate'] >= ALLOWANCE for row in files[key]):
            raise ValueError('numerical allowance exceeded')
    for item in files['breakdown']:
        summary, = [row for row in files['word_summary'] if row['minimum'] == .25
                    and all(row[key] == item[key] for key in ('plan', 'level', 'scale'))]
        if item['actual'] != summary['passed']:
            raise ValueError('changed four-word count')
    if any(row['slack'] <= row['extra'] for row in files['clocks']):
        raise ValueError('unresolved schedule')
    if any(row['passed'] and row['peak'] >= RANGE for row in files['validation']):
        raise ValueError('clipped deployment')


def study():
    files, binaries = {name: [] for name in EXPECTED}, {}
    designs, models, aligned, filters, recovery, nominee, fixed, moved = nominal(files, binaries)
    print('nominal programs verified', flush=True)
    detection(files, binaries, designs, models, aligned, filters)
    analog_trials(files, binaries, designs, recovery, nominee, fixed)
    ordered(files, binaries, designs, models, moved)
    all_designs = {**designs, 'register': nominee, **{name: pair[0] for name, pair in moved.items()}}
    files['cost'] = list(costs.ledger(files, all_designs, {**aligned, **filters}, recovery))
    reconcile(files)
    return files, binaries, models


def plot(path, files, models):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    green, rust, ink = '#007665', '#ac4027', '#182f39'
    colors = ['#1b639b', green, '#b75d10', '#96345f']
    figure, axes = plt.subplots(2, 2, figsize=(14.4, 9.), layout='constrained')
    seconds = (SAMPLES + WAKE - END) * 1e6
    for axis, plan, title in zip(axes[0], ('reverse', 'forward'),
                                 ('Return 7 ticks early  |  oldest first', 'Return 7 ticks late  |  newest first')):
        matrix = models[plan + '_matrix']
        for age, (color, sample) in enumerate(zip(colors, models[plan + '_picks'])):
            axis.plot(seconds, matrix[:, age], lw=1.8, color=color, label=('Latest' if not age else f'Age {age}'))
            axis.scatter(seconds[sample], matrix[sample, age], color=color, edgecolor='white', s=50, zorder=3)
        axis.axhline(0., color=ink, lw=.7)
        axis.set(title=title, xlabel='Time after cue (us)', ylabel='ADC input per unit pulse', ylim=(-.24, 1.14))
        axis.legend(ncol=4, frameon=False, loc='upper center', fontsize=9)
    comparison, word = axes[1]
    for level, offset, color in ((1, .18, green), (8, -.18, rust)):
        labels = ('full', 'short', 'forward', 'reverse')
        counts = [next(item['passed'] for item in files['services'] if item['plan'] == name and
                       item['level'] == level and item['scale'] == 1) for name in labels]
        bars = comparison.barh(np.arange(4) + offset, counts, height=.31, color=color,
                               label='Stiffer' if level == 1 else 'Softer')
        comparison.bar_label(bars, padding=3, fontsize=9)
    comparison.set(yticks=range(4), yticklabels=['Aligned / 29', 'Aligned / 8', 'Forward / 4', 'Reverse / 4'],
                   xlabel='Certified assemblies out of 96', xlim=(0, 106), xticks=[0, 24, 48, 72, 96],
                   title='R392  |  train versus up to three events or alternation')
    comparison.legend(loc='lower right', ncol=2, frameon=False, fontsize=9)
    for number, (plan, label, color) in enumerate((('baseline', 'Original ports', '#536d80'),
                                                   ('original', 'Both moved 1.08 mm', green))):
        counts = [next(row['passed'] for row in files['paired'] if (row['plan'], row['level'], row['scale'])
                       == (plan, level, scale)) for level in (1, 8) for scale in (1, 5)]
        bars = word.bar(np.arange(4) + (number - .5) * .36, counts, width=.35, color=color, label=label)
        word.bar_label(bars, padding=3, fontsize=9)
    word.set(xticks=range(4), xticklabels=['Stiff', 'Stiff, 5x', 'Soft', 'Soft, 5x'], ylim=(0, 123),
             xlabel='Supports and period-error multiplier', ylabel='All 81 words correct / 96 guides',
             title='R402  |  four signed markers, minimum strength 0.25')
    word.legend(frameon=False, ncol=2, fontsize=9, loc='upper center')
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is comparison else 'y', alpha=.18)
    figure.suptitle('One pickup, four different ages   |   Simulated returns, no hardware result', fontsize=15)
    figure.savefig(path, dpi=140)
    plt.close(figure)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib

    digests = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files, binaries, models = study()
    folder.mkdir(parents=True, exist_ok=False)
    for key, entries in files.items():
        write_table(folder / f'{key}.csv', entries)
    for name, data in binaries.items():
        (folder / name).write_bytes(data)
    plot(folder / 'thirdlook.png', files, models)
    metadata = dict(inputs=digests, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={key: len(entries) for key, entries in files.items()}, simulated_only=True, measured_host=False,
                    seeds=dict(binary=(*validation.SEEDS, validation.POLE_SEED), register=register.SEEDS,
                               words=symbol.SEEDS, translated=notch.SEEDS),
                    rate_hz=RATE, filter_hz=LOWPASS, slot_s=SLOT, cue_s=END, wake_s=WAKE, deadline_s=.001,
                    period_s=PERIOD, turns=LAPS, steps=STEPS, window=WINDOW, allowance=ALLOWANCE,
                    common_line=DEVICE.line._asdict(), geometry=dict(**physical.NOMINATIONS, register=register.NOMINEE),
                    bits=BITS, noise=NOISE, tolerance=TOLERANCE, python=platform.python_version(), numpy=np.__version__,
                    scipy=scipy.__version__, matplotlib=matplotlib.__version__, zlib=zlib.ZLIB_RUNTIME_VERSION,
                    system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    print('verified R384; input/output hashes', len(digests), len(metadata['outputs']),
          'rows', sum(metadata['counts'].values()), folder)


if __name__ == '__main__':
    main()