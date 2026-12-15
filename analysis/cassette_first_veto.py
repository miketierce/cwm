"""R194, R199-R200. First and last unsafe defaults and their use on an actual cursor path."""

from math import comb

import numpy as np

from analysis.cassette_chord import PRIOR as ROM
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_run_gate import WIDTH
from analysis.cassette_spatial import BITS, LENGTHS, columns
from simulations.cassette_chord import LIMIT, electrical_modes
from simulations.cassette_first_veto import EARLY, LATE, certificate, histories
from simulations.cassette_fixed_rom import TONES
from simulations.cassette_spatial import hub, patch_model


CLEAR = LENGTHS + 1
DESIGNS = ('glass', 'capped', 'current', 'wired')
POLICIES = ('hybrid', 'staged', 'parallel')


def first_veto(words):
    """Internal clear sentinel sorts after every real length, even 31."""
    words = np.asarray(words, dtype=np.uint32)
    result = np.full(words.shape, CLEAR, np.uint8)
    for index in reversed(range(LENGTHS)):
        result[(words & (1 << index)) != 0] = index + 1
    return result


def priorities():
    return first_veto(columns())


def last_veto(words):
    words = np.asarray(words, dtype=np.uint32)
    result = np.zeros(words.shape, np.uint8)
    for index, bit in enumerate(BITS):
        result[(words & bit) != 0] = index + 1
    return result


def dense_reference():
    """Scan the original target answers in run order, without using the mask image."""
    with np.load(ROM / 'images.npz', allow_pickle=False) as saved:
        answers = saved['dense'][SIZE:].reshape(LENGTHS, SIZE, WIDTH)
        defaults = saved['default'].reshape(LENGTHS, SIZE)
    reference = np.full((SIZE, SIZE), CLEAR, np.uint8)
    for last in range(SIZE):
        for rank in range(WIDTH):
            for index in range(LENGTHS):
                if answers[index, last, rank] != defaults[index, last]:
                    reference[last, rank + (rank >= last)] = index + 1
                    break
    return reference


def resolve(present, table):
    if present.dtype != bool or present.shape[-1] != len(table):
        raise ValueError('expected occupancy for each tone')
    first = np.where(present, table, CLEAR).min(axis=-1)
    return np.where(first == CLEAR, 0, first)


def domain(tables):
    for last, table in enumerate(tables):
        legal = np.delete(table, last)
        for priority in np.unique(legal):
            later = int((legal > priority).sum())
            equal = int((legal == priority).sum())
            for size in range(1, LIMIT + 1):
                yield dict(last=last, result=int(priority) % CLEAR, size=size, members=equal, later=later,
                           sets=comb(later + equal, size) - comb(later, size))


def permissions(queries):
    for size in range(1, LIMIT + 1):
        selected = (queries.stage == 'balanced') & (queries.size == size)
        words = queries.truth[selected]
        first = first_veto(words)
        safe = (words[:, None] & BITS) == 0
        prefix = np.arange(1, CLEAR)[None] < first[:, None]
        suffix = np.arange(1, CLEAR)[None] > last_veto(words)[:, None]
        if ((prefix | suffix) & ~safe).any():
            raise ValueError('unsafe boundary')
        yield dict(size=size, cases=len(words), immediate=(first == 1).sum(), clear=(first == CLEAR).sum(),
                   usable=prefix.sum(), safe=safe.sum(), later=(safe & ~prefix).sum(),
                   interrupted=(safe & ~prefix).any(axis=1).sum(), suffix=suffix.sum(),
                   outside=(prefix | suffix).sum(), interior=(safe & ~prefix & ~suffix).sum())


