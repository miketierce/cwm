"""R111-R113. Compare a frozen late-choice draft with direct and compact ROMs."""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_draft import BASE, compile_tables, key, route, traces
from analysis.cassette_draft_decode import serve
from analysis.cassette_execution_report import rows as read_rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_return_stress import BASE as PRIOR, ROOT
from simulations.cassette_join import HOLD, QUIET, START, TOGGLE


BITS = 7
SHUFFLE = 20270514
POSITIONS = np.arange(BITS)


def dictionary(rows):
    masks = rows[:, 1] ^ rows[:, 2]
    benefit = np.bincount(masks, weights=rows[:, 4], minlength=1 << BITS)
    order = np.argsort(-benefit[1:], kind='stable')[:BITS] + 1
    return np.r_[0, order]


def pack(rows, masks):
    """Encode unsupported exceptions as unconditional predictions, never drop a request."""
    lookup = np.zeros(1 << BITS, int)
    lookup[masks] = np.arange(len(masks))
    index = lookup[rows[:, 1] ^ rows[:, 2]]
    base = np.where(index, rows[:, 1], rows[:, 3])
    return np.column_stack((rows[:, 0], base, index))


def select(packed, masks, arriving):
    trigger, base, index = packed.T
    return base ^ np.where(arriving == trigger, masks[index], 0)


def relative(rows, size):
    masks = np.stack([dictionary(rows[rows[:, 1] == normal]) for normal in range(size)])
    table = np.empty((len(rows), 3), int)
    for normal, group in enumerate(masks):
        selected = rows[:, 1] == normal
        table[selected] = pack(rows[selected], group)
    return table, masks


def payloads(size):
    total = size ** 2
    compact = total * (2 * BITS + 3)
    relative_bits = compact + size * BITS ** 2
    override = (size ** 3 - 1).bit_length() + BITS
    slots = (relative_bits - total * BITS) // override
    return dict(blind=total * BITS, blind3=size * total * BITS, late=total * 3 * BITS, fixed=compact,
                learned=compact + BITS ** 2, relative=relative_bits, direct1=size * BITS, direct2=total * BITS,
                direct3=size * total * BITS, sparse=total * BITS + slots * override)


def overrides(trace, tables):
    size = len(tables['direct1'])
    early = key(trace.visible, size)
    full = early * size + trace.arriving
    plain = tables['direct2'][full % size ** 2]
    improved = tables['direct3'][early, trace.arriving]
    gain = (improved == trace.target).astype(int) - (plain == trace.target)
    benefits = np.bincount(full, weights=gain, minlength=size ** 3)
    bits = payloads(size)
    capacity = (bits['sparse'] - bits['direct2']) // ((size ** 3 - 1).bit_length() + BITS)
    order = np.argsort(-benefits, kind='stable')[:capacity]
    keys = np.sort(order[benefits[order] > 0])
    return np.column_stack((keys, tables['direct3'].ravel()[keys]))


def sparse_lookup(keys, fallback, entries):
    results = fallback.copy()
    if len(entries):
        indices = np.minimum(np.searchsorted(entries[:, 0], keys), len(entries) - 1)
        matched = entries[indices, 0] == keys
        results[matched] = entries[indices[matched], 1]
    return results


def followups(trace, tables, relative_rows, masks, entries):
    size = len(tables['direct1'])
    early = key(trace.visible, size)
    trigger, normal, index = relative_rows[early].T
    selected = normal ^ np.where(trace.arriving == trigger, masks[normal, index], 0)
    full = early * size + trace.arriving
    fallback = tables['direct2'][full % size ** 2]
    return dict(relative=selected, sparse=sparse_lookup(full, fallback, entries))


def shuffled(indices, arriving):
    order = indices.argsort(kind='stable')
    breaks = np.flatnonzero(np.diff(indices[order])) + 1
    rng = np.random.default_rng(SHUFFLE)
    moved = arriving.copy()
    for group in np.split(order, breaks):
        moved[group] = rng.permutation(arriving[group])
    return moved


def proposals(trace, tables, masks, packed):
    visible, arriving, _ = trace
    size = len(tables['direct1'])
    early = key(visible, size)
    rows = tables['rows'][early]
    selected = route(rows, arriving)
    digital = rows[:, 1] ^ np.where(arriving == rows[:, 0], rows[:, 1] ^ rows[:, 2], 0)
    np.testing.assert_array_equal(digital, selected)
    answers = dict(blind=rows[:, 3], blind3=tables['blind3'][visible[:, -3] * size ** 2 + early],
                   late=selected, shuffled=route(rows, shuffled(early, arriving)),
                   direct1=tables['direct1'][arriving], direct2=tables['direct2'][visible[:, -1] * size + arriving],
                   direct3=tables['direct3'][early, arriving])
    for name, table in packed.items():
        answers[name] = select(table[early], masks[name], arriving)
    return answers


