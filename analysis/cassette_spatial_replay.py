"""R179, R181-R182. Drive each tile from one chronological voltage stream."""

from itertools import combinations
from typing import NamedTuple

import numpy as np

from analysis.cassette_chord import GRID, STRESSES, voltage
from analysis.cassette_native import SAMPLES
from analysis.cassette_spatial import (
    BITS, SIZE, WIDTH, capture, combine, gain_witness, logical, prefer_selected, reachable, selected_capture,
)
from simulations.cassette_chord import LIMIT, SCALE
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, REFERENCE_Q, TONES, WINDOW, drawings
from simulations.cassette_joint_rom import OMEGA, junction
from simulations.cassette_spatial import circuit, hub, singletons, spatial_trace


SEED = 20261217
READERS = ('digital', 'adaptive', 'quarter', 'split', 'strict', 'sites', 'circuit')
OFFSETS = np.array([0, 1, 7, 31])


class Queries(NamedTuple):
    last: np.ndarray
    ids: np.ndarray
    size: np.ndarray
    stage: np.ndarray
    truth: np.ndarray


def schedule(oracle):
    tests = []
    for last in range(len(oracle)):
        valid = np.delete(np.arange(SIZE), last)
        for size in range(1, LIMIT + 1):
            for anchor in range(WIDTH):
                tests.append(('balanced', last, valid[(anchor + OFFSETS[:size]) % WIDTH]))
    for last, table in enumerate(oracle):
        seen = set()
        for level in reachable(table, last):
            for word, ids in level.items():
                if word not in seen:
                    tests.append(('reachable', last, ids))
                    seen.add(word)
    for last, table in enumerate(oracle):
        for pair in logical(table, last)[2]:
            for field in ('clear_ids', 'veto_ids'):
                tests.append(('pivot', last, np.fromstring(pair[field], sep=' ', dtype=int)))
    stages, endings, sets = zip(*tests)
    size = np.array(list(map(len, sets)))
    symbols = np.full((len(sets), LIMIT), -1, int)
    truth = np.empty(len(sets), np.uint32)
    for index, (_, last, ids) in enumerate(tests):
        if last in ids or len(set(ids)) != len(ids) or not 1 <= len(ids) <= LIMIT:
            raise ValueError('invalid simultaneous alternatives')
        symbols[index, :len(ids)] = ids
        truth[index] = np.bitwise_or.reduce(oracle[last, list(ids)])
    return Queries(np.asarray(endings), symbols, size, np.asarray(stages), truth)


def stimulus(queries, stressed, offset=0.):
    rng = np.random.default_rng(SEED)
    waves = np.empty((len(queries.last), SAMPLES))
    for size in range(1, LIMIT + 1):
        active = queries.size == size
        ids = queries.ids[active, :size]
        gains = rng.uniform(LOW, HIGH, ids.shape) if stressed else 1.
        phases = rng.uniform(-np.pi, np.pi, ids.shape) if stressed else 0.
        waves[active] = voltage(ids, gains, phases, offset=offset)
    return waves


def digital(waves, last, tables, stressed):
    sampled = waves.copy()
    if stressed:
        sampled[:, 0] += ALLOWANCE * np.sqrt(SAMPLES / 2)
    present = capture(sampled)
    result = np.zeros(len(waves), np.uint32)
    for ending, table in enumerate(tables):
        active = last == ending
        result[active] = combine(present[active], table)
    return result


def adaptive(waves, last, tables, stressed):
    result = np.zeros(len(last), np.uint32)
    for ending, table in enumerate(tables):
        active = last == ending
        sampled = waves[active]
        if stressed:
            sampled[:, 0] += ALLOWANCE * np.sqrt(SAMPLES / 2)
        enabled = table != 0
        if prefer_selected(enabled.sum()):
            present = selected_capture(sampled, enabled)
        else:
            present = capture(sampled)
        result[active] = combine(present, table)
    return result


