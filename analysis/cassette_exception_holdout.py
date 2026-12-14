"""R118. Score frozen exception detectors on previously unscored blocks and greedy prompts."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from analysis.cassette_draft import CONTEXT, ROOT, contexts, corpus
from analysis.cassette_draft_decode import generate, propose
from analysis.cassette_exception import FROZEN, HOLDOUT, OUTPUT, SIZE, frozen, lookup, verify_prior
from analysis.cassette_exception_cost import ledger
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash


BLOCK = 512
BOOTSTRAPS = 2000
SEED = 20270614
LENGTH = 64


@dataclass(frozen=True)
class Policy:
    name: str
    stage: int = -1
    detector: object = None

    def predict(self, rom, program, triples):
        if self.name == 'base':
            return propose(rom, 'direct2', triples), np.zeros(len(triples), bool)
        if self.name == 'sparse':
            values = propose(rom, 'sparse', triples)
            return values, values != propose(rom, 'direct2', triples)
        return lookup(rom, program, self.detector, triples)


def locked(base):
    verify_prior()
    folder = base / 'mechanism'
    manifest = json.loads((folder / 'manifest.json').read_text())
    for root, section in ((ROOT, 'inputs'), (folder, 'outputs')):
        for name, digest in manifest[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed study dependency: {name}')
    alphabet, rom, programs = frozen()
    if np.any(rom['direct2'][rom['sparse'][:, 0] % SIZE ** 2] == rom['sparse'][:, 1]):
        raise ValueError('a stored override is identical to the default')
    settings = {item['path']: item for item in rows(folder / 'settings.csv')}
    policies = [Policy('base'), Policy('sparse')]
    tones = rows(folder / 'tones.csv')
    for name, stage in dict.fromkeys((row['path'], int(row['stage'])) for row in tones):
        if stage == 2 and name not in settings:
            continue
        group = [row for row in tones if (row['path'], row['stage']) == (name, str(stage))]
        np.testing.assert_array_equal([int(row['symbol']) for row in group], np.arange(SIZE))
        detected = np.array([bool(int(row['detected'])) for row in group])
        if name in settings:
            setting = settings[name]
            mv = np.array([float(row['amplitude']) for row in group])
            compare = (mv - float(setting['threshold_mv'])) * int(setting['polarity']) > 0
            np.testing.assert_array_equal(compare, detected)
        policies.append(Policy(name, stage, detected))
    return alphabet, rom, programs, policies


def encode(text, alphabet):
    clean = re.sub(rb'[^' + re.escape(alphabet.tobytes()) + rb']+', b' ', text)
    symbols = np.frombuffer(clean, dtype=np.uint8)
    indices = np.searchsorted(alphabet, symbols)
    np.testing.assert_array_equal(alphabet[indices], symbols)
    return indices


def identities(windows):
    return np.ascontiguousarray(windows, dtype=np.uint8).view(f'V{CONTEXT}').ravel()


def partition(tokens, prior):
    count = len(tokens) // BLOCK
    blocks = tokens[:count * BLOCK].reshape(count, BLOCK)
    windows = np.lib.stride_tricks.sliding_window_view(blocks, CONTEXT, axis=1).reshape(-1, CONTEXT)
    groups = np.repeat(np.arange(count), BLOCK - CONTEXT + 1)
    keep = ~np.isin(identities(windows), prior)
    if not keep.any():
        raise ValueError('no new contexts')
    return windows[keep], groups[keep], dict(symbols=len(tokens), blocks=count, trimmed=len(tokens) % BLOCK,
                                             excluded=int((~keep).sum()), retained=int(keep.sum()))


def fresh(alphabet):
    _, original = corpus()
    with np.load(FROZEN / 'target/answers.npz', allow_pickle=False) as saved:
        starts = contexts(original[-1])[saved['starts']]
        generated = np.column_stack((starts, saved['rollout'].reshape(len(starts), -1)))
    previous = np.concatenate((identities(contexts(np.concatenate(original))),
                               identities(np.lib.stride_tricks.sliding_window_view(generated, CONTEXT, axis=1))))
    return partition(encode(HOLDOUT.read_bytes(), alphabet), previous)


def weights(visible, triples):
    yield 'frequency', np.ones(len(visible))
    for unit, keys in (('context', identities(visible)), ('triple', triples @ np.array([SIZE ** 2, SIZE, 1]))):
        _, inverse, counts = np.unique(keys, return_inverse=True, return_counts=True)
        yield unit, 1. / counts[inverse]


def resample(groups):
    _, index = np.unique(groups, return_inverse=True)
    count = int(index.max()) + 1
    rng = np.random.default_rng(SEED)
    draws = rng.multinomial(count, np.full(count, 1 / count), size=BOOTSTRAPS)
    return index, draws


def interval(numerator, denominator, draws):
    ratios = (draws @ numerator) / (draws @ denominator)
    return np.quantile(ratios, [.025, .975])


def evaluate(visible, groups, pairs, rom, programs, policies):
    triples = np.column_stack((visible[:, -2:], pairs[:, 0]))
    target = pairs[:, 1]
    base = propose(rom, 'direct2', triples)
    baseline = base == target
    full = propose(rom, 'sparse', triples)
    keys = triples @ np.array([SIZE ** 2, SIZE, 1])
    block, draws = resample(groups)
    units = list(weights(visible, triples))
    quality, errors = [], []
    for policy in policies:
        program = programs[policy.stage % 2]
        predicted, fired = policy.predict(rom, program, triples)
        wanted = keys == program['key'] if policy.stage >= 0 else full != base
        hit = predicted == target
        delta = hit.astype(int) - baseline
        identity = dict(path=policy.name, stage=policy.stage)
        for unit, weight in units:
            total = np.bincount(block, weight)
            accepted = np.bincount(block, weight * hit)
            gain = np.bincount(block, weight * delta)
            lower, upper = interval(accepted, total, draws)
            low_gain, high_gain = interval(gain, total, draws)
            quality.append(dict(**identity, weighting=unit, units=round(total.sum()),
                                agreement=accepted.sum() / total.sum(), low=lower, high=upper,
                                gain_pp=100 * gain.sum() / total.sum(), low_pp=100 * low_gain, high_pp=100 * high_gain))
        false = fired & ~wanted
        errors.append(dict(**identity, requests=len(keys), positives=wanted.sum(), missed=(wanted & ~fired).sum(),
                           fired=fired.sum(), false=false.sum(), false_nonkey=(false & (base == full)).sum(),
                           false_other=(false & (base != full)).sum(), wrong_value_on_key=(wanted & fired & (predicted != full)).sum(),
                           wrong_corrections=(fired & (predicted != full)).sum(), rejected_corrections=(fired & ~hit).sum(),
                           rescued=(delta > 0).sum(), spoiled=(delta < 0).sum(), accepted=hit.sum()))
    return quality, errors


def search_reads(entries, keys):
    """Charge a sorted lower-bound search, retaining the last upper candidate for equality."""
    lower = np.zeros(len(keys), int)
    upper = np.full(len(keys), len(entries))
    reads = 0
    while (lower < upper).any():
        active = np.flatnonzero(lower < upper)
        middle = (lower[active] + upper[active]) // 2
        less = entries[middle, 0] < keys[active]
        lower[active[less]] = middle[less] + 1
        upper[active[~less]] = middle[~less]
        reads += len(active)
    np.testing.assert_array_equal(lower, np.searchsorted(entries[:, 0], keys))
    return reads


def verification(prompts, predict, rom, programs, policies):
    serial, _ = generate(prompts, LENGTH, predict, None)
    _, draws = resample(np.arange(len(prompts)))
    for policy in [Policy('serial'), *policies]:
        program = programs[policy.stage % 2]
        requests = []

        def draft(current):
            triples = current[:, -3:]
            requests.append(triples.copy())
            return policy.predict(rom, program, triples)[0]

        tokens, counts = generate(prompts, LENGTH, predict, None if policy.name == 'serial' else draft)
        np.testing.assert_array_equal(tokens, serial)
        singles, attempts, accepted = (counts[field] for field in ('singles', 'attempts', 'accepted'))
        if requests:
            triples = np.vstack(requests)
            suffix = triples[:, 1] * SIZE + triples[:, 2]
            keys = triples[:, 0] * SIZE ** 2 + suffix
            if len(keys) != attempts.sum():
                raise ValueError('lost a speculative request')
            enabled = int(np.count_nonzero(suffix == program['row'])) if policy.stage >= 0 else 0
            probes = search_reads(rom['sparse'], keys) if policy.name == 'sparse' else 0
            if policy.stage >= 0:
                packed = np.packbits(policy.detector, bitorder='little')
                bits = ((packed[triples[:, 0] // 8] >> (triples[:, 0] % 8)) & 1).astype(bool)
                digital = np.where((suffix == program['row']) & bits, program['correction'], rom['direct2'][suffix])
                np.testing.assert_array_equal(digital, policy.predict(rom, program, triples)[0])
        else:
            enabled = probes = 0
        rounds = singles + attempts
        lower, upper = interval(rounds, np.full(len(rounds), LENGTH), draws)
        yield dict(path=policy.name, stage=policy.stage, prompts=len(prompts), tokens=tokens.size,
                   singles=int(singles.sum()), attempts=int(attempts.sum()), accepted=int(accepted.sum()),
                   discarded=int((attempts - accepted).sum()), rounds=int(rounds.sum()),
                   windows=int((singles + 2 * attempts).sum()), wrong=int(np.count_nonzero(tokens != serial)),
                   enabled=enabled, probes=probes, rounds_per_token=rounds.sum() / tokens.size,
                   low=lower, high=upper, pair_limit=1 + accepted.sum() / attempts.sum() if attempts.any() else None)


def inference(visible, groups, rom, programs, policies):
    import torch

    from analysis.cassette_draft_target import Target, greedy

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    target = Target(SIZE)
    with np.load(FROZEN / 'target/weights.npz', allow_pickle=False) as saved:
        target.load_state_dict({key: torch.from_numpy(value) for key, value in saved.items()})
    target.eval().requires_grad_(False)

    def predict(inputs):
        return target(torch.from_numpy(inputs))[:, -1].argmax(-1).numpy()

    with torch.inference_mode():
        batches = [greedy(target, torch.from_numpy(visible[start:start + 256]))[1].numpy()
                   for start in range(0, len(visible), 256)]
        pairs = np.concatenate(batches)
        _, first = np.unique(groups, return_index=True)
        prompts = visible[first]
        np.testing.assert_array_equal(predict(prompts), pairs[first, 0])
        verified = list(verification(prompts, predict, rom, programs, policies))
    return pairs, verified


def example_queries(base, rom, programs, policies):
    with np.load(FROZEN / 'target/answers.npz', allow_pickle=False) as saved:
        pairs = saved['compilation'].astype(int)
    visible = contexts(corpus()[1][1])
    triples = np.column_stack((visible[:, -2:], pairs[:, 0]))
    keys = triples @ np.array([SIZE ** 2, SIZE, 1])
    table = rows(base / 'mechanism/tones.csv')
    for policy in policies:
        if policy.name not in ('enrolled', 'nominal'):
            continue
        program = programs[policy.stage % 2]
        for requested in programs:
            index = int(np.flatnonzero(keys == requested['key'])[0])
            triple = triples[index:index + 1]
            tone, = [row for row in table if row['path'] == policy.name and int(row['stage']) == policy.stage
                     and int(row['symbol']) == triple[0, 0]]
            draft, fired = policy.predict(rom, program, triple)
            target = pairs[index, 1]
            yield dict(path=policy.name, stage=policy.stage, compilation_index=index, key=keys[index],
                       first=triple[0, 0], second=triple[0, 1], arriving=triple[0, 2],
                       command_hz=tone['command_hz'], amplitude_mv=tone['amplitude'], fired=int(fired[0]),
                       draft=draft[0], sparse=propose(rom, 'sparse', triple)[0], verified=target,
                       discard_successor=int(draft[0] != target))


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    folder = base / 'service'
    if folder.exists() or (base / 'inventory.json').exists():
        parser.error('use a fresh R118 run')
    alphabet, rom, programs, policies = locked(base)
    examples = list(example_queries(base, rom, programs, policies))
    visible, groups, details = fresh(alphabet)
    pairs, verified = inference(visible, groups, rom, programs, policies)
    quality, errors = evaluate(visible, groups, pairs, rom, programs, policies)
    costs = list(ledger(verified))
    files = dict(quality=quality, errors=errors, verified=verified, costs=costs, examples=examples)
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / (name + '.csv'), records)
    np.save(folder / 'greedy_pairs.npy', pairs.astype(np.uint8), allow_pickle=False)
    mechanism = base / 'mechanism/manifest.json'
    manifest = json.loads(mechanism.read_text())
    sources = [Path(__file__), ROOT / 'analysis/cassette_exception_cost.py',
               ROOT / 'docs/CASSETTE_EXCEPTION_ACCOUNTING.md', ROOT / 'tests/test_cassette_exception_holdout.py']
    manifest['inputs'].update({str(path.relative_to(ROOT)): file_hash(path) for path in sources})
    outputs = {'mechanism/' + name: digest for name, digest in manifest['outputs'].items()}
    outputs['mechanism/manifest.json'] = file_hash(mechanism)
    for path in sorted(folder.iterdir()):
        outputs[str(path.relative_to(base))] = file_hash(path)
    manifest.update(outputs=outputs, torch=torch.__version__, numpy=np.__version__, bootstrap_seed=SEED,
                    bootstraps=BOOTSTRAPS, block_size=BLOCK, prompt_length=CONTEXT, emitted=LENGTH, **details)
    (base / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('inputs/outputs', len(manifest['inputs']), len(outputs), details)
    for row in quality:
        if row['weighting'] == 'frequency':
            print(row['path'], row['stage'], 'agreement, gain pp [95%]',
                  *[round(float(row[key]), 5) for key in ('agreement', 'gain_pp', 'low_pp', 'high_pp')])
    print('greedy outputs per method', verified[0]['tokens'], 'mismatches', sum(row['wrong'] for row in verified))


if __name__ == '__main__':
    main()