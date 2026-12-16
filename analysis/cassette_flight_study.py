"""R313-R327. Can a later cue select a past interval still in flight? Offline only."""

import argparse
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis.cassette_draft import ROOT
from analysis.cassette_expiry_study import verify
from analysis.cassette_flight import NOISE, TOLERANCE, apertures, limits, open_paths
from analysis.cassette_flight_challenge import COUNT, EVENT_SEED, SEED, challenge, summary
from analysis.cassette_flight_history import BITS, ERROR, HISTORY, assessments, guides, matrices, ranged, velocity_paths
from analysis.cassette_flight_plate import compare as plate_control
from analysis.cassette_flight_taps import RETURN, budget, compare, rates, readers
from analysis.cassette_flight_tolerance import ECHOES, KEPT, TARGET, compile_reader, fixed, sweep as tolerances
from analysis.cassette_flight_two import POSITIONS, TARGETS, sweep as two_ages
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_synchrony_study import OUTPUT as PRIOR, sources as prior_sources
from simulations.cassette_fixed_rom import REFERENCE_Q
from simulations.cassette_flight import BETA, DISTANCES, END, FAST, RATE, READS, SLOT, WAKE, late_matrix, plate, read, scales
from simulations.cassette_flight_controls import LENGTH, alternatives
from simulations.cassette_flight_guide import DELAY, INDICES, RETURNS
from simulations.cassette_frame_transient import LOWPASS


