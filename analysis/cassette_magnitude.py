"""R124-R127. Signed and quadratic reads of the frozen exception mapping."""

import argparse
import json
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_draft_decode import propose
from analysis.cassette_exception import COUNT, ROOT, SIZE, frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_joint_rom import OUTPUT as PRIOR, STRESSES, sources as prior_sources
from analysis.cassette_joint_service import junction_bill
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_opposed import (
    CASES, Detector, adverse_cases, drawing, edge_summary, edge_table, examine, layouts, resources, restore,
)
from analysis.cassette_rom_service import address, bill, direct, replay, verify
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, drawings
from simulations.cassette_joint_rom import SPRING
from simulations.cassette_magnitude import (
    DRIVES, PREFIX_DRIVE, SHARED_BUSES, SHARED_SIGNS, SQUARE_THRESHOLD, SQUARE_WINDOW, TAP_THRESHOLD,
    aperture, ideal, mean_read, opposed, prior_reads, quadratic, timed_reads, waveforms,
)


FOUR = np.array([[0, 43, 56], [0, 49, 43], [0, 43, 43], [0, 49, 56]])
PROBES = address(FOUR)
SHARED = drawings()[[0, 43, 56, 49, 43]]
CORRECTION = 43
OUTPUT = PRIOR.parent / 'magnitude_20261214'


def original(rom):
    corrections = np.full(COUNT, -1)
    corrections[rom['sparse'][:, 0]] = rom['sparse'][:, 1]
    np.testing.assert_array_equal(corrections[PROBES], [CORRECTION, CORRECTION, -1, -1])
    by_prefix = corrections.reshape(SIZE, -1)[:, PROBES[:2]]
    return corrections, int((by_prefix != CORRECTION).all(axis=1).sum())


def tally(corrections, test, scores, threshold, signed=None):
    accepted = scores > threshold
    others = np.ones(COUNT, bool)
    others[PROBES[:2]] = False
    strongest = np.where(others, scores, -np.inf).argmax()
    weakest = scores[PROBES[:2]].min()
    firing = accepted & others
    return dict(test=test, threshold=threshold, **{f'probe_{index}': scores[key] for index, key in enumerate(PROBES)},
                **{f'signed_{index}': signed[key] if signed is not None else None for index, key in enumerate(PROBES)},
                missed=2 - accepted[PROBES[:2]].sum(), false=firing.sum(), other_same=(firing & (corrections == CORRECTION)).sum(),
                other_value=(firing & (corrections >= 0) & (corrections != CORRECTION)).sum(),
                nonkey=(firing & (corrections < 0)).sum(), strongest=strongest, rival=scores[strongest],
                min_hit=weakest, gap=weakest - scores[strongest])


def falsifier(corrections):
    triples = np.column_stack(np.unravel_index(np.arange(COUNT), (SIZE,) * 3))
    ideal_scores = aperture(ideal(*FOUR[:2]), triples)
    yield tally(corrections, 'ideal_magnitude', abs(ideal_scores), 1.5, ideal_scores)
    field = opposed(FOUR[None, :2])[0][0]
    signed = aperture(field.real, triples)
    yield tally(corrections, 'signed', signed, .25, signed)
    yield tally(corrections, 'magnitude', abs(signed), .25, signed)
    yield tally(corrections, 'digital_prefix', abs(signed) * (triples[:, 0] == 0), .25, signed)
    reversed_field = mean_read(drawings()[FOUR[:2].ravel()], [0, 1, 2] * 2, [1, 1, 1, -1, -1, 1])[0][0]
    changed = aperture(reversed_field.real, triples)
    yield tally(corrections, 'one_reversed', abs(changed), .25, changed)
    for label, spring in (('junction', SPRING), ('electronic', 0.)):
        waves, weights = waveforms(SHARED, SHARED_BUSES, SHARED_SIGNS, SQUARE_WINDOW, spring=spring)
        for phase, drives in (('quarter', DRIVES), ('zero', [PREFIX_DRIVE, 1., 1.])):
            rms, average = quadratic(waves, weights, drives)
            yield tally(corrections, f'{label}_{phase}_rms', rms, SQUARE_THRESHOLD)
            yield tally(corrections, f'{label}_{phase}_absolute', average, SQUARE_THRESHOLD)
        taps, weights = timed_reads(SHARED, spring=spring)
        rms, average = quadratic(taps, weights, DRIVES)
        yield tally(corrections, f'{label}_taps_rms', rms, TAP_THRESHOLD)
        yield tally(corrections, f'{label}_taps_absolute', average, TAP_THRESHOLD)
    for name, options in STRESSES.items():
        taps, weights = timed_reads(SHARED, **options)
        yield tally(corrections, f'taps_{name}', quadratic(taps, weights, DRIVES)[0], TAP_THRESHOLD)


