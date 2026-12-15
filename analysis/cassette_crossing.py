"""R128-R132. Can first passage replace two sampled and squared velocity readings?"""

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, minimize_scalar

from analysis.cassette_clock_envelope import STEPS, blocking, clock_test
from analysis.cassette_event_bank import SHORT, curve_map, examine, ports, replay_launch
from analysis.cassette_event_service import service
from analysis.cassette_exception import COUNT, ROOT, SIZE, frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_joint_rom import STRESSES
from analysis.cassette_magnitude import CORRECTION, FOUR, OUTPUT as PRIOR, PROBES, SHARED, corners, sources as prior_sources
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_opposed import restore
from analysis.cassette_rom_service import direct
from simulations.cassette_crossing import REVISED, RISING, TURNED, WINDOW, components, crossings, evaluate, retained, sample
from simulations.cassette_fixed_rom import TONES
from simulations.cassette_magnitude import DRIVES, SHARED_BUSES, SHARED_SIGNS, TAP_THRESHOLD


CHALLENGE = np.r_[PROBES, 3293, 7076]
OUTPUT = PRIOR.parent / 'crossing_20261214'


def probe_cases():
    for name, drives, cutoff in (('original', DRIVES, TAP_THRESHOLD), ('turned', TURNED, TAP_THRESHOLD),
                                 ('revised', TURNED, REVISED)):
        for control, options in (('junction', {}), ('electronic', dict(spring=0.)), ('reversed', {})):
            signs = (*SHARED_SIGNS[:-1], 1) if control == 'reversed' else SHARED_SIGNS
            yield name, control, drives, cutoff, components(SHARED, SHARED_BUSES, signs, WINDOW, **options)
    for condition, options in STRESSES.items():
        yield 'revised', condition, TURNED, REVISED, components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW, **options)


def probe_tables():
    correct = np.zeros(COUNT, bool)
    correct[PROBES[:2]] = True
    for name, control, drives, cutoff, terms in probe_cases():
        peaks, upper, unresolved = crossings(terms, drives, cutoff)
        rival = np.where(correct, -np.inf, peaks).argmax()
        yield dict(rule=name, condition=control, cutoff=cutoff, missed=(correct & (upper <= cutoff)).sum(),
                   false=(~correct & (peaks > cutoff)).sum(), unresolved=unresolved,
                   min_hit=peaks[correct].min(), min_hit_upper=upper[correct].min(),
                   max_wrong=peaks[rival], max_wrong_upper=upper[~correct].max(), rival=rival,
                   **{f'peak_{key}': peaks[key] for key in CHALLENGE})


def events(terms, drives, ids, threshold):
    """Resolve the positive intervals, not just one peak or the sum of disconnected widths."""
    def level(time):
        values = evaluate(terms, np.array([time]), WINDOW)[np.arange(3), ids, 0]
        return (values @ drives).real - threshold

    field, offsets, error = sample(terms, drives, 4096)
    heights = field.real[np.arange(3), ids].sum(axis=0) - threshold
    changes = np.flatnonzero(np.diff(heights > 0))
    edges = [brentq(level, offsets[edge], offsets[edge + 1], xtol=1e-16) for edge in changes]
    if heights[0] > 0:
        edges.insert(0, offsets[0])
    if heights[-1] > 0:
        edges.append(offsets[-1])
    if not edges and heights.max() + error >= 0:
        raise ValueError('unresolved pulse')
    for start, end in zip(edges[::2], edges[1::2]):
        peak = minimize_scalar(lambda time: -level(time), bounds=(start, end), method='bounded', options={'xatol': 1e-15})
        yield dict(start_us=start * 1e6, end_us=end * 1e6, width_us=(end - start) * 1e6,
                   peak_us=peak.x * 1e6, peak=threshold - peak.fun)


