"""R143. Speculate about the writer, but cache only exact target answers."""

from collections import deque
from dataclasses import dataclass

import numpy as np

from analysis.cassette_phrase import DEPTHS
from analysis.cassette_phrase_decode import verify_batch
from analysis.cassette_reuse import CAPACITY, repeat
from analysis.cassette_rom_service import address


class Pending:
    """One most recently issued speculative path, not a range of known future input."""

    def __init__(self, context, guesses, answers, accepted, keep_rejected):
        if len(answers) != len(guesses) + 1 or not 0 <= accepted <= len(guesses):
            raise ValueError('mismatched speculation')
        limit = len(guesses) if keep_rejected else accepted
        self.context = context.copy()
        self.guesses = guesses[:limit].copy()
        self.answers = answers[1:limit + 1].copy()
        self.accepted = accepted
        self.used = 0

    def consume(self, current):
        if self.used >= len(self.guesses):
            return None
        self.context[:-1] = self.context[1:]
        self.context[-1] = self.guesses[self.used]
        if not np.array_equal(current, self.context):
            self.used = len(self.guesses)
            return None
        answer = int(self.answers[self.used])
        self.used += 1
        return answer, self.used > self.accepted


def issue(current, guesses, predict, keep_rejected):
    answers, accepted, _ = verify_batch(current, guesses, predict)
    pending = [Pending(context, word, values, prefix, keep_rejected)
               for context, word, values, prefix in zip(current, guesses, answers, accepted)]
    return answers, accepted, pending


@dataclass(frozen=True)
class Policy:
    source: str = 'single'
    depth: int = 0
    keep: bool = True
    memo: str = 'none'

    @property
    def name(self):
        label = self.source if not self.depth else f'{self.source}_{self.depth}'
        return label + ('' if self.keep else '_prune') + ('' if self.memo == 'none' else '_' + self.memo)

    @property
    def suffix(self):
        return {'echo3': 3, 'echo8': 8}.get(self.source, 0)

    @property
    def bank(self):
        return self.source in ('word', 'gate')


def policies():
    for memo in ('none', 'recent', 'block'):
        yield Policy(memo=memo)
    for depth in DEPTHS:
        for source in ('word', 'gate', 'base', 'echo3', 'echo8'):
            yield Policy(source, depth)
        for source in ('word', 'echo8'):
            yield Policy(source, depth, keep=False)
        yield Policy('echo8', depth, memo='block')


class Cursor:
    """One cold block. Only the current context, remaining length and earlier calls are visible."""

    def __init__(self, policy, width, requests):
        self.policy = policy
        self.pending = None
        self.history = np.empty(width + requests - 1, dtype=int)
        self.seen = {}
        self.memo = {}
        self.recent = deque(maxlen=CAPACITY)
        self.position = 0
        self.requests = requests

    def request(self, context, load, log):
        policy = self.policy
        position = self.position
        self.position += 1
        lanes = min(policy.depth, self.requests - self.position)
        suffix = policy.suffix
        prior = None
        if suffix:
            past = self.history[:len(context) + position]
            if position == 0:
                past[:] = context
            else:
                past[-1] = context[-1]
            tag = bytes(context[-suffix:].astype(np.uint8))
            prior = self.seen.get(tag)
            self.seen[tag] = position
        if self.pending is not None:
            log['tested'] = 1
            hit = self.pending.consume(context)
            if hit is not None:
                answer, rejected = hit
                log.update(used=1, rejected=int(rejected), lane=self.pending.used)
                if self.pending.used == len(self.pending.guesses):
                    self.pending = None
                return answer, None
            self.pending = None
        if policy.memo != 'none':
            identity = bytes(context.astype(np.uint8))
            if policy.memo == 'recent':
                log['memo_tests'] = len(self.recent)
                answer = next((value for key, value in reversed(self.recent) if key == identity), None)
            else:
                log['memo_tests'] = 1
                answer = self.memo.get(identity)
            log['memo_query'] = 1
            if answer is not None:
                log['memo_hit'] = 1
                return answer, None
        if not lanes:
            return None, None
        if suffix:
            if prior is None:
                return None, None
            log['lag'] = position - prior
            return None, repeat(past, position - prior, lanes)
        key = int(address(context[-3:]))
        word, fired = load(key, policy)
        log.update(loaded=1, key=key, override=int(fired))
        if policy.source == 'gate' and not fired:
            return None, None
        return None, word[:lanes]

    def commit(self, context, answer):
        if self.policy.memo == 'recent':
            self.recent.append((bytes(context.astype(np.uint8)), answer))
        elif self.policy.memo == 'block':
            self.memo[bytes(context.astype(np.uint8))] = answer


FIELDS = ('used', 'rejected', 'tested', 'lane', 'loaded', 'override', 'memo_query', 'memo_tests', 'memo_hit',
          'lag', 'key', 'submitted', 'accepted', 'first', 'answer')


def serve(contexts, policy, predict, load):
    """One chronological step per stream. Batch only different streams at that step."""
    blocks, requests, width = contexts.shape
    controllers = [Cursor(policy, width, requests) for _ in range(blocks)]
    trace = {field: np.zeros((blocks, requests), dtype=int) for field in FIELDS}
    for position in range(requests):
        current = contexts[:, position, :]
        logs = [{} for _ in controllers]
        batches = {}
        for block, controller in enumerate(controllers):
            answer, guesses = controller.request(current[block], load, logs[block])
            if answer is not None:
                logs[block]['answer'] = answer
                continue
            count = 0 if guesses is None else len(guesses)
            batches.setdefault(count, []).append((block, guesses))
        for count, items in batches.items():
            batch = np.array([block for block, _ in items])
            if not count:
                for block, value in zip(batch, predict(current[batch])):
                    logs[block]['answer'] = int(value)
                continue
            words = np.stack([guesses for _, guesses in items])
            values, accepted, pending = issue(current[batch], words, predict, policy.keep)
            for index, block in enumerate(batch):
                logs[block].update(answer=int(values[index, 0]), first=int(words[index, 0]),
                                   submitted=count, accepted=int(accepted[index]))
                if len(pending[index].guesses):
                    controllers[block].pending = pending[index]
        for block, record in enumerate(logs):
            controllers[block].commit(current[block], record['answer'])
            for field, value in record.items():
                trace[field][block, position] = value
    return trace