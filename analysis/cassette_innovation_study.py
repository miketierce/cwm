"""R274-R288. Can motion that predates a change reveal the change? Offline only."""

import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis.cassette_draft import ROOT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_study import verify
from analysis.cassette_frame_sampling import RATE, WINDOWS
from analysis.cassette_frame_study import OUTPUT as PRIOR, sources as prior_sources
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation import (
    CONDITIONS, LAUNCHES, MASSES, NOISE, PHASES, PRIMARY, SENSORS, SHIFT, TEST_LABELS, episode, panels, service,
)
from analysis.cassette_innovation_challenge import SEED as MOVING_SEED, TRUTH, challenge
from analysis.cassette_innovation_cone import sweep as cone_sweep
from analysis.cassette_innovation_contact import sweep as contacts
from analysis.cassette_innovation_drift import SEED as DRIFT_SEED, challenge as drift_challenge
from analysis.cassette_innovation_margin import audit
from analysis.cassette_innovation_null import directions, join, services, transforms
from analysis.cassette_innovation_prefix import sweep as prefixes
from analysis.cassette_innovation_pulse import budget, experiments, sweep as pulses
from analysis.cassette_innovation_split import sweep as split_sweep
from analysis.cassette_innovation_timing import sweep as timing
from analysis.cassette_innovation_window import SEED as WINDOW_SEED, challenge as window_challenge
from analysis.cassette_mixer_challenge import file_hash
from simulations.cassette_frame_null import FREQUENCY, basis
from simulations.cassette_frame_transient import CHECKPOINTS, LOWPASS
from simulations.cassette_innovation import consistency, impact_checks


