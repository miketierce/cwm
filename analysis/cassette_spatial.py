"""R176. Query a full family of frozen suffix decisions on the same predecessor set."""

import numpy as np

from analysis.cassette_chord import PRIOR as ROM, STRESSES, THRESHOLD, masks, quantize
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_native import BINS, SAMPLES
from analysis.cassette_run_gate import WIDTH
from simulations.cassette_chord import (
    GRID_STEPS, LIMIT, SCALE, electrical_history, electrical_modes, power_guard, power_terms, work,
)
from simulations.cassette_fixed_rom import ALLOWANCE, TONES
from simulations.cassette_spatial import hub, patch_model


LENGTHS = CONTEXT - 1
PREFIXES = (1, 2, 4, 8, 16, LENGTHS)
BITS = np.uint32(1) << np.arange(LENGTHS, dtype=np.uint32)
DESIGNS = ('question', 'quarter', 'signature', 'sites')


def columns():
    questions = masks().reshape(LENGTHS, SIZE, SIZE)
    return (questions.transpose(1, 2, 0).astype(np.uint32) @ BITS).astype(np.uint32)


def truth_columns():
    """Independent check: reconstruct every bit from dense greedy outputs and defaults."""
    with np.load(ROM / 'images.npz', allow_pickle=False) as saved:
        answers = saved['dense'][SIZE:].reshape(LENGTHS, SIZE, WIDTH)
        defaults = saved['default'].reshape(LENGTHS, SIZE)
    truth = np.zeros((SIZE, SIZE), np.uint32)
    for last in range(SIZE):
        valid = np.arange(SIZE) != last
        for age in range(LENGTHS):
            truth[last, valid] |= (answers[age, last] != defaults[age, last]).astype(np.uint32) << age
    return truth


def capture(waves):
    if waves.shape[-1] != SAMPLES:
        raise ValueError('expected a full folded aperture')
    quantized = np.clip(np.rint(waves / .25), -16, 15) * .25
    values = np.fft.rfft(quantized, axis=-1)[..., BINS]
    return abs(values) > SAMPLES * THRESHOLD / 2


def selected_capture(waves, enabled):
    """Use only public enabled coefficients, with a single shared 8-bit aperture."""
    roots = np.exp(-2j * np.pi * BINS[enabled, None] * np.arange(SAMPLES) / SAMPLES)
    values = quantize(waves) @ roots.T
    result = np.zeros((*waves.shape[:-1], SIZE), bool)
    result[..., enabled] = abs(values) > SAMPLES * THRESHOLD / 2
    return result


def prefer_selected(frequencies):
    return (SAMPLES + 2) * frequencies < (SAMPLES * 8 + 2 * SIZE)


def combine(present, table):
    """Reduce only active input columns, without a separate acquisition per question."""
    if present.dtype != bool or present.shape[-1] != SIZE or table.shape != (SIZE,):
        raise ValueError('expected one public table and an occupancy vector per aperture')
    words = np.zeros(present.shape[:-1], np.uint32)
    query, tone = np.nonzero(present.reshape(-1, SIZE))
    np.bitwise_or.at(words.reshape(-1), query, table[tone])
    return words


def reachable(table, last):
    """One witness per OR and cardinality, updated downward so no ID is used twice."""
    states = [{0: ()}] + [{} for _ in range(LIMIT)]
    for tone, column in enumerate(table):
        if tone == last:
            continue
        value = int(column)
        for size in range(LIMIT, 0, -1):
            for word, prior in states[size - 1].items():
                states[size].setdefault(word | value, prior + (tone,))
    return states[1:]


def questions(table, length):
    """Collapse equal questions and leave fixed-clear bit positions unwired."""
    groups = {}
    for bit in BITS[:length]:
        ids = tuple(np.flatnonzero(table & bit))
        if ids:
            groups[ids] = groups.get(ids, 0) | int(bit)
    return groups


def logical(table, last):
    states = reachable(table, last)
    words = {}
    for level in states:
        for word, ids in level.items():
            words.setdefault(word, ids)
    witnesses = []
    for position in range(LENGTHS):
        flip = 1 << position
        for word, ids in words.items():
            if not word & flip and (word | flip) in words:
                witnesses.append(dict(last=last, length=position + 1, clear_word=word, veto_word=word | flip,
                                      clear_ids=' '.join(map(str, ids)), veto_ids=' '.join(map(str, words[word | flip]))))
                break
    diagnostics = []
    for length in PREFIXES:
        mask = (1 << length) - 1
        values = {word & mask for word in words}
        distinct = questions(table, length)
        pivotal = sum(any((word ^ bits) in values for word in values) for bits in distinct.values())
        active = bin(int(np.bitwise_or.reduce(table & mask))).count('1')
        diagnostics.append(dict(last=last, length=length, active=active, distinct=len(distinct),
                                pivotal_groups=pivotal, words=len(values), min_binary_reads=(len(values) - 1).bit_length(),
                                signatures=len(set((table & mask).tolist()) - {0}),
                                frequencies=np.count_nonzero(table & mask)))
    summary = dict(last=last, **{f'size{index}': len(level) for index, level in enumerate(states, 1)},
                   words=len(words), pivotal_bits=len(witnesses), all_clear=0 in words)
    return summary, diagnostics, witnesses


