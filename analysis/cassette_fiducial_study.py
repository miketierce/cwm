"""R404-R416. One strike wakes a reader of preceding pitch positions."""

import argparse
import json
from pathlib import Path
import platform
import zlib

import numpy as np
import scipy

from analysis import cassette_fiducial as fid
from analysis import cassette_fiducial_cost as cost
from analysis import cassette_fiducial_depth as depth
from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_live as live
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_phase as phase
from analysis import cassette_fiducial_return as late
from analysis import cassette_fiducial_shape as shape
from analysis import cassette_fiducial_strike as strike
from analysis import cassette_fiducial_width as width
from analysis.cassette_cyclefold_running import ALLOWANCE
from analysis.cassette_cyclefold_validation import COUNT, cases, inputs
from analysis.cassette_draft import ROOT
from analysis.cassette_expiry_study import verify
from analysis.cassette_flight_history import BITS
from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_thirdlook_study import sources as upstream
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, WINDOW
from simulations.cassette_flight import RATE, SLOT
from simulations.cassette_frame_transient import LOWPASS


OUTPUT = fid.PRIOR.parent / 'fiducial_20261217'
MODULES = ('', '_cost', '_depth', '_edge', '_live', '_loss', '_phase', '_return', '_shape', '_strike', '_study',
           '_width')
PROTOCOLS = ('', '_cost', '_depth', '_edge', '_live', '_loss', '_phase', '_return', '_shape', '_strike', '_width')
EXPECTED = dict(replay=384, ambiguity=2, timing=88, profiles=87, shapes=124, shape_fine=31,
                indexed=112, wakes=5, triggered=152, worst=28, benchmark=84, grid=150, plans=5, joint=45,
                edges=4, mesh=6, widths=4, live=384, live_direct=576, live_summary=4, live_fine=16,
                ages=1536, depths=16, split=29, delayed=2, returns=384, return_direct=576,
                return_summary=4, return_fine=16, phase=8, offsets=43, timer=864, cost=40)


def sources():
    prior = upstream()
    meta = verify(fid.PRIOR)
    if set(meta['inputs']) != {str(path.relative_to(ROOT)) for path in prior}:
        raise ValueError('R403 input list changed')
    accessed = ('inventory.json', 'model.npz', 'translated.csv', 'translated.npz')
    return [*dict.fromkeys(prior), *(fid.PRIOR / name for name in accessed),
            ROOT / 'tests/test_cassette_fiducial.py', ROOT / 'simulations/cassette_fiducial.py',
            *(ROOT / f'analysis/cassette_fiducial{suffix}.py' for suffix in MODULES),
            *(ROOT / f'docs/CASSETTE_FIDUCIAL{suffix.upper()}_PROTOCOL.md' for suffix in PROTOCOLS)]


def store(arrays, key, proof):
    for field, value in proof.items():
        if not np.isfinite(value).all():
            raise ValueError(f'nonfinite {key} {field}')
        arrays[f'{key}_{field}'] = value


def observations(files, binaries, key, trials):
    data = {}
    for index, (row, proof, bank) in enumerate(trials):
        files[key].append(dict(index=index, **row))
        store(data, index, proof)
        if bank is not None:
            data[f'{index}_bank'] = bank
    binaries[key + '.npz'] = packed(**data)


