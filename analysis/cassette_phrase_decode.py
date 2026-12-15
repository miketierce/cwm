"""R137. Greedy verification of one precompiled word per launch."""

from collections import Counter

import numpy as np

from analysis.cassette_draft_decode import generate
from analysis.cassette_exception import FROZEN, SIZE
from analysis.cassette_exception_holdout import LENGTH, fresh
from analysis.cassette_phrase import DEPTHS
from analysis.cassette_rom_service import address


def verify_batch(current, guesses, predict):
    """Each submitted lane sees only the speculative prefix preceding that lane."""
    width = current.shape[1]
    proposed = np.column_stack((current, guesses))
    windows = np.lib.stride_tricks.sliding_window_view(proposed, width, axis=1)
    target = predict(windows.reshape(-1, width).copy()).reshape(windows.shape[:2])
    prefix = np.logical_and.accumulate(target[:, :-1] == guesses, axis=1)
    return target, prefix.sum(axis=1), windows[:, :-1, -3:]


def generate_words(prompts, length, predict, lookup, depth):
    """Batch independent prompt rounds; no candidate is allowed to read target labels."""
    if length < 1 or depth < 1 or prompts.shape[1] < 3:
        raise ValueError('invalid sequence length, draft width or context')
    width = prompts.shape[1]
    history = np.zeros((len(prompts), width + length), dtype=int)
    history[:, :width] = prompts
    history[:, width] = predict(history[:, :width].copy())
    cursor = np.ones(len(prompts), int)
    singles = np.ones_like(cursor)
    trials = []
    while (cursor < length).any():
        lanes = np.minimum(depth, length - cursor - 1)
        for count in np.unique(lanes[lanes >= 0]):
            batch = np.flatnonzero(lanes == count)
            current = history[batch[:, None], cursor[batch, None] + np.arange(width)]
            if count == 0:
                history[batch, width + cursor[batch]] = predict(current)
                singles[batch] += 1
                cursor[batch] += 1
                continue
            keys = address(current[:, -3:])
            words, branches = lookup(keys)
            if words.shape != (len(batch), depth):
                raise ValueError('one complete word required per proposal')
            guesses = words[:, :count]
            target, accepted, inputs = verify_batch(current, guesses, predict)
            for position, prompt in enumerate(batch):
                start = cursor[prompt]
                take = int(accepted[position]) + 1
                history[prompt, width + start:width + start + take] = target[position, :take]
                trials.append(dict(prompt=int(prompt), start=int(start), key=int(keys[position]),
                                   branch=int(branches[position]), submitted=int(count), accepted=take - 1,
                                   guesses=guesses[position].copy(), targets=target[position].copy(),
                                   inputs=inputs[position].copy()))
                cursor[prompt] += take
    np.testing.assert_array_equal(cursor, length)
    return history[:, width:], singles, trials


def work(singles, trials, length, depth):
    attempts = len(trials)
    submitted = sum(item['submitted'] for item in trials)
    hits = sum(item['accepted'] for item in trials)
    rounds = int(np.sum(singles)) + attempts
    tokens = np.size(singles) * length
    if rounds + hits != tokens:
        raise ValueError('unaccounted target outputs')
    return dict(tokens=tokens, singles=int(np.sum(singles)), attempts=attempts, submitted=submitted,
                unsubmitted=depth * attempts - submitted, accepted=hits, discarded=submitted - hits,
                rounds=rounds, windows=rounds + submitted, wrong=0)


def lanes(trials, depth, base):
    for source, group in (('all', trials), ('exception', [item for item in trials if item['branch'] >= 0]),
                          ('ordinary', [item for item in trials if item['branch'] < 0])):
        if not group:
            continue
        for lane in range(depth):
            sent = [item for item in group if item['submitted'] > lane]
            reached = [item for item in sent if item['accepted'] >= lane]
            correct = [item for item in reached if item['accepted'] > lane]
            overrides = [item for item in reached if item['guesses'][lane] != base[int(address(item['inputs'][lane])) % SIZE ** 2]]
            yield dict(source=source, lane=lane + 1, launches=len(group), submitted=len(sent), reached=len(reached),
                       accepted=len(correct), rejected=len(reached) - len(correct), off_path=len(sent) - len(reached),
                       overrides=len(overrides), accepted_overrides=sum(item['accepted'] > lane for item in overrides))


def replay_target(alphabet):
    import torch

    from analysis.cassette_draft_target import Target

    visible, groups, _ = fresh(alphabet)
    _, first = np.unique(groups, return_index=True)
    prompts = visible[first]
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    target = Target(SIZE)
    with np.load(FROZEN / 'target/weights.npz', allow_pickle=False) as weights:
        target.load_state_dict({name: torch.from_numpy(value) for name, value in weights.items()})
    target.eval().requires_grad_(False)

    @torch.inference_mode()
    def predict(context):
        return target(torch.from_numpy(context))[:, -1].argmax(-1).numpy()

    serial, _ = generate(prompts, LENGTH, predict, None)
    return prompts, serial, predict


def base_words(base):
    values = np.empty((len(base), max(DEPTHS)), np.uint8)
    suffix = np.arange(len(base))
    for lane in values.T:
        lane[:] = base[suffix]
        suffix = (suffix % SIZE) * SIZE + lane
    return values


def lookup(method, depth, bank, branch, ordinary, simple):
    def read(keys):
        if method == 'full':
            return bank[keys, :depth], branch[keys]
        table = ordinary if method == 'ordinary' else simple
        return table[keys % len(table), :depth], np.full(len(keys), -1)
    return read