def adverse():
    terms = components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW)
    field, times, pad = sample(terms, TURNED, 1024)
    histories = [(-1, np.zeros_like(times), 0.)]
    for key in CHALLENGE:
        ids = np.array(np.unravel_index(key, (SIZE,) * 3))
        motion, curvature = retained(SHARED, SHARED_BUSES, SHARED_SIGNS, TURNED, ids, times)
        histories.append((key, motion, curvature * (times[1] - times[0]) ** 2 / 8))
    for stage, monitored in product(('cold', 'gain', 'phase', 'receiver'), (False, True)):
        gains, timing, offsets, bias = corners(stage, monitored)
        keep = offsets[:, 0] == offsets[:, 1]
        gains, timing, noise, bias = gains[keep], timing[keep], offsets[keep, 0], bias[keep]
        monitor = gains.mean(axis=1) * bias if monitored else np.ones(len(gains))
        for key in CHALLENGE:
            ids = np.array(np.unravel_index(key, (SIZE,) * 3))
            wanted = key in PROBES[:2]
            source = gains * np.exp(2j * np.pi * TONES[ids] * timing * 1e-6)
            current = (source @ field[np.arange(3), ids]).real + noise[:, None]
            for prior, motion, extra in histories:
                lower = (current + motion).max(axis=1) / monitor
                upper = lower + (1.1 * pad + extra) / monitor
                index = lower.argmin() if wanted else lower.argmax()
                yield dict(stage=stage, monitored=monitored, key=key, prior=prior, wanted=wanted, cases=len(gains),
                           wrong=(upper <= REVISED).sum() if wanted else (lower > REVISED).sum(),
                           unresolved=((lower <= REVISED) & (upper > REVISED)).sum(),
                           peak=lower[index], peak_upper=upper[index], monitor=monitor[index], noise=noise[index],
                           **{f'gain_{port}': gains[index, port] for port in range(3)},
                           **{f'phase_us_{port}': timing[index, port] for port in range(3)})


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R127 dependency: {name}')
    return [inventory, Path(__file__), ROOT / 'analysis/cassette_event_bank.py',
            ROOT / 'analysis/cassette_clock_envelope.py', ROOT / 'analysis/cassette_event_service.py',
            ROOT / 'simulations/cassette_crossing.py', ROOT / 'tests/test_cassette_crossing.py',
            ROOT / 'docs/CASSETTE_CROSSING_PROTOCOL.md', ROOT / 'docs/CASSETTE_EVENT_BANK_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_SHORT_GATE_PROTOCOL.md', ROOT / 'docs/CASSETTE_CLOCK_ENVELOPE_PROTOCOL.md']


def bank_tables(layout, base, expected):
    files = dict(bank=[], bounds=[], witnesses=[], blocking=[], intervals=[])
    maps = {}
    for label, duration in (('rising', WINDOW), ('short', SHORT)):
        details, totals, maps[label], _ = examine(layout, base, expected, label, window=duration)
        files['bank'].extend(details)
        files['bounds'].extend(totals)
        for width in (3, 4, 6):
            group = [item for item in details if item['width'] == width]
            for maximize in (False, True):
                field = 'guarded_reject' if maximize else 'guarded_hit'
                record = min(group, key=lambda item: item[field])
                files['witnesses'].append(replay_launch(layout, record, base, expected, duration, maximize))
                if label == 'rising' and not maximize:
                    check, examples = blocking(layout, record)
                    files['blocking'].append(check)
                    files['intervals'].extend(examples)
    controls = dict(crest=dict(drives=np.ones(3)), center={}, electronic=dict(spring=0.),
                    disconnected=dict(disconnect_negative=True), **STRESSES)
    files['controls'] = [examine(layout, base, expected, label, checks={}, **options)[3]
                         for label, options in controls.items()]
    details, clocks = clock_test(layout)
    files['clock_rows'], files['clocks'] = details, clocks
    selected = [item['row'] for item in details if item['rounded_min'] > 0]
    levels = {width: np.array([row['code'] for row in clocks if row['width'] == width]) / STEPS
              for width in (3, 4, 6)}
    maps['clock'] = curve_map(layout, levels, selected, base)
    return files, maps, selected