def corners(stage, monitored):
    gains = (1.,) if stage == 'cold' else (.9, 1.1)
    timing = (0.,) if stage in ('cold', 'gain') else (-.25, .25)
    offset = (-ALLOWANCE, ALLOWANCE) if stage == 'receiver' else (0.,)
    bias = (.99, 1.01) if stage == 'receiver' and monitored else (1.,)
    values = np.array(list(product(*([gains] * 3 + [timing] * 3 + [offset] * 2 + [bias]))))
    return values[:, :3], values[:, 3:6], values[:, 6:8], values[:, 8]


def adverse():
    keys = np.r_[PROBES, 3293, 7076]
    inputs = np.column_stack(np.unravel_index(keys, (SIZE,) * 3))
    waves, _ = timed_reads(SHARED)
    histories = [(-1, np.zeros(2))] + [(key, prior_reads(SHARED, ids)) for key, ids in zip(keys, inputs)]
    for stage, monitored in product(('cold', 'gain', 'phase', 'receiver'), (False, True)):
        gains, phase_us, offsets, bias = corners(stage, monitored)
        cutoff = TAP_THRESHOLD * bias * (gains.mean(axis=1) if monitored else 1.)
        for key, ids in zip(keys, inputs):
            wanted = key in PROBES[:2]
            drives = DRIVES * gains * np.exp(2j * np.pi * TONES[ids] * phase_us * 1e-6)
            signal = (drives @ waves[np.arange(3), ids]).real
            for prior, motion in histories:
                samples = signal + motion + offsets
                rms = np.sqrt((samples ** 2).mean(axis=1))
                correct = (rms > cutoff) == wanted
                margins = (rms - cutoff) * (1 if wanted else -1)
                index = margins.argmin()
                yield dict(stage=stage, monitored=monitored, query=key, wanted=wanted, prior=prior,
                           cases=len(rms), wrong=(~correct).sum(), minimum=margins[index],
                           **{f'gain_{port}': gains[index, port] for port in range(3)},
                           **{f'us_{port}': phase_us[index, port] for port in range(3)},
                           **{f'offset_{tap}': offsets[index, tap] for tap in range(2)},
                           bias=bias[index], early=samples[index, 0], late=samples[index, 1],
                           rms=rms[index], threshold=cutoff[index])


def probe_reader(base, timed):
    if timed:
        waves, weights = timed_reads(SHARED)
        signals = (waves * DRIVES[:, None, None]).real
    else:
        scores = opposed(FOUR[None, :2])[0][0].real

    def query(triples):
        if timed:
            samples = signals[np.arange(3), triples].sum(axis=1)
            fire = samples ** 2 @ weights > TAP_THRESHOLD ** 2
        else:
            fire = (abs(aperture(scores, triples)) > .25) & (triples[:, 0] == 0)
        return np.where(fire, CORRECTION, base[SIZE * triples[:, 1] + triples[:, 2]])

    return query


def estimate(row, parts, path, qualify):
    wired = path == 'wired'
    extra = parts['opposed'] * (.001 if wired else .005)
    if row['method'] in ('prefix', 'taps'):
        if wired:
            parts = dict(parts, plates=5)
            extra = 0.
        elif row['method'] == 'taps':
            extra = 2 * DRIVE * 1000 + .006 + (0. if path == 'awake' else .001)
    result = junction_bill(row, parts, path, not wired, qualify)
    commands = result['slots'] if not wired and row['method'] in ('prefix', 'taps') else 0
    extra_bytes = int(row['method'] == 'prefix' and not wired)
    idle_ms = row['singles'] + 1.5 * row['attempts'] + result['slots'] * SLOT * 1000 + result['control_ops'] * 1e-6
    standby = (1 + 8e-6 * (SIZE ** 2 + 1 + extra_bytes)) * commands * 1e-6 + 8e-6 * extra_bytes * idle_ms
    increment = extra * result['slots'] + commands + standby
    return dict(method=row['method'], path=path, qualify=qualify, slots=result['slots'],
                original_support_nj=result['support_nj'], extra_nj=increment, support_nj=result['support_nj'] + increment,
                **{key: result[key] + increment / row['tokens'] for key in ('per_id_1_5_nj', 'per_id_2_nj')})


def costs(verified, resources):
    hardware = {row['bank']: row for row in resources}
    for name in ('prefix', 'taps'):
        hardware[name] = dict(keys=2, pickups=1, plates=6 if name == 'prefix' else 5, references=1,
                              straps=7, contacts=bin(CORRECTION).count('1'), opposed=int(name == 'prefix'))
    serial = dict(method='serial', tokens=verified[0]['tokens'], singles=verified[0]['tokens'],
                  attempts=0, wrong=0, windows=verified[0]['tokens'], discarded=0)
    direct = [bill(serial, 'serial')]
    devices = []
    for row in verified:
        name = row['method']
        if name in hardware:
            parts = hardware[name]
            devices.append(estimate(row, parts, 'wired', False))
            for path, qualify in product(('aperture', 'awake'), (False, True)):
                devices.append(estimate(row, parts, path, qualify))
        else:
            direct.append(bill(row, name, dict(rows=hardware['hybrid']['keys'])))
    return direct, devices


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, group in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[group].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed junction dependency: {name}')
    return [inventory, Path(__file__), ROOT / 'analysis/cassette_opposed.py',
            ROOT / 'simulations/cassette_magnitude.py', ROOT / 'tests/test_cassette_magnitude.py',
            ROOT / 'docs/CASSETTE_MAGNITUDE_PROTOCOL.md', ROOT / 'docs/CASSETTE_SQUARE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_TWO_TAP_PROTOCOL.md', ROOT / 'docs/CASSETTE_OPPOSED_PROTOCOL.md']


