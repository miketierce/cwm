"""R289-R301. Reproduce the pre-event reference experiments, simulation only."""

import argparse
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
from analysis.cassette_frame_sampling import RATE
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation import MASSES, NOISE
from analysis.cassette_innovation_challenge import TRUTH
from analysis.cassette_innovation_drift import DRIFTS, SEED as DRIFT_SEED
from analysis.cassette_innovation_study import check_decisions, packed, sources as prior_sources
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_presignal import EARLY, POST, PREFIX, PRIOR, prefix, previous, times
from analysis.cassette_presignal_aperture import banks, nominal_samples, sweep as apertures
from analysis.cassette_presignal_challenge import SEED, cohort, comparison
from analysis.cassette_presignal_clock import LAYOUTS, clock_columns, sweep as clocks
from analysis.cassette_presignal_cost import costs
from analysis.cassette_presignal_direct import direct, time_secant
from analysis.cassette_presignal_forecast import archived_bank, operators, score, summary
from analysis.cassette_presignal_interleave import identity, sweep as interleaves
from analysis.cassette_presignal_mirror import PAIRS, SECOND_SEED, compare, pair_model, second
from analysis.cassette_presignal_retry import sweep as retries
from analysis.cassette_presignal_validation import (
    CLOCK_SEED, MIRROR_SEED, PRIMARY_SEED, controls, fixtures, readings, window_summary,
)
from analysis.cassette_presignal_veto import summary as admissions, veto
from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_frame_transient import LOWPASS


OUTPUT = PRIOR.parent / 'presignal_20261216'
MODULES = ('', '_aperture', '_challenge', '_clock', '_cost', '_direct', '_forecast', '_interleave',
           '_mirror', '_retry', '_validation', '_veto')
EXPECTED = dict(continuity=144, veto=288, admissions=6, forecast=864, diagnostic=18, assemblies=96,
                receivers=96, challenge=4992, clock=14400, mirror=3840, aperture=6912, retry=1920, direct=168,
                unseen=192, validation=16128, controls=72, windows=156, identity=10, interleave=2304, cost=36)


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, *(PRIOR / name for name in ('inventory.json', 'one_cycle.npz', 'modal_drift.npz',
                                                   'drift.csv', 'installations.csv')), Path(__file__),
            ROOT / 'simulations/cassette_presignal.py', ROOT / 'tests/test_cassette_presignal.py',
            *(ROOT / f'analysis/cassette_presignal{suffix}.py' for suffix in MODULES),
            *(ROOT / f'docs/CASSETTE_PRESIGNAL{suffix.upper()}_PROTOCOL.md' for suffix in (*MODULES, '_sign'))]


def records(samples, other):
    return packed(**samples._asdict(), second_calibration=other.calibration, second_observed=other.observed,
                  early_ticks=EARLY, late_ticks=POST, labels=TRUTH)


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected study tables')
    dimensions = ('fixture', 'condition', 'method', 'prior_us', 'delay_us', 'bits', 'placement', 'layout',
                  'rule', 'stride', 'cohort', 'clock', 'offset', 'source')
    for name, expected in EXPECTED.items():
        entries = files[name]
        if len(entries) != expected:
            raise ValueError(f'incomplete {name}: {len(entries)}/{expected}')
        keys = [key for key in dimensions if key in entries[0]]
        if name == 'direct':
            keys.append('cycles')
        if len({tuple(row[key] for key in keys) for row in entries}) != expected:
            raise ValueError(f'duplicate plan in {name}')
        for row in entries:
            if 'cases' not in row:
                continue
            total = sum(row[key] for key in ('correct', 'false', 'missed', 'wrong', 'ties'))
            if total != row['cases'] or not 0 <= row['certified'] <= row['correct']:
                raise ValueError(f'unaccounted decision in {name}')
            if 'answers' in row:
                check_decisions(row, TRUTH)
    for condition, (ppm, _) in enumerate(DRIFTS):
        stored, = rows(PRIOR / 'drift.csv', placement='before', cycles=9, extra_ppm=ppm, bits=0)
        baseline = [row for row in files['forecast'] if row['method'] == 'static' and row['condition'] == condition]
        if any(' '.join(row[key] for row in baseline) != stored[key] for key in ('answers', 'passed')):
            raise ValueError('changed R288 reader')
    windows = {(row['clock'], row['fixture']): row for row in files['validation']
               if row['method'] == 'bridge9' and row['stride'] == 4 and row['bits'] == 12}
    for row in files['interleave']:
        if row['offset'] == 0:
            original = windows[row['clock'], row['fixture']]
            if any(row[key] != original[key] for key in ('answers', 'passed', 'lower')):
                raise ValueError('changed R299 sampling phase')


def study():
    files, binaries = {}, {}
    old, files['continuity'] = previous()
    binaries['prefix.npz'] = packed(early_ticks=EARLY, prefix_ticks=PREFIX, installed=old.before, current=old.current)
    files['veto'] = list(veto(old))
    files['admissions'] = list(admissions(files['veto']))
    files['forecast'] = list(score(old, archived_bank(), operators()))
    files['diagnostic'] = list(summary(files['forecast']))
    columns, raw, secant = clock_columns(), nominal_samples(), time_secant()
    binaries['model.npz'] = packed(nominal=raw[0], derivatives=raw[1], secant=secant, columns=columns,
                                   early_ticks=EARLY, late_ticks=POST, **LAYOUTS)
    files['assemblies'], samples = cohort()
    files['receivers'], other = second()
    binaries['paired.npz'] = records(samples, other)
    files['challenge'] = list(comparison(samples))
    files['clock'] = list(clocks(samples, columns))
    files['mirror'] = list(compare(samples, other, rules=('split', 'joint', 'phase')))
    files['aperture'] = list(apertures(samples, other, raw, columns))
    files['retry'] = list(retries(old, samples, raw))
    files['direct'] = list(direct(samples, raw, secant))
    files['unseen'], samples, other = fixtures()
    binaries['heldout.npz'] = records(samples, other)
    files['validation'] = list(readings(samples, other, raw, columns))
    files['controls'] = list(controls(samples, raw, secant))
    files['windows'] = list(window_summary(files['validation'], files['controls']))
    files['identity'] = list(identity(samples, other, raw))
    files['interleave'] = list(interleaves(samples, other, raw))
    files['cost'] = list(costs(files['windows']))
    reconcile(files)
    return files, binaries