def score(name, trace, tables, answers):
    visible, arriving, target = trace
    early = key(visible, len(tables['direct1']))
    rows = tables['rows'][early]
    blind = answers['blind'] == target
    either = (rows[:, 1] == target) | (rows[:, 2] == target)
    _, unique = np.unique(visible, axis=0, return_index=True)
    for method, proposed in answers.items():
        accepted = proposed == target
        verified = np.where(accepted, proposed, target)
        np.testing.assert_array_equal(verified, target)
        recovered = (accepted & ~blind).sum()
        broken = (~accepted & blind).sum()
        yield dict(stream=name, method=method, requests=len(target), accepted=accepted.sum(),
                   acceptance=accepted.mean(), rescued=recovered, spoiled=broken, gain_pp=100 * (recovered - broken) / len(target),
                   rejected=(~accepted).sum(), wrong_after_check=(verified != target).sum(),
                   unique=len(unique), unique_hits=accepted[unique].sum(), unique_acceptance=accepted[unique].mean(),
                   unseen=(~tables['seen'][early]).sum(), pair_ceiling=either.sum(),
                   distinct=(rows[:, 1] != rows[:, 2]).sum(), exceptions=(rows[:, 0] == arriving).sum())


def bounds():
    path = PRIOR / 'joins/bounds.csv'
    record = json.loads((PRIOR / 'inventory.json').read_text())
    if file_hash(path) != record['outputs']['joins/bounds.csv']:
        raise ValueError('changed R106 bounds')
    banks = {name: np.full((count, 2, 6, 4), np.nan) for name, count in (('earlier', 60), ('later', 60), ('capped', 1))}
    for row in read_rows(path):
        index = tuple(int(row[field]) for field in ('index', 'read', 'previous', 'code'))
        banks[row['archive']][index] = float(row['minimum_mv'])
    if not all(np.isfinite(matrix).all() for matrix in banks.values()):
        raise ValueError('incomplete R106 bound matrix')
    return banks


def packets(rows, mute):
    """Physical commands are set before the predicate arrives. QUIET is not START."""
    normal = (rows[:, 1, None] >> POSITIONS) & 1
    exception = (rows[:, 2, None] >> POSITIONS) & 1
    return np.where(mute & (normal == exception), QUIET, 2 * exception + normal)


def decode(codes, normal, address):
    retained = (normal[:, None] >> POSITIONS) & 1
    received = (codes >> address[:, None]) & 1
    bits = np.where(codes == QUIET, retained, received)
    return (bits << POSITIONS).sum(axis=1)


def certify(matrix, mute):
    prior = [START, QUIET, TOGGLE, HOLD] if mute else [START, 0, 1, 2, 3]
    current = [TOGGLE, HOLD] if mute else list(range(4))
    selected = matrix[:, :, prior][:, :, :, current]
    index, read, previous, code = np.unravel_index(selected.argmin(), selected.shape)
    return dict(joins=selected[0].size, models=len(matrix), passed=(selected.min(axis=(1, 2, 3)) > 0).sum(),
                minimum_mv=selected.min(), index=index, read=read, previous=prior[previous], code=current[code])


def exposure(matrix, codes, address):
    previous = np.vstack((np.full((1, codes.shape[1]), START), codes[:-1]))
    active = codes != QUIET
    current = np.where(active, codes, 0)
    worst = matrix.min(axis=0)
    requested = active & (worst[address[:, None], previous, current] <= 0)
    either = active & (worst.min(axis=0)[previous, current] <= 0)
    return requested.any(axis=1), either.any(axis=1)


def routing(name, trace, rows, banks):
    address = (rows[:, 0] == trace.arriving).astype(int)
    for mute in (False, True):
        codes = packets(rows, mute)
        active = (codes != QUIET).sum(axis=1)
        for choice in (0, 1):
            np.testing.assert_array_equal(decode(codes, rows[:, 1], np.full_like(address, choice)), rows[:, 1 + choice])
        actual = decode(codes, rows[:, 1], address)
        np.testing.assert_array_equal(actual, route(rows, trace.arriving))
        for archive, matrix in banks.items():
            requested, either = exposure(matrix, codes, address)
            yield dict(stream=name, encoding='difference' if mute else 'plain', archive=archive,
                       **certify(matrix, mute), requests=len(actual), active=active.sum(), peak=active.max(),
                       idle=(active == 0).sum(), uncertified=requested.sum(), vulnerable=either.sum(),
                       guaranteed_hits=((actual == trace.target) & ~requested).sum())


