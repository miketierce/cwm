"""R328-R346. Does a prescribed travel lag compute a signed change? Offline only."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis.cassette_draft import ROOT
from analysis.cassette_expiry_study import verify as verify_archive
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_flight_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_rendezvous import nominal
from analysis.cassette_rendezvous_bin import reflected_cases, resolve
from analysis.cassette_rendezvous_challenge import EVENT_SEED, SEED, challenge, controls, summary
from analysis.cassette_rendezvous_cost import budget, missing
from analysis.cassette_rendezvous_design import basis_waves, choose, design, polarities, reference, verify
from analysis.cassette_rendezvous_end import adjusted, best, survey as end_survey
from analysis.cassette_rendezvous_error import counterfactuals, decomposition
from analysis.cassette_rendezvous_image import compile_pin, survey as image_survey
from analysis.cassette_rendezvous_load import port_survey, survey
from analysis.cassette_rendezvous_phase import PHASES, scan, time_test
from analysis.cassette_rendezvous_pilot import TRAINING, pilot_sweep
from analysis.cassette_rendezvous_return import (
    END_SEED, SEEDS as RETURN_SEEDS, full_reader, refine as refine_pin, validate as validate_pin,
)
from analysis.cassette_rendezvous_shape import SPAN, convergence, shapes
from analysis.cassette_rendezvous_validation import SEEDS, refine, totals, validate
from simulations.cassette_flight import END, RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import DIFFERENCE, LAG, SPEED, geometry
from simulations.cassette_rendezvous_causal import PERIODS, STEPS
from simulations.cassette_rendezvous_filament import DISTANCES, transit
from simulations.cassette_rendezvous_shape import SHAPES, effort


OUTPUT = PRIOR.parent / 'rendezvous_20261216'
MODULES = ('', '_bin', '_challenge', '_cost', '_design', '_end', '_error', '_image', '_load', '_phase',
           '_pilot', '_return', '_shape', '_validation')
SIMULATIONS = ('', '_causal', '_filament', '_shape')
PROTOCOLS = (*MODULES, '_read', '_causal', '_filament', '_port', '_audit')
EXPECTED = dict(geometry=6, nominal=102, effort=3, shapes=18, phase=384, clock=45, transit=28, convergence=8,
                load=336, ports=192, design=1280, programs=10, polarity=8, fixtures=96, challenge=768, summary=8,
                errors=480, counterfactuals=14, pilots=1728, pilot_summary=18, validation=6144, services=48,
                fine=2, bins=13, image=96, pinned=256, ends=154, adjusted=256, reflected=1920, return_services=20,
                return_fine=4, return_bins=7, missing=1024, cost=68)


def sources():
    upstream = prior_sources()
    verify_archive(PRIOR)
    return [*upstream, PRIOR / 'inventory.json', Path(__file__), ROOT / 'tests/test_cassette_rendezvous.py',
            *(ROOT / f'analysis/cassette_rendezvous{suffix}.py' for suffix in MODULES),
            *(ROOT / f'simulations/cassette_rendezvous{suffix}.py' for suffix in SIMULATIONS),
            *(ROOT / f'docs/CASSETTE_RENDEZVOUS{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def initial(files):
    archive = dict(slots=INDICES, target=DIFFERENCE, pilots=TRAINING, basis=basis_waves())
    for index, (row, matrix) in enumerate(geometry()):
        files['geometry'].append(dict(index=index, **row))
        archive[f'geometry_{index}'] = matrix
    for index, (row, matrix, fit) in enumerate(nominal()):
        files['nominal'].append(dict(index=index, **row))
        archive[f'matrix_{index}'] = matrix
        archive[f'inverse_{index}'] = fit.inverse
        archive[f'witness_{index}'] = fit.witnesses
    files['effort'] = [effort(shape) for shape in SHAPES]
    files['shapes'] = [row for row, _, _ in shapes()]
    files['phase'] = list(scan())
    files['clock'] = list(time_test(files['phase']))
    files['transit'] = list(transit())
    files['convergence'] = list(convergence())
    files['load'] = list(survey(files['phase']))
    files['ports'] = list(port_survey(files['phase']))
    return archive


def store_programs(archive, prefix, programs):
    for name, program in programs.items():
        key = prefix + name
        archive[key + '_phase'] = program.phase
        archive[key + '_gain'] = program.gain
        archive[key + '_weights'] = program.weights
        archive[key + '_pulses'] = program.pulses()
        archive[key + '_decoder'] = program.reader().inverse


def compile_study(files, archive):
    for opposed in (False, True):
        ports = reference(opposed)
        candidates = list(design(ports))
        chosen = choose(candidates)
        files['design'].extend(row for row, _ in candidates)
        checks = list(verify(ports, chosen))
        for entry in checks:
            match, = [row for row, program in candidates if program is chosen[entry['family']]]
            if abs(entry['upper'] - match['upper']) > 1e-7:
                raise ValueError('launch superposition disagrees with full propagation')
        files['programs'].extend(checks)
        store_programs(archive, 'opposed_' if opposed else 'same_', chosen)
        if opposed:
            programs = chosen
    files['polarity'] = list(polarities(programs['ordinary']))
    baseline = controls()
    for name, reader in dict(**baseline, pin_reference=full_reader()).items():
        archive[name + '_decoder'] = reader.inverse
        archive[name + '_indices'] = reader.indices
    files['image'] = list(image_survey(files['phase']))
    configured, pin = compile_pin(PHASES)
    files['pinned'] = [row for row, _ in configured]
    store_programs(archive, 'pinned_', pin)
    ends = list(end_survey())
    files['ends'] = [row for row, _ in ends]
    winner, _ = best(ends)
    if (winner['compliance_us'], winner['drag'], winner['move']) != (0., 0., 2):
        raise ValueError('different termination from the frozen R344 configuration')
    revised, final_pin = adjusted(winner)
    files['adjusted'] = [row for row, _ in revised]
    store_programs(archive, 'moved_', final_pin)
    return programs, baseline, final_pin


def witness_table(entries, archive, label, iterator):
    for index, (row, evidence) in enumerate(iterator):
        entries.append(dict(index=index, **row))
        for key, value in evidence.items():
            archive[f'{label}_{index}_{key}'] = value


def trials(files, binaries, programs, baseline, pin):
    evidence = {}
    files['fixtures'], files['challenge'], raw = challenge(programs, baseline)
    files['summary'] = list(summary(files['challenge']))
    examples = []
    for index, (row, corner) in enumerate(decomposition(programs, raw)):
        files['errors'].append(dict(index=index, **row))
        examples.append(corner)
    for name, values in zip(('input', 'noise', 'capture', 'error'), zip(*examples)):
        evidence['corner_' + name] = np.stack(values)
    failed = [row['fixture'] for row in files['errors'] if row['plan'] == 'two36' and row['failure']]
    files['counterfactuals'] = list(counterfactuals(programs['two36'], failed, raw))
    files['pilots'] = list(pilot_sweep(programs, baseline, raw))
    files['pilot_summary'] = list(totals(files['pilots']))
    binaries['challenge.npz'] = packed(**raw)
    files['validation'], raw = validate(programs, baseline)
    files['services'] = list(totals(files['validation']))
    files['fine'] = list(refine(programs, files['validation']))
    witness_table(files['bins'], evidence, 'bin', resolve(programs, files['validation'], raw))
    triples = []
    for plan in ('ordinary', 'two36'):
        for fixture, matrix in enumerate(raw[plan + '_1_matrix']):
            for row, history in missing(matrix):
                files['missing'].append(dict(index=len(triples), plan=plan, fixture=fixture, **row))
                triples.append(history)
    evidence['triples'] = np.stack(triples)
    binaries['validation.npz'] = packed(**raw)
    files['reflected'], raw = validate_pin(programs, pin, baseline)
    files['return_services'] = list(totals(files['reflected']))
    files['return_fine'] = list(refine_pin(pin, files['reflected']))
    witness_table(files['return_bins'], evidence, 'return', reflected_cases(pin['shared'], files['reflected'], raw))
    binaries['reflected.npz'] = packed(**raw)
    binaries['witnesses.npz'] = packed(**evidence)
    for study_name, table in (('R340', 'services'), ('R344', 'return_services')):
        files['cost'].extend(budget(study_name, files[table], programs, pin, baseline))


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected tables')
    dimensions = ('near', 'far', 'sign', 'mode', 'retained', 'request', 'shape', 'phase', 'choice', 'method',
                  'shift_us', 'diameter_um', 'hz', 'load', 'plan', 'launcher_us', 'source_us', 'opposed',
                  'family', 'launch', 'reads', 'fixture', 'removed', 'pilots', 'level', 'compliance_us', 'drag',
                  'move', 'omitted', 'study')
    for table, count in EXPECTED.items():
        entries = files[table]
        if len(entries) != count:
            raise ValueError(f'incomplete {table}: {len(entries)}/{count}')
        keys = [name for name in dimensions if name in entries[0]]
        if len({tuple(entry[key] for key in keys) for entry in entries}) != count:
            raise ValueError(f'duplicate {table} condition')
        for row in entries:
            if row.keys() != entries[0].keys():
                raise ValueError(f'inconsistent {table} fields')
            if row.get('passed') and (row.get('overload') or row.get('impossible') or row.get('failed_example')):
                raise ValueError(f'inconsistent {table} bound')
            if 'lower' in row and 'upper' in row and row['lower'] > row['upper'] + 1e-7:
                raise ValueError(f'inverted {table} bounds')
            if 'fixtures' in row and 'served' in row:
                if row['served'] + row.get('failed', 0) > row['fixtures'] or row['served'] > row.get('correct', count + 128):
                    raise ValueError(f'inconsistent {table} count')
            elif row.get('served') and (row['upper'] > TOLERANCE or row['overload'] or not row['correct']):
                raise ValueError(f'unearned {table} service')
    for row in files['fine'] + files['return_fine']:
        if not row['same'] or row['change'] >= 1e-6:
            raise ValueError('resolution affected the registered result')
    for table, size in (('pilot_summary', 96), ('services', 128), ('return_services', 96)):
        if any(row['fixtures'] != size for row in files[table]):
            raise ValueError(f'incomplete {table} assemblies')
    for table in ('services', 'return_services'):
        for row in files[table]:
            if row['plan'] == 'electrical':
                original, = [entry for entry in files[table] if entry['plan'] == 'balance'
                             and row['level'] == entry['level'] and row['pilots'] == entry['pilots']]
                if row['served'] != original['served'] or abs(row['worst'] - original['worst']) > 1e-8:
                    raise ValueError('changed reciprocal control')


def study():
    files = {name: [] for name in EXPECTED}
    archive = initial(files)
    programs, baseline, pin = compile_study(files, archive)
    binaries = {'model.npz': packed(**archive)}
    trials(files, binaries, programs, baseline, pin)
    reconcile(files)
    return files, binaries, programs


def plot(path, files, programs):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from simulations.cassette_rendezvous_shape import waveform

    teal, blue, rust, ink = '#007969', '#235e91', '#ad4222', '#203139'
    figure, axes = plt.subplots(2, 2, figsize=(14, 8.6), layout='constrained')
    (meeting, pulses), (bounds, end) = axes
    for index in range(4):
        old = (index - LAG - 4) * SLOT * 1000
        recent = (index - 4) * SLOT * 1000
        arrival = recent + DISTANCES[0] * 1000 / SPEED
        meeting.plot([old, arrival], [DISTANCES[1] * 1000, 0], color=blue, lw=1.7)
        meeting.plot([recent, arrival], [-DISTANCES[0] * 1000, 0], color=teal, lw=1.7)
        meeting.scatter(arrival, 0, color=ink, s=24, zorder=3)
    meeting.axvline(0, color=rust, lw=1, ls='--')
    meeting.axhline(0, color=ink, lw=.75)
    meeting.text(-1.43, 232, 'Earlier launches', color=blue, weight='bold')
    meeting.text(-.87, -94, 'Recent launches', color=teal, weight='bold')
    meeting.text(-.035, 220, 'Cue', color=rust, ha='right')
    meeting.text(.17, 30, 'Pickup', color=ink)
    meeting.set(xlim=(-1.55, .52), ylim=(-110, 260), yticks=[-63.36, 0, 213.12],
                xlabel='Time relative to cue (ms)', ylabel='Position (mm)',
                title='One fixed lag, four meetings | ideal wavefront timing')

    fraction = np.linspace(0., 1., 1001)
    for index, (label, color) in enumerate((('Near drive', teal), ('Far drive', blue))):
        pulse = waveform(programs['two36'].pulses()[index], fraction)
        pulses.plot(fraction * SLOT * 1e6, (.5 - index) * pulse, color=color, lw=2., label=label)
    pulses.axhline(0, color=ink, lw=.7)
    pulses.set(xlabel='Time within one input slot (us)', ylabel='Normalized force per coefficient',
               title='Opposite launches shaped for the loaded guide')
    pulses.legend(frameon=False, loc='upper right')

    configurations = [('ordinary', 'Ordinary'), ('balance', 'Balanced'), ('two24', 'Two, 24 kHz'),
                      ('two36', 'Two, 36 kHz'), ('pair_full', 'Separate, 58 reads'), ('ring', 'Digital ring')]
    selected = {(row['plan'], row['level'], row['pilots']): row for row in files['services']}
    positions = np.arange(len(configurations))
    for shift, level, pilots, label, color in ((-.24, 1, 0, 'No pilot', ink), (0., 1, 1, 'One pilot', teal),
                                              (.24, 3, 1, 'One pilot, 3x drift', rust)):
        errors = [selected[name, level, pilots]['worst'] for name, _ in configurations]
        bounds.barh(positions + shift, errors, height=.22, color=color, label=label)
    bounds.axvline(.05, color=rust, lw=1, ls='--')
    bounds.set(yticks=positions, yticklabels=[title for _, title in configurations],
               xlabel='Worst absolute error bound | dashed line = 0.05',
               title='128 new assemblies | worst case over all input histories')
    bounds.invert_yaxis()
    bounds.legend(loc='lower right', fontsize=8.5, frameon=False)

    for level, color, label in ((1, teal, 'Base support'), (8, rust, '8x compliance')):
        cases = [row for row in files['reflected'] if row['level'] == level and row['plan'] == 'pin_shape'
                 and row['pilots'] == 1]
        end.scatter([row['compliance_us'] for row in cases], [row['upper'] for row in cases],
                    s=18, color=color, alpha=.8, label=label)
    end.axhline(.05, color=ink, lw=1., ls='--')
    end.set(xlabel='Nominal support time Z/k (us)', ylabel='Worst signed change error bound',
            title='One physical source and its echo | 96 further assemblies')
    end.legend(loc='upper left', frameon=False, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is bounds else 'y', alpha=.17)
    figure.suptitle('A travel-time subtraction   |   Hypothetical filament, simulation only', fontsize=15)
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
    files, binaries, programs = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, entries in files.items():
        write_table(folder / f'{name}.csv', entries)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'rendezvous.png', files, programs)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(entries) for name, entries in files.items()}, simulated_only=True,
                    measured_host=False, seeds=dict(challenge=(SEED, EVENT_SEED), validation=SEEDS,
                                                   reflected=(*RETURN_SEEDS, END_SEED)), rate_hz=RATE,
                    filter_hz=LOWPASS, slot_s=SLOT, cue_s=END, wake_s=WAKE, lag=LAG, speed=SPEED,
                    distances_m=DISTANCES.tolist(), steps=STEPS, periods=PERIODS, tolerance=TOLERANCE,
                    span=SPAN, bits=BITS, noise=NOISE, python=platform.python_version(), numpy=np.__version__,
                    scipy=scipy.__version__, matplotlib=matplotlib.__version__, zlib=zlib.ZLIB_RUNTIME_VERSION,
                    system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R327; input/output hashes', len(inputs), len(manifest['outputs']),
          'rows', sum(manifest['counts'].values()), folder)


if __name__ == '__main__':
    main()