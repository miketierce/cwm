"""R117. Check consecutive draft errors outside short greedy cycles."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_draft import BASE, CONTEXT, traces
from analysis.cassette_draft_decode import propose
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_return_stress import ROOT


PROTOCOL = ROOT / 'docs/CASSETTE_DRAFT_REBOUND_PROTOCOL.md'


def contrast(hit, following, correction):
    """Standardize both success rates to the correction mix on shared support."""
    support = 1 + int(correction.max())
    misses = np.bincount(correction[~hit], minlength=support)
    hits = np.bincount(correction[hit], minlength=support)
    missed_then_right = np.bincount(correction[~hit & following], minlength=support)
    right_twice = np.bincount(correction[hit & following], minlength=support)
    both = (misses > 0) & (hits > 0)
    overlap = misses[both].sum()
    if not overlap:
        raise ValueError('no common correction support')
    after_miss = following[~hit].mean()
    after_hit = following[hit].mean()
    matched_miss = missed_then_right[both].sum() / overlap
    matched_hit = np.average(right_twice[both] / hits[both], weights=misses[both])
    return dict(requests=len(hit), misses=misses.sum(), missed_again=(~hit & ~following).sum(),
                hits=hits.sum(), right_twice=right_twice.sum(), after_miss=after_miss, after_hit=after_hit,
                difference_pp=100 * (after_miss - after_hit), supported_misses=overlap,
                matched_miss=matched_miss, matched_hit=matched_hit, matched_pp=100 * (matched_miss - matched_hit))


def text_cases(trace, third, rom, method):
    current = np.column_stack((trace.visible[:, -2:], trace.arriving))
    advanced = np.column_stack((current[:, 1:], trace.target))
    hit = propose(rom, method, current) == trace.target
    following = propose(rom, method, advanced) == third
    _, unique = np.unique(trace.visible, axis=0, return_index=True)
    for sample, selected in (('all', slice(None)), ('unique', unique), ('disjoint', slice(None, None, CONTEXT))):
        yield dict(method=method, sample=sample, **contrast(hit[selected], following[selected], trace.target[selected]))


def visited(trace, rom, method):
    prompts = trace.visible[::64]
    serial = np.column_stack((trace.arriving, trace.target)).reshape(len(prompts), -1)
    histories = np.column_stack((prompts, serial))
    contexts = np.lib.stride_tricks.sliding_window_view(histories, CONTEXT, axis=1)
    opportunities = {}
    for prefix, tokens in zip(contexts, serial):
        cursor = 1
        while cursor < len(tokens) - 1:
            state = prefix[cursor]
            accepted = bool(propose(rom, method, state[None])[0] == tokens[cursor])
            next_cursor = cursor + 1 + int(accepted)
            if not accepted and next_cursor < len(tokens) - 1:
                following = propose(rom, method, prefix[next_cursor][None])[0] == tokens[next_cursor]
                opportunities.setdefault(state.tobytes(), []).append(bool(following))
            cursor = next_cursor
    if any(len(set(results)) != 1 for results in opportunities.values()):
        raise ValueError('one visible context produced inconsistent continuations')
    return dict(method=method, eligible=sum(map(len, opportunities.values())),
                repeated_misses=sum(len(results) for results in opportunities.values() if not results[0]),
                distinct=len(opportunities), distinct_missed_again=sum(not results[0] for results in opportunities.values()),
                largest_group=max(map(len, opportunities.values())))


def continuation(base, trace, size):
    import torch

    from analysis.cassette_draft_target import Target

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    target = Target(size)
    with np.load(base / 'target/weights.npz', allow_pickle=False) as weights:
        target.load_state_dict({name: torch.from_numpy(value) for name, value in weights.items()})
    target.eval().requires_grad_(False)
    advanced = np.column_stack((trace.visible[:, 2:], trace.arriving, trace.target))
    with torch.inference_mode():
        answers = [target(torch.from_numpy(advanced[start:start + 256]))[:, -1].argmax(-1).numpy()
                   for start in range(0, len(advanced), 256)]
    return np.concatenate(answers).astype(np.uint8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    folder = base / 'rebound'
    if folder.exists():
        parser.error('use a fresh R116 run')
    prior = base / 'inventory.json'
    manifest = json.loads(prior.read_text())
    for root, section in ((ROOT, 'inputs'), (base, 'outputs')):
        for name, digest in manifest[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R116 file: {name}')
    with np.load(base / 'target/answers.npz', allow_pickle=False) as saved:
        streams = dict(traces(saved))
    with np.load(base / 'draft/rom.npz', allow_pickle=False) as saved:
        rom = dict(saved)
    third = continuation(base, streams['text'], len(rom['direct1']))
    results, visits = [], []
    for method in ('difference', 'sparse'):
        cases = list(text_cases(streams['text'], third, rom, method))
        visit = visited(streams['rollout'], rom, method)
        earlier, = rows(base / 'schedule/totals.csv', method=method, policy='continuous')
        if visit['eligible'] != int(earlier['after_miss']) or visit['repeated_misses'] != int(earlier['missed_again']):
            raise ValueError('changed R116 miss trajectory')
        original, = rows(base / 'draft/quality.csv', stream='text', method='late' if method == 'difference' else method)
        if cases[0]['hits'] != int(original['accepted']):
            raise ValueError('changed text positions')
        results.extend(cases)
        visits.append(visit)
    folder.mkdir(parents=True, exist_ok=False)
    write_table(folder / 'text.csv', results)
    write_table(folder / 'visited.csv', visits)
    np.save(folder / 'third.npy', third, allow_pickle=False)
    sources = [PROTOCOL, Path(__file__), ROOT / 'tests/test_cassette_draft_rebound.py']
    record = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in sources},
                  prior_sha256=file_hash(prior),
                  outputs={name: file_hash(folder / name) for name in ('text.csv', 'visited.csv', 'third.npy')})
    (folder / 'manifest.json').write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
    for row in results + visits:
        print(row)


if __name__ == '__main__':
    main()