def permission_counts(tables):
    first, last = first_veto(tables), last_veto(tables)
    valid = ~np.eye(len(tables), tables.shape[1], dtype=bool)
    for index, bit in enumerate(BITS, 1):
        def count(mask, size):
            return sum(comb(int(width), size) for width in (mask & valid).sum(axis=1))

        for size in range(1, LIMIT + 1):
            safe = count((tables & bit) == 0, size)
            prefix = count(first > index, size)
            suffix = count(last < index, size)
            clear = count(tables == 0, size)
            outside = prefix + suffix - clear
            yield dict(length=index, size=size, safe=safe, prefix=prefix, suffix=suffix,
                       clear=clear, outside=outside, interior=safe - outside)


def boundary_collision(tables):
    from analysis.cassette_spatial import reachable

    for last, table in enumerate(tables):
        seen = {}
        for level in reachable(table, last):
            for word, ids in level.items():
                if not word:
                    continue
                key = (word & -word).bit_length(), word.bit_length()
                previous, inputs = seen.setdefault(key, (word, ids))
                if previous != word:
                    change = word ^ previous
                    return dict(last=last, first=key[0], final=key[1], differs=(change & -change).bit_length(),
                                left_ids=' '.join(map(str, inputs)), right_ids=' '.join(map(str, ids)),
                                left_word=previous, right_word=word)
    raise ValueError('no conflicting interior permission')


def lost_example(tables):
    for last, words in enumerate(tables):
        first = first_veto(words)
        for left in range(SIZE):
            different = (words != words[left]) & (first == first[left])
            if different.any():
                right = np.flatnonzero(different)[0]
                later = first_veto(words[left:left + 1] ^ words[right])[0]
                return dict(last=last, left=left, right=right, first=first[left], differs=later,
                            left_word=words[left], right_word=words[right])
    raise ValueError('no lost-permission witness')


def writer_decisions(ids, ranks, words, defaults):
    """Watch the current run only. A refresh is due at the first cursor after a veto."""
    decisions = []
    for block, stream in enumerate(ids):
        current = previous = 0
        prior = last = None
        next_stop = None
        for tick, symbol in enumerate(stream):
            if symbol != last:
                previous, current = current, 1
                prior, last = last, int(symbol)
                next_stop = None
            else:
                current += 1
            if tick < LENGTHS or current > LENGTHS or previous + current < CONTEXT:
                continue
            limit = int(ranks[last, prior])
            mask = int(words[last, prior])
            final = mask.bit_length()
            refresh = next_stop is None or current > next_stop
            if refresh:
                remaining = mask >> (current - 1)
                next_stop = current - 1 + (remaining & -remaining).bit_length() if remaining else CLEAR
            decisions.append(dict(block=block, cursor=tick - LENGTHS, prior=prior, last=last, run=current,
                                  entered=current == 1, strict=previous >= LENGTHS and current < limit,
                                  prefix=current < limit, position=not bool(mask & (1 << (current - 1))),
                                  strict_suffix=previous >= LENGTHS and current > final,
                                  suffix=current > final, outside=current < limit or current > final, final=final,
                                  refresh=refresh, next_safe=current < next_stop, first=limit % CLEAR,
                                  next_veto=next_stop % CLEAR, default=int(defaults[current - 1, last])))
    return decisions


