"""R139. Exact draft tags, and matches on the committed stream only."""

from collections import deque
from dataclasses import dataclass

import numpy as np

from analysis.cassette_phrase_decode import verify_batch
from analysis.cassette_rom_service import address


CAPACITY = 16
POLICIES = ('none', 'last', 'serial', 'parallel', 'direct')


class DraftStore:
    """One prompt and one fixed width. Lookup returns (word, comparisons, dependent steps)."""

    def __init__(self, policy):
        if policy not in POLICIES:
            raise ValueError('unknown draft store')
        self.policy = policy
        self.recent = deque(maxlen=1 if policy == 'last' else CAPACITY)
        self.slots = [None] * CAPACITY

    def lookup(self, key):
        if self.policy == 'none':
            return None, 0, 0
        if self.policy == 'direct':
            item = self.slots[key % CAPACITY]
            return (item[1] if item is not None and item[0] == key else None), 1, 1
        if self.policy == 'parallel':
            matches = [word for tag, word in self.recent if tag == key]
            return matches[0] if matches else None, len(self.recent), 1
        for step, (tag, word) in enumerate(self.recent, 1):
            if tag == key:
                return word, step, step
        return None, len(self.recent), max(1, len(self.recent))

    def remember(self, key, word):
        if self.policy == 'none':
            return
        item = (key, np.array(word, copy=True))
        if self.policy == 'direct':
            self.slots[key % CAPACITY] = item
        else:
            self.recent.appendleft(item)


def previous(history, width, policy):
    """Newest exact match in an overlapping history. Returns lag, comparisons and search steps."""
    if policy == 'none':
        return 0, 0, 0
    if policy not in ('serial', 'parallel', 'lag9') or not 0 < width <= len(history):
        raise ValueError('invalid context search')
    count = min(CAPACITY, len(history) - width)
    if policy == 'lag9':
        if count < 9:
            return 0, 0, 0
        equal = np.array_equal(history[-width:], history[-width - 9:-9])
        return 9 if equal else 0, 1, 1
    if not count:
        return 0, 0, 0
    windows = np.lib.stride_tricks.sliding_window_view(history[-width - count:], width)
    if policy == 'parallel':
        matched = np.flatnonzero((windows[:-1] == windows[-1]).all(axis=1))
        return (count - int(matched[-1]) if len(matched) else 0), count, 1
    for lag in range(1, count + 1):
        if np.array_equal(windows[-lag - 1], windows[-1]):
            return lag, lag, lag
    return 0, count, count


def repeat(history, lag, length):
    if not 0 < lag <= len(history) or length < 1:
        raise ValueError('no committed segment')
    return np.resize(history[-lag:], length)


@dataclass(frozen=True)
class Route:
    depth: int
    store: str = 'none'
    state: str = 'none'
    recent: str = 'none'
    bank: bool = True

    @property
    def name(self):
        source = 'word' if self.bank else 'local'
        return f'{source}_{self.depth}_{self.store}_{self.state}_{self.recent}'


def counters():
    return dict(singles=0, attempts=0, submitted=0, accepted=0, discarded=0, copied=0, lag=0,
                loads=0, load_lanes=0, hits=0, fills=0, recent_hits=0, recent_lanes=0, recent_accepted=0,
                store_tests=0, store_steps=0, state_tests=0, state_steps=0, recent_tests=0, recent_steps=0)


def search(history, width, policy, name, counts):
    lag, tests, steps = previous(history, width, policy)
    counts[name + '_tests'] += tests
    counts[name + '_steps'] += steps
    return lag


def proposal(history, lanes, route, store, load, counts, reads):
    lag = search(history, 3, route.recent, 'recent', counts)
    if lag:
        counts['recent_hits'] += 1
        counts['recent_lanes'] += lanes
        return repeat(history, lag, lanes), True
    if not route.bank:
        return None, False
    key = int(address(history[-3:]))
    word, tests, steps = store.lookup(key)
    counts['store_tests'] += tests
    counts['store_steps'] += steps
    miss = word is None
    if miss:
        word = load(key, route.depth)
        if np.shape(word) != (route.depth,):
            raise ValueError('a load must return one whole draft word')
        reads.append(key)
        counts['loads'] += 1
        counts['load_lanes'] += lanes
    else:
        counts['hits'] += 1
    if route.store != 'none' and (miss or route.store in ('serial', 'parallel')):
        store.remember(key, word)
        counts['fills'] += 1
    return word[:lanes], False


def generate(prompts, length, predict, route, load):
    """Use one cold store per prompt. Only already emitted IDs can cause a hit."""
    width = prompts.shape[1]
    if width < 3 or length < 1 or route.depth < 0 or (route.depth == 0 and route.bank):
        raise ValueError('invalid service shape')
    history = np.empty((len(prompts), width + length), int)
    history[:, :width] = prompts
    cursor = np.zeros(len(prompts), int)
    stores = [DraftStore(route.store) for _ in prompts]
    work = [counters() for _ in prompts]
    reads = [[] for _ in prompts]
    while np.any(cursor < length):
        batches = {}
        for prompt in np.flatnonzero(cursor < length):
            start = cursor[prompt]
            committed = history[prompt, :width + start]
            remaining = length - start
            counts = work[prompt]
            lag = search(committed, width, route.state, 'state', counts)
            if lag:
                history[prompt, width + start:] = repeat(committed, lag, remaining)
                counts.update(lag=lag, copied=int(remaining))
                cursor[prompt] = length
                continue
            lanes = min(route.depth, remaining - 1) if start else 0
            word, recent = None, False
            if lanes:
                word, recent = proposal(committed, lanes, route, stores[prompt], load, counts, reads[prompt])
            batches.setdefault(0 if word is None else lanes, []).append((prompt, word, recent))
        for lanes, items in batches.items():
            batch = np.array([prompt for prompt, _, _ in items])
            contexts = history[batch[:, None], cursor[batch, None] + np.arange(width)]
            if not lanes:
                history[batch, width + cursor[batch]] = predict(contexts)
                cursor[batch] += 1
                for prompt in batch:
                    work[prompt]['singles'] += 1
                continue
            guesses = np.stack([word for _, word, _ in items])
            targets, prefix, _ = verify_batch(contexts, guesses, predict)
            for index, (prompt, _, recent) in enumerate(items):
                accepted = int(prefix[index])
                start = width + cursor[prompt]
                history[prompt, start:start + accepted + 1] = targets[index, :accepted + 1]
                cursor[prompt] += accepted + 1
                counts = work[prompt]
                counts['attempts'] += 1
                counts['submitted'] += int(lanes)
                counts['accepted'] += accepted
                counts['discarded'] += int(lanes) - accepted
                counts['recent_accepted'] += accepted * int(recent)
    for counts in work:
        rounds = counts['singles'] + counts['attempts']
        if rounds + counts['accepted'] + counts['copied'] != length:
            raise ValueError('unaccounted target output')
        if counts['loads'] + counts['hits'] + counts['recent_hits'] != counts['attempts']:
            raise ValueError('unaccounted proposal')
        counts.update(rounds=rounds, windows=rounds + counts['submitted'], tokens=length)
    return history[:, width:], work, reads