OUTPUT = PRIOR.parent / 'flight_20261216'
MODULES = ('', '_history', '_two', '_tolerance', '_taps', '_challenge', '_plate')
SIMULATIONS = ('', '_open', '_controls', '_guide')
PROTOCOLS = (*MODULES, '_wake', '_open', '_limit', '_control', '_velocity', '_echo', '_fixed', '_budget')
EXPECTED = dict(scales=20, finite=9, open=7, alternatives=12, limits=44, history=36, velocity=24,
                ranged=60, echo=150, two=60, tolerance=150, fixed=450, taps=16, fixtures=128,
                challenge=1536, services=12, bounded=24, budget=12, rates=60)


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, PRIOR / 'inventory.json', Path(__file__), ROOT / 'tests/test_cassette_flight.py',
            *(ROOT / f'analysis/cassette_flight{suffix}.py' for suffix in MODULES),
            *(ROOT / f'simulations/cassette_flight{suffix}.py' for suffix in SIMULATIONS),
            *(ROOT / f'docs/CASSETTE_FLIGHT{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def propagation(files):
    files['scales'] = list(scales())
    files['finite'] = list(apertures())
    models = {f'plate{distance}': read(late_matrix(plate(distance))) for distance in DISTANCES}
    for row, matrix in open_paths():
        name = 'open_%d_%g' % (row['mm'], row['speed_factor'])
        models[name] = matrix
        files['open'].append(dict(design=name, **row))
    for name, matrix, bill in alternatives():
        models[name] = matrix
        files['alternatives'].append(dict(design=name, rows=len(matrix), **bill))
    files['limits'] = list(limits(models))
    return packed(**models)


def history(files):
    stored = {}
    for key, paths in (('history', matrices()), ('velocity', velocity_paths())):
        for name, matrix, span in paths:
            label = key + '_' + name
            stored[label] = matrix
            for row, result in assessments(name, matrix, span):
                files[key].append(row)
                suffix = label + '_' + str(row['prior'])
                stored['inverse_' + suffix] = result.inverse
                stored['witness_' + suffix] = result.witnesses
            files['ranged'].extend(dict(readout=key, **row) for row in ranged(name, matrix))
    return packed(**stored)


def archive_solutions(records, solutions, bounded=False):
    stored = dict(slots=INDICES[:68] if bounded else INDICES)
    for index, (row, matrix, result) in enumerate(solutions):
        records.append(dict(index=index, **row))
        stored[f'matrix_{index}'] = matrix
        stored[f'inverse_{index}'] = result.inverse
        stored[f'witness_{index}'] = result.witnesses
    return packed(**stored)


def frozen_readers(designs, compiled):
    stored = dict(slots=INDICES, targets=TARGETS, positions=POSITIONS)
    for name, reader in designs.items():
        stored['inverse_' + name] = reader.inverse
        stored['indices_' + name] = reader.indices
        stored['span_' + name] = reader.span
    for index, (span, variants) in enumerate(compiled.values()):
        stored[f'calibration_{index}'] = span
        for name, inverse in variants.items():
            stored[f'compiled_{index}_{name}'] = inverse
    return packed(**stored)


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected result table')
    dimensions = ('path', 'hz', 'mm', 'order', 'design', 'units', 'prior', 'readout', 'ticks', 'echo',
                  'paths', 'kind', 'change', 'plan', 'length_mm', 'fixture', 'requests')
    for name, number in EXPECTED.items():
        entries = files[name]
        if len(entries) != number:
            raise ValueError(f'incomplete {name}: {len(entries)}/{number}')
        keys = [key for key in dimensions if key in entries[0]]
        if len({tuple(row[key] for key in keys) for row in entries}) != number:
            raise ValueError(f'duplicate {name} condition')
        for row in entries:
            if row.keys() != entries[0].keys():
                raise ValueError(f'inconsistent fields in {name}')
            if row.get('passed') and (row.get('impossible') or row.get('failed_example') or row.get('overload')):
                raise ValueError(f'contradictory certificate in {name}')
            if 'lower' in row and 'upper' in row and row['lower'] > row['upper'] + 1e-7:
                raise ValueError(f'inverted error bounds in {name}')
    if max(row['quadrature'] for row in files['open']) >= 1e-7:
        raise ValueError('open path not converged')
    for row in files['services']:
        if row['fixtures'] != COUNT or row['served'] + row['failed'] > COUNT or row['served'] > row['correct']:
            raise ValueError('invalid served count')
    for row in files['challenge']:
        if row['served'] and (row['deadline_us'] > 1000. or not row['correct'] or not row['passed']):
            raise ValueError('unearned late-read credit')
    common = {(row['ticks'], row['echo'], row['paths']): row['upper'] for row in files['echo']
              if row['ticks'] in (24, 25, 26)}
    expanded = {(row['ticks'], row['echo'], row['paths']): row['recent'] for row in files['two']
                if row['echo'] in RETURNS}
    if len(common) != 30 or common.keys() != expanded.keys():
        raise ValueError('missing shared echo settings')
    if any(abs(common[key] - expanded[key]) > 1e-7 for key in common):
        raise ValueError('adding a request changed earlier answers')


def study():
    files = {name: [] for name in EXPECTED}
    binaries = {'propagation.npz': propagation(files), 'history.npz': history(files)}
    binaries['echo.npz'] = archive_solutions(files['echo'], guides())
    binaries['two.npz'] = archive_solutions(files['two'], two_ages())
    files['tolerance'] = list(tolerances())
    compiled = {echo: compile_reader(echo) for echo in ECHOES}
    files['fixed'] = list(fixed(compiled))
    designs = readers()
    files['taps'] = list(compare(designs))
    binaries['readers.npz'] = frozen_readers(designs, compiled)
    files['fixtures'], files['challenge'], raw = challenge(designs)
    files['services'] = list(summary(files['challenge']))
    binaries['challenge.npz'] = packed(**raw, target=raw['history'] @ TARGET.T)
    binaries['bounded.npz'] = archive_solutions(files['bounded'], plate_control(), bounded=True)
    files['budget'] = list(budget(designs, files['services']))
    files['rates'] = list(rates(files['budget']))
    reconcile(files)
    return files, binaries, raw['history'][0]


def plot(path, files, history_values):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    teal, blue, rust, ink, faint = '#007969', '#235e91', '#ae4427', '#203139', '#91a0a3'
    figure = plt.figure(figsize=(14, 9), layout='constrained')
    grid = figure.add_gridspec(3, 2, height_ratios=[1., .8, 1.35])
    space = figure.add_subplot(grid[0, :])
    timing = figure.add_subplot(grid[1, :])
    phase, success = figure.add_subplot(grid[2, 0]), figure.add_subplot(grid[2, 1])
    speed = LENGTH * RATE / DELAY
    position = np.linspace(0., .216, 3001)
    slot = 4 - position / (speed * SLOT)
    wave = np.sin(np.pi * slot) ** 2
    for index, coefficient in zip(INDICES, history_values):
        mask = (slot >= index) & (slot < index + 1)
        color = teal if 0 <= index < 4 else blue if -13 <= index < -9 else faint
        space.plot(position[mask] * 1000, wave[mask] * coefficient, color=color, lw=2)
    for start, stop, color, name in ((0, 4, teal, 'Latest four slots'), (13, 17, blue, 'Earlier four slots')):
        bounds = np.array([start, stop]) * SLOT * speed * 1000
        space.axvspan(*bounds, color=color, alpha=.09)
        space.text(bounds.mean(), 1.09, name, color=color, ha='center', weight='bold')
    for location in (72, 216):
        space.axvline(location, color=ink, lw=1.2, ls='--')
        space.text(location - 1, -.99, f'Tap at {location} mm', ha='right', fontsize=9)
    space.annotate('Travel', xy=(126, .97), xytext=(94, .97), va='center', arrowprops=dict(arrowstyle='->'))
    space.set(xlim=(0, 218), ylim=(-1.16, 1.36), xticks=range(0, 217, 24), xlabel='Distance along the ideal guide (mm)',
              ylabel='Signed amplitude', title='At the cue, both requested intervals have ended at the source')
    timing.axvspan(0, (WAKE - END) * 1e6, color=faint, alpha=.22)
    for height, start, color in ((1, DELAY - 16, teal), (0, 3 * DELAY - 17 * 4, blue)):
        for index in range(4):
            left = (start + 4 * index) / RATE * 1e6
            timing.barh(height, SLOT * 1e6 - 1, .44, left=left, color=color, alpha=.82)
    budget, = [row for row in files['budget'] if row['plan'] == 'compact' and row['path'] == 'taps']
    timing.axvline(budget['cue_to_data_us'], color=rust, ls='--', lw=1.4)
    timing.text(45, 1.4, 'Receiver awake', color=ink, ha='left', fontsize=9)
    timing.text(budget['cue_to_data_us'] - 4, 1.4, 'Last acquisition bin', ha='right', color=rust, fontsize=9)
    indices = next(row['indices'] for row in files['taps'] if row['plan'] == 'compact' and row['length_mm'] == 216)
    selected = np.fromstring(indices, dtype=int, sep=' ')
    timing.scatter((WAKE - END + (selected % KEPT + .5) / RATE) * 1e6, 1 - selected // KEPT - .32,
                   marker='|', s=100, color=ink)
    timing.set(xlim=(0, 667), ylim=(-.64, 1.72), yticks=[0, 1], yticklabels=['Far tap', 'Near tap'],
               xlabel='Time after cue (us)   |   Bars: unfiltered arrivals, ticks: selected filtered samples',
               title='Two windows arrive together while the receiver is on')
    for name, label, color in (('full', 'All returns', blue), ('first', 'First echo only', teal)):
        entries = [row for row in files['echo'] if row['paths'] == name and row['echo'] == .2]
        phase.semilogy([row['ticks'] for row in entries], [row['upper'] for row in entries], 'o-',
                       color=color, label=label, markersize=4)
    phase.axhline(TOLERANCE, color=rust, ls='--', label='0.05 limit')
    phase.set(xlabel='One-way delay (48 kHz ticks)', ylabel='Worst coefficient error bound',
              title='72 mm echo guide: alignment changes the recent read', xticks=range(18, 33, 2), ylim=(.0003, 2.))
    phase.legend(loc='upper center', ncol=3, frameon=False, fontsize=8.5)
    outcomes = {(row['plan'], row['path']): row['served'] for row in files['services']}
    plans = [('nominal', 'echo', 'Short echo, 29'), ('sum', 'stray', 'Tap sum, 29'),
             ('peaks', 'stray', 'Peak reads, 8'), ('compact', 'stray', 'Selected reads, 16'),
             ('separate', 'stray', 'Full pair, 58'), ('ring', 'ring', 'Continuous ring')]
    bars = success.barh([label for _, _, label in plans], [outcomes[name, path_name] for name, path_name, _ in plans],
                        color=[rust, blue, blue, teal, teal, ink], height=.6)
    success.bar_label(bars, padding=4, fontsize=9)
    success.invert_yaxis()
    success.set(xlim=(0, 146), xlabel='Setups meeting the bound for all inputs / 128',
                title='Two ages with combined errors and stray tap paths')
    for axis in (space, timing, phase, success):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis in (timing, success) else 'y', alpha=.18)
    figure.suptitle('A moving record, not a faster wire   |   Model only, not a measured delay line', fontsize=15)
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
    files, binaries, history_values = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, entries in files.items():
        write_table(folder / f'{name}.csv', entries)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'flight.png', files, history_values)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(entries) for name, entries in files.items()}, simulated_only=True,
                    measured_host=False, seeds=dict(fixture=SEED, event=EVENT_SEED), rate_hz=RATE, filter_hz=LOWPASS,
                    slot_s=SLOT, cue_s=END, wake_s=WAKE, reads=READS, final_reads=KEPT, target_slots=TARGETS.tolist(),
                    history=HISTORY, guide_ticks=DELAY, guide_m_s=LENGTH * RATE / DELAY, echo=RETURN,
                    beta=BETA, quality=REFERENCE_Q, fast_m_s=FAST, tolerance=TOLERANCE, bits=BITS,
                    normalized_noise=NOISE, rounding_and_noise=ERROR, python=platform.python_version(),
                    numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__,
                    zlib=zlib.ZLIB_RUNTIME_VERSION, system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R312; inputs and outputs', len(inputs), len(manifest['outputs']),
          'rows', sum(manifest['counts'].values()), folder)


if __name__ == '__main__':
    main()