def compile_rom(training, size):
    tables = compile_tables(training, size)
    rows = tables['rows']
    masks = {'fixed': np.r_[0, 1 << POSITIONS], 'learned': dictionary(rows)}
    packed = {name: pack(rows, group) for name, group in masks.items()}
    relative_rows, groups = relative(rows, size)
    entries = overrides(training, tables)
    rom = dict(blind=rows[:, 3], late=rows[:, :3], relative=relative_rows, relative_masks=groups,
               fixed=packed['fixed'], learned=packed['learned'], learned_masks=masks['learned'], sparse=entries,
               **{name: tables[name] for name in ('blind3', 'direct1', 'direct2', 'direct3')})
    return tables, masks, packed, rom


def storage(size, rom):
    for method, limit in payloads(size).items():
        bits = limit
        if method == 'sparse':
            bits = size ** 2 * BITS + len(rom['sparse']) * ((size ** 3 - 1).bit_length() + BITS)
        if bits > limit:
            raise ValueError('over budget')
        yield dict(method=method, budget_bits=limit, bits=bits, bytes_rounded_up=(bits + 7) // 8)


def collect(streams, size):
    tables, masks, packed, rom = compile_rom(streams['compilation'], size)
    banks = bounds()
    quality, signals = [], []
    for name, trace in streams.items():
        guesses = proposals(trace, tables, masks, packed)
        guesses.update(followups(trace, tables, rom['relative'], rom['relative_masks'], rom['sparse']))
        quality.extend(score(name, trace, tables, guesses))
        if name != 'compilation':
            selected = rom['late'][key(trace.visible, size)]
            signals.extend(routing(name, trace, selected, banks))
    return rom, {'quality.csv': quality, 'routing.csv': signals, 'storage.csv': list(storage(size, rom))}


def verify_target(folder):
    manifest = json.loads((folder / 'manifest.json').read_text())
    for root, group in ((ROOT, 'inputs'), (folder, 'outputs')):
        for name, expected in manifest[group].items():
            if file_hash(root / name) != expected:
                raise ValueError(f'changed target dependency: {name}')
    return manifest


def closed_loop(folder, stream, rom):
    import torch

    from analysis.cassette_draft_target import Target

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    target = Target(len(rom['direct1']))
    with np.load(folder / 'weights.npz', allow_pickle=False) as weights:
        target.load_state_dict({name: torch.from_numpy(value) for name, value in weights.items()})
    target.eval().requires_grad_(False)

    @torch.inference_mode()
    def predict(contexts):
        return target(torch.from_numpy(contexts))[:, -1].argmax(-1).numpy()

    prompts = stream.visible[::64]
    serial = np.column_stack((stream.arriving, stream.target)).reshape(len(prompts), -1)
    cases = list(serve(prompts, serial, rom, predict))
    totals = []
    for method in dict.fromkeys(row['method'] for row in cases):
        group = [row for row in cases if row['method'] == method]
        counts = {name: sum(int(row[name]) for row in group) for name in group[0] if name not in ('method', 'prompt')}
        attempts = counts['attempts']
        totals.append(dict(method=method, **counts,
                           hits_per_attempt=counts['accepted'] / attempts if attempts else None,
                           pair_cost_limit=(counts['tokens'] - counts['singles']) / attempts if attempts else None))
    return cases, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    folder = base / 'draft'
    if folder.exists():
        parser.error('use a fresh draft directory')
    target = verify_target(base / 'target')
    with np.load(base / 'target/answers.npz', allow_pickle=False) as saved:
        streams = dict(traces(saved))
        size = len(saved['alphabet'])
    if size != 65:
        raise ValueError('changed alphabet')
    rom, files = collect(streams, size)
    files['prompts.csv'], files['decode.csv'] = closed_loop(base / 'target', streams['rollout'], rom)
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / name, records)
    np.savez_compressed(folder / 'rom.npz', **rom)
    sources = [Path(__file__), ROOT / 'analysis/cassette_draft_decode.py', ROOT / 'tests/test_cassette_draft.py',
               ROOT / 'docs/CASSETTE_DRAFT_RULE_PROTOCOL.md', ROOT / 'docs/CASSETTE_DRAFT_FOLLOWUP_PROTOCOL.md',
               ROOT / 'simulations/cassette_join.py', ROOT / 'analysis/cassette_history_study.py',
               ROOT / 'analysis/cassette_execution_report.py', ROOT / 'analysis/cassette_mixer_challenge.py',
               PRIOR / 'inventory.json', PRIOR / 'joins/bounds.csv']
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in sources},
                    target={**target['outputs'], 'manifest.json': file_hash(base / 'target/manifest.json')},
                    outputs={name: file_hash(folder / name) for name in (*files, 'rom.npz')},
                    counts={name: len(records) for name, records in files.items()}, shuffle_seed=SHUFFLE)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    for row in files['routing.csv']:
        if row['archive'] == 'later':
            print('stream, encoding, active, peak, idle, uncertified, vulnerable',
                  *(row[key] for key in ('stream', 'encoding', 'active', 'peak', 'idle', 'uncertified', 'vulnerable')))
    for row in files['decode.csv']:
        print(row)


if __name__ == '__main__':
    main()