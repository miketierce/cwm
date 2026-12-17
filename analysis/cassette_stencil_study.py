"""R347-R365. Physical lag pairs, return timing and support references. Offline only."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis import cassette_stencil_contact as contact
from analysis import cassette_stencil_drive as drive
from analysis import cassette_stencil_layout as layout
from analysis import cassette_stencil_remote as remote
from analysis import cassette_stencil_shape as shape
from analysis import cassette_stencil_trim as trim
from analysis import cassette_stencil_validation as validation
from analysis.cassette_draft import ROOT
from analysis.cassette_expiry_study import verify
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_rendezvous_design import basis_waves
from analysis.cassette_rendezvous_pilot import TRAINING
from analysis.cassette_rendezvous_study import sources as prior_sources
from analysis.cassette_rendezvous_validation import totals
from analysis.cassette_stencil import PRIOR, SHIFTS, replay
from analysis.cassette_stencil_bin import resolve
from analysis.cassette_stencil_cost import adoption, budget, timing_summary
from analysis.cassette_stencil_echo import TARGET, limits
from analysis.cassette_stencil_pilot import NULL, diagnostic
from analysis.cassette_stencil_reference import PROBES, presets
from analysis.cassette_stencil_refine import omissions, refine
from analysis.cassette_stencil_service import PILOT, service
from simulations.cassette_flight import END, RATE, SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import DIFFERENCE, LAG, SPEED
from simulations.cassette_rendezvous_causal import PERIODS, STEPS
from simulations.cassette_stencil import LOADED


OUTPUT = PRIOR.parent / 'stencil_20261217'
MODULES = ('', '_bin', '_contact', '_cost', '_drive', '_echo', '_layout', '_pilot', '_reference', '_refine',
           '_remote', '_service', '_shape', '_study', '_trim', '_validation')
PROTOCOLS = ('', '_bin', '_contact', '_cost', '_drive', '_echo', '_layout', '_pilot', '_rail', '_reference',
             '_remote', '_shape', '_validation')
EXPECTED = dict(replay=3264, diagnostic=768, diagnostic_summary=8, images=21, layout=522, pulses=750,
                moved=60, contacts=102, drives=1200, general=24, rails=6, lag=960, lag_summary=10,
                timing=3264, choices=768, timing_summary=8, service=4608, services=48, bins=960, missing=1536,
                fine=16, presets=75, fixed=1920, fixed_summary=20, trim=192, trim_summary=2, trim_bins=768,
                adoption=1, trim_fine=4, continuation=17, remote=240, remote_summary=5, remote_fine=2, cost=91)


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, *(PRIOR / name for name in ('inventory.json', 'model.npz', 'reflected.npz', 'reflected.csv')),
            *(ROOT / f'analysis/cassette_stencil{suffix}.py' for suffix in MODULES),
            *(ROOT / f'simulations/cassette_stencil{suffix}.py' for suffix in ('', '_rail')),
            ROOT / 'tests/test_cassette_stencil.py',
            *(ROOT / f'docs/CASSETTE_STENCIL{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def archive_fits(files, models, name, entries):
    for row, matrix, fit in entries:
        index = len(files[name])
        files[name].append(dict(index=index, **row))
        models[f'{name}_{index}_matrix'] = matrix
        models[f'{name}_{index}_inverse'] = fit.inverse
        models[f'{name}_{index}_witness'] = fit.witnesses


def store(models, name, plans):
    for label, plan in plans.items():
        key = f'{name}_{label}_'
        models[key + 'sites'] = plan.rail.sites
        models[key + 'weights'] = plan.weights
        models[key + 'pulses'] = plan.pulses()
        models[key + 'inverse'] = plan.inverse
        models[key + 'span'] = plan.span
        models[key + 'times'] = plan.times()


def design(files):
    models = dict(slots=INDICES, target=TARGET, level=PILOT, basis=basis_waves(), shifts=SHIFTS, probes=PROBES,
                  lag_target=DIFFERENCE, lag_level=TRAINING[0], lag_null=NULL)
    archive_fits(files, models, 'images', limits())
    archive_fits(files, models, 'layout', layout.sweep())
    for trials, general in shape.sweep():
        files['pulses'].extend(trials)
        archive_fits(files, models, 'moved', general)
    contacts = list(contact.sweep())
    archive_fits(files, models, 'contacts', contacts)
    segments = {name: data for name, *data in contact.nominate(contacts)}
    for name, (device, span, _, fit) in segments.items():
        models[name + '_dimensions'] = np.array([device.left, device.gap, device.right])
        models[name + '_span'] = span
        models[name + '_inverse'] = fit.inverse
    files['drives'], general, files['rails'], plans = drive.design()
    archive_fits(files, models, 'general', general)
    files['presets'], knots, settings = presets(plans['balance'])
    models['knots'] = knots
    store(models, 'rail', plans)
    store(models, 'preset', settings)
    for row, values in remote.scan(plans['balance']):
        files['continuation'].append(row)
        models[f"remote_{row['margin']}"] = values
    return models, plans, segments, settings, knots


def replay_data(files):
    regenerated = list(replay())
    files['replay'] = [item[0] for item in regenerated]
    files['diagnostic'] = list(diagnostic(regenerated))
    files['diagnostic_summary'] = list(timing_summary(files['diagnostic']))
    return packed(install=np.stack([item[1] for item in regenerated]), matrix=np.stack([item[2] for item in regenerated]))


def held_out(files, binaries, plans, segments):
    cases = list(validation.fixtures())
    binaries['fixtures.npz'] = packed(**validation.fixture_data(cases))
    files['lag'], files['timing'], files['choices'], raw = validation.lag(cases)
    files['lag_summary'] = list(totals(files['lag']))
    files['timing_summary'] = list(timing_summary(files['choices']))
    binaries['lag.npz'] = packed(**raw)
    files['service'], raw = service(cases, segments, plans)
    files['services'] = list(totals(files['service']))
    binaries['finite.npz'] = packed(**{key: value for key, value in raw.items() if key.split('_')[0] in segments})
    binaries['curvature.npz'] = packed(**{key: value for key, value in raw.items() if key.split('_')[0] not in segments})
    examples = defaultdict(list)
    for index, (row, example) in enumerate(resolve(files['service'], raw)):
        files['bins'].append(dict(index=index, **row))
        for field, values in example.items():
            examples[field].append(values)
    for index, (row, history) in enumerate(omissions(raw)):
        files['missing'].append(dict(index=index, **row))
        examples['missing'].append(history)
    binaries['witnesses.npz'] = packed(**{name: np.stack(values) for name, values in examples.items()})
    files['fine'] = list(refine(cases, files['lag'], files['service'], segments, plans))


def additional(files, binaries, plans, settings, knots):
    cases = trim.fixtures()
    files['fixed'], files['trim'], files['trim_bins'], raw = trim.compare(cases, settings, knots)
    files['fixed_summary'] = list(totals(files['fixed']))
    files['trim_summary'] = list(trim.compare_counts(files['trim'], files['fixed']))
    files['adoption'] = [adoption(files['trim_summary'], files['fixed_summary'])]
    files['trim_fine'] = list(trim.refine(cases, settings, knots, files['trim']))
    binaries['trim.npz'] = packed(**validation.fixture_data(cases), **raw)
    cases = remote.fixtures()
    files['remote'], raw = remote.check(cases, plans['balance'])
    files['remote_summary'] = list(remote.summary(files['remote']))
    files['remote_fine'] = list(remote.refine(cases, plans['balance'], files['remote']))
    binaries['remote.npz'] = packed(**validation.fixture_data(cases), **raw)


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected set of tables')
    dimensions = ('study', 'level', 'plan', 'pilots', 'fixture', 'phase', 'prior', 'distance', 'shortened',
                  'mode', 'model', 'gap', 'length', 'move', 'split', 'mass', 'drag', 'left_us', 'right_us',
                  'family', 'offset', 'reason', 'margin', 'omitted')
    for name, count in EXPECTED.items():
        rows = files[name]
        if len(rows) != count:
            raise ValueError(f'incomplete {name}: {len(rows)}/{count}')
        keys = [key for key in dimensions if key in rows[0]]
        if len({tuple(row[key] for key in keys) for row in rows}) != count:
            raise ValueError(f'duplicate {name} condition')
        for row in rows:
            if row.keys() != rows[0].keys() or any(isinstance(value, (float, np.floating)) and not np.isfinite(value)
                                                   for value in row.values()):
                raise ValueError(f'invalid {name} record')
            if 'lower' in row and row['lower'] > row['upper'] + 1e-7:
                raise ValueError(f'inverted {name} bounds')
            if 'fixtures' in row:
                if row.get('served', 0) + row.get('failed', 0) > row['fixtures']:
                    raise ValueError(f'inconsistent {name} counts')
            elif row.get('served') and (row.get('upper', 0.) > TOLERANCE or row.get('overload')
                                       or row.get('failed') or row.get('latest_us', 0.) > 1000.):
                raise ValueError(f'unsupported {name} credit')
    for name in ('lag_summary', 'services', 'fixed_summary', 'timing_summary', 'trim_summary', 'remote_summary'):
        size = remote.COUNT if name == 'remote_summary' else validation.COUNT
        if any(row['fixtures'] != size for row in files[name]):
            raise ValueError(f'missing {name} fixtures')
    for name in ('bins', 'trim_bins'):
        if any(row['passed'] + row['failed'] > 1 or abs(row['upper'] - row['lower']) > 1e-6 for row in files[name]):
            raise ValueError(f'invalid {name} audit')
    for name in ('lag_summary', 'services'):
        for row in files[name]:
            if row['plan'] == 'balance':
                other, = [item for item in files[name] if item['plan'] == 'electrical'
                          and (item['level'], item['pilots']) == (row['level'], row['pilots'])]
                if row['served'] != other['served'] or abs(row['worst'] - other['worst']) > 1e-8:
                    raise ValueError('reciprocal mismatch')


def study():
    files = {name: [] for name in EXPECTED}
    binaries = {'replay.npz': replay_data(files)}
    print('frozen replay verified', flush=True)
    models, plans, segments, settings, knots = design(files)
    binaries['model.npz'] = packed(**models)
    print('nominal programs frozen', flush=True)
    held_out(files, binaries, plans, segments)
    additional(files, binaries, plans, settings, knots)
    files['cost'] = list(budget(files, plans, settings, segments))
    reconcile(files)
    return files, binaries


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, green, orange, blue = '#1b3437', '#007665', '#b54421', '#31659b'
    figure, axes = plt.subplots(2, 2, figsize=(15, 9.2), layout='constrained')
    (paths, scores), (sensor, extent) = axes
    for site, name in ((0, 'Pin'), (26, 'Pickup'), (48, 'Near'), (100, 'Far')):
        paths.axvline(site, color=ink, lw=.7, alpha=.45)
        paths.text(site, 4.45, name, ha='center', color=ink, weight='bold')
    for position, source, reflect, color, label in (
            (4, 48, False, green, '+ x[j]'), (3, 48, True, orange, '- x[j-13]'),
            (2, 100, False, orange, '- x[j-13]'), (1, 100, True, green, '+ x[j-26]')):
        paths.scatter(source, position, s=30, color=color, zorder=3)
        if reflect:
            paths.plot([source, 0], [position, position], color=color, lw=2.)
        start = (0, position) if reflect else (source, position)
        finish = (26, position - .36 if reflect else position)
        paths.annotate('', xy=finish, xytext=start, arrowprops=dict(arrowstyle='-|>', color=color, lw=2.))
        paths.text(106, position, label, color=color, va='center', weight='bold')
    paths.set(xlim=(-7, 129), ylim=(.26, 4.9), xticks=[0, 26, 48, 100], yticks=[],
              title='One reflecting end  |  four paths, three ages, divide by four',
              xlabel='Ideal string geometry, distance in travel ticks')
    paths.spines[['left', 'bottom']].set_visible(False)
    names = ('light', 'independent', 'balance', 'separate', 'peak')
    places = np.arange(len(names))
    for level, offset, color, text in ((1, .18, green, 'Stiffer'), (8, -.18, orange, 'Softer')):
        values = [next(row['served'] for row in files['services'] if row['plan'] == name and row['pilots']
                       and row['level'] == (0 if name == 'peak' else level)) for name in names]
        bars = scores.barh(places + offset, values, height=.32, color=color, label=text)
        scores.bar_label(bars, padding=3, fontsize=9)
    scores.set(yticks=places, yticklabels=['Two pins, light / 29', 'Shaped pair / 4', 'Balance / 4',
                                         'Two pickups / 58', 'Peak ring / continuous'],
               xlim=(0, 106), xticks=[0, 24, 48, 72, 96], xlabel='Certified assemblies out of 96',
               title='R359  |  same curvature request, one level pilot')
    scores.legend(frameon=False, loc='lower right', ncol=2)
    softer = [row for row in files['trim'] if row['level'] == 8]
    sensor.plot([0., 2.3], [0., 2.3], color=ink, lw=1., ls='--')
    for key, color, label in (('live', orange, 'After drift'), ('installed', blue, 'At installation')):
        sensor.scatter([row[key] for row in softer], [row['estimate'] for row in softer],
                       color=color, s=18, alpha=.8, label=label)
    sensor.set(xlabel='Simulated support time Z/k (us)', ylabel='Pilot estimate (us)',
               title='R363  |  timing reference, 96 new softer supports')
    sensor.legend(frameon=False)
    group = [row for row in files['remote_summary'] if row['margin'] > 0]
    locations = np.arange(len(group))
    accepted = np.array([row['served'] for row in group])
    bars = extent.bar(locations, accepted, width=.56, color=green, label='Certified')
    extent.bar(locations, [row['overloaded'] for row in group], bottom=accepted,
               width=.56, color='#dec7b7', label='Range risk')
    extent.bar_label(bars, labels=[f'{number}/48' for number in accepted], padding=4, color=ink, weight='bold')
    lengths = {row['margin']: row['length_mm'] for row in files['continuation']}
    extent.set(xticks=locations, xticklabels=[f"{lengths[row['margin']]:.2f}" for row in group],
               xlabel='Entire pinned guide length (mm)', ylabel='Assemblies', ylim=(0, 59), yticks=[0, 12, 24, 36, 48],
               title='R364  |  a reflecting far end costs length')
    extent.legend(frameon=False, loc='upper left', ncol=2)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        if axis is not paths:
            axis.grid(axis='x' if axis is scores else 'y', alpha=.18)
    figure.suptitle('A change in slope from delayed waves   |   Simulated filament, not a hardware result', fontsize=15)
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
    for name, entries in files.items():
        write_table(folder / f'{name}.csv', entries)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'stencil.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(entries) for name, entries in files.items()}, simulated_only=True,
                    measured_host=False, seeds=dict(validation=(*validation.SEEDS, validation.SUPPORT_SEED),
                                                   trim=(*trim.SEEDS, trim.SUPPORT_SEED),
                                                   remote=(*remote.SEEDS, remote.SUPPORT_SEED)),
                    rate_hz=RATE, filter_hz=LOWPASS, slot_s=SLOT, cue_s=END, wake_s=WAKE, deadline_s=.001,
                    lag=LAG, speed=SPEED, diameter_um=LOADED.diameter_um, damping=LOADED.damping,
                    mass_us=LOADED.mass_us, drag=LOADED.drag, steps=validation.STEPS, design_steps=STEPS,
                    periods=PERIODS, tolerance=TOLERANCE, bits=BITS, noise=NOISE, python=platform.python_version(),
                    numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__,
                    zlib=zlib.ZLIB_RUNTIME_VERSION, system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R346; input/output hashes', len(inputs), len(manifest['outputs']),
          'rows', sum(manifest['counts'].values()), folder)


if __name__ == '__main__':
    main()