OUTPUT = PRIOR.parent / 'innovation_20261215'
PROTOCOLS = ('', '_HISTORY', '_SERVICE', '_NULL', '_CONE', '_SPLIT', '_MARGIN', '_CHALLENGE', '_CONTACT',
             '_PULSE', '_BUDGET', '_TIMING', '_WINDOW', '_PREFIX', '_DRIFT')


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, PRIOR / 'inventory.json', PRIOR / 'bandwidth.csv', Path(__file__),
            ROOT / 'simulations/cassette_innovation.py', ROOT / 'tests/test_cassette_innovation.py',
            *(ROOT / f'analysis/cassette_innovation{suffix}.py' for suffix in (
                '', '_challenge', '_cone', '_contact', '_drift', '_margin', '_null', '_prefix', '_pulse',
                '_split', '_timing', '_window')),
            *(ROOT / f'docs/CASSETTE_INNOVATION{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def packed(**values):
    stream = BytesIO()
    np.savez_compressed(stream, **values)
    return stream.getvalue()


def impacts(files):
    for order in (1, 2):
        field = basis(order, receiver=SHIFT, sources=SENSORS)
        files['impact'].extend(dict(order=order, **row) for row in impact_checks(field))
        files['consistency'].extend(dict(order=order, **row) for row in consistency(field, PHASES))
    if max(max(row['cold_peak'], row['empty_peak']) for row in files['consistency']) >= 1e-7:
        raise ValueError('failed R273 continuity check')


def counterexamples(panel, axes, files):
    files['margin'], samples = audit(panel, axes)
    inputs, templates, transforms_by_case = [], [], []
    for row in files['margin']:
        launch = row['launch']
        encoder, mapping, _ = transforms(panel[0], panel[1], axes, launch, 0, 'difference2')
        inputs.append(join(episode(panel[2], launch, 0), True)[row['case'], row['column']])
        templates.append((join(episode(panel[0], launch, 0), True) @ encoder.T)[:5])
        transforms_by_case.append(mapping)
    return packed(samples=samples, inputs=inputs, templates=templates, transforms=transforms_by_case,
                  ticks=WINDOWS.ravel())


def check_decisions(row, labels):
    if row['cases'] % len(labels):
        raise ValueError('partial label group')
    truth = np.tile(labels, row['cases'] // len(labels))
    answers = np.fromstring(row['answers'], sep=' ', dtype=int)
    passed = np.fromstring(row['passed'], sep=' ', dtype=int)
    if answers.shape != truth.shape or passed.shape != truth.shape or not np.isin(passed, [0, 1]).all():
        raise ValueError('incomplete query trace')
    correct = answers == truth
    if correct.sum() != row['correct'] or int(passed.sum()) != row['certified'] or passed[~correct].any():
        raise ValueError('inconsistent query trace')


def reconcile(files):
    counts = dict(impact=456, consistency=38, service=129, null=192, cone=448, split=512,
                  fixtures=64, challenge=12352, contact=1161, pulse=640, budget=774, timing=54,
                  arrivals=96, window=1536, prefix=124, installations=48, drift=48)
    for name, expected in counts.items():
        if len(files[name]) != expected:
            raise ValueError(f'incomplete {name}: {len(files[name])}/{expected}')
    prior = rows(PRIOR / 'bandwidth.csv', path='filtered', cycles=9, checkpoint=1)[0]
    cold = files['service'][0]
    if any(cold[key] != int(prior[key]) for key in ('cases', 'correct', 'certified')):
        raise ValueError('different cold control')
    for name, records in files.items():
        for row in records:
            if 'correct' not in row:
                continue
            errors = sum(row[key] for key in ('false', 'missed', 'wrong', 'ties'))
            if row['correct'] + errors != row['cases'] or not 0 <= row['certified'] <= row['correct']:
                raise ValueError(f'unpriced decision in {name}')
            if 'answers' in row:
                labels = TRUTH if name in ('challenge', 'window', 'prefix', 'drift') else TEST_LABELS
                check_decisions(row, labels)
    for row in files['prefix']:
        if row['cycles'] != 9 or row['method'] not in ('joint', 'null_split'):
            continue
        reader = 'current' if row['method'] == 'joint' else 'dark2'
        law = 'rest' if row['placement'] == 'after' else 'mixed'
        subset = [item for item in files['window'] if item['incoming'] == law and item['reader'] == reader
                  and item['delay_us'] == row['delay_us']]
        if any(row[key] != ' '.join(item[key] for item in subset) for key in ('answers', 'passed')):
            raise ValueError('prefix disagrees with full-window reader')
    for name, fields in (('service', ('launch', 'drive_ms', 'reader')),
                         ('split', ('launch', 'drive_ms', 'reader', 'mode')),
                         ('challenge', ('fixture', 'launch', 'drive_ms', 'reader', 'rule', 'comoving')),
                         ('budget', ('launch', 'conditioning', 'wave', 'reader', 'rule', 'comoving')),
                         ('window', ('fixture', 'incoming', 'delay_us', 'reader')),
                         ('drift', ('extra_ppm', 'placement', 'cycles', 'bits'))):
        if len({tuple(row[key] for key in fields) for row in files[name]}) != len(files[name]):
            raise ValueError(f'duplicate {name} design')


def study():
    files, binaries = defaultdict(list), {}
    impacts(files)
    panel, axes = panels(), directions()
    files['service'] = list(service(*panel))
    files['null'] = list(services(*panel, axes))
    files['cone'] = list(cone_sweep(panel, axes))
    files['split'] = list(split_sweep(panel, axes))
    binaries['counterexamples.npz'] = counterexamples(panel, axes, files)
    files['fixtures'], files['challenge'], samples = challenge(panel[0], axes)
    binaries['ninth.npz'] = packed(**samples)
    files['contact'] = list(contacts(panel[0], axes))
    for cycles in (12, 3, 1):
        plans, derivatives = experiments(cycles)
        files['budget'].extend(budget(plans, derivatives, cycles))
        if cycles == 12:
            files['pulse'] = list(pulses(plans, derivatives))
        if cycles == 1:
            files['timing'] = list(timing(plans, derivatives))
            files['arrivals'], files['window'], samples = window_challenge(plans[0], derivatives)
            files['prefix'] = list(prefixes(files['arrivals'], samples))
            binaries['one_cycle.npz'] = packed(**samples)
            files['installations'], files['drift'], drifted = drift_challenge(samples)
            binaries['modal_drift.npz'] = packed(**drifted)
    reconcile(files)
    return files, binaries


def plot(path, files, samples):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    teal, blue, rust, ink, pale = '#007969', '#235e91', '#ad4222', '#203139', '#dcebe7'
    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5), layout='constrained')
    (timeline, history), (latency, stress) = axes
    for height, start, name in ((1, 0., 'Before contact'), (0, 5., 'After contact')):
        timeline.hlines(height, 0., 9., color=ink, lw=.8)
        drive = np.linspace(0., 1 / 3, 101)
        timeline.plot(start + drive, height + .23 * np.cos(drive * 6 * np.pi), color=rust, lw=2)
        for window in WINDOWS:
            left = 5 + window[0] * 1000 / RATE
            timeline.fill_between([left, left + 1], height - .35, height + .35, color=pale, zorder=-1)
        timeline.text(1.25, height + .16, name, color=ink, fontsize=10)
    timeline.axvspan(4.75, 5., color='#dfba71', alpha=.75)
    timeline.text(4.88, 1.44, 'Arrival', ha='center', color=ink)
    timeline.text(7., 1.44, 'Read windows', ha='center', color=teal)
    timeline.set(yticks=[], xticks=range(10), xlim=(-.1, 9.1), ylim=(-.65, 1.8), xlabel='Time (ms) from preparation',
                 title='Same one-cycle drive, different side of the event')
    timeline.spines['left'].set_visible(False)

    for table, name, mode, label, color in (('service', 'current', None, 'Current only', rust),
            ('null', 'difference2', None, 'Difference + drift null', blue),
            ('split', 'difference2', 'light', 'Separate presence and site', teal)):
        records = [row for row in files[table] if row['reader'] == name and row['drive_ms'] == 0
                   and row.get('mode') == mode]
        history.plot(range(1, len(LAUNCHES) + 1), [row['certified'] for row in records], color=color,
                     marker='o', markersize=4, lw=2, label=label)
    history.set(xticks=range(1, len(LAUNCHES) + 1), xticklabels=[str(value) for value in LAUNCHES],
                xlabel='Scheduled onset after 4 ms empty bursts (5 ms spacing)', ylim=(275, 540),
                ylabel='Over the margin / 522', title='One pickup, no new drive: history matters')
    history.legend(loc='lower left', ncol=2, frameon=False, fontsize=8.5)

    with np.load(BytesIO(samples), allow_pickle=False) as archive:
        times = (archive['ticks'] + .5) * 1000 / RATE
        still, moving = archive['trials'][0, 0, :2]
        records = still + files['arrivals'][0]['fraction'] * (moving - still)
        for label, color in enumerate((teal, blue, rust, ink)):
            for index in range(3):
                section = slice(48 * index, 48 * (index + 1))
                delta = records[label + 1, section] - records[0, section]
                latency.plot(times[section], delta, lw=1.4, color=color, label=f'Site {label}' if not index else None)
    latency.set(xlim=(0, 4), xlabel='Time (ms) from observation gate', ylabel='Displacement difference (normalized)',
                title='Residual motion changes by site | simulated fixture 0')
    latency.margins(y=.22)
    latency.legend(loc='upper center', ncol=4, frameon=False, fontsize=9)

    for placement, delay, label, color, style in (('before', 0, 'Before', teal, '-'),
            ('before', 1, 'Before, 1 us late', teal, '--'), ('after', 0, 'After', blue, '-'),
            ('after', 1, 'After, 1 us late', blue, '--')):
        group = [row for row in files['prefix'] if row['method'] == 'null_split' and
                 row['placement'] == placement and row['delay_us'] == delay]
        stress.plot([row['cycles'] for row in group], [row['certified'] for row in group], lw=2., marker='o',
                    ls=style, markersize=4.5, label=label, color=color)
    stress.set(xticks=range(5, 10), ylim=(270, 497), ylabel='Over the margin / 480', xlabel='Complete cycles observed',
               title='96 independent simulated fixtures | fixed sample clock')
    stress.legend(loc='lower right', ncol=2, frameon=False, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y', alpha=.18)
    fig.suptitle('Can the plate be driven before the input arrives?   |   Simulated dynamics, not measurements', fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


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
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'innovation.png', files, binaries['one_cycle.npz'])
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, measured_host=False,
                    simulated_only=True, seeds=dict(moving=MOVING_SEED, window=WINDOW_SEED, drift=DRIFT_SEED),
                    frequency=FREQUENCY, filter_hz=LOWPASS, rate=RATE, input_noise=NOISE, primary_launch=PRIMARY,
                    launches=CHECKPOINTS, conditions=CONDITIONS, nominal=MASSES, python=platform.python_version(),
                    numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__,
                    zlib=zlib.ZLIB_RUNTIME_VERSION, system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R273; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()))


if __name__ == '__main__':
    main()