def study(folder, alphabet, rom):
    corrections, minimum = original(rom)
    tests = list(falsifier(corrections))
    files = dict(probes=tests, corners=list(adverse()), resources=[], stresses=[], guarantees=[], witnesses=[])
    dense, indexed = direct(rom)
    base = np.tile(rom['direct2'], SIZE)
    subset = base.copy()
    subset[PROBES[:2]] = CORRECTION
    expected = dict(base=base, sparse=dense, dense=dense, indexed=dense, prefix=subset, taps=subset)
    readers = dict(base=lambda triples: propose(rom, 'direct2', triples),
                   sparse=lambda triples: propose(rom, 'sparse', triples),
                   dense=lambda triples: dense[address(triples)], indexed=lambda triples: indexed.query(triples)[0],
                   prefix=probe_reader(rom['direct2'], False), taps=probe_reader(rom['direct2'], True))
    for keys in np.array_split(np.arange(COUNT), 32):
        inputs = np.column_stack(np.unravel_index(keys, (SIZE,) * 3))
        for name in ('prefix', 'taps'):
            np.testing.assert_array_equal(readers[name](inputs), subset[keys])
    entries = rom['sparse']
    edges, scores = edge_table(entries)
    files['matching'] = list(edge_summary(entries, edges, scores))
    for name, plan in layouts(entries, edges, scores).items():
        path = folder / (name + '_layout.csv')
        write_table(path, list(drawing(plan)))
        layout = restore(rows(path))
        device = Detector(layout)
        readers[name] = partial(device.read, base=rom['direct2'])
        expected[name] = dense
        files['resources'].append(dict(bank=name, **resources(layout, entries)))
        files['stresses'].extend(dict(bank=name, **case) for case in examine(layout, base, dense))
        for case, settings in CASES.items():
            result = device.screen(layout, settings)
            files['guarantees'].append(dict(bank=name, case=case, **result))
            if case in ('guarded', 'loss5'):
                files['witnesses'].extend(dict(bank=name, **item) for item in adverse_cases(layout, device, base, dense, settings))
    files['replay'], prompts = replay(alphabet, rom, readers, expected)
    files['verification'] = list(verify(rom, readers, prompts, indexed))
    for name in ('base', 'dense', 'indexed', 'sparse'):
        prior, = rows(PRIOR / 'verification.csv', method=name)
        actual, = (item for item in files['verification'] if item['method'] == name)
        if any(int(prior[key]) != value for key, value in actual.items() if key != 'method'):
            raise ValueError('changed R123 replay')
    files['direct'], files['costs'] = costs(files['verification'], files['resources'])
    return files, minimum


def main():
    import networkx as nx
    import scipy
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    dependencies = sources()
    alphabet, rom, _ = frozen()
    folder.mkdir(parents=True, exist_ok=False)
    files, minimum = study(folder, alphabet, rom)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    inventory = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in dependencies},
                     outputs={path.name: file_hash(path) for path in sorted(folder.glob('*.csv'))},
                     counts={name: len(items) for name, items in files.items()},
                     numpy=np.__version__, scipy=scipy.__version__, torch=torch.__version__, networkx=nx.__version__,
                     incompatible_prefixes=minimum, addresses=COUNT)
    (folder / 'inventory.json').write_text(json.dumps(inventory, indent=2, allow_nan=False) + '\n')
    print('verified R123, hashes', len(dependencies), len(inventory['outputs']), 'prefix counterexamples', minimum)
    for row in files['matching']:
        print(row['case'], 'eligible / selected / forbidden under signed read', row['eligible'], row['paired'], row['eligible_crossed'])
    for row in files['resources']:
        print(row['bank'], 'pickups, comparisons, opposed, crossed', row['pickups'], row['comparisons'],
              row['opposed'], row['forbidden_signed'])
    for row in files['guarantees']:
        print(row['bank'], row['case'], 'guaranteed keys, margin', row['guaranteed_keys'], row['minimum'])
    for row in files['costs']:
        if not row['qualify']:
            print(row['method'], row['path'], 'nJ per verified token', round(row['per_id_1_5_nj'], 4), round(row['per_id_2_nj'], 4))


if __name__ == '__main__':
    main()