def contacts(files, binaries):
    files['replay'] = list(fid.replay())
    files['ambiguity'] = list(edge.ambiguity())
    observations(files, binaries, 'timing', fid.timing())
    settings, bank, peaks = shape.contacts()
    files['profiles'] = settings
    observations(files, binaries, 'shapes', ((row, proof, None) for row, proof in shape.compare(settings, bank, peaks)))
    files['shape_fine'] = list(shape.refine(settings, bank, peaks))
    binaries['profiles.npz'] = packed(bank=bank, peaks=peaks)
    pulses = strike.waves()
    observations(files, binaries, 'indexed', strike.indexed(pulses))
    options = list(strike.nominal(pulses[1.]))
    reader = strike.choose(options)
    verify_reader(reader, loss.PREVIOUS)
    data = {}
    for row, _, proof in options:
        files['wakes'].append(dict(**row, chosen=int(row['ticks'] == reader.ticks)))
        store(data, row['ticks'], proof)
    binaries['wakes.npz'] = packed(**data)
    data = {}
    for index, (row, proof, bank) in enumerate(strike.triggered(pulses, reader)):
        files['triggered'].append(dict(index=index, **row))
        store(data, index, proof)
        data[f'{index}_bank'] = bank[:, reader.picks]
    binaries['triggered.npz'] = packed(**data)
    files['worst'] = list(strike.worst(files['triggered']))
    files['benchmark'] = list(strike.benchmark(reader))
    print('source and onset comparisons complete', flush=True)


def verify_reader(actual, expected):
    if not all(np.array_equal(first, second) for first, second in zip(actual, expected)):
        raise ValueError('different reader selected')


def nominal(files, binaries):
    files['grid'], details, selections = loss.grid()
    if selections['joint'][0] != edge.NOMINEE:
        raise ValueError('different loss nomination')
    verify_reader(selections['joint'][1], edge.READER)
    files['plans'], joint, proofs, data = loss.confirm(selections)
    for index, (row, proof) in enumerate(zip(joint, proofs)):
        files['joint'].append(dict(index=index, **row))
        store(data, index, proof)
    binaries['loss.npz'] = packed(grid=details, **data)
    files['edges'] = list(edge.edges())
    if not files['edges'][0]['passed']:
        raise ValueError('no valid triggering comparator')
    data = {}
    for steps in (STEPS, 2 * STEPS):
        for row, proof in edge.check_nominal(steps):
            files['mesh'].append(row)
            store(data, f"{steps}_{row['subdivisions']}", proof)
        binaries[f'mesh_{steps}.npz'] = packed(**data)
        data = {}
    for steps in (STEPS, 2 * STEPS):
        for row, proof in width.challenge(steps):
            files['widths'].append(row)
            store(data, f"{steps}_{row['divisions']}", proof)
    for row, proof in late.nominal():
        files['delayed'].append(row)
        store(data, f"return_{row['steps']}", proof)
    pulse = strike.waves(loss.device(*edge.NOMINEE))[1.]
    signal = fid.GAIN * pulse.sample(-PERIOD * fid.HISTORY, late.TIMES, loss.WAKE)
    binaries['continuous.npz'] = packed(nominal=signal, **data)
    files['phase'], files['offsets'], proofs, data = phase.challenge()
    if abs(files['phase'][0]['peak'] - files['delayed'][0]['peak']) > 1e-10:
        raise ValueError('nominal clock calculation changed')
    for index, proof in enumerate(proofs):
        store(data, index, proof)
    binaries['phase.npz'] = packed(**data)
    print('geometry, continuous input and phase checked', flush=True)
    return signal


def field(files, binaries):
    records = list(cases(seeds=live.SEEDS))
    files['live'], files['live_direct'], arrays = live.validate(records)
    files['live_summary'] = list(live.summarize(files['live']))
    files['live_fine'] = list(live.refine(records, files['live'], arrays))
    files['ages'] = list(depth.previous(files['live'], arrays))
    files['depths'] = list(depth.summary(files['ages']))
    data = {}
    for item in files['live']:
        if item['unresolved']:
            row, proof = depth.resolve(records[item['fixture']], item)
            index = len(files['split'])
            files['split'].append(dict(index=index, **row))
            store(data, index, proof)
    binaries['split.npz'] = packed(**data)
    binaries['fixtures.npz'] = packed(**inputs(records))
    for name, proof in arrays.items():
        binaries[name + '.npz'] = packed(**proof)
    records = list(cases(seeds=late.SEEDS))
    extension = late.extensions(len(records))
    files['returns'], files['return_direct'], arrays = late.validate(records, extension)
    files['return_summary'] = list(late.summary(files['returns']))
    files['return_fine'] = list(late.refine(records, extension, files['returns'], arrays))
    binaries['return_fixtures.npz'] = packed(extension=extension, **inputs(records))
    for name, proof in arrays.items():
        binaries[name + '.npz'] = packed(**proof)


