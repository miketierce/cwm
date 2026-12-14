"""Replay fixed drawings and inexpensive digital controls on R118's already-used contexts."""

import numpy as np

from analysis.cassette_draft_decode import generate, propose
from analysis.cassette_exception import COUNT, FROZEN, OUTPUT as PRIOR, SIZE
from analysis.cassette_exception_cost import events, price
from analysis.cassette_exception_holdout import LENGTH, fresh, search_reads, weights
from simulations.cassette_fixed_rom import DRIVE, SLOT, THRESHOLD, WINDOW, levels, recognition


def address(triples):
    return triples @ np.array([SIZE ** 2, SIZE, 1])


class Indexed:
    """A directory per (b,c), then a search among only the row's a values."""

    def __init__(self, rom):
        self.base = rom['direct2']
        keys, answers = rom['sparse'].T
        suffix = keys % SIZE ** 2
        order = np.argsort(suffix, kind='stable')
        self.offsets = np.r_[0, np.cumsum(np.bincount(suffix, minlength=SIZE ** 2))].astype(np.uint16)
        self.first = (keys[order] // SIZE ** 2).astype(np.uint8)
        self.answers = answers[order].astype(np.uint8)

    def query(self, triples):
        first, second, arriving = triples.T
        row = SIZE * second + arriving
        start = self.offsets[row].astype(int)
        stop = self.offsets[row + 1].astype(int)
        end = stop.copy()
        probes = np.zeros(len(triples), int)
        while (start < stop).any():
            active = np.flatnonzero(start < stop)
            probes[active] += 1
            middle = (start[active] + stop[active]) // 2
            below = self.first[middle] < first[active]
            start[active[below]] = middle[below] + 1
            stop[active[~below]] = middle[~below]
        output = self.base[row].copy()
        candidates = np.flatnonzero(start < end)
        selected = candidates[self.first[start[candidates]] == first[candidates]]
        output[selected] = self.answers[start[selected]]
        return output, probes


class Cartridge:
    """Simulation cache holds only the tone response of each distinct physical size."""

    def __init__(self, layout, base, threshold=THRESHOLD, **conditions):
        sides, self.straps = layout
        self.base = base
        sizes, inverse = np.unique(sides.ravel(), return_inverse=True)
        self.wiring = inverse.reshape(-1, 3)
        self.detectors = levels(sizes, **conditions)[0] > threshold if len(sizes) else None

    def query(self, triples):
        fallback = self.base[SIZE * triples[:, 1] + triples[:, 2]]
        if self.detectors is None:
            return fallback
        hits = np.ones((len(triples), len(self.straps)), bool)
        for port, symbols in enumerate(triples.T):
            hits &= self.detectors[self.wiring[:, port], symbols[:, None]]
        return recognition(hits.sum(axis=1), self.straps[hits.argmax(axis=1)], fallback)


def direct(rom):
    triples = np.column_stack(np.unravel_index(np.arange(COUNT), (SIZE,) * 3))
    expected = propose(rom, 'sparse', triples)
    indexed = Indexed(rom)
    np.testing.assert_array_equal(indexed.query(triples)[0], expected)
    dense = np.tile(rom['direct2'], SIZE)
    keys, values = rom['sparse'].T
    dense[keys] = values
    np.testing.assert_array_equal(dense, expected)
    return dense, indexed


def replay(alphabet, rom, readers, expected):
    visible, groups, _ = fresh(alphabet)
    pairs = np.load(PRIOR / 'service/greedy_pairs.npy', allow_pickle=False).astype(int)
    triples = np.column_stack((visible[:, -2:], pairs[:, 0]))
    inputs = address(triples)
    target = pairs[:, 1]
    base = propose(rom, 'direct2', triples) == target
    full = propose(rom, 'sparse', triples)
    metrics = []
    voting = list(weights(visible, triples))
    for name, lookup in readers.items():
        predictions = np.concatenate([lookup(batch) for batch in np.array_split(triples, 32)])
        np.testing.assert_array_equal(predictions, expected[name][inputs])
        correct = predictions == target
        metrics.append(dict(method=name, queries=len(inputs), accepted=correct.sum(), gained=(correct & ~base).sum(),
                            spoiled=(base & ~correct).sum(), different=(predictions != full).sum(),
                            **{unit: np.average(correct, weights=mass) for unit, mass in voting}))
    _, first = np.unique(groups, return_index=True)
    return metrics, visible[first]


def verify(rom, readers, prompts, indexed):
    import torch

    from analysis.cassette_draft_target import Target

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
    for method, lookup in readers.items():
        queries = []

        def draft(context):
            triples = context[:, -3:]
            queries.append(triples.copy())
            return lookup(triples)

        tokens, work = generate(prompts, LENGTH, predict, draft)
        np.testing.assert_array_equal(tokens, serial)
        triples = np.concatenate(queries)
        singles, attempts, hits = (int(work[field].sum()) for field in ('singles', 'attempts', 'accepted'))
        if len(triples) != attempts:
            raise ValueError('unbilled draft')
        probes = 0
        if method == 'sparse':
            probes = search_reads(rom['sparse'], address(triples))
        elif method == 'indexed':
            probes = int(indexed.query(triples)[1].sum())
        yield dict(method=method, tokens=tokens.size, singles=singles, attempts=attempts, accepted=hits,
                   discarded=attempts - hits, rounds=singles + attempts, windows=singles + 2 * attempts,
                   wrong=int((tokens != serial).sum()), probes=probes)


def bill(row, device, hardware=None, qualify=False):
    """Apply the R118 price model to actual calls. Fixed-logic and signal costs are separate."""
    counts = events(dict(row, path=device, stage=-1))
    attempts = row['attempts']
    channels = slots = 0
    readout = routing = 0.
    if device == 'dense':
        counts['helper_bytes'] = COUNT
        counts['operations'] += attempts
    if device == 'indexed':
        counts['helper_bytes'] += 2 * (SIZE ** 2 + 1) + 2 * hardware['rows']
        counts['operations'] += 4 * attempts + 2 * row['probes']
    if device in ('dedicated', 'shared', 'wired'):
        rows = hardware['rows']
        channels = 0 if device == 'wired' else int(hardware[device])
        slots = attempts + (SIZE if qualify else 0)
        counts['helper_bytes'] += (7 * rows + 7) // 8
        counts['operations'] += 3 * slots + attempts
        junctions = hardware['input_taps'] + 2 * rows + hardware['connected_outputs']
        routing = .001 * slots * junctions
        if device != 'wired':
            counts['setup_ms'] += 1000 * SLOT * slots
            readout = slots * (1000 * (3 * DRIVE + channels * WINDOW) + .001 * channels)
    budget = price(row, counts)
    support = budget['other_nj'] + routing + readout
    unit = row['tokens']
    single = row['singles'] * 1000
    return dict(method=row['method'], device=device, qualification=qualify, helper_bytes=counts['helper_bytes'],
                channels=channels, analog_slots=slots if channels else 0, control_ops=counts['operations'],
                standby_nj=budget['standing_nj'], junction_nj=routing, drive_readout_nj=readout, support_nj=support,
                per_id_1_5_nj=(single + 1500 * attempts + support) / unit,
                per_id_2_nj=(single + 2000 * attempts + support) / unit)


def economics(verified, hardware):
    calls = {row['method']: row for row in verified}
    count = calls['base']['tokens']
    serial = dict(method='serial', tokens=count, singles=count, attempts=0, wrong=0, windows=count, discarded=0)
    ledger = [bill(serial, 'serial')]
    for name in ('base', 'sparse', 'dense', 'indexed'):
        ledger.append(bill(calls[name], name, hardware['full']))
    for bank in ('pair', 'full', 'guarded'):
        ledger.append(bill(calls[bank], 'wired', hardware[bank]))
    direct_bills = ledger.copy()
    headroom = []
    for bank in ('pair', 'full', 'guarded', 'loaded'):
        components = hardware['full' if bank == 'loaded' else bank]
        row = calls[bank]
        minimum = bill(row, 'floor')
        for device in ('dedicated', 'shared'):
            for qualify in (False, True):
                ledger.append(bill(row, device, components, qualify))
            for multiple, field in ((1.5, 'per_id_1_5_nj'), (2., 'per_id_2_nj')):
                best = min(direct_bills, key=lambda item: item[field])
                sparse = next(item for item in direct_bills if item['method'] == 'sparse')
                residual = (best[field] - minimum[field]) * count / row['attempts']
                relative = (sparse[field] - minimum[field]) * count / row['attempts']
                channels = components[device]
                headroom.append(dict(bank=bank, device=device, pair_multiple=multiple, winner=best['method'],
                                     winner_device=best['device'], channels=channels, budget_nj_per_request=residual,
                                     best_pj_per_channel=1000 * residual / channels if channels else None,
                                     sparse_pj_per_channel=1000 * relative / channels if channels else None))
    return ledger, headroom