def recurrence(contexts, serial):
    """Diagnostic only. A short recurring suffix is not necessarily a repeated target state."""
    for prompt, (states, tokens) in enumerate(zip(contexts, serial)):
        seen = {}
        start = repeat = None
        for offset, state in enumerate(states):
            identity = state.tobytes()
            if identity in seen:
                start, repeat = seen[identity], offset
                break
            seen[identity] = offset
        tail = tokens[-48:]
        period = next((size for size in range(1, len(tail) // 2 + 1)
                       if np.array_equal(tail[size:], tail[:-size])), None)
        yield dict(prompt=prompt, repeated_at=repeat, previous=start, period=repeat - start if repeat else None,
                   tail_period=period, generated=' '.join(map(str, tokens)))


def audit_path(contexts, serial, direct, groups, depth):
    """Walk only the serial path, independent of the verifier's off-path labels."""
    populations = {name: [] for name in ('first', 'new_key', 'repeated_key', 'modal_key', 'other_keys')}
    modal, _ = Counter(item['key'] for group in groups for item in group).most_common(1)[0]
    for states, answers, trials in zip(contexts, serial, groups):
        ids = address(states[:-1, -3:])
        valid = direct[ids] == answers
        previous = set()
        cursor = 1
        for item in trials:
            count = min(depth, len(answers) - cursor - 1)
            errors = np.flatnonzero(~valid[cursor:cursor + count])
            prefix = int(errors[0]) if len(errors) else count
            if (item['start'], item['key'], item['submitted'], item['accepted']) != (cursor, ids[cursor], count, prefix):
                raise ValueError('serial walk disagrees with speculative prefix')
            if cursor == 1:
                populations['first'].append(item)
            key = item['key']
            populations['repeated_key' if key in previous else 'new_key'].append(item)
            populations['modal_key' if key == modal else 'other_keys'].append(item)
            previous.add(key)
            cursor += prefix + 1
        if cursor not in (len(answers) - 1, len(answers)):
            raise ValueError('unverified positions')
    for name, items in populations.items():
        returned = 0
        for item in items:
            stop = item['start'] + item['accepted'] + 1
            returned += int(address(contexts[item['prompt'], stop, -3:]) == item['key'])
        yield dict(depth=depth, population=name, most_common_key=modal, attempts=len(items),
                   distinct_keys=len({item['key'] for item in items}), submitted=sum(item['submitted'] for item in items),
                   accepted=sum(item['accepted'] for item in items), multiple=sum(item['accepted'] >= 2 for item in items),
                   all_lanes=sum(item['accepted'] == depth for item in items), returned_to_key=returned,
                   exception_starts=sum(item['branch'] >= 0 for item in items),
                   exception_multiple=sum(item['branch'] >= 0 and item['accepted'] >= 2 for item in items))


def replay(alphabet, rom, bank, branch, ordinary, index):
    prompts, serial, predict = replay_target(alphabet)
    simple = base_words(rom['direct2'])
    contexts = np.lib.stride_tricks.sliding_window_view(np.column_stack((prompts, serial)), prompts.shape[1], axis=1)
    direct = np.tile(rom['direct2'], SIZE)
    direct[rom['sparse'][:, 0]] = rom['sparse'][:, 1]
    files = dict(verification=[], prompts=[], lanes=[], examples=[], visits=[], cycles=list(recurrence(contexts, serial)))
    for method in ('full', 'base', 'ordinary'):
        for depth in DEPTHS:
            label = dict(method=method, depth=depth)
            read = lookup(method, depth, bank, branch, ordinary, simple)
            tokens, singles, trials = generate_words(prompts, LENGTH, predict, read, depth)
            np.testing.assert_array_equal(tokens, serial)
            by_prompt = [[] for _ in prompts]
            for trial in trials:
                by_prompt[trial['prompt']].append(trial)
            for prompt, group in enumerate(by_prompt):
                measures = work(singles[prompt], group, LENGTH, depth)
                probes = 0
                if method == 'full':
                    inputs = np.stack([trial['inputs'][0] for trial in group])
                    probes = int(index.query(inputs)[1].sum())
                files['prompts'].append(dict(**label, prompt=prompt, **measures, probes=probes))
            totals = work(singles, trials, LENGTH, depth)
            counts = [item for item in files['prompts'] if item['method'] == method and item['depth'] == depth]
            if any(sum(item[name] for item in counts) != value for name, value in totals.items()):
                raise ValueError('per-prompt work mismatch')
            files['verification'].append(dict(**label, **totals, probes=sum(item['probes'] for item in counts),
                                              multiple=sum(item['accepted'] >= 2 for item in trials),
                                              later=sum(max(0, item['accepted'] - 1) for item in trials),
                                              complete=sum(item['accepted'] == item['submitted'] for item in trials)))
            files['lanes'].extend(dict(**label, **item) for item in lanes(trials, depth, rom['direct2']))
            if method == 'full':
                files['visits'].extend(audit_path(contexts, serial, direct, by_prompt, depth))
                for fired in (False, True):
                    for passed in (False, True):
                        sample = next((item for item in trials if (item['branch'] >= 0) == fired
                                       and item['submitted'] == depth and (item['accepted'] == depth) == passed), None)
                        if sample is not None:
                            record = {name: sample[name] for name in ('prompt', 'start', 'key', 'branch', 'accepted')}
                            files['examples'].append(dict(depth=depth, **record, guesses=' '.join(map(str, sample['guesses'])),
                                                          targets=' '.join(map(str, sample['targets']))))
    return files