def reconcile(files):
    if set(files) != set(EXPECTED):
        raise ValueError('unexpected evidence tables')
    dimensions = ('index', 'study', 'task', 'reader', 'fixture', 'level', 'scale', 'steps', 'subdivisions',
                  'divisions', 'reason', 'service', 'age', 'depth', 'plan', 'fraction', 'tau_ms', 'varying',
                  'spread_us', 'uncertainty_us', 'offset', 'loss', 'advance_us', 'phase_us', 'ticks', 'group',
                  'prior', 'direction', 'stale', 'current')
    for key, expected in EXPECTED.items():
        rows = files[key]
        if len(rows) != expected:
            raise ValueError(f'incomplete {key} {len(rows)}/{expected}')
        labels = [label for label in dimensions if label in rows[0]]
        if len({tuple(row[label] for label in labels) for row in rows}) != expected:
            raise ValueError(f'duplicate {key} identity')
        for row in rows:
            if row.keys() != rows[0].keys() or any(isinstance(value, (float, np.floating)) and not np.isfinite(value)
                                                  for value in row.values()):
                raise ValueError(f'inconsistent {key} evidence')
            if 'fixtures' in row and row['fixtures'] != COUNT:
                raise ValueError('unpaired service comparison')
            if 'fixtures' not in row and row.get('passed') and (row.get('overload') or row.get('failed')):
                raise ValueError(f'unsupported {key} answer')
    for key in ('live_summary', 'return_summary'):
        for row in files[key]:
            if sum(row[field] for field in ('passed', 'failed', 'overload', 'unresolved')) != COUNT:
                raise ValueError('incomplete classification')
    for key in ('shape_fine', 'live_fine', 'return_fine'):
        if any(row['aggregate'] >= ALLOWANCE for row in files[key]):
            raise ValueError('numerical allowance exceeded')


def study():
    files, binaries = {name: [] for name in EXPECTED}, {}
    contacts(files, binaries)
    signal = nominal(files, binaries)
    field(files, binaries)
    files['timer'] = list(cost.timer_check())
    files['cost'] = list(cost.ledger(files))
    reconcile(files)
    return files, binaries, signal


