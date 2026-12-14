"""R115. Verify a speculative pair while retaining the real token on rejection."""

import numpy as np

from analysis.cassette_draft import route


METHODS = ('blind', 'late', 'difference', 'relative', 'direct2', 'direct3', 'sparse')


def propose(rom, method, current):
    from analysis.cassette_draft_study import decode, packets, sparse_lookup

    size = len(rom['direct1'])
    first, last, arriving = current[:, -3:].T
    early = first * size + last
    if method == 'blind':
        return rom['blind'][early]
    if method == 'late':
        return route(rom['late'][early], arriving)
    if method == 'difference':
        rows = rom['late'][early]
        address = (arriving == rows[:, 0]).astype(int)
        return decode(packets(rows, True), rows[:, 1], address)
    if method == 'relative':
        trigger, normal, index = rom['relative'][early].T
        return normal ^ np.where(arriving == trigger, rom['relative_masks'][normal, index], 0)
    if method == 'direct3':
        return rom['direct3'][early, arriving]
    fallback = rom['direct2'][last * size + arriving]
    if method == 'direct2':
        return fallback
    if method == 'sparse':
        return sparse_lookup(early * size + arriving, fallback, rom['sparse'])
    raise ValueError(method)


def generate(prompts, length, predict, draft, lane_counts=None):
    """Batch prompts for replay; count target calls per prompt, not per Python batch."""
    width = prompts.shape[1]
    history = np.zeros((len(prompts), width + length), dtype=int)
    history[:, :width] = prompts
    cursor = np.zeros(len(prompts), int)
    attempts = np.zeros_like(cursor)
    singles = np.zeros_like(cursor)
    accepted = np.zeros_like(cursor)
    prefetched = np.zeros_like(cursor)
    active = np.zeros_like(cursor)
    used = np.zeros_like(cursor)
    if lane_counts is not None and length >= 3:
        prefetched += 1
        active += lane_counts[prompts[:, -2], prompts[:, -1]]
    while np.any(cursor < length):
        batch = np.flatnonzero(cursor < length)
        current = history[batch[:, None], cursor[batch, None] + np.arange(width)]
        single = (cursor[batch] == 0) | (cursor[batch] == length - 1) | (draft is None)
        if single.any():
            positions = batch[single]
            history[positions, width + cursor[positions]] = predict(current[single])
            cursor[positions] += 1
            singles[positions] += 1
        if single.all():
            continue
        positions = batch[~single]
        context = current[~single]
        guess = draft(context)
        if lane_counts is not None:
            remaining = length - cursor[positions]
            first, last, arrived = context[:, -3:].T
            used[positions] += lane_counts[first, last]
            need_reject = remaining >= 3
            need_accept = (remaining >= 4) & ((last != arrived) | (arrived != guess))
            prefetched[positions] += need_reject.astype(int) + need_accept
            active[positions] += (need_reject * lane_counts[last, arrived]
                                  + need_accept * lane_counts[arrived, guess])
        advanced = np.column_stack((context[:, 1:], guess))
        verified, successor = np.split(predict(np.vstack((context, advanced))), 2)
        match = verified == guess
        history[positions, width + cursor[positions]] = verified
        winners = positions[match]
        history[winners, width + cursor[winners] + 1] = successor[match]
        cursor[positions] += 1
        cursor[winners] += 1
        attempts[positions] += 1
        accepted[winners] += 1
    np.testing.assert_array_equal(singles + attempts + accepted, np.full(len(prompts), length))
    if lane_counts is not None and ((prefetched < attempts).any() or (active < used).any()):
        raise ValueError('undercharged prefetch')
    return history[:, width:], dict(singles=singles, attempts=attempts, accepted=accepted,
                                   prefetched=prefetched, active=active, used=used)


def serve(prompts, serial, rom, predict):
    size = len(rom['direct1'])
    differences = rom['late'][:, 1] ^ rom['late'][:, 2]
    lanes = np.unpackbits(differences.astype(np.uint8)[:, None], axis=1).sum(axis=1).astype(int).reshape(size, size)
    for method in ('serial', *METHODS):
        def draft(current):
            return propose(rom, method, current)

        tokens, stats = generate(prompts, serial.shape[1], predict, None if method == 'serial' else draft,
                                 lanes if method == 'difference' else None)
        np.testing.assert_array_equal(tokens, serial)
        for prompt in range(len(prompts)):
            costs = {name: values[prompt] for name, values in stats.items()}
            yield dict(method=method, prompt=prompt, tokens=serial.shape[1], **costs,
                       rejected=costs['attempts'] - costs['accepted'], rounds=costs['singles'] + costs['attempts'],
                       windows=costs['singles'] + 2 * costs['attempts'], mismatches=(tokens[prompt] != serial[prompt]).sum())