"""R128-R132. Price the comparator, reset, latch and clock against matched verified work."""

from functools import partial
from itertools import product

import numpy as np

from analysis.cassette_clock_envelope import INTERVALS
from analysis.cassette_draft_decode import propose
from analysis.cassette_event_bank import SHORT, owners
from analysis.cassette_exception import SIZE
from analysis.cassette_exception_cost import events, price
from analysis.cassette_joint_service import junction_bill
from analysis.cassette_magnitude import CORRECTION, PROBES, SHARED
from analysis.cassette_rom_service import address, bill, replay, verify
from simulations.cassette_crossing import WINDOW
from simulations.cassette_fixed_rom import DRIVE, SLOT


def resources(name, layout):
    widths = np.array([len(parts) for parts, _ in layout])
    return dict(method=name, keys=int((widths != 3).sum()) + len(layout), pickups=len(layout),
                plates=int(widths.sum()), references=len(np.unique(widths)), straps=7 * len(layout),
                contacts=sum(bin(int(value)).count('1') for _, value in layout),
                reversed_contacts=2 if name == 'probe' else 3 * int((widths == 6).sum()),
                gate_us=(SHORT if name == 'short' else WINDOW) * 1e6)


def event_bill(row, parts, path, qualify=False):
    if path not in ('gate', 'awake', 'free_clock'):
        raise ValueError(path)
    scheduled = row['method'] == 'clock' and path != 'free_clock'
    counts = events(dict(row, path='event', stage=-1))
    slots = row['attempts'] + (SIZE if qualify else 0)
    pickups = parts['pickups']
    settings = parts['references'] * ((INTERVALS + 1) * 2 if scheduled else 1)
    counts['helper_bytes'] += (parts['straps'] + pickups + 7) // 8
    if scheduled:
        counts['helper_bytes'] += 2 * (INTERVALS + 1) * parts['references']
    counts['operations'] += slots * (3 + 4 + settings + 2) + row['attempts']
    counts['setup_ms'] += 1000 * SLOT * slots
    budget = price(row, counts)
    drive = slots * (5 if row['method'] == 'probe' else 3) * DRIVE * 1000
    active_us = 1000. if path == 'awake' else parts['gate_us']
    acquisition = .001 * active_us * slots * pickups
    routing = .001 * slots * (parts['plates'] + parts['contacts'] + pickups + parts['reversed_contacts'])
    flag = .003 * slots * pickups
    total = budget['other_nj'] + drive + acquisition + routing + flag
    return dict(method=row['method'], path=path, qualify=qualify, slots=slots, pickups=pickups,
                updates=settings * slots, helper_bytes=counts['helper_bytes'], operations=counts['operations'],
                idle_nj=budget['standing_nj'], drive_nj=drive, acquisition_nj=acquisition, routing_nj=routing,
                flag_nj=flag, support_nj=total,
                per_id_1_5_nj=(1000 * row['singles'] + 1500 * row['attempts'] + total) / row['tokens'],
                per_id_2_nj=(1000 * row['singles'] + 2000 * row['attempts'] + total) / row['tokens'])


def cached(outcomes, triples):
    """The already exhaustively evaluated event map is a simulation cache, not the input encoder."""
    return outcomes[address(triples)]


def service(alphabet, rom, dense, indexed, layout, selected, maps):
    base = np.tile(rom['direct2'], SIZE)
    expected = dict(base=base, dense=dense, indexed=dense, sparse=dense, rising=dense, short=dense)
    expected['probe'] = base.copy()
    expected['probe'][PROBES[:2]] = CORRECTION
    expected['clock'] = base.copy()
    retained = [layout[index] for index in selected]
    for parts, value in retained:
        expected['clock'][address(owners(parts))] = value
    readers = dict(base=lambda triples: propose(rom, 'direct2', triples),
                   sparse=lambda triples: propose(rom, 'sparse', triples),
                   dense=partial(cached, dense), indexed=lambda triples: indexed.query(triples)[0])
    for name, output in maps.items():
        np.testing.assert_array_equal(output, expected[name])
        readers[name] = partial(cached, output)
    quality, prompts = replay(alphabet, rom, readers, expected)
    calls = list(verify(rom, readers, prompts, indexed))
    totals = {row['method']: row for row in calls}
    hardware = [resources('probe', [(SHARED, CORRECTION)]), resources('rising', layout),
                resources('short', layout), resources('clock', retained)]
    tokens = calls[0]['tokens']
    serial = dict(method='serial', tokens=tokens, singles=tokens, attempts=0, wrong=0, windows=tokens, discarded=0)
    direct = [bill(serial, 'serial')]
    for name in ('base', 'sparse', 'dense', 'indexed'):
        direct.append(bill(totals[name], name, dict(rows=len(rom['sparse']))))
    costs, wired = [], []
    for parts in hardware:
        name = parts['method']
        row = totals[name]
        paths = ('gate', 'awake', 'free_clock') if name == 'clock' else ('gate', 'awake')
        costs.extend(event_bill(row, parts, path, cold) for path, cold in product(paths, (False, True)))
        electronic = junction_bill(row, parts, 'wired', False)
        extra = .001 * row['attempts'] * (parts['reversed_contacts'] // 3)
        electronic['routing_nj'] += extra
        electronic['support_nj'] += extra
        for field in ('per_id_1_5_nj', 'per_id_2_nj'):
            electronic[field] += extra / tokens
        wired.append(electronic)
    return dict(replay=quality, verification=calls, resources=hardware, costs=costs, wired=wired, direct=direct)