def layout(table, design):
    """Map each disjoint pickup's leaf IDs to the output wires it can assert."""
    if design == 'question':
        return questions(table, LENGTHS)
    if design == 'quarter':
        patches = {}
        for ids, output in questions(table, LENGTHS).items():
            for lane in range(4):
                patch = tuple(tone for tone in ids if tone % 4 == lane)
                if patch:
                    patches[patch] = patches.get(patch, 0) | output
        return patches
    if design == 'signature':
        return {tuple(np.flatnonzero(table == value)): int(value) for value in np.unique(table) if value}
    if design == 'sites':
        return {(tone,): int(value) for tone, value in enumerate(table)}
    raise ValueError('unknown spatial layout')


def scaled_margin(bound, ratio):
    """Scale the entire linear response, but not the final meter error."""
    off = (bound['absent_upper'] - ALLOWANCE) * ratio + ALLOWANCE
    on = (bound['present_lower'] + ALLOWANCE) * ratio - ALLOWANCE
    gate = np.rint(GRID_STEPS * (off + on) / 2) / GRID_STEPS
    return min(gate - off, on - gate)


def guards(table, design, last):
    plan = layout(table, design)
    tile = hub(list(plan))
    legal = np.ones(SIZE, bool)
    if design != 'sites':
        legal[last] = False
    for index, (patch, output) in enumerate(plan.items()):
        if not output:
            continue
        gain = tile[1] * len(patch)
        model = patch_model(tile, patch, gain)
        selected = np.isin(np.arange(SIZE), patch)
        bound = power_guard(model, selected, legal)
        yield dict(design=design, last=last, pickup=index, output=output, leaves=tile[1],
                   ids=' '.join(map(str, patch)), size=len(patch), gain=gain,
                   native=scaled_margin(bound, 1 / gain), fixed=scaled_margin(bound, SIZE / gain),
                   restored=bound['margin'], noisy=bound['noisy_margin'], gate=bound['threshold'],
                   clear=bound['absent_upper'], veto=bound['present_lower'])


def screen(tables):
    universal = list(guards(np.ones(SIZE, np.uint32), 'sites', 0))
    for design in DESIGNS:
        for last, table in enumerate(tables):
            if design == 'sites':
                for record in universal:
                    output = int(table[record['pickup']])
                    if output:
                        yield dict(record, last=last, output=output)
            else:
                yield from guards(table, design, last)


def gain_witness(table, witness):
    """Return actual from-rest powers, not a failed sufficient bound."""
    plan = layout(table, 'quarter')
    tile = hub(list(plan))
    drives = np.zeros((2, SIZE), complex)
    for index, name in enumerate(('clear', 'veto')):
        ids = np.fromstring(witness[name + '_ids'], sep=' ', dtype=int)
        drives[index, ids] = SCALE
    prior = np.zeros_like(tile[2])
    for index, patch in enumerate(plan):
        terms = power_terms(patch_model(tile, patch))
        first, second = [work(terms, signal, prior) for signal in drives]
        yield dict(last=witness['last'], length=witness['length'], pickup=index, clear=first, veto=second,
                   common=(first + second) / 2, error=abs(first - second) / 2)


def shifted(tables, records, condition):
    """Re-evaluate the complete loaded tile with its original pickup gains and cutoffs."""
    by_last = {}
    for item in records:
        if item['design'] == 'quarter':
            by_last.setdefault(item['last'], []).append(item)
    for last, group in by_last.items():
        patches = list(layout(tables[last], 'quarter'))
        tile = hub(patches, **STRESSES[condition])
        legal = np.arange(SIZE) != last
        for row in group:
            patch = patches[row['pickup']]
            model = patch_model(tile, patch, row['gain'])
            limits = power_guard(model, np.isin(np.arange(SIZE), patch), legal)
            margin = min(row['gate'] - limits['absent_upper'], limits['present_lower'] - row['gate'])
            yield dict(condition=condition, last=last, pickup=row['pickup'], output=row['output'],
                       gate=row['gate'], nominal=row['restored'], margin=margin)


def split_readers(tables):
    """Change only the electrodes: the complete set of leaves in a tile stays fixed."""
    history = electrical_history(TONES)
    for last, table in enumerate(tables):
        plan = layout(table, 'signature')
        tile = hub(list(plan))
        legal = np.arange(SIZE) != last
        for technology in ('split', 'strict', 'circuit'):
            def inspect(patch):
                selected = np.isin(np.arange(SIZE), patch)
                if technology == 'circuit':
                    model = electrical_modes(TONES[selected])
                    return power_guard(model, selected, legal, branch_history=history[selected].sum(axis=0))
                return power_guard(patch_model(tile, patch, SIZE), selected, legal)

            gate_test = 'noisy_certified' if technology == 'strict' else 'certified'
            index = 0
            for members, output in plan.items():
                whole = inspect(members)
                keep = whole[gate_test] or len(members) == 1
                patches = [members] if keep else [(member,) for member in members]
                for patch in patches:
                    bound = whole if keep else inspect(patch)
                    yield dict(design=technology, last=last, pickup=index, output=output, leaves=tile[1],
                               ids=' '.join(map(str, patch)), size=len(patch), parent=len(members),
                               split=not keep, gate=bound['threshold'], clear=bound['absent_upper'],
                               veto=bound['present_lower'], margin=bound['margin'], noisy=bound['noisy_margin'],
                               qualified=bound[gate_test])
                    index += 1