"""R253-R272. Distributed fields, transient apertures and a separate split-weight control."""

import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import torch

from analysis.cassette_draft import ROOT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_service import SEED as EDIT_SEED
from analysis.cassette_expiry_study import verify
from analysis.cassette_factor_service import SEED as CHALLENGE_SEED
from analysis.cassette_frame import ambiguity, bank, geometry
from analysis.cassette_frame_aperture import MASK_SEED, SEED as MIXER_SEED, footprints, quadrants, ring_sweep, sweep
from analysis.cassette_frame_balance import NOISE, direct_controls, sweep as balance
from analysis.cassette_frame_band import sweep as bandwidth
from analysis.cassette_frame_echo import costs, leakage, null_checks, polarity, populations, switched
from analysis.cassette_frame_host import benchmark, summary
from analysis.cassette_frame_location import SEED as LOCATION_SEED, challenge, sweep as locations
from analysis.cassette_frame_precision import PRIOR, SEED as PRECISION_SEED, THRESHOLDS, study as precision
from analysis.cassette_frame_sampling import RATE, carry, panels, sampling_error, score, train_sweep
from analysis.cassette_frame_transient import cutoffs, sweep as transient
from analysis.cassette_history_study import write_table
from analysis.cassette_invalidation_history import PARENT, git
from analysis.cassette_logit import frozen_model
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_restore_study import sources as prior_sources
from simulations.cassette_frame import ANGLES, SECTOR, complete_triplets, ring, violations
from simulations.cassette_frame_null import FREQUENCY, patterns, truncation
from simulations.cassette_frame_plate import SEED as PLATE_SEED, transients


OUTPUT = PRIOR.parent / 'frame_20261215'
TIMING = PRIOR.parent / 'frame_host_20261215'
PROTOCOLS = ('', '_APERTURE', '_RING', '_PLATE', '_FOOTPRINT', '_NULL', '_BALANCE', '_MARGIN', '_TRANSIENT',
             '_ECHO', '_LEAK', '_SWITCH', '_POLARITY', '_SAMPLING', '_CARRY', '_TRAIN', '_PRECISION', '_HOST',
             '_LOCATION', '_CHALLENGE', '_BAND')


