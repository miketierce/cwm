"""R148. Cycle-check schedules using only states the fast stream has reached."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_phrase_decode import verify_batch
from analysis.cassette_reuse import CAPACITY, repeat
from analysis.cassette_rom_service import address


METHODS = ('none', 'floyd', 'brent', 'lag9', 'recent', 'tag1', 'tag3', 'memo', 'last_round')
TAGS = {'tag1': 1, 'tag3': 3, 'memo': CONTEXT}


def floyd_meeting(entry, period):
    """First fast index, counting neither the trivial initial tie nor cycle localization."""
    if entry < 0 or period < 1:
        raise ValueError('invalid functional graph')
    return 2 * period * max(1, (entry + period - 1) // period)


def checkpoint(method, position):
    """Candidate state indices, before the call at this position. No future cursor."""
    if position <= 0:
        return ()
    if method == 'floyd':
        return (position // 2,) if position % 2 == 0 else ()
    if method == 'brent':
        return ((1 << (position.bit_length() - 1)) - 1,)
    if method == 'lag9':
        return (position - 9,) if position >= 9 else ()
    if method == 'recent':
        return range(position - 1, max(-1, position - CAPACITY - 1), -1)
    if method == 'none':
        return ()
    raise ValueError(method)


class Watch:
    """The tag can nominate a delay; only a full equality can return one."""

    def __init__(self, method):
        if method not in METHODS:
            raise ValueError(method)
        self.method = method
        self.tag = TAGS.get(method, 0)
        self.index = {}
        self.last_position = -1
        self.queries = 0
        self.comparisons = 0
        self.candidates = 0
        self.writes = 0
        self.aliases = 0

    def check(self, committed):
        position = len(committed) - CONTEXT
        if position <= self.last_position:
            raise ValueError('cursor did not advance')
        if self.tag:
            for earlier in range(max(0, self.last_position), position):
                end = CONTEXT + earlier
                key = tuple(committed[end - self.tag:end])
                self.index[key] = earlier
                self.writes += 1
            candidate = self.index.get(tuple(committed[-self.tag:]))
            choices = () if candidate is None else (candidate,)
        elif self.method == 'last_round':
            choices = (self.last_position,) if self.last_position >= 0 else ()
        else:
            choices = checkpoint(self.method, position)
        self.last_position = position
        self.queries += int(bool(choices) or (position > 0 and self.tag > 0))
        self.candidates += len(choices)
        self.comparisons += len(choices) if self.method != 'memo' else 0
        delay = 0
        for earlier in choices:
            if self.method == 'memo' or np.array_equal(committed[-CONTEXT:], committed[earlier:earlier + CONTEXT]):
                if not delay:
                    delay = position - earlier
            elif self.tag:
                self.aliases += 1
        return delay

    def counts(self):
        return dict(queries=self.queries, comparisons=self.comparisons, candidates=self.candidates,
                    writes=self.writes, aliases=self.aliases, entries=len(self.index))


def fast_stream(prompt, answers, method, batches=None, intermediate=False):
    """Replay committed segments only. Mid-round evidence cannot refund an issued round."""
    watch = Watch(method)
    count = len(answers)
    committed = np.empty(CONTEXT + count, int)
    committed[:CONTEXT] = prompt
    if batches is None:
        batches = np.ones(count, int)
    if min(batches) <= 0 or sum(batches) != count:
        raise ValueError('invalid committed trajectory')
    watch.check(committed[:CONTEXT])
    completed = delay = calls = 0
    meeting = None
    for size in batches:
        begin = completed
        completed += int(size)
        calls += 1
        committed[CONTEXT + begin:CONTEXT + completed] = answers[begin:completed]
        if completed == count:
            break
        first = begin + 1 if intermediate else completed
        for position in range(first, completed + 1):
            delay = watch.check(committed[:CONTEXT + position])
            if delay:
                meeting = position
                break
        if delay:
            committed[CONTEXT + completed:] = repeat(committed[:CONTEXT + completed], delay, count - completed)
            break
    np.testing.assert_array_equal(committed[CONTEXT:], answers)
    return dict(meeting=meeting, delay=delay, paid_ids=completed, copied=count - completed,
                rounds=calls, **watch.counts())


def writer_stream(contexts, answers, method):
    """An external cursor can reuse a past answer but cannot commit the continuation."""
    watch = Watch(method)
    committed = np.r_[contexts[0], contexts[1:, -1]]
    returned = np.empty_like(answers)
    hits = possible = changed = wrong = 0
    example = None
    for position, answer in enumerate(answers):
        delay = watch.check(committed[:CONTEXT + position])
        if not delay:
            returned[position] = answer
            continue
        earlier = position - delay
        returned[position] = returned[earlier]
        hits += 1
        if position + 1 < len(answers):
            possible += 1
            changed += int(contexts[earlier + 1, -1] != contexts[position + 1, -1])
            if answers[earlier + 1] != answers[position + 1]:
                wrong += 1
                if example is None:
                    example = dict(previous=earlier, current=position, delay=delay, answer=answer,
                                   old_input=contexts[earlier + 1, -1], actual_input=contexts[position + 1, -1],
                                   old_next=answers[earlier + 1], actual_next=answers[position + 1])
    np.testing.assert_array_equal(returned, answers)
    return dict(hits=hits, rounds=len(answers) - hits, next_available=possible,
                changed_input=changed, wrong_if_extended=wrong, **watch.counts()), example


def independent(prompts, length, predict):
    """Classic Floyd, with actual model evaluations for both pointers and fast IDs retained."""
    fast, slow = prompts.copy(), prompts.copy()
    output = np.empty((len(prompts), length), int)
    counts = np.zeros(len(prompts), int)
    meets = np.zeros(len(prompts), int)
    for end in range(1, length + 1):
        active = np.flatnonzero(meets == 0)
        if not len(active):
            break
        values = predict(fast[active])
        fast[active] = np.column_stack((fast[active, 1:], values))
        output[active, end - 1] = values
        if end % 2 or end == length:
            continue
        slow[active] = np.column_stack((slow[active, 1:], predict(slow[active])))
        counts[active] += 1
        winners = active[(slow[active] == fast[active]).all(axis=1)]
        for prompt in winners:
            meets[prompt] = end
            output[prompt, end:] = repeat(output[prompt, :end], end // 2, length - end)
    return output, counts, meets


def verified_batches(prompts, length, predict, bank):
    """Record a full physical-word verifier trace. A detector may stop it only between calls."""
    history = np.empty((len(prompts), CONTEXT + length), int)
    history[:, :CONTEXT] = prompts
    cursor = np.zeros(len(prompts), int)
    calls = [[] for _ in prompts]
    last = np.full(len(prompts), -1, int)
    cached = np.empty((len(prompts), bank.shape[1]), int)
    while (cursor < length).any():
        lanes = np.where(cursor == 0, 0, np.minimum(bank.shape[1], length - cursor - 1))
        for count in np.unique(lanes[lanes >= 0]):
            batch = np.flatnonzero(lanes == count)
            contexts = history[batch[:, None], cursor[batch, None] + np.arange(CONTEXT)]
            if count == 0:
                history[batch, CONTEXT + cursor[batch]] = predict(contexts)
                for prompt in batch:
                    calls[prompt].append((1, 0, -1))
                cursor[batch] += 1
                continue
            keys = address(contexts[:, -3:])
            miss = last[batch] != keys
            loaded = batch[miss]
            cached[loaded] = bank[keys[miss]]
            last[loaded] = keys[miss]
            answers, accepted, _ = verify_batch(contexts, cached[batch, :count], predict)
            for offset, prompt in enumerate(batch):
                take = int(accepted[offset]) + 1
                start = CONTEXT + cursor[prompt]
                history[prompt, start:start + take] = answers[offset, :take]
                calls[prompt].append((take, int(count), int(keys[offset]) if miss[offset] else -1))
                cursor[prompt] += take
    return history[:, CONTEXT:], calls


def paid_rounds(calls, stop, probes):
    taken = calls[:stop['rounds']]
    loads = [key for _, _, key in taken if key >= 0]
    submitted = sum(lanes for _, lanes, _ in taken)
    attempts = sum(lanes > 0 for _, lanes, _ in taken)
    if sum(size for size, _, _ in taken) != stop['paid_ids']:
        raise ValueError('unbilled partial batch')
    return dict(submitted=submitted, attempts=attempts, loads=len(loads), indexed=int(probes[loads].sum()),
                discarded=stop['rounds'] + submitted - stop['paid_ids'])