def plot(path, files, binaries):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, teal, blue, rust, gold = '#203139', '#007969', '#235e91', '#ad4222', '#dfba71'
    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5), layout='constrained')
    (timeline, mirror), (windows, phases) = axes
    with np.load(BytesIO(binaries['heldout.npz']), allow_pickle=False) as data:
        ticks = LAYOUTS['span48']
        timeline.plot(times(EARLY) * 1000, data['early'][0, 0], lw=.75, color=ink, alpha=.45)
        timeline.scatter(times(ticks) * 1000, prefix(data['early'][0, 0], ticks), s=14, color=teal,
                         label='48 reference samples')
        for block in np.split(np.arange(144), 3):
            timeline.plot(times(POST[block]) * 1000, data['observed'][0, 0, 0, 1, block], lw=.75, color=ink, alpha=.45)
        timeline.scatter(times(POST[::4]) * 1000, data['observed'][0, 0, 0, 1, ::4], s=14, color=blue,
                         label='36 late samples')
    timeline.axvspan(0., 1 / 3, color=rust, alpha=.3, label='Drive')
    timeline.axvspan(4.75, 5., color=gold, alpha=.7, label='Arrival')
    timeline.set(xlim=(-.1, 9.1), xticks=range(10), xlabel='Time from preparation (ms)',
                 ylabel='Signed receiver signal (model units)', title='One pickup: observe the empty plate, then the change')
    timeline.margins(y=.2)
    timeline.legend(loc='upper center', ncol=4, frameon=False, fontsize=8.5, handlelength=1.)

    with np.load(BytesIO(binaries['model.npz']), allow_pickle=False) as model:
        reference = banks((model['nominal'], model['derivatives']), 4)[0]
    _, _, rays = pair_model(reference, 'bridge9', PAIRS['bridge9'])
    for index, color in enumerate((teal, rust)):
        ray = rays[index + 1]
        signed = (ray[1:] * ray[0].conj() / abs(ray[0])).real
        mirror.plot(np.arange(1, 10), signed, marker='o', markersize=4, color=color, label=f'Site {index}')
    mirror.axhline(0., color=ink, lw=.8)
    mirror.set(xticks=range(1, 10), xlabel='Observation cycle', ylabel='In-phase mirror difference',
               title='Two pickups: reflected contacts reverse the sign')
    mirror.margins(y=.2)
    mirror.legend(loc='upper center', ncol=2, frameon=False, fontsize=9)

    plans = (('before_time_joint', 2, 'Late only, 72'), ('static', 4, 'Late only, 36'),
             ('span12', 2, '12 early + 72 late'), ('span48', 4, '48 early + 36 late'),
             ('bridge9', 4, 'Mirror pair, 72'), ('after_time_joint', 4, 'After drive, 36'))
    selected = {(row['method'], row['stride']): row for row in files['cost']}
    failures = [selected[method, stride]['possible'] - selected[method, stride]['arrival_off']
                for method, stride, _ in plans]
    bars = windows.barh([name for _, _, name in plans], failures, color=[ink, ink, teal, teal, blue, rust], height=.58)
    windows.bar_label(bars, padding=4, color=ink)
    windows.invert_yaxis()
    windows.set(xlim=(0, max(failures) + 3), xlabel='Assemblies with any error out of 192',
                title='Shared clock, 12-bit conversion | five alternatives each')

    for clock, label, color in (('shared', 'Shared', teal), ('first', 'First only', blue), ('second', 'Second only', rust)):
        totals = [sum(row['cases'] - row['correct'] for row in files['interleave']
                      if row['clock'] == clock and row['offset'] == offset) for offset in range(4)]
        phases.plot(range(4), totals, marker='o', lw=2, color=color, label=label)
    phases.set(xticks=range(4), xlabel='First selected sample in each 16-sample cycle',
               ylabel='Incorrect answers out of 960', title='Same mirror pair, 72 samples | which clock shifts?')
    phases.margins(y=.2)
    phases.legend(loc='upper left', frameon=False, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is windows else 'y', alpha=.18)
    fig.suptitle('Time and reflection as references   |   Simulated plate, not laboratory data', fontsize=15)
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
    for name, entries in files.items():
        write_table(folder / f'{name}.csv', entries)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'presignal.png', files, binaries)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(entries) for name, entries in files.items()}, measured_host=False,
                    simulated_only=True, seeds=dict(replay=DRIFT_SEED, paired=SEED, mirror=SECOND_SEED,
                                                   heldout=PRIMARY_SEED, second=MIRROR_SEED, clock=CLOCK_SEED),
                    frequency=FREQUENCY, filter_hz=LOWPASS, rate=RATE, input_noise=NOISE, nominal=MASSES,
                    stresses=DRIFTS, python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, zlib=zlib.ZLIB_RUNTIME_VERSION,
                    system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R288; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()), folder)


if __name__ == '__main__':
    main()