def spatial(waves, last, tables, design, records):
    by_last = {}
    for record in records:
        if record['design'] == design:
            by_last.setdefault(record['last'], []).append(record)
    if design == 'sites':
        tile = hub([(tone,) for tone in range(SIZE)])
        shared = spatial_trace(tile, GRID, np.arange(len(waves)), waves)
    elif design == 'circuit':
        tile = circuit()
        shared = spatial_trace(tile, GRID, np.arange(len(waves)), waves, tables[last] != 0)
    elif design not in ('quarter', 'split', 'strict'):
        raise ValueError('not a qualified spatial reader')
    words = np.zeros(len(last), np.uint32)
    margin = np.empty(len(last))
    for ending in range(len(tables)):
        slots = np.flatnonzero(last == ending)
        group = by_last[ending]
        patches = [np.fromstring(row['ids'], sep=' ', dtype=int) for row in group]
        if design in ('sites', 'circuit'):
            sites = shared[slots]
        else:
            tile = hub(patches)
            sites = spatial_trace(tile, GRID, slots, waves[slots])
        weights = np.zeros((len(tile[0]), len(group)))
        for index, patch in enumerate(patches):
            factor = tile[1] if design == 'quarter' else 1. if design == 'circuit' else SIZE / len(patch)
            weights[np.searchsorted(tile[0], patch), index] = factor
        scores = sites @ weights - np.array([row['gate'] for row in group])
        outputs = np.array([row['output'] for row in group], np.uint32)
        low = np.bitwise_or.reduce(np.where(scores > ALLOWANCE, outputs, 0), axis=1)
        high = np.bitwise_or.reduce(np.where(scores > -ALLOWANCE, outputs, 0), axis=1)
        np.testing.assert_array_equal(low, high)
        words[slots] = low
        margin[slots] = abs(scores).min(axis=1) - ALLOWANCE
    if not (margin > 0).all():
        raise ValueError('ambiguous physical pickup')
    return words, margin


def replay(queries, tables, records):
    for stressed, offset in ((False, 0.), (True, 0.), (True, 600.)):
        waves = stimulus(queries, stressed, offset)
        for reader in (('digital',) if offset else READERS):
            if reader in ('digital', 'adaptive'):
                read = digital if reader == 'digital' else adaptive
                result = read(waves, queries.last, tables, stressed)
                margins = None
            else:
                result, margins = spatial(waves, queries.last, tables, reader, records)
            if not offset:
                np.testing.assert_array_equal(result, queries.truth)
            different = result ^ queries.truth
            for stage in ('balanced', 'reachable', 'pivot'):
                active = queries.stage == stage
                yield dict(reader=reader, stressed=stressed, offset_hz=offset, stage=stage,
                           words=active.sum(), word_errors=np.count_nonzero(different[active]),
                           bit_errors=np.count_nonzero(different[active, None] & BITS),
                           all_clear=(queries.truth[active] == 0).sum(),
                           margin=margins[active].min() if margins is not None else None)


def stress_words(oracle, pickups):
    for last, table in enumerate(oracle):
        group = [row for row in pickups if row['last'] == last and row['design'] == 'quarter']
        patches = [np.fromstring(row['ids'], sep=' ', dtype=int) for row in group]
        gates = np.array([row['gate'] for row in group])
        straps = np.array([row['output'] for row in group], np.uint32)
        valid = np.arange(SIZE) != last
        for condition, options in dict(nominal={}, **STRESSES).items():
            tile = hub(patches, **options)
            raw = singletons(tile)
            readings = np.column_stack([row['gain'] * raw[:, np.searchsorted(tile[0], patch)].mean(axis=1)
                                        for row, patch in zip(group, patches)])
            failed = np.zeros(SIZE, bool)
            unperturbed = failed.copy()
            witness = dict(tone=None, amplitude=None, offset=None, expected=None, obtained=None)
            for amplitude in (SCALE * LOW, SCALE * HIGH):
                for offset in (0., -ALLOWANCE, ALLOWANCE):
                    active = readings * amplitude ** 2 + offset > gates
                    answer = np.bitwise_or.reduce(np.where(active, straps, 0), axis=1)
                    different = valid & (answer != table)
                    if different.any() and not failed.any():
                        tone = np.flatnonzero(different)[0]
                        witness = dict(tone=tone, amplitude=amplitude, offset=offset,
                                       expected=table[tone], obtained=answer[tone])
                    failed |= different
                    if not offset:
                        unperturbed |= different
            yield dict(last=last, condition=condition, words=valid.sum(), wrong=failed.sum(),
                       without_offset=unperturbed.sum(), **witness)


def collision(tables, pickups, pivots):
    last = np.bincount([row['last'] for row in pivots]).argmax()
    witness = next(row for row in pivots if row['last'] == last)
    readings = list(gain_witness(tables[last], witness))
    group = [row for row in pickups if row['last'] == last and row['design'] == 'quarter']
    if len(group) != len(readings):
        raise ValueError('missing physical reading')
    for key in ('clear', 'veto'):
        answer = 0
        for item, row in zip(readings, group):
            if item[key] * row['gain'] > row['gate']:
                answer |= row['output']
        if answer != witness[key + '_word']:
            raise ValueError('restored pivot mismatch')
    return [dict(**item, clear_ids=witness['clear_ids'], veto_ids=witness['veto_ids'],
                 clear_word=witness['clear_word'], veto_word=witness['veto_word'],
                 offset_clear=item['common'] - item['clear'], offset_veto=item['common'] - item['veto'],
                 fixed_error=SIZE * item['error']) for item in readings]


