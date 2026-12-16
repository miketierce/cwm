"""R302-R312. Relative clocks, a broken mirror and sparse signed sensing. Offline only."""

import argparse
from collections import defaultdict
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
from analysis.cassette_innovation_study import check_decisions, packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_presignal import EARLY, POST
from analysis.cassette_presignal_clock import LAYOUTS
from analysis.cassette_presignal_study import sources as prior_sources
from analysis.cassette_presignal_validation import CLOCK_SEED, MIRROR_SEED, PRIMARY_SEED
from analysis.cassette_synchrony import APERTURES, PRIOR, directions, rate_weights, replay, timing, weights
from analysis.cassette_synchrony_challenge import SEEDS, consistency, controls, fixtures, sweep
from analysis.cassette_synchrony_cost import costs
from analysis.cassette_synchrony_loss import audit, hybrids
from analysis.cassette_synchrony_reader import models, replay_readers, switch
from analysis.cassette_synchrony_turn import signs, sweep as turns
from analysis.cassette_synchrony_validation import JITTER, JITTER_SEED, SEEDS as NEW_SEEDS, challenge, totals, validate
from simulations.cassette_frame_null import FREQUENCY, MODAL_MASS
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_synchrony import DOSES


OUTPUT = PRIOR.parent / 'synchrony_20261216'
MODULES = ('', '_reader', '_challenge', '_turn', '_validation', '_loss', '_cost')
PROTOCOLS = (*MODULES, '_scalar', '_shape', '_rate', '_sign')
EXPECTED = dict(continuity=384, timing=120, replay=24576, replay_summary=128, switch=18432, switch_summary=96,
                dynamics=7, assemblies=64, shapes=192, challenge=15360, windows=240, controls=2304, control_windows=36,
                turn=10944, sign=6912, turn_summary=171, sign_summary=108, unseen=128, validation=28672, services=224,
                loss=1536, fractions=12, hybrid=4096, hybrid_windows=32, cost=91)
