"""R119-R120. Dimension-only key compiler, geometry interventions and process checks."""

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_draft_decode import propose
from analysis.cassette_exception import OUTPUT as PRIOR, ROOT, SIZE, frozen, verify_prior
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_rom_service import Cartridge, address, direct, economics, replay, verify
from simulations.cassette_fixed_rom import (
    ALLOWANCE, THRESHOLD, TONES, WINDOW, drawings, evaluate_bank, fundamental, levels,
)


SEED = 20270714
CHALLENGE = .4
OUTPUT = PRIOR.parent / 'fixed_rom_20261214'
IDS = np.arange(SIZE)
OTHER = ~np.eye(SIZE, dtype=bool)


def cutting_list(entries):
    """Keep the key only in the three dimensions; even the row order is arbitrary."""
    keys, straps = entries.T
    symbols = np.column_stack(np.unravel_index(keys, (SIZE,) * 3))
    sides = drawings()[symbols]
    for index in np.random.default_rng(SEED).permutation(len(entries)):
        first, second, third = sides[index]
        yield dict(first_um=first, second_um=second, third_um=third, output_bits=f'{straps[index]:07b}')


def read_layout(records):
    sides = np.array([[int(row[key]) for key in ('first_um', 'second_um', 'third_um')] for row in records]).reshape(-1, 3)
    straps = np.array([int(row['output_bits'], 2) for row in records], int)
    if (straps >= SIZE).any() or (sides <= 0).any():
        raise ValueError('invalid cartridge drawing')
    return sides, straps


def scenarios():
    yield 'nominal', {}
    yield 'q150', dict(quality=150.)
    yield 'q600', dict(quality=600.)
    yield 'rotary', dict(rotary=True)
    for offset, thickness in product((-1, 0, 1), (99.9, 100., 100.1)):
        if offset != 0 or thickness != 100.:
            yield f'side{offset:+d}_thick{thickness:.1f}', dict(offset=offset, thickness_um=thickness)


def transfer(sides, offset=0., **conditions):
    return levels(sides + offset, **conditions)


def limits(low, high):
    intended = np.diag(low)
    rival = np.where(OTHER, high, -np.inf).max(axis=1)
    return intended, rival, np.minimum(intended - THRESHOLD, THRESHOLD - rival)


def process_grid():
    cases, guarded = [], []
    for name, conditions in scenarios():
        amplitude, low, high = transfer(drawings(), **conditions)
        intended, rival, margin = limits(low, high)
        cases.append(dict(scenario=name, passed=(margin > 0).sum(), missed=(intended <= THRESHOLD).sum(),
                          false_possible=(rival >= THRESHOLD).sum(), cold_errors=((amplitude > THRESHOLD) != ~OTHER).sum(),
                          weakest=margin.argmin(), minimum=margin.min(), max_other=rival.max(), min_match=intended.min(),
                          common_threshold=bool(intended.min() > rival.max())))
        if name not in ('q150', 'q600'):
            guarded.append((intended, rival))
    weakest = np.min([item[0] for item in guarded], axis=0)
    strongest = np.max([item[1] for item in guarded], axis=0)
    keep = (weakest > THRESHOLD) & (strongest < THRESHOLD)
    sizes = drawings()
    frequencies = fundamental(sizes * 1e-6)
    parts = [dict(symbol=index, tone_hz=TONES[index], side_um=sizes[index], actual_hz=frequencies[index],
                  error_hz=frequencies[index] - TONES[index], min_match=weakest[index], max_other=strongest[index],
                  retained=bool(keep[index])) for index in IDS]
    return cases, parts, keep


def tolerance():
    for axis, step in (('side', .1), ('thickness', .01)):
        for index in range(51):
            displacement = index * step
            both = []
            for sign in (-1, 1):
                change = sign * displacement
                options = dict(offset=change) if axis == 'side' else dict(thickness_um=100. + change)
                both.append(transfer(drawings(), **options))
            low = np.minimum(both[0][1], both[1][1])
            high = np.maximum(both[0][2], both[1][2])
            intended, rival, margin = limits(low, high)
            yield dict(axis=axis, displacement_um=displacement, passed=(margin > 0).sum(), minimum=margin.min(),
                       weakest=margin.argmin(), min_match=intended.min(), max_other=rival.max())


def choose(rom, programs, keep):
    entries = rom['sparse']
    symbols = np.column_stack(np.unravel_index(entries[:, 0], (SIZE,) * 3))
    pair = np.array([[item['key'], item['correction']] for item in programs])
    return dict(lower=pair[:1], upper=pair[1:], pair=pair, full=entries, guarded=entries[keep[symbols].all(axis=1)])