def writer_audit(ranks, words):
    from analysis.cassette_cursor_study import stream
    from analysis.cassette_exception import frozen
    from analysis.cassette_execution_report import rows
    from analysis.cassette_native_service import answer_plan

    contexts, truth = stream(frozen()[0])
    ids = np.column_stack((contexts[:, 0], contexts[:, 1:, -1]))
    _, owners = answer_plan(ids, 'memo')
    with np.load(ROM / 'images.npz', allow_pickle=False) as image:
        defaults = image['default'].reshape(LENGTHS, SIZE)
    decisions = writer_decisions(ids, ranks, words, defaults)
    any_veto = np.bitwise_or.reduce(words, axis=1)
    prior = {(int(row['block']), int(row['cursor'])): row for row in rows(ROM / 'opportunities.csv', constant=False)}
    for record in decisions:
        key = record['block'], record['cursor']
        reference = prior.pop(key)
        eligible = owners[key] == key[1]
        correct = record['default'] == truth[key]
        unanimous = not bool(any_veto[record['last']] & BITS[record['run'] - 1])
        if (unanimous != (reference['invariant'] == 'True') or int(reference['first_id']) != record['prior']
                or int(reference['last_id']) != record['last'] or int(reference['answer']) != truth[key]
                or int(reference['default']) != record['default'] or (unanimous and not correct)):
            raise ValueError('different R159 word or public default')
        if (record['position'] != correct or record['next_safe'] != correct or (record['outside'] and not correct)
                or eligible != (reference['new_block'] == 'True') or reference['trailing'] != str(record['run'])):
            raise ValueError('writer audit mismatch')
        record.update(actual=int(truth[key]), new=eligible, unanimous=unanimous)
    if prior:
        raise ValueError('incomplete writer audit')
    return decisions


def groups(table, last):
    legal = np.arange(SIZE) != last
    classes = np.unique(table[legal])
    implicit = int(classes[-1])
    patches = {int(value): np.flatnonzero(legal & (table == value)) for value in classes[:-1]}
    return implicit, patches


def inspect(tile, ids, design, legal, start, history):
    mask = np.isin(np.arange(SIZE), ids)
    if design in ('current', 'wired'):
        model = electrical_modes(TONES[ids])
        gain = 1
        prior = history[start] if design == 'current' else None
    else:
        gain = tile[1] * len(ids)
        if design == 'capped':
            gain = min(gain, SIZE)
        model = patch_model(tile, ids, gain)
        prior = None
    limits = certificate(model, mask, legal, start, prior)
    return dict(ids=' '.join(map(str, ids)), members=len(ids), gain=gain, start_ms=start * 1000, **limits)


def divide(ids, measure):
    whole = measure(ids)
    if whole['certified'] or len(ids) == 1:
        return [whole]
    readers = []
    for lane in range(4):
        patch = ids[ids % 4 == lane]
        if not len(patch):
            continue
        bound = measure(patch)
        if bound['certified'] or len(patch) == 1:
            readers.append(bound)
        else:
            readers.extend(measure(np.array([tone])) for tone in patch)
    return readers


def compile_readers(tables):
    """Only a certified first-stage clear permits omitting first-veto tones from late bounds."""
    settings, readers = [], []
    history = {start: histories(start) for start in (EARLY, LATE)}
    for last, table in enumerate(tables):
        implicit, patches = groups(table, last)
        if 1 not in patches:
            raise ValueError('expected a nonconstant first decision')
        tile = hub(list(patches.values()))
        legal = np.arange(SIZE) != last
        for design in DESIGNS:
            for policy in POLICIES:
                label = dict(last=last, design=design, policy=policy)
                channels = []
                for priority, ids in patches.items():
                    if policy == 'hybrid' and priority != 1:
                        continue
                    early = priority == 1 and policy != 'parallel'
                    allowed = legal & (table != 1) if policy == 'staged' and not early else legal
                    start = EARLY if early else LATE

                    def measure(patch):
                        return inspect(tile, patch, design, allowed, start, history)

                    selected = [measure(ids)] if policy == 'hybrid' else divide(ids, measure)
                    channels.extend(dict(**label, priority=priority, early=early, **row) for row in selected)
                passed = all(row['certified'] for row in channels)
                enabled = policy == 'hybrid' or passed
                early_count = sum(row['early'] for row in channels)
                settings.append(dict(**label, implicit=implicit, classes=len(patches) + 1, leaves=tile[1],
                                     first_members=len(patches[1]), early=early_count, late=len(channels) - early_count,
                                     two_sided=passed, enabled=enabled, gain=max(row['gain'] for row in channels),
                                     margin=min(row['margin'] for row in channels)))
                readers.extend(channels)
    return settings, readers