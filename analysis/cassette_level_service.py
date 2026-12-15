"""R190, R192. Causal binary and ternary metering on the frozen shared-force tiles."""

from itertools import product

import numpy as np

from analysis.cassette_chord import GRID, STRESSES, voltage
from analysis.cassette_exception import SIZE
from analysis.cassette_level import ANCHOR, ENDING, example
from analysis.cassette_level_bank import DESIGNS, source_groups
from analysis.cassette_spatial import guards
from analysis.cassette_spatial_replay import Queries, adaptive, stimulus
from simulations.cassette_chord import SCALE, electrical_modes
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, TONES
from simulations.cassette_level import quantized
from simulations.cassette_spatial import circuit, hub, singletons, spatial_trace


MODES = ('threshold', 'adc8')


def code_gates(row):
    labels = ('neither', 'small', 'large') if row['sign'] > 0 else ('large', 'neither', 'small')
    intervals = [[row[name + '_low'], row[name + '_high']] for name in labels]
    codes = quantized(intervals, 8)
    if (codes[:-1, 1] >= codes[1:, 0]).any():
        return None
    return (codes[:-1, 1] + codes[1:, 0]) // 2


def restore(part, leaves, electrical):
    scale = 1. if electrical else SIZE / (leaves * len(part['ids']))
    return dict(ids=' '.join(map(str, part['ids'])), output=part['output'], other_ids='', other_output=0,
                scale=scale, sign=0, gate=part['gate'], second=None, margin=part['margin'])


def install(group, channels, design, mode):
    if mode not in MODES:
        raise ValueError('unknown level reader')
    leaves = sum(len(part['ids']) for part in group)
    active = []
    for item in channels:
        if mode == 'adc8' and item['sign']:
            gates = code_gates(item)
            if gates is None:
                active.extend(restore(group[item[key]], leaves, design == 'electrical') for key in ('first', 'partner'))
                continue
            item = dict(item, gate=gates[0], second=gates[1])
        active.append(item)
    return active


def weights(tile, readers):
    matrix = np.zeros((len(tile[0]), len(readers)))
    for index, row in enumerate(readers):
        for field, factor in (('ids', 1), ('other_ids', 3 * row['sign'])):
            if factor:
                ids = np.fromstring(row[field], sep=' ', dtype=int)
                sites = np.searchsorted(tile[0], ids)
                np.testing.assert_array_equal(tile[0][sites], ids)
                matrix[sites, index] = tile[1] * row['scale'] * factor
    return matrix


def decode(scores, readers, mode):
    sign = np.array([row['sign'] for row in readers])
    first = np.array([row['gate'] for row in readers])
    second = np.array([row['second'] if row['sign'] else np.inf for row in readers])
    if mode == 'adc8':
        scores = np.where(sign != 0, quantized(scores, 8), scores)
    small = np.array([row['output'] for row in readers], np.uint32)
    large = np.array([row['other_output'] for row in readers], np.uint32)
    low = np.where(sign < 0, large, 0)
    middle = np.where(sign < 0, 0, small)
    high = np.where(sign < 0, small, large)
    return np.where(scores > second, high, np.where(scores > first, middle, low))


def audit_wires(readers, table):
    restored = np.zeros(SIZE, np.uint32)
    used = set()
    for row in readers:
        if row['sign'] and row['other_output'] | row['output'] != row['other_output']:
            raise ValueError('non-nested ternary channel')
        for field, answer in (('ids', 'output'), ('other_ids', 'other_output')):
            if row[field]:
                members = np.fromstring(row[field], sep=' ', dtype=int)
                if used.intersection(members):
                    raise ValueError('repeated site')
                used.update(members)
                restored[members] = row[answer]
    np.testing.assert_array_equal(restored, table)


def score_rows(queries, actual, design, mode, stressed):
    np.testing.assert_array_equal(actual, queries.truth)
    for stage in ('balanced', 'reachable', 'pivot'):
        active = queries.stage == stage
        yield dict(design=design, mode=mode, stressed=stressed, stage=stage, words=active.sum(),
                   errors=(actual[active] != queries.truth[active]).sum())


def replay(queries, tables, channels):
    groups = {source: source_groups(tables, source) for source in ('split', 'circuit')}
    by_tile = {}
    for row in channels:
        by_tile.setdefault((row['design'], row['last']), []).append(row)
    trials, installations, stress = [], [], []
    for stressed in (False, True):
        waves = stimulus(queries, stressed)
        direct = adaptive(waves, queries.last, tables, stressed)
        trials.extend(score_rows(queries, direct, 'adaptive', 'sampled', stressed))
        electric = circuit()
        shared = spatial_trace(electric, GRID, np.arange(len(waves)), waves, tables[queries.last] != 0)
        for design in DESIGNS:
            electrical = design == 'electrical'
            results = {mode: np.zeros(len(waves), np.uint32) for mode in MODES}
            for last, table in enumerate(tables):
                active = np.flatnonzero(queries.last == last)
                group = groups['circuit' if electrical else 'split'][last]
                patches = [part['ids'] for part in group]
                tile = electric if electrical else hub(patches)
                sites = shared[active] if electrical else spatial_trace(tile, GRID, active, waves[active])
                for mode in MODES:
                    readers = install(group, by_tile[design, last], design, mode)
                    matrix = weights(tile, readers)
                    scores = sites @ matrix
                    low = decode(scores - ALLOWANCE, readers, mode)
                    high = decode(scores + ALLOWANCE, readers, mode)
                    np.testing.assert_array_equal(low, high)
                    results[mode][active] = np.bitwise_or.reduce(low, axis=1)
                    if not stressed:
                        audit_wires(readers, table)
                        pairs = [row for row in readers if row['sign']]
                        installations.append(dict(design=design, mode=mode, last=last, original=len(group),
                                                  readers=len(readers), ternary=len(pairs),
                                                  negative=sum(row['sign'] < 0 for row in pairs),
                                                  close=sum(row['margin'] <= .005 for row in pairs)))
                        stress.extend(singleton_trials(table, last, readers, mode, design, matrix, patches))
            for mode, words in results.items():
                trials.extend(score_rows(queries, words, design, mode, stressed))
    return installations, trials, stress


