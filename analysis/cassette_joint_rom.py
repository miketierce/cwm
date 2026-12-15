"""R121-R123. One signed junction observation and physically grouped exception banks."""

import argparse
import json
from collections import defaultdict
from itertools import combinations, product
from pathlib import Path

import numpy as np

from analysis.cassette_draft_decode import propose
from analysis.cassette_exception import COUNT, ROOT, SIZE, frozen
from analysis.cassette_fixed_rom import OUTPUT as PRIOR, read_layout, rows, sources as prior_sources
from analysis.cassette_history_study import write_table
from analysis.cassette_joint_service import JointReader, cost_tables
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_rom_service import address, direct, replay, verify
from simulations.cassette_fixed_rom import drawings, recognition
from simulations.cassette_joint_rom import THRESHOLD, extreme, firing, response, separation, tracked


OUTPUT = PRIOR.parent / 'joint_rom_20261214'
FOLLOWUP = .77
MODES = ('single', 'all', 'adjacent', 'spaced')


def group_rows(sides, straps, mode):
    """Group the fabrication drawing, not a stream of queries. Last two ports stay fixed."""
    if mode not in MODES:
        raise ValueError(mode)
    groups = defaultdict(list)
    for (first, second, third), value in zip(sides, straps):
        groups[second, third, value].append(first)
    for (second, third, value), ports in sorted(groups.items()):
        firsts = sorted(ports)
        if mode == 'all':
            batches = [firsts]
        elif mode == 'single':
            batches = [[part] for part in firsts]
        else:
            if mode == 'spaced':
                middle = (len(firsts) + 1) // 2
                firsts = [part for pair in zip(firsts, firsts[middle:]) for part in pair] + firsts[len(firsts) // 2:middle]
            batches = [firsts[index:index + 2] for index in range(0, len(firsts), 2)]
        for batch in batches:
            yield (*batch, second, third), value


def incompatible(left, right, valid):
    """Find two required rejections with the same combined score as the two hits."""
    for position in range(3):
        cross, other = list(left), list(right)
        cross[position], other[position] = other[position], cross[position]
        if tuple(cross) not in valid and tuple(other) not in valid:
            return tuple(cross), tuple(other)
    return None


def pooling_limit(entries):
    for value in np.unique(entries[:, 1]):
        indices = entries[entries[:, 1] == value, 0]
        keys = sorted(zip(*np.unravel_index(indices, (SIZE,) * 3)))
        valid = set(keys)
        rivals = {key: set() for key in keys}
        witness = None
        for left, right in combinations(keys, 2):
            cross = incompatible(left, right, valid)
            if cross:
                rivals[left].add(right)
                rivals[right].add(left)
                if witness is None:
                    witness = [left, right, *cross]
        clique = []
        for key in sorted(keys, key=lambda item: -len(rivals[item])):
            if all(item in rivals[key] for item in clique):
                clique.append(key)
        yield dict(value=value, keys=len(keys), pairs=len(keys) * (len(keys) - 1) // 2,
                   incompatible=sum(map(len, rivals.values())) // 2, minimum_rows=len(clique),
                   clique=' '.join(map(str, address(np.asarray(clique)))),
                   hit_and_cross=' '.join(map(str, address(np.asarray(witness)))) if witness else '')


def stored_layout():
    sides, straps = read_layout(rows(PRIOR / 'full_layout.csv'))
    alphabet = drawings()
    labels = np.abs(sides[..., None] - alphabet).argmin(axis=-1)
    np.testing.assert_array_equal(sides, alphabet[labels])
    return sides, straps, np.column_stack((address(labels), straps))


def bank(groups, **conditions):
    """Solve the manufacturing list by width. Only its physical sizes determine the score."""
    widths = np.array([len(ports) for ports, _ in groups])
    fields = np.empty((len(groups), 3, SIZE), complex)
    memory = np.empty(len(groups))
    for width in np.unique(widths):
        selected = np.flatnonzero(widths == width)
        dimensions = np.array([groups[index][0] for index in selected])
        fields[selected], memory[selected] = response(dimensions, **conditions)
    return fields, memory, widths


def ownership(groups):
    """Expected key sets for scoring only; these labels are never used by the physical read."""
    labels = {int(side): symbol for symbol, side in enumerate(drawings())}
    allowed = np.zeros((len(groups), 3, SIZE), bool)
    for index, (ports, _) in enumerate(groups):
        allowed[index, 0, [labels[part] for part in ports[:-2]]] = True
        allowed[index, 1, labels[ports[-2]]] = True
        allowed[index, 2, labels[ports[-1]]] = True
    return allowed


def cold_map(field, thresholds, straps, base):
    counts = np.zeros(COUNT, dtype=np.int16)
    values = np.zeros(COUNT, dtype=np.uint8)
    for row, threshold, output in zip(field.real, thresholds, straps):
        hits = firing(row, threshold)
        counts[hits] += 1
        values[hits] = output
    return recognition(counts, values, base), counts


def limits(solution, allowed, threshold, scaled, phase_us):
    field, memory, widths = solution
    targets, others, desired, rivals = separation(field, memory, allowed, phase_us)
    scale = widths / 3 if scaled else np.ones(len(field))
    margin = np.minimum(targets * scale - threshold, threshold - others * scale)
    return dict(minimum=margin.min(), weakest=margin.argmin(), passed=(margin > 0).sum(),
                miss_risk=(targets * scale <= threshold).sum(), false_risk=(others * scale >= threshold).sum(),
                min_match=(targets * scale).min(), max_rival=(others * scale).max(),
                global_gap=(targets * scale).min() - (others * scale).max(),
                row_overlap=(targets <= others).sum()), margin, desired, rivals


def exhaustive(solution, thresholds, straps, base, expected):
    actual, counts = cold_map(solution[0], thresholds, straps, base)
    wanted = expected != base
    fired = counts == 1
    wrong = actual != expected
    return dict(misses=(wanted & ~fired).sum(), false=(~wanted & fired).sum(), conflicts=(counts > 1).sum(),
                bad_value=(wanted & fired & wrong).sum(), wrong=wrong.sum(), total_fires=counts.sum()), actual


def witness(solution, thresholds, straps, base, expected, keys, phase_us, maximize):
    """Challenge every row separately; replay a selected legal setting through all pickups."""
    field = solution[0]
    candidates = []
    for index, (row, query) in enumerate(zip(field, keys)):
        gains, angles, offset = extreme(row, query, phase_us, maximize)
        value = (row[np.arange(3), query] * gains * np.exp(1j * angles)).real.sum() + offset
        margin = (thresholds[index] - value) if maximize else (value - thresholds[index])
        candidates.append((margin, index, gains, angles, offset))
    margin, index, gains, angles, offset = min(candidates, key=lambda item: item[0])
    query = keys[index]
    address_id = int(address(query))
    values = (field[:, np.arange(3), query] * (gains * np.exp(1j * angles))).real.sum(axis=1)
    values[index] += offset
    matches = values > thresholds
    actual = straps[matches][0] if matches.sum() == 1 else base[address_id]
    return dict(goal='false' if maximize else 'miss', phase_us=phase_us, row=index, query=address_id,
                **{f'id_{port}': query[port] for port in range(3)},
                **{f'gain_{port}': gains[port] for port in range(3)},
                **{f'phase_rad_{port}': angles[port] for port in range(3)},
                offset=offset, reading=values[index], threshold=thresholds[index], margin=margin,
                passing=matches.sum(), base=base[address_id], expected=expected[address_id], actual=actual,
                wrong=actual != expected[address_id])


def split_failed(groups, reliable):
    if len(groups) != len(reliable):
        raise ValueError('missing row checks')
    for (ports, value), keep in zip(groups, reliable):
        if keep:
            yield ports, value
        else:
            for part in ports[:-2]:
                yield (part, *ports[-2:]), value


def reference_check(groups, solution, loss, bias):
    widths = solution[2]
    thresholds = FOLLOWUP * (3 / widths)
    on, off, desired, rivals = tracked(solution, ownership(groups), thresholds, loss, bias)
    good = np.minimum(on, off) > 0
    positive, negative = on.argmin(), off.argmin()
    return dict(loss=loss, bias=bias, rows=len(groups), passed=good.sum(), keys=(widths[good] - 2).sum(),
                on=on[positive], on_row=positive, on_query=address(desired[positive]),
                off=off[negative], off_row=negative, off_query=address(rivals[negative])), good


def referenced_witness(solution, straps, base, expected, report, maximize):
    """Real drive and shared monitor. Only the challenged row gets adverse local errors."""
    field, _, widths = solution
    thresholds = FOLLOWUP * (3 / widths)
    goal = 'off' if maximize else 'on'
    index = report[goal + '_row']
    key = report[goal + '_query']
    inputs = np.array(np.unravel_index(key, (SIZE,) * 3))
    sense = 1 if maximize else -1
    _, angles, offset = extreme(field[index], inputs, .25, maximize)
    readings = (field[:, np.arange(3), inputs] * np.exp(1j * angles)).real
    transfer = 1 + sense * report['loss'] * np.sign(readings[index])
    readings[index] *= transfer
    monitor = 1 - sense * report['bias']
    gains = 1 + sense * .1 * np.sign(readings[index] - thresholds[index] * monitor / 3)
    values = readings @ gains
    values[index] += offset
    thresholds *= monitor * gains.mean()
    hits = values > thresholds
    actual = straps[hits][0] if hits.sum() == 1 else base[key]
    margin = sense * (thresholds[index] - values[index])
    np.testing.assert_allclose(margin, report[goal] + solution[1][index] * (1 + report['loss']), atol=1e-10, rtol=0)
    return dict(goal=goal, row=index, query=key, loss=report['loss'], bias=report['bias'], monitor=monitor * gains.mean(),
                **{f'gain_{port}': gains[port] for port in range(3)},
                **{f'transfer_{port}': transfer[port] for port in range(3)},
                **{f'phase_rad_{port}': angles[port] for port in range(3)},
                offset=offset, reading=values[index], threshold=thresholds[index], margin=margin,
                passing=hits.sum(), base=base[key], expected=expected[key], actual=actual, wrong=actual != expected[key])


def drawing(groups):
    for index, (ports, value) in enumerate(groups):
        yield dict(row=index, alternatives_um=' '.join(map(str, ports[:-2])), second_um=ports[-2],
                   third_um=ports[-1], output_bits=f'{value:07b}', reference=FOLLOWUP * (3 / len(ports)))


def read_drawing(records):
    groups = []
    for row in records:
        ports = (*map(int, row['alternatives_um'].split()), int(row['second_um']), int(row['third_um']))
        if len(ports) not in (3, 4) or float(row['reference']) != FOLLOWUP * (3 / len(ports)):
            raise ValueError('changed width reference')
        groups.append((ports, int(row['output_bits'], 2)))
    return groups


STRESSES = dict(weak_link=dict(spring=.01), linewidth=dict(spring=1.), strong_link=dict(spring=3.),
                q150=dict(quality=150.), q600=dict(quality=600.), smaller=dict(offset=-1.), larger=dict(offset=1.),
                thinner=dict(thickness_um=99.9), thicker=dict(thickness_um=100.1),
                rotary=dict(rotary=True), loaded=dict(added_mass=.005))


def planned_layouts(sides, straps):
    layouts = {mode: list(group_rows(sides, straps, mode)) for mode in MODES}
    individual = layouts['single']
    _, margin, _, _ = limits(bank(individual), ownership(individual), FOLLOWUP, False, .25)
    layouts['omit'] = [group for group, slack in zip(individual, margin) if slack > 0]
    pairs = layouts['spaced']
    _, reliable = reference_check(pairs, bank(pairs), .02, .01)
    layouts['split'] = list(split_failed(pairs, reliable))
    return layouts


def labels_for(groups, base):
    expected = base.copy()
    alphabet = {int(side): symbol for symbol, side in enumerate(drawings())}
    for ports, strap in groups:
        for first in ports[:-2]:
            key = (alphabet[first] * SIZE + alphabet[ports[-2]]) * SIZE + alphabet[ports[-1]]
            if expected[key] != base[key] or strap == base[key]:
                raise ValueError('duplicate or non-exception key')
            expected[key] = strap
    return expected


def physical_screen(groups, name, base, files):
    allowed = ownership(groups)
    expected = labels_for(groups, base)
    straps = np.array([value for _, value in groups])
    solution = bank(groups)
    widths = solution[2]
    sizes = np.concatenate([ports for ports, _ in groups])
    files['resources'].append(dict(bank=name, keys=len(sizes) - 2 * len(groups), pickups=len(groups),
                                   plates=len(sizes), face_mm2=np.sum((sizes / 1000.) ** 2), max_width=widths.max(),
                                   references=len(np.unique(widths)), straps=7 * len(groups),
                                   contacts=sum(bin(int(output)).count('1') for output in straps)))
    tests = [('fixed', THRESHOLD, False), ('followup', FOLLOWUP, True)]
    if widths.max() > 3:
        tests.append(('by_size', THRESHOLD, True))
    for test, threshold, scaled in tests:
        thresholds = threshold * (3 / widths if scaled else np.ones(len(groups)))
        cold, _ = exhaustive(solution, thresholds, straps, base, expected)
        files['addresses'].append(dict(bank=name, test=test, **cold))
        for phase in (None, 0., .25):
            stats, margins, on, off = limits(solution, allowed, threshold, scaled, phase)
            files['margins'].append(dict(bank=name, test=test, phase_us=phase, **stats,
                                         keys=(widths[margins > 0] - 2).sum()))
            if phase is not None and name in ('single', 'all', 'split'):
                for maximize, keys in ((False, on), (True, off)):
                    case = witness(solution, thresholds, straps, base, expected, keys, phase, maximize)
                    files['adverse'].append(dict(bank=name, test=test, **case))
    if name == 'omit':
        return solution
    for bias, loss in product((0., .01), (0., .01, .02, .05, .1)):
        result, _ = reference_check(groups, solution, loss, bias)
        files['reference'].append(dict(bank=name, condition='nominal', **result))
        if bias == .01 and loss in (.02, .05):
            for maximize in (False, True):
                case = referenced_witness(solution, straps, base, expected, result, maximize)
                files['reference_adverse'].append(dict(bank=name, **case))
    for label, conditions in STRESSES.items():
        stress = bank(groups, **conditions)
        check, _ = reference_check(groups, stress, .02, .01)
        files['reference'].append(dict(bank=name, condition=label, **check))
        if name in ('single', 'split'):
            scale = 3 / widths if name == 'split' else np.ones(len(groups))
            threshold = FOLLOWUP if name == 'split' else THRESHOLD
            cold, _ = exhaustive(stress, threshold * scale, straps, base, expected)
            files['addresses'].append(dict(bank=name, test=label, **cold))
            if name == 'single':
                stats, margins, _, _ = limits(stress, allowed, threshold, False, .25)
                files['margins'].append(dict(bank=name, test=label, phase_us=.25, **stats,
                                             keys=(widths[margins > 0] - 2).sum()))
    return solution


def interventions(sides, straps, programs, base, files):
    pair = read_layout(rows(PRIOR / 'pair_layout.csv'))
    pairs = list(group_rows(*pair, 'single'))
    for name, source in (('pair', pairs), ('single', list(group_rows(sides, straps, 'single')))):
        threshold = np.full(len(source), THRESHOLD)
        outputs = np.array([value for _, value in source])
        expected = labels_for(source, base)
        ordinary = bank(source)
        shuffled = [((source[index - 1][0][0], *ports[1:]), value) for index, (ports, value) in enumerate(source)]
        for test, model in (('junction', ordinary), ('electrical_sum', bank(source, spring=0.)),
                            ('disconnected', (np.zeros_like(ordinary[0]),)), ('permuted', bank(shuffled))):
            result, _ = exhaustive(model, threshold, outputs, base, expected)
            files['controls'].append(dict(bank=name, test=test, **result))
    for index, (parts, value) in enumerate(pairs):
        single = [(parts, value)]
        solution = bank(single)
        actual, counts = cold_map(solution[0], [THRESHOLD], [value], base)
        key, = np.flatnonzero(counts)
        if key not in {item['key'] for item in programs} or actual[key] != value:
            raise ValueError('single-key swap failed')
        for phase in (None, 0., .25):
            stats, _, desired, rivals = limits(solution, ownership(single), THRESHOLD, False, phase)
            files['pair'].append(dict(row=index, key=key, phase_us=phase, first_um=parts[0], second_um=parts[1],
                                      third_um=parts[2], value=value, on=stats['min_match'], off=stats['max_rival'],
                                      wanted=address(desired[0]), impostor=address(rivals[0])))


def sources():
    prior_sources()
    inventory = PRIOR / 'inventory.json'
    previous = json.loads(inventory.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed fixed ROM dependency: {name}')
    return [inventory, Path(__file__), ROOT / 'analysis/cassette_joint_service.py',
            ROOT / 'simulations/cassette_joint_rom.py', ROOT / 'simulations/cassette_adder.py',
            ROOT / 'tests/test_cassette_joint_rom.py', ROOT / 'docs/CASSETTE_JOINT_ROM_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_JOINT_POOL_PROTOCOL.md', ROOT / 'docs/CASSETTE_JOINT_REFERENCE_PROTOCOL.md']


def study(folder):
    alphabet, rom, programs = frozen()
    dense, indexed = direct(rom)
    base = np.tile(rom['direct2'], SIZE)
    sides, straps, entries = stored_layout()
    np.testing.assert_array_equal(entries[entries[:, 0].argsort()], rom['sparse'])
    layouts = planned_layouts(sides, straps)
    plan = folder / 'split_layout.csv'
    write_table(plan, list(drawing(layouts['split'])))
    layouts['split'] = read_drawing(rows(plan))
    files = defaultdict(list)
    files['pooling'] = list(pooling_limit(entries))
    interventions(sides, straps, programs, base, files)
    readers = dict(base=lambda triples: propose(rom, 'direct2', triples),
                   sparse=lambda triples: propose(rom, 'sparse', triples),
                   dense=lambda triples: dense[address(triples)], indexed=lambda triples: indexed.query(triples)[0])
    expected = dict(base=base, sparse=dense, dense=dense, indexed=dense)
    for name, groups in layouts.items():
        solution = physical_screen(groups, name, base, files)
        targets = labels_for(groups, base)
        if name != 'omit':
            np.testing.assert_array_equal(targets, dense)
        thresholds = FOLLOWUP * (3 / solution[2])
        outputs = np.array([value for _, value in groups])
        readers[name] = JointReader(solution, thresholds, outputs, rom['direct2']).query
        actual, counts = cold_map(solution[0], thresholds, outputs, base)
        np.testing.assert_array_equal(actual, targets)
        np.testing.assert_array_equal(counts, targets != base)
        expected[name] = targets
    files['replay'], prompts = replay(alphabet, rom, readers, expected)
    files['verification'] = list(verify(rom, readers, prompts, indexed))
    for name in ('base', 'sparse', 'dense', 'indexed'):
        previous, = rows(PRIOR / 'verification.csv', method=name)
        current, = (item for item in files['verification'] if item['method'] == name)
        if any(int(previous[key]) != value for key, value in current.items() if key != 'method'):
            raise ValueError(f'changed direct service: {name}')
    files['direct'], files['costs'], files['headroom'] = cost_tables(files['verification'], files['resources'])
    return files


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    folder.mkdir(parents=True, exist_ok=False)
    files = study(folder)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    inventory = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                     outputs={path.name: file_hash(path) for path in sorted(folder.glob('*.csv'))},
                     numpy=np.__version__, torch=torch.__version__, addresses=COUNT,
                     counts={name: len(records) for name, records in files.items()})
    (folder / 'inventory.json').write_text(json.dumps(inventory, indent=2, allow_nan=False) + '\n')
    print('verified previous inputs; new hashes', len(inputs), len(inventory['outputs']))
    print('row lower bound', sum(row['minimum_rows'] for row in files['pooling']))
    for row in files['reference']:
        if row['condition'] == 'nominal' and row['bias'] == .01 and row['loss'] == .02:
            print('guaranteed rows and keys', row['bank'], row['passed'], '/', row['rows'], row['keys'])
    for row in files['replay']:
        print(row['method'], 'matches', row['accepted'], 'vs full', row['different'])
    for row in files['costs']:
        if row['method'] in ('single', 'split') and not row['qualify']:
            print(row['method'], row['path'], 'monitor', row['monitored'], 'input nJ / verified ID',
                  round(row['per_id_1_5_nj'], 3), round(row['per_id_2_nj'], 3))


if __name__ == '__main__':
    main()