def resources(name, sides, straps):
    distinct = [np.unique(group, return_counts=True) for group in sides.T]
    shared = np.concatenate([lengths for lengths, _ in distinct])
    fanout = np.concatenate([counts for _, counts in distinct])
    return dict(bank=name, rows=len(straps), dedicated=sides.size, shared=len(shared),
                first=len(distinct[0][0]), second=len(distinct[1][0]), third=len(distinct[2][0]),
                dedicated_mm2=((sides / 1000.) ** 2).sum(), shared_mm2=((shared / 1000.) ** 2).sum(),
                max_fanout=fanout.max(initial=0), input_taps=sides.size, correction_bits=7 * len(straps),
                connected_outputs=sum(bin(int(value)).count('1') for value in straps))


def matched(parts):
    reference = TONES[np.abs(drawings()[:, None] - parts).argmin(axis=0)]
    amplitude = abs(np.sinc(WINDOW * (reference[:, None] - TONES)))
    return amplitude, .9 * amplitude - ALLOWANCE, 1.1 * amplitude + ALLOWANCE


def score_bank(layout, intended, fallback, mode, conditions, threshold=THRESHOLD):
    sides, straps = layout
    if mode == 'permuted':
        sides = sides.copy()
        sides[:, 0] = np.roll(sides[:, 0], 1)
    expected = fallback.copy()
    expected[intended[:, 0]] = intended[:, 1]
    wanted = expected != fallback

    def transform(parts):
        if mode == 'flat':
            return (np.ones((len(parts), SIZE)),) * 3
        if mode == 'electronic':
            return matched(parts)
        return transfer(parts, **conditions)

    if len(straps):
        output, counts, guaranteed, fixed, possible = evaluate_bank(sides, straps, fallback, transform, threshold)
    else:
        counts = possible = np.zeros(len(fallback), int)
        output = guaranteed = fallback
        fixed = np.ones(len(fallback), bool)
    fired = counts == 1
    changed = output != fallback
    mismatch = output != expected
    uncertain = ~fixed | (guaranteed != expected)
    witness = int(mismatch.argmax()) if mismatch.any() else None
    record = dict(scenario=mode, threshold=threshold, keys=len(intended), hit=(wanted & fired).sum(), missed=(wanted & ~fired).sum(),
                  false=(~wanted & fired).sum(), bad_value=(wanted & fired & mismatch).sum(),
                  conflicts=(counts > 1).sum(), false_correction=(~wanted & changed).sum(), errors=mismatch.sum(),
                  uncertified=uncertain.sum(), possible_false=(~wanted & (possible > 0)).sum(),
                  witness=witness, expected=expected[witness] if witness is not None else None,
                  observed=output[witness] if witness is not None else None)
    return record, output


def mass_challenge(banks):
    indices = {name: np.column_stack(np.unravel_index(entries[:, 0], (SIZE,) * 3)) for name, entries in banks.items()}
    for mass in (0., .001, .0025, .005, .01):
        trials = []
        for rotary, quality, offset, delta in product((False, True), (150., 300., 600.), (-1, 0, 1), (-.1, 0., .1)):
            cold, low, high = transfer(drawings(), offset=offset, thickness_um=100. + delta,
                                       quality=quality, rotary=rotary, added_mass=mass)
            intended, rival, _ = limits(low, high)
            bad = ((cold > CHALLENGE) != ~OTHER).any(axis=1)
            trials.append((rotary, (not rotary and quality == 300 and offset == delta == 0), intended, rival, bad))
        for scope in ('nominal', 'basic', 'rotary', 'combined'):
            selected = [item for item in trials if scope == 'combined' or (scope == 'nominal' and item[1])
                        or (scope == 'basic' and not item[0]) or (scope == 'rotary' and item[0])]
            intended = np.min([item[2] for item in selected], axis=0)
            rival = np.max([item[3] for item in selected], axis=0)
            wrong = np.any([item[4] for item in selected], axis=0)
            for threshold in (THRESHOLD, CHALLENGE):
                reliable = (intended > threshold) & (rival < threshold)
                yield dict(scope=scope, added_mass=mass, cases=len(selected), threshold=threshold,
                           min_match=intended.min(), max_other=rival.max(), common_threshold=intended.min() > rival.max(),
                           symbols=reliable.sum(), cold_failed_at_040=wrong.sum(),
                           **{name: reliable[parts].all(axis=1).sum() for name, parts in indices.items()})


