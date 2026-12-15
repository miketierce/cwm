"""R136. Compile a frozen three-symbol function into suffix and exception words."""

import numpy as np

from analysis.cassette_draft_decode import propose
from analysis.cassette_event_bank import owners
from analysis.cassette_exception import COUNT, SIZE
from analysis.cassette_joint_rom import STRESSES
from analysis.cassette_opposed import CASES, Detector
from analysis.cassette_rom_service import Indexed, address
from simulations.cassette_joint_rom import firing


DEPTHS = (1, 2, 4, 8)


def continuations(rom, suffix, first, depth):
    """The first ID erases the oldest input; later IDs follow the full frozen rule."""
    size = len(rom['direct1'])
    suffix = np.asarray(suffix, dtype=int)
    words = np.empty((len(suffix), depth), dtype=np.uint8)
    words[:, 0] = first
    previous, current = np.divmod(suffix, size)
    for column in range(1, depth):
        history = np.column_stack((previous, current, words[:, column - 1]))
        words[:, column] = propose(rom, 'sparse', history)
        previous, current = current, history[:, -1]
    return words


def compile_words(rom, depth):
    if depth not in DEPTHS:
        raise ValueError('unsupported draft width')
    base = rom['direct2']
    keys, values = rom['sparse'].T
    ordinary = continuations(rom, np.arange(len(base)), base, depth)
    special = continuations(rom, keys % len(base), values, depth)
    return ordinary, special


def wire_words(rom, layout, special):
    """At manufacture only: assign one word per positive branch, then the opposed tails."""
    keys = rom['sparse'][:, 0]
    positive, negative, used = [], [], []
    for parts, strap in layout:
        ids = address(owners(parts))
        locations = np.searchsorted(keys, ids)
        np.testing.assert_array_equal(keys[locations], ids)
        used.extend(ids)
        words = special[locations]
        if not (words[:, 0] == strap).all():
            raise ValueError('output strap changed')
        if len(parts) == 6:
            negative.append(words[1])
        elif not (words == words[0]).all():
            raise ValueError('one branch cannot choose two continuations')
        positive.append(words[0])
    np.testing.assert_array_equal(np.sort(used), keys)
    return np.array(positive + negative)


def resolve(model):
    """No target labels. Exactly one fired comparison selects its word, else use B."""
    field, _, rows, _ = model.signals()
    counts = np.zeros(COUNT, dtype=np.int16)
    branch = np.full(COUNT, -1, dtype=np.int16)
    for index, (scores, level) in enumerate(zip(field.real, model.threshold[rows])):
        hits = firing(scores, level)
        counts[hits] += 1
        branch[hits] = index
    branch[counts != 1] = -1
    return branch, counts


def select_words(branch, ordinary, outputs):
    result = ordinary[np.arange(COUNT) % len(ordinary)]
    fired = branch >= 0
    result[fired] = outputs[branch[fired]]
    return result


def dictionary(ordinary, outputs):
    words = np.concatenate((ordinary, outputs))
    vocabulary, codes = np.unique(words, axis=0, return_inverse=True)
    codes = codes.reshape(-1, 1).astype(np.uint16)
    return vocabulary, codes[:len(ordinary)], codes[len(ordinary):]


def word_lines(layout, outputs):
    opposite = np.array([index for index, (parts, _) in enumerate(layout) if len(parts) == 6], dtype=int)
    positive, negative = outputs[:len(layout)], outputs[len(layout):]
    split = (positive[opposite] != negative).any(axis=1)
    bank = np.concatenate((positive, negative[split]))
    lines = np.concatenate((np.arange(len(layout)), opposite))
    lines[len(layout) + np.flatnonzero(split)] = np.arange(len(layout), len(bank))
    np.testing.assert_array_equal(bank[lines], outputs)
    return bank, lines


def assembly(layout, ordinary, outputs):
    bank, lines = word_lines(layout, outputs)
    vocabulary, default_codes, straps = dictionary(ordinary, bank)
    return dict(vocabulary=vocabulary, default_codes=default_codes, line_codes=straps,
                branch_to_line=lines.astype(np.uint16))