def study():
    alphabet, rom, _ = frozen()
    dense, indexed = direct(rom)
    base = np.tile(rom['direct2'], SIZE)
    layout = restore(rows(PRIOR / 'hybrid_layout.csv'))
    files, maps, selected = bank_tables(layout, base, dense)
    files['probes'], files['corners'] = list(probe_tables()), list(adverse())
    terms = components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW)
    files['events'] = [dict(key=key, **event) for key, ids in zip(PROBES, FOUR)
                       for event in events(terms, TURNED, ids, REVISED)]
    peaks, _, ambiguous = crossings(terms, TURNED, REVISED)
    if ambiguous:
        raise ValueError('incomplete probe map')
    maps['probe'] = np.where(peaks > REVISED, CORRECTION, base)
    files.update(service(alphabet, rom, dense, indexed, layout, selected, maps))
    for name in ('base', 'sparse', 'dense', 'indexed'):
        baseline, = rows(PRIOR / 'verification.csv', method=name)
        current, = (row for row in files['verification'] if row['method'] == name)
        if any(int(baseline[key]) != count for key, count in current.items() if key != 'method'):
            raise ValueError(f'changed R127 service: {name}')
    return files


def plot(path, witnesses):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), layout='constrained')
    times = np.linspace(-WINDOW / 2, WINDOW / 2, 2001)
    terms = components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW)
    field = (evaluate(terms, times, WINDOW) * TURNED[:, None, None]).real
    for ids, label, color in zip((*FOUR[:2], [0, 50, 43]), ('LF / er', 'LF / ke', 'LF / le (rival)'),
                                 ('#08745f', '#34579c', '#ac482c')):
        trace = field[np.arange(3), ids].sum(axis=0)
        axes[0].plot(times * 1e6, trace, color=color, label=label, lw=2)
        axes[0].fill_between(times * 1e6, REVISED, trace, where=trace > REVISED, color=color, alpha=.38)
    axes[0].axhline(REVISED, ls='--', color='#273134', label='Trigger 0.535')
    axes[0].set_title('R129: two different keys reach one positive trigger')
    axes[0].set_ylabel('Junction velocity, normalized')
    layout = restore(rows(PRIOR / 'hybrid_layout.csv'))
    for row in witnesses:
        if row['test'] != 'rising' or row['width'] != 6:
            continue
        parts = layout[row['row']][0]
        terms = components(parts, *ports(parts), WINDOW)
        ids = np.array(np.unravel_index(row['query'], (SIZE,) * 3))
        gains, phases, transfer = (np.array([row[f'{prefix}_{bus}'] for bus in range(3)])
                                   for prefix in ('gain', 'phase', 'transfer'))
        drive = RISING * gains * transfer * np.exp(1j * phases)
        trace = (drive @ evaluate(terms, times, WINDOW)[np.arange(3), ids]).real + row['offset']
        label, color = ('t-l (wanted)', '#08745f') if row['goal'] == 'miss' else ('u-t (rival)', '#ac482c')
        axes[1].plot(times * 1e6, trace / row['threshold'], label=label, color=color, lw=2)
    axes[1].axhline(1., ls='--', color='#273134', label='Trigger')
    axes[1].set_title('R130: same row, two legal adverse launches')
    axes[1].set_ylabel('Velocity / monitored threshold')
    for axis in axes:
        axis.legend(loc='lower center', bbox_to_anchor=(.5, -.34), ncol=2, frameon=False)
        axis.set_xlabel('Time from gate center (us)')
        axis.set_xlim(-4.5, 4.5)
        axis.grid(alpha=.18)
        axis.spines[['top', 'right']].set_visible(False)
    fig.suptitle('Simulated junction trajectories | 4 ms drive, final 9 us observed', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    import matplotlib
    import scipy
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'trajectories.png', files['witnesses'])
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, addresses=COUNT,
                    numpy=np.__version__, torch=torch.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R127, new hashes', len(inputs), len(manifest['outputs']))
    for row in files['bounds']:
        print(row['test'], row['stage'], 'complete rows / keys', row['passing'], row['covered'])
    for row in files['blocking']:
        print('row', row['row'], 'blocked intervals', row['blocked'], '/', row['bins'], 'min', row['minimum'])
    for row in files['replay']:
        print(row['method'], 'accepted / different from sparse', row['accepted'], row['different'])
    for row in files['costs']:
        if not row['qualify']:
            print(row['method'], row['path'], 'conditional nJ per ID', round(row['per_id_1_5_nj'], 3),
                  round(row['per_id_2_nj'], 3))


if __name__ == '__main__':
    main()