def integration():
    """Independently solve unreduced displacement, velocity and integrated work in angular time."""
    from scipy.integrate import solve_ivp

    patches = [(0, 1, 64), (0, 5), (1, 5, 62)]
    ids = np.array([0, 1, 5, 64])
    phases = np.array([.33, -.91, 1.6, 1.1])
    gains = np.array([.9, 1., 1.08, 1.12])
    tile = hub(patches)
    signal = voltage(ids, gains, phases)
    readings = spatial_trace(tile, GRID, np.array([0]), signal[None])[0]
    leaves = np.concatenate(patches)
    width = len(leaves)
    mass, damping, stiffness = junction(drawings()[leaves][None])
    angular = 2 * np.pi * TONES[ids] / OMEGA

    def rates(time, state):
        drive = SCALE * gains @ np.cos(angular * time + phases)
        velocity = state[width:2 * width]
        net = drive / (width * REFERENCE_Q) - stiffness[0] @ state[:width] - damping[0] * velocity
        return np.concatenate((velocity, net / mass[0], velocity * drive))

    stop, interval = OMEGA * DRIVE, OMEGA * WINDOW
    solution = solve_ivp(rates, (0., stop), np.zeros(3 * width), method='DOP853', rtol=1e-10, atol=1e-13,
                         t_eval=[stop - interval, stop])
    if not solution.success:
        raise ValueError(solution.message)
    direct = 2 * (solution.y[2 * width:, -1] - solution.y[2 * width:, 0]) / interval
    reduced = readings[np.searchsorted(tile[0], leaves)]
    np.testing.assert_allclose(direct, reduced, atol=1e-9, rtol=0.)
    for index, tone in enumerate(leaves):
        yield dict(leaf=index, tone=tone, direct=direct[index], reduced=reduced[index],
                   error=abs(direct[index] - reduced[index]))


def face(patterns, count, fixed=True):
    """Largest full Boolean face, or a full projection when other locations may vary."""
    for dimension in range(count, 0, -1):
        for axes in combinations(range(count), dimension):
            mask = sum(1 << axis for axis in axes)
            buckets = {}
            for value in patterns:
                base = value & ~mask if fixed else 0
                buckets.setdefault(base, set()).add(value & mask)
            for base in sorted(buckets):
                if len(buckets[base]) == 2 ** dimension:
                    return axes, base
    return (), 0


def direct_example(table, records, last=12):
    group = [row for row in records if row['design'] == 'question' and row['last'] == last]
    if not group or any(row['restored'] <= 0 for row in group):
        raise ValueError('no direct coverage for this ending')
    patterns = {}
    for level in reachable(table, last):
        for word, ids in level.items():
            flags = sum((1 << index) for index, row in enumerate(group) if word & row['output'])
            patterns.setdefault(flags, (word, ids))
    fixed, base = face(patterns, len(group))
    projected, _ = face(patterns, len(group), fixed=False)
    mask = sum(1 << axis for axis in fixed)
    patches = [np.fromstring(row['ids'], sep=' ', dtype=int) for row in group]
    tile = hub(patches)
    cases = [('representative', flags, *patterns[flags]) for flags in sorted(patterns)]
    if last == 12:
        for code in range(8):
            ids = (13,) + tuple(tone for bit, tone in enumerate((29, 19, 0)) if code & (1 << bit))
            word = int(np.bitwise_or.reduce(table[list(ids)]))
            expected = 12 | (code & 3) | ((code & 4) << 2)
            cases.append(('anchored', expected, word, ids))
    for stressed in (False, True):
        rng = np.random.default_rng(SEED)
        signals = []
        for _, _, _, ids in cases:
            gain = rng.uniform(LOW, HIGH, len(ids)) if stressed else 1.
            phase = rng.uniform(-np.pi, np.pi, len(ids)) if stressed else 0.
            signals.append(voltage(ids, gain, phase))
        raw = spatial_trace(tile, GRID, np.arange(len(signals)), np.array(signals))
        for index, (case, flags, word, ids) in enumerate(cases):
            for pickup, (row, patch) in enumerate(zip(group, patches)):
                value = row['gain'] * raw[index, np.searchsorted(tile[0], patch)].mean()
                wanted = (flags >> pickup) & 1
                margin = (value - row['gate']) * (2 * wanted - 1) - ALLOWANCE
                if margin <= 0 or (word & row['output']) != wanted * row['output']:
                    raise ValueError('local pickup did not directly supply its question')
                yield dict(case=case, last=last, stressed=stressed, pattern=flags, word=word, ids=' '.join(map(str, ids)),
                           pickup=pickup, straps=row['output'], value=value, threshold=row['gate'],
                           margin=margin, wanted=wanted, fixed_axes=' '.join(map(str, fixed)), base=base,
                           on_face=(flags & ~mask) == base, projected_axes=' '.join(map(str, projected)))