def wiring(layout, ordinary, special, outputs):
    """Share complete identical words on one junction, not across different pickups."""
    opposed = len(outputs) - len(layout)
    for depth in DEPTHS:
        bank, _ = word_lines(layout, outputs[:, :depth])
        count = len(bank)
        vocabulary, _, codes = dictionary(ordinary[:, :depth], bank)
        bits = (len(vocabulary) - 1).bit_length()
        yield dict(depth=depth, keys=len(special), base_words=len(ordinary), pickups=len(layout),
                   plates=sum(len(parts) for parts, _ in layout), comparisons=len(outputs),
                   opposed=opposed, split=count - len(layout), joined=len(outputs) - count,
                   straps=count, strap_bits=7 * depth * count, contacts=int(np.unpackbits(bank).sum()),
                   vocabulary=len(vocabulary), code_bits=bits, code_contacts=int(np.unpackbits(codes.view(np.uint8)).sum()),
                   distinct_base=len(np.unique(ordinary[:, :depth], axis=0)),
                   distinct_overrides=len(np.unique(special[:, :depth], axis=0)),
                   dense_bits=7 * depth * COUNT, sparse_bits=7 * depth * (len(ordinary) + len(special)) + 19 * len(special))


def indexed_words(rom, ordinary, special):
    """The R120 directory and search are unchanged; each value is now an entire word."""
    index = Indexed(rom)
    order = np.argsort(rom['sparse'][:, 0] % len(ordinary), kind='stable')
    index.base = ordinary
    index.answers = special[order]
    return index


def verify_words(rom, direct, expected, ordinary, special, outputs, branch, layout):
    ids = np.arange(COUNT)
    triples = np.column_stack(np.unravel_index(ids, (SIZE,) * 3))
    index = indexed_words(rom, ordinary, special)
    indexed, _ = index.query(triples)
    np.testing.assert_array_equal(indexed, expected)
    routed = np.r_[np.arange(len(layout)), np.flatnonzero([len(parts) == 6 for parts, _ in layout])]
    merged = select_words(branch, ordinary, outputs[routed])
    current = ids
    for lane in expected.T:
        raw = direct[current]
        np.testing.assert_array_equal(lane, raw)
        current = (current % SIZE ** 2) * SIZE + raw
    for depth in DEPTHS:
        image = assembly(layout, ordinary[:, :depth], outputs[:, :depth])
        straps = image['line_codes'][image['branch_to_line']]
        codes = select_words(branch, image['default_codes'], straps)[:, 0]
        np.testing.assert_array_equal(image['vocabulary'][codes], expected[:, :depth])
        damaged = (merged[:, :depth] != expected[:, :depth]).any(axis=1)
        yield dict(depth=depth, addresses=COUNT, ids=COUNT * depth, wrong_indexed=0, wrong_codes=0,
                   wrong_serial=0, lost_if_merged=damaged.sum(), first_lost=np.argmax(damaged) if damaged.any() else None)


def inspect_bank(layout, ordinary, outputs, expected):
    controls = dict(physical={}, electronic={}, disconnected={}, **STRESSES)
    records = []
    for name, options in controls.items():
        model = Detector(layout, name, **options)
        branch, counts = resolve(model)
        words = select_words(branch, ordinary, outputs)
        guard = model.screen(layout, CASES['guarded'])
        high_loss = model.screen(layout, CASES['loss5'])
        if name == 'physical':
            committed = words, branch
            np.testing.assert_array_equal(words, expected)
            np.testing.assert_array_equal(counts, expected[:, 0] != ordinary[np.arange(COUNT) % SIZE ** 2, 0])
            if guard['passed'] != len(layout):
                raise ValueError('failed R127 continuous uncertainty guard')
        for depth in DEPTHS:
            different = words[:, :depth] != expected[:, :depth]
            records.append(dict(control=name, depth=depth, fired=(counts == 1).sum(), conflicts=(counts > 1).sum(),
                                wrong_words=different.any(axis=1).sum(), wrong_ids=different.sum(),
                                later_only=(different.any(axis=1) & ~different[:, 0]).sum(),
                                guaranteed=guard['guaranteed_keys'], margin=guard['minimum'], loss5=high_loss['guaranteed_keys']))
    return records, committed