def plot(path, files, signal):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ink, green, rust = '#182f39', '#007665', '#ac4027'
    colors = ('#23689a', green, '#a86308', '#983459')
    figure = plt.figure(figsize=(14., 9.), layout='constrained')
    grid = figure.add_gridspec(2, 2, height_ratios=(1.2, 1.))
    arrivals = figure.add_subplot(grid[0, :])
    cohort = figure.add_subplot(grid[1, 0])
    clocks = figure.add_subplot(grid[1, 1])
    times = (loss.WAKE + late.TIMES) * 1e6
    for age, pick, color in zip((3, 2, 1, 0), sorted(late.PICKS), colors):
        name = f'{age} back' if age else 'Waking strike'
        arrivals.plot(times, signal[:, age], color=color, lw=2, label=name)
        value = signal[pick, age]
        arrivals.scatter(times[pick], value, s=64, color=color, edgecolor='white', zorder=4)
        arrivals.annotate(f'{name}\n{times[pick]:.2f} us', (times[pick], value), xytext=(0, 15),
                          textcoords='offset points', ha='center', color=color, fontsize=10, weight='bold')
    arrivals.axvline(40e6 / RATE, color=ink, ls='--', lw=1.1)
    arrivals.text(40e6 / RATE - 6., .79, 'Nominal direct travel\n833.33 us', ha='right', color=ink)
    arrivals.axhline(0., color=ink, lw=.7)
    arrivals.set(xlim=(190, 970), ylim=(-.17, 1.17), xlabel='Time from strike onset (us)',
                 ylabel='Normalized ADC input',
                 title='One pickup, four separate unit-impulse responses   |   Dots mark fixed readings')
    positions = np.arange(4)
    for offset, key, field, title, color in ((-.18, 'live_summary', 'passed', 'Four before', '#517797'),
                                             (.18, 'return_summary', 'signed', 'Three before + strike', green)):
        bars = cohort.bar(positions + offset, [row[field] for row in files[key]], .34, color=color, label=title)
        cohort.bar_label(bars, padding=2, color=ink)
    cohort.set_xticks(positions, ('Stiff', 'Stiff 5x', 'Soft', 'Soft 5x'))
    cohort.set(ylim=(0, 120), yticks=(0, 24, 48, 72, 96), ylabel='All words certified / 96',
               title='Different tasks and fresh assemblies   |   5x period error')
    cohort.legend(frameon=False, ncol=2, loc='upper center', fontsize=9)
    margins = [row['margin_codes'] for row in files['phase']]
    bars = clocks.barh(np.arange(len(margins)), margins, color=[green if gap > 0 else rust for gap in margins])
    clocks.bar_label(bars, fmt='%.1f', padding=4, color=ink, fontsize=9)
    clocks.axvline(0., lw=.8, color=ink)
    clocks.set_yticks(np.arange(len(margins)), ['Edge aligned', 'Next 48 kHz',
                                                *(f'Center {48 * step} kHz' for step in phase.MASTERS)])
    clocks.invert_yaxis()
    clocks.set(xlim=(-56, 26), xlabel='Worst early margin (ADC codes)',
               title='Nominal clock phase   |   ADC always at 48 kHz')
    for axis in (arrivals, cohort, clocks):
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x' if axis is clocks else 'y', alpha=.18)
    figure.suptitle('The strike wakes the reader before its own direct arrival   |   Simulation only',
                    fontsize=16, color=ink)
    figure.savefig(path, dpi=145)
    plt.close(figure)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib

    digests = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files, binaries, signal = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, rows in files.items():
        write_table(folder / f'{name}.csv', rows)
    for name, payload in binaries.items():
        (folder / name).write_bytes(payload)
    plot(folder / 'fiducial.png', files, signal)
    metadata = dict(inputs=digests, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={key: len(rows) for key, rows in files.items()}, simulated_only=True, measured_host=False,
                    seeds=dict(four=live.SEEDS, delayed=late.SEEDS, extension=late.JITTER_SEED),
                    rate_hz=RATE, filter_hz=LOWPASS, slot_s=SLOT, period_s=PERIOD, nominal_contact_s=strike.DURATION,
                    turns=LAPS, steps=STEPS, window=WINDOW, allowance=ALLOWANCE, bits=BITS, noise=fid.NOISE,
                    minimum=fid.MINIMUM, comparator=edge.THRESHOLD, advance_us=edge.ADVANCE_US,
                    offset_ticks=edge.NOMINEE[0], damping=edge.NOMINEE[1], wake_s=loss.WAKE, gain=fid.GAIN,
                    four_indices=edge.READER.picks.tolist(), four_levels=edge.READER.levels.tolist(),
                    delayed_indices=late.PICKS.tolist(), delayed_levels=late.LEVELS_ADC.tolist(),
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, zlib=zlib.ZLIB_RUNTIME_VERSION,
                    system=platform.system(), machine=platform.machine())
    (folder / 'inventory.json').write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    print('verified R403; input/output hashes', len(digests), len(metadata['outputs']),
          'rows', sum(metadata['counts'].values()), folder)


if __name__ == '__main__':
    main()