SPARSE = ('sites', 'rule', 'method', 'clock', 'slots')


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, *(PRIOR / name for name in ('inventory.json', 'heldout.npz', 'model.npz', 'interleave.csv',
                                                   'unseen.csv')), Path(__file__),
            ROOT / 'simulations/cassette_synchrony.py', ROOT / 'tests/test_cassette_synchrony.py',
            *(ROOT / f'analysis/cassette_synchrony{suffix}.py' for suffix in MODULES),
            *(ROOT / f'docs/CASSETTE_SYNCHRONY{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def fractions(records):
    groups = defaultdict(list)
    for row in records:
        groups[row['rule'], row['kind']].append(row)
    for (rule, kind), group in groups.items():
        removed = sum(row['removed'] for row in group)
        total = sum(row['total'] for row in group)
        if not 0 <= removed <= total or not np.isfinite(total):
            raise ValueError('invalid odd-coordinate energy')
        yield dict(rule=rule, kind=kind, fixtures=len(group), total=total, removed=removed,
                   fraction=removed / total if total else None)


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected study tables')
    identifiers = ('study', 'fixture', 'channel', 'path', 'layout', 'bits', 'clock', 'method', 'offset',
                   'change', 'dose', 'rule', 'points', 'slots', 'kind')
    for name, count in EXPECTED.items():
        records = files[name]
        if len(records) != count:
            raise ValueError(f'incomplete {name}: {len(records)}/{count}')
        keys = [key for key in identifiers if key in records[0]]
        if len({tuple(row[key] for key in keys) for row in records}) != count:
            raise ValueError(f'duplicate condition in {name}')
        for row in records:
            if row.keys() != records[0].keys():
                raise ValueError(f'inconsistent fields in {name}')
            if 'cases' not in row:
                continue
            total = sum(row[key] for key in ('correct', 'false', 'missed', 'wrong', 'ties'))
            if total != row['cases'] or not 0 <= row['certified'] <= row['correct']:
                raise ValueError(f'incomplete accounting in {name}')
            if 'answers' in row:
                check_decisions(row, TRUTH)
            elif row['cases'] != 5 * row['fixtures'] or not 0 <= row['robust'] <= row['windows'] <= row['fixtures']:
                raise ValueError(f'partial window in {name}')
    baseline = {(row['fixture'], row['clock'], row['offset']): row for row in files['replay']
                if row['method'] == 'bridge' and row['clock'] != 'zero'}
    original = rows(PRIOR / 'interleave.csv')
    if len(baseline) != len(original):
        raise ValueError('missing R300 reference')
    for entry in original:
        current = baseline[int(entry['fixture']), entry['clock'], int(entry['offset'])]
        if any(current[key] != entry[key] for key in ('answers', 'passed')):
            raise ValueError('changed R300 decisions')


def study():
    files, binaries = {}, {}
    previous, delays, files['continuity'] = replay()
    np.testing.assert_array_equal(delays, [float(row['delay_us']) for row in rows(PRIOR / 'unseen.csv')])
    binaries['prefix.npz'] = packed(early_ticks=EARLY, installed=previous.installed, early=previous.early, delays=delays)
    nominal, slope, rate = directions(POST)
    taps = {'weight_' + name: weights(LAYOUTS[name]) for name in APERTURES}
    binaries['reference.npz'] = packed(late_ticks=POST, empty=nominal, slope=slope, growth=rate, **taps,
                                       affine12=rate_weights(LAYOUTS['span12']), affine48=rate_weights(LAYOUTS['span48']))
    files['timing'] = list(timing(previous, delays))
    geometry = models()
    files['replay'] = list(replay_readers(previous, delays, geometry))
    files['replay_summary'] = list(totals(files['replay'], ('clock', 'offset', 'method')))
    files['switch'] = list(switch(previous, delays, geometry))
    files['switch_summary'] = list(totals(files['switch'], ('change', 'offset', 'method')))
    files['dynamics'] = list(consistency())
    files['assemblies'], files['shapes'], shots = fixtures()
    for index, (dose, shot) in enumerate(shots.items()):
        binaries[f'background{index}.npz'] = packed(dose=dose, early_ticks=EARLY, late_ticks=POST, labels=TRUTH,
                                                     **shot._asdict())
    files['challenge'] = list(sweep(files['assemblies'], shots, {index: geometry[index] for index in (0, 2)}))
    files['windows'] = list(totals(files['challenge'], ('dose', 'clock', 'method', 'offset')))
    files['controls'] = list(controls(shots))
    files['control_windows'] = list(totals(files['controls'], ('dose', 'clock', 'method')))
    files['turn'] = list(turns(shots))
    files['sign'] = list(signs(shots))
    for name in ('turn', 'sign'):
        files[name + '_summary'] = list(totals(files[name], ('dose', *SPARSE)))
    files['unseen'], jitter, held = challenge()
    binaries['unseen.npz'] = packed(dose=DOSES[-1], early_ticks=EARLY, late_ticks=POST, labels=TRUTH,
                                    jitter_unit=jitter, **held._asdict())
    files['validation'] = list(validate(held))
    files['services'] = list(totals(files['validation'], ('points', *SPARSE)))
    files['loss'] = list(audit(held))
    files['fractions'] = list(fractions(files['loss']))
    files['hybrid'] = list(hybrids(held))
    files['hybrid_windows'] = list(totals(files['hybrid'], ('clock', 'rule', 'method')))
    files['cost'] = list(costs(files['windows'], files['control_windows'], files['services'], files['hybrid_windows']))
    reconcile(files)
    return files, binaries


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    teal, blue, rust, ink = '#007969', '#235e91', '#ad4222', '#203139'
    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5), layout='constrained')
    (clock, gap), (loss, windows) = axes
    for name, label, color in (('span12', 'Fixed offset, 12 early per site', rust),
                               ('affine12', 'Offset + rate, 12', blue), ('affine48', 'Offset + rate, 48', teal)):
        points = [row for row in files['challenge'] if row['dose'] == DOSES[-1] and row['method'] == name
                  and row['clock'] == 'drifting' and row['offset'] == 0]
        actual, estimated = [np.array([row[key + '_us'] + .0065 * row[key + '_ppm'] for row in points])
                             for key in ('actual', 'estimate')]
        clock.scatter(actual, estimated, color=color, s=15, alpha=.75, label=label)
    clock.plot([-3, 3], [-3, 3], color=ink, lw=.9, ls='--', zorder=0)
    clock.set(xlabel='True relative delay at 9 ms (us)', ylabel='Forecast (us)',
              title='Earlier motion reveals relative timing | 64 assemblies')
    clock.legend(loc='upper left', frameon=False, fontsize=8.5)

    group = {(row['change'], row['method']): row for row in files['switch_summary'] if row['offset'] == 2}
    positions = np.arange(4)
    for index, (method, label, color) in enumerate((('bridge', 'Uncorrected', rust),
                                                  ('span12', 'Early correction', teal), ('stacked', 'Stacked', blue))):
        misses = [960 - group[change, method]['correct'] for change in ('stable', 'onset', 'removed', 'swapped')]
        bars = gap.bar(positions + (index - 1) * .25, misses, .23, color=color, label=label)
        gap.bar_label(bars, fontsize=8, padding=2)
    gap.set(xticks=positions, xticklabels=['Stable', 'New delay', 'Delay gone', 'Sides swap'], ylim=(0, 225),
            ylabel='Errors out of 960', title='A change after the prefix | 192 earlier assemblies, offset 2')
    gap.legend(loc='upper left', frameon=False, fontsize=8.5)

    energy = {(row['rule'], row['kind']): 100 * row['fraction'] for row in files['fractions']}
    for index, (kind, label, color) in enumerate((('time', 'Coherent skew', teal),
                                                 ('jitter', 'Jitter', blue), ('load', 'Contact', rust))):
        values = [energy[rule, kind] for rule in ('fixed', 'quiet', 'steep', 'peak')]
        bars = loss.bar(positions + (index - 1) * .25, values, .23, color=color, label=label)
        loss.bar_label(bars, fmt='%.1f', fontsize=8, padding=2)
    loss.set(xticks=positions, xticklabels=['Fixed', 'Quiet', 'Steep', 'Peak'], ylim=(0, 128),
             ylabel='Squared signal removed (%)', title='One timing direction also removes some contact information')
    loss.legend(loc='upper center', ncol=3, frameon=False, fontsize=8.5)

    designs = [(1, 'steep', 'bridge', '18, steep bridge'), (1, 'steep', 'late_null', '18, steep null'),
               (1, 'peak', 'late_null', '18, peak null'), (1, 'fixed', 'affine12', '42, timed bridge'),
               (2, 'fixed', 'stacked', '36, stacked'), (1, 'peak', 'after_time_split', '9, driven after')]
    selected = {(row['points'], row['rule'], row['method'], row['clock']): row for row in files['services']}
    positions = np.arange(len(designs))
    for shift, condition, label, color in ((-.18, 'drifting', 'Independent drift', teal),
                                            (.18, 'jitter250', 'Plus 250 ns jitter', rust)):
        failures = [128 - selected[points, rule, method, condition]['windows'] for points, rule, method, _ in designs]
        bars = windows.barh(positions + shift, failures, .34, label=label, color=color)
        windows.bar_label(bars, fontsize=8, padding=3)
    windows.set(yticks=positions, yticklabels=[name for _, _, _, name in designs], xlim=(0, 109),
                xlabel='Assemblies with any error out of 128', title='Held out | conversions and reader, all five inputs required')
    windows.invert_yaxis()
    windows.legend(loc='lower right', frameon=False, fontsize=8.5)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is windows else 'y', alpha=.18)
    fig.suptitle('Can the plate supply a timing reference?   |   Simulated dynamics, not measurements', fontsize=15)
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
    plot(folder / 'synchrony.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(entries) for name, entries in files.items()}, measured_host=False,
                    simulated_only=True, seeds=dict(replay=(PRIMARY_SEED, MIRROR_SEED, CLOCK_SEED),
                                                   challenge=SEEDS, unseen=NEW_SEEDS, jitter=JITTER_SEED),
                    frequency=FREQUENCY, filter_hz=LOWPASS, rate=RATE, input_noise=NOISE, nominal=MASSES,
                    background=DOSES, modal_mass_kg=MODAL_MASS, jitter_us=JITTER, python=platform.python_version(),
                    numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__,
                    zlib=zlib.ZLIB_RUNTIME_VERSION, system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R301; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()), folder)


if __name__ == '__main__':
    main()