def sources():
    upstream = prior_sources()
    verify(PRIOR)
    return [*upstream, PRIOR / 'inventory.json', PRIOR / 'jobs.csv', PRIOR / 'witnesses.csv',
            PRIOR / 'live16_direct.bin', ROOT / 'simulations/chladni_plates.py', Path(__file__),
            ROOT / 'tests/test_cassette_frame.py',
            *(ROOT / f'analysis/cassette_frame{suffix}.py' for suffix in (
                '', '_aperture', '_balance', '_transient', '_echo', '_sampling', '_location', '_precision', '_host', '_band')),
            *(ROOT / f'simulations/cassette_frame{suffix}.py' for suffix in ('', '_plate', '_null', '_transient')),
            *(ROOT / f'docs/CASSETTE_FRAME{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def spatial(data, files):
    files['geometry'] = list(geometry(data))
    files['ambiguity'] = [ambiguity(data)]
    files['aperture'] = list(sweep(data))
    files['ring'] = list(ring_sweep(data))
    files['violations'] = list(violations(data.weight))
    files['quadrants'] = list(quadrants(data))
    files['traces'] = list(transients())
    files['area'] = list(footprints())
    files['patterns'] = list(patterns())
    files['truncation'] = list(truncation())
    files['balance'] = list(balance())
    files['ordinary'] = list(direct_controls())
    print('aperture masks', sum(row['tests'] for row in files['aperture']), 'steady plans', len(files['balance']), flush=True)


def temporal(files):
    files['transient'] = list(transient())
    files['cutoffs'] = list(cutoffs())
    for panel in populations():
        if not files['nulls']:
            files['nulls'] = list(null_checks(panel[1]))
        files['echo'].extend(costs(*panel))
        files['leak'].extend(leakage(*panel))
        files['switch'].extend(switched(*panel))
        files['polarity'].extend(polarity(*panel))
    files['sampling_error'] = list(sampling_error())
    for panel in panels():
        files['sampling'].extend(score(*panel))
    files['carry'] = list(carry())
    files['train'] = list(train_sweep())
    files['locations'] = list(locations())
    files['fixtures'], files['challenge'], samples = challenge()
    files['bandwidth'] = list(bandwidth())
    payload = BytesIO()
    np.savez_compressed(payload, **samples)
    return payload.getvalue()


def reconcile(files):
    counts = dict(geometry=7, aperture=228, ring=68, quadrants=15, area=48, patterns=5, balance=36,
                  transient=140, echo=96, leak=156, switch=120, polarity=120, sampling=36, carry=111,
                  train=114, locations=192, fixtures=64, challenge=2048, bandwidth=76, prices=3, precision=1434)
    for name, count in counts.items():
        if len(files[name]) != count:
            raise ValueError(f'incomplete {name}: {len(files[name])} of {count}')
    for group in files.values():
        for row in group:
            if 'certified' in row and 'correct' in row and not 0 <= row['certified'] <= row['correct'] <= row['cases']:
                raise ValueError('uncounted decisions')
    for row in files['challenge']:
        answers = np.fromstring(row['answers'], sep=' ', dtype=int)
        if row['correct'] != int((answers == [4, 0, 1, 2, 3]).sum()) or row['certified'] != sum(map(int, row['passed'].split())):
            raise ValueError('different fixture results')
    for price in files['prices']:
        selected = [row for row in files['precision'] if row['bits'] == price['bits'] and row['suite'] != 'shapes']
        if sum(row['cases'] for row in selected) != 958945:
            raise ValueError('different precision workload')
        for row in selected:
            if row['fetched'] != price['front'] * row['batches'] + price['tail'] * row['reloads']:
                raise ValueError('unpaid precision traffic')


def study():
    model = frozen_model()
    files = defaultdict(list)
    spatial(bank(model), files)
    samples = temporal(files)
    files['prices'], files['precision'], failures, binaries = precision(model)
    if failures:
        files['failures'] = failures
    binaries['simulated_site9.npz'] = samples
    reconcile(files)
    return files, binaries


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    teal, blue, rust, ink, pale = '#00756a', '#255f91', '#b34e25', '#20313a', '#dde8e7'
    fig = plt.figure(figsize=(14.4, 9.), layout='constrained')
    outer = fig.add_gridspec(2, 2, width_ratios=(1.08, 1.))
    circle = fig.add_subplot(outer[0, 0])
    signal = ring() @ bank(frozen_model()).weight[0]
    missing = (np.arange(len(ANGLES)) >= SECTOR) & (np.arange(len(ANGLES)) < SECTOR * 2)
    observed = np.where(missing, np.nan, signal)
    completed = complete_triplets(observed, missing)
    degrees = np.rad2deg(ANGLES)
    circle.axvspan(120, 240, color=pale, alpha=.65)
    circle.plot(degrees, signal, color=ink, lw=.85, alpha=.6)
    circle.scatter(degrees[~missing], observed[~missing], s=17, color=blue, label='Visible')
    circle.scatter(degrees[missing], completed[missing], marker='x', s=32, color=rust, label='Recovered from two partners')
    circle.set(xlim=(0, 360), xticks=np.arange(0, 361, 60), xlabel='Angle around the ideal ring (degrees)',
               ylabel='Signed field, example coefficient vector', title='An entire third of the aperture can be hidden')
    circle.margins(y=.25)
    circle.legend(frameon=False, fontsize=9, ncol=2, loc='upper left')

    inner = outer[0, 1].subgridspec(2, 1)
    palette = matplotlib.colors.LinearSegmentedColormap.from_list('errors', ['#e1f3ed', '#f3c98c', '#a0361b'])
    for index, count in enumerate((3, 9)):
        axis = fig.add_subplot(inner[index])
        rows_at_count = [row for row in files['locations'] if row['cycles'] == count]
        gaps = np.array([sum(row['cases'] - row['certified'] for row in rows_at_count if row['site'] == str(site))
                         for site in range(1, 22)]).reshape(3, 7)
        axis.imshow(gaps, origin='lower', aspect='auto', cmap=palette, vmin=0, vmax=450)
        for position, value in np.ndenumerate(gaps):
            axis.text(position[1], position[0], str(value), va='center', ha='center', fontsize=9,
                      color=ink if value < 325 else 'white')
        chosen = int(next(row['site'] for row in rows_at_count if row['chosen'])) - 1
        axis.add_patch(plt.Rectangle((chosen % 7 - .46, chosen // 7 - .46), .92, .92, fill=False, ec=ink, lw=2))
        axis.set(xticks=range(7), xticklabels=range(6, 43, 6), yticks=range(3), yticklabels=(6, 12, 18),
                 ylabel='x (mm)', title=f'{count} readings: cases outside the margin / 1,125  |  box = nominal pick',
                 xlabel='y (mm)' if index else '')
        axis.tick_params(length=0)

    comparison = fig.add_subplot(outer[1, 0])
    options = [('0', 9), ('9', 3), ('9', 9), ('SDD', 3), ('SDD', 9)]
    labels = ['Original site, 9', 'New site, 3', 'New site, 9', 'Two lobes, 3', 'Two lobes, 9']
    for column, (delay, method, color, label) in enumerate(((0, 'signed', teal, 'Coherent'),
            (1, 'signed', blue, '1 us late'), (0, 'magnitude', rust, 'Magnitude'))):
        counts = [sum(row['certified'] for row in files['challenge'] if row['delay_us'] == delay and
                      row['method'] == method and (row['site'], row['cycles']) == option) for option in options]
        places = np.arange(len(options)) + (column - 1) * .24
        comparison.barh(places, counts, height=.205, color=color, label=label)
        for position, value in zip(places, counts):
            comparison.text(value + 4, position, str(value), fontsize=8, va='center', color=ink)
    comparison.set(yticks=range(5), yticklabels=labels, xlim=(0, 360), ylim=(4.6, -1.05),
                   xlabel='Cases clearing the noise margin / 320', title='Same 144 samples on 64 new simulated fixtures')
    comparison.legend(frameon=False, loc='upper left', fontsize=9, ncol=3)

    history = fig.add_subplot(outer[1, 1])
    for plan, matched, label, color in (('SDD', 1, 'Signed, matched', teal), ('SDD', 0, 'Signed, periodic fit', rust),
                                        ('mux3', 1, 'Multiplexed, matched', blue)):
        values = [row['certified'] for row in files['train'] if row['plan'] == plan and row['matched'] == matched][:16]
        history.plot(range(1, 17), values, color=color, marker='o', markersize=4, lw=1.7, label=label)
    history.axhline(522, color=ink, ls=':', lw=1)
    history.set(xlim=(.7, 16.3), xticks=range(1, 17), ylim=(0, 605), ylabel='Cases clearing the margin / 522',
                xlabel='Launch number, identical persistent load', title='A 5 ms period fails during startup')
    history.legend(frameon=False, loc='upper center', fontsize=8.5, ncol=3)
    for axis in (circle, comparison, history):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is comparison else 'y', alpha=.17)
    fig.suptitle('Geometry and ringing as information  |  Ideal fields and simulated plate, not laboratory measurements', fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--host-from', type=Path, help='measure split-weight costs from a verified frame study')
    args = parser.parse_args(argv)
    host = args.host_from is not None
    folder = args.output or (TIMING if host else OUTPUT)
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    parent = git('rev-parse', PARENT + '^{commit}').decode().strip()
    if host:
        saved = verify(args.host_from)
        if saved['inputs'] != inputs or saved['parent'] != parent or saved['measured_host']:
            raise ValueError('changed frame registry')
        trials, setup = benchmark(rows(args.host_from / 'precision.csv', bits=24))
        files = dict(trials=trials, setup=setup, summary=list(summary(trials, setup)))
        binaries = {}
    else:
        files, binaries = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    if not host:
        plot(folder / 'frame.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, parent=parent,
                    seeds=dict(edit=EDIT_SEED, previous_challenge=CHALLENGE_SEED, mixer=MIXER_SEED,
                               masks_plus_sites=MASK_SEED, plate=PLATE_SEED, extra=PRECISION_SEED, fixtures=LOCATION_SEED),
                    frequency=FREQUENCY, sample_rate=RATE, input_noise=NOISE, gap_limits=THRESHOLDS,
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, torch=torch.__version__, torch_threads=torch.get_num_threads(),
                    zlib=zlib.ZLIB_RUNTIME_VERSION, system=platform.system(), machine=platform.machine(), measured_host=host)
    if host:
        manifest['study_sha256'] = file_hash(args.host_from / 'inventory.json')
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R252; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()))
    if host:
        for row in files['summary']:
            print(row['mode'], row['plan'], round(row['with_setup_ms'], 3), 'ms; errors', row['errors'])


if __name__ == '__main__':
    main()