def singleton_trials(table, last, readers, mode, design, matrix, patches):
    electrical = design == 'electrical'
    if electrical:
        cases = dict(nominal=1., slower=.999, faster=1.001)
    else:
        cases = dict(nominal={}, **STRESSES)
    for name, conditions in cases.items():
        if electrical:
            rates, _, free = electrical_modes(TONES * conditions)
            tile = np.arange(SIZE), 1, rates, np.repeat(np.eye(SIZE), 2, axis=1), -free
        else:
            tile = hub(patches, **conditions)
        scores = singletons(tile) @ matrix
        wrong, plain = np.zeros(SIZE, bool), np.zeros(SIZE, bool)
        witness = dict(tone=None, amplitude=None, error=None, expected=None, obtained=None)
        for amplitude in (.441, .561):
            for error in (0., -ALLOWANCE, ALLOWANCE):
                local = decode(scores * amplitude ** 2 + error, readers, mode)
                answers = np.bitwise_or.reduce(local, axis=1)
                failed = (answers != table) & (np.arange(SIZE) != last)
                if failed.any() and not wrong.any():
                    tone = np.flatnonzero(failed)[0]
                    witness = dict(tone=tone, amplitude=amplitude, error=error, expected=table[tone], obtained=answers[tone])
                wrong |= failed
                if not error:
                    plain |= failed
        if name == 'nominal' and wrong.any():
            raise ValueError('nominal singleton error')
        yield dict(design=design, mode=mode, last=last, condition=name, cases=SIZE - 1,
                   wrong=wrong.sum(), plain=plain.sum(), **witness)


def example_readers(table, row):
    readers = [dict(ids=str(ANCHOR), other_ids='19', output=int(table[ANCHOR]), other_output=int(table[19]),
                    sign=int(row['weight'] / 3), scale=1., gate=row['left'], second=row['right'])]
    for site in guards(table, 'question', ENDING):
        if site['pickup'] in (0, 4):
            tone = int(site['ids'])
            readers.append(dict(ids=site['ids'], other_ids='', output=int(table[tone]), other_output=0,
                                sign=0, scale=1., gate=site['gate'], second=None))
    audit_wires(readers, table)
    return readers


def tile_trials(queries, table, levels):
    use = queries.last == ENDING
    restricted = Queries(*(values[use] for values in queries))
    patches, _ = example()
    for row in levels:
        if row['condition'] != 'nominal' or row['pattern'] != 0:
            continue
        readers = example_readers(table, row)
        for name, conditions in dict(nominal={}, **STRESSES).items():
            tile = hub(patches, **conditions)
            matrix = weights(tile, readers)
            counts = []
            if name == 'nominal':
                for stressed in (False, True):
                    waves = stimulus(restricted, stressed)
                    scores = spatial_trace(tile, GRID, np.arange(len(waves)), waves) @ matrix
                    for error in (-ALLOWANCE, ALLOWANCE):
                        answers = np.bitwise_or.reduce(decode(scores + error, readers, 'threshold'), axis=1)
                        np.testing.assert_array_equal(answers, restricted.truth)
                    counts.append(len(waves))
            raw = singletons(tile) @ matrix
            failed = np.zeros(SIZE, bool)
            both = []
            for gains in product((LOW, HIGH), repeat=2):
                wave = voltage([ANCHOR, 19], gains)
                both.append(spatial_trace(tile, GRID, np.array([0]), wave[None])[0] @ matrix)
            both_failed = np.zeros(len(both), bool)
            for error in (0., -ALLOWANCE, ALLOWANCE):
                for gain in (LOW, HIGH):
                    readings = decode(raw * (SCALE * gain) ** 2 + error, readers, 'threshold')
                    failed |= (np.bitwise_or.reduce(readings, axis=1) != table) & (np.arange(SIZE) != ENDING)
                joined = decode(np.array(both) + error, readers, 'threshold')
                both_failed |= np.bitwise_or.reduce(joined, axis=1) != (table[ANCHOR] | table[19])
            yield dict(weight=row['weight'], condition=name, replayed=sum(counts), singletons=SIZE - 1,
                       wrong=failed.sum(), together=len(both), wrong_together=both_failed.sum())