def study(rom, banks, layouts):
    dense, indexed = direct(rom)
    fallback = np.tile(rom['direct2'], SIZE)
    expected = dict(base=fallback, sparse=dense, dense=dense, indexed=dense)
    readers = dict(base=lambda triples: propose(rom, 'direct2', triples),
                   sparse=lambda triples: propose(rom, 'sparse', triples),
                   dense=lambda triples: dense[address(triples)], indexed=lambda triples: indexed.query(triples)[0])
    truth = []
    checks = list(scenarios()) + [(name, {}) for name in ('flat', 'permuted', 'electronic')]
    for name, layout in layouts.items():
        readers[name] = Cartridge(layout, rom['direct2']).query
        for mode, conditions in checks:
            result, output = score_bank(layout, banks[name], fallback, mode, conditions)
            truth.append(dict(bank=name, **result, different_from_full=(output != dense).sum()))
            if mode == 'nominal':
                expected[name] = output
            if mode == 'electronic' and (result['errors'] or result['uncertified']):
                raise ValueError('bad electronic reference')
    layout = layouts['full']
    for mass in (0., .005):
        result, output = score_bank(layout, banks['full'], fallback, f'mass_{mass:g}', dict(added_mass=mass), CHALLENGE)
        truth.append(dict(bank='full', **result, different_from_full=(output != dense).sum()))
        if mass:
            readers['loaded'] = Cartridge(layout, rom['direct2'], CHALLENGE, added_mass=mass).query
            expected['loaded'] = output
    for name in ('full', 'guarded', 'pair'):
        digital = fallback.copy()
        digital[banks[name][:, 0]] = banks[name][:, 1]
        np.testing.assert_array_equal(digital, expected[name])
    return truth, readers, expected, indexed


def sources():
    verify_prior()
    inventory = PRIOR / 'inventory.json'
    prior = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in prior[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R118 input or output: {name}')
    return [inventory, Path(__file__), ROOT / 'analysis/cassette_rom_service.py',
            ROOT / 'simulations/cassette_fixed_rom.py', ROOT / 'simulations/chladni_plates.py',
            ROOT / 'tests/test_cassette_fixed_rom.py', ROOT / 'docs/CASSETTE_FIXED_ROM_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_FIXED_ROM_CHALLENGE.md']


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    alphabet, rom, programs = frozen()
    grid, parts, keep = process_grid()
    banks = choose(rom, programs, keep)
    folder.mkdir(parents=True, exist_ok=False)
    layouts = {}
    for name, entries in banks.items():
        records = list(cutting_list(entries))
        if name in ('pair', 'full', 'guarded') and records:
            path = folder / f'{name}_layout.csv'
            write_table(path, records)
            records = rows(path)
        layouts[name] = read_layout(records)
    hardware = {name: resources(name, *layout) for name, layout in layouts.items()}
    truth, readers, expected, indexed = study(rom, banks, layouts)
    metrics, prompts = replay(alphabet, rom, readers, expected)
    verified = list(verify(rom, readers, prompts, indexed))
    for name in ('base', 'sparse'):
        archived, = rows(PRIOR / 'service/verified.csv', path=name)
        actual, = (item for item in verified if item['method'] == name)
        if any(int(archived[key]) != value for key, value in actual.items() if key != 'method'):
            raise ValueError(f'changed R118 service: {name}')
    bills, headroom = economics(verified, hardware)
    files = dict(parts=parts, grid=grid, tolerance=list(tolerance()), resources=list(hardware.values()),
                 addresses=truth, load=list(mass_challenge(banks)), replay=metrics, verification=verified,
                 costs=bills, headroom=headroom)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.glob('*.csv'))},
                    order_seed=SEED, torch=torch.__version__, numpy=np.__version__,
                    counts={name: len(records) for name, records in files.items()})
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R118, inputs and outputs', len(inputs), len(manifest['outputs']))
    for row in truth:
        if row['bank'] == 'full':
            print('cold errors / not guaranteed', row['scenario'], row['errors'], row['uncertified'])
    for row in verified:
        print(row['method'], 'rounds/windows/probes', row['rounds'], row['windows'], row['probes'])
    for row in bills:
        if not row['qualification']:
            print(row['method'], row['device'], 'nJ/ID scenarios', round(row['per_id_1_5_nj'], 3), round(row['per_id_2_nj'], 3))


if __name__ == '__main__':
    main()