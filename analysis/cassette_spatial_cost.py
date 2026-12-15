"""R180. Per-word cost of one exposure with multiple simultaneous decisions."""

import numpy as np

from analysis.cassette_chord_cost import ADC_PRICES, BUFFER
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_native import SAMPLES
from analysis.cassette_native_service import READ_MS
from analysis.cassette_spatial import LENGTHS, PREFIXES, SIZE, WIDTH, layout, prefer_selected
from simulations.cassette_chord import LIMIT
from simulations.cassette_fixed_rom import DRIVE, SLOT, WINDOW


SAMPLED = ('fft', 'selected', 'adaptive', 'parallel')
GLASS = ('quarter', 'split', 'strict', 'sites')
RESONANT = GLASS + ('circuit',)
SLOTS = WIDTH * LIMIT
FRAMES = SLOTS * SIZE


def inventory(tables, records):
    groups = {(name, last): [] for name in RESONANT for last in range(SIZE)}
    for row in records:
        if row['design'] in RESONANT:
            groups[row['design'], row['last']].append(row)
    result = []
    for (name, last), group in groups.items():
        if not group or not all(row['qualified'] if 'qualified' in row else row['restored'] > 0 for row in group):
            raise ValueError('unqualified tile cannot be priced')
        leaves = group[0]['leaves']
        for length in PREFIXES:
            enabled = [row for row in group if row['output'] & ((1 << length) - 1)]
            result.append(dict(design=name, last=last, length=length, leaves=leaves, meters=len(enabled),
                               live_leaves=sum(row['size'] for row in enabled),
                               pooled=sum(row['size'] > 1 for row in enabled),
                               distinct=len(layout(tables[last] & ((1 << length) - 1), 'question'))))
    return result


def activities(tables, queries, settings, diagnostics, length):
    balanced = queries.stage == 'balanced'
    last, ids = queries.last[balanced], queries.ids[balanced]
    if len(last) != FRAMES or not np.array_equal(np.bincount(last), np.full(SIZE, SLOTS)):
        raise ValueError('unbalanced cost schedule')
    enabled = (tables & ((1 << length) - 1)) != 0
    frequencies = enabled.sum(axis=1)
    present = (enabled[last[:, None], ids] & (ids >= 0)).sum()
    live = frequencies > 0
    rows = [row for row in diagnostics if row['length'] == length]
    if len(rows) != SIZE:
        raise ValueError('missing word bounds')
    common = dict(length=length, active=int(live.sum() * SLOTS), present=int(present),
                  min_reads=sum(row['min_binary_reads'] for row in rows) * SLOTS,
                  distinct=sum(row['distinct'] for row in rows) * SLOTS)
    workloads = {}
    for name in RESONANT:
        plan = [row for row in settings if row['design'] == name and row['length'] == length]
        if len(plan) != SIZE:
            raise ValueError('incomplete cost inventory')
        meters = sum(row['meters'] for row in plan)
        leaves = sum(row['leaves'] for row in plan)
        taps = sum(row['live_leaves'] for row in plan) if name == 'circuit' else leaves
        workloads[name] = dict(installed=SIZE if name == 'sites' else meters,
                               elements=SIZE if name in ('sites', 'circuit') else leaves,
                               peak=max(row['meters'] for row in plan), reads=meters * SLOTS, taps=taps * SLOTS)
    return common, frequencies, workloads


def bill(activity, name, adc_pj=1., drive_uw=1.):
    common, frequencies, workloads = activity
    length, active = common['length'], common['active']
    packed = (length + 7) // 8
    digital = name == 'word'
    resonant = name in RESONANT
    if name not in SAMPLED + RESONANT + ('word',):
        raise ValueError('unknown reader')
    equipment = workloads.get(name, dict(installed=0, elements=0, peak=0, reads=0, taps=0))
    reads = equipment['reads']
    storage = 2 * SIZE
    commands = 3 * FRAMES + (0 if digital else active)
    support = 0. if digital else 1000 * DRIVE * active
    common_nj = commands + support + .001 * (16 + length) * FRAMES
    base_idle = 1000 * SLOT * FRAMES
    sensor = logic = route = 0.
    samples = drives = 0
    if name in SAMPLED:
        samples = active * SAMPLES
        sensor = active * 1000 * WINDOW + samples * adc_pj * .001
        fft = (SAMPLES * 8 + 2 * SIZE) * (frequencies > 0)
        selected = (SAMPLES + 2) * frequencies
        if name == 'adaptive':
            events = np.where(prefer_selected(frequencies), selected, fft)
            workspace = BUFFER['digital']
        elif name == 'selected':
            events, workspace = selected, BUFFER['folded8']
        else:
            events, workspace = fft, BUFFER['pooled5']
        storage += workspace
        logic += .001 * SLOTS * events.sum()
    if resonant:
        drives = active
        storage += 2 * equipment['installed']
        sensor = 1000 * (DRIVE * drive_uw * drives + WINDOW * (active + reads))
        route = active
        logic += .001 * (21 * reads + (3 if name == 'circuit' else 1) * equipment['taps'])
        if name == 'circuit':
            storage += SIZE ** 2
            logic += .001 * active * 8 * SIZE
    if name in SAMPLED + ('sites', 'word'):
        storage += SIZE * (9 + WIDTH * packed)
        logic += .001 * 72 * active
        if name == 'parallel':
            logic += .001 * active * WIDTH * (8 * packed + length)
        else:
            route += common['present']
            logic += .001 * (SIZE * active + common['present'] * (8 * packed + length))
    else:
        storage += packed * equipment['installed']
        logic += .001 * reads * (8 * packed + length)
    idle = base_idle * (1 + 8e-6 * storage)
    total = 1000 + common_nj + route + sensor + logic + idle
    worst = READ_MS + 1000 * (DRIVE if resonant else 0. if digital else WINDOW)
    mean = READ_MS + (worst - READ_MS) * active / FRAMES
    if worst > DEADLINE_MS:
        raise ValueError('missed service deadline')
    return dict(name=name, adc_pj=adc_pj, drive_uw=drive_uw, words=FRAMES, **common, **equipment,
                drives=drives, samples=samples, storage_bytes=storage, common_nj=common_nj, route_nj=route,
                sensor_nj=sensor, local_nj=logic, idle_nj=idle, total_nj=total, per_word_nj=total / FRAMES,
                per_distinct_nj=total / common['distinct'], mean_ms=mean, worst_ms=worst,
                floor_nj=None if digital else (1000 + common_nj + base_idle + common['min_reads']) / FRAMES)


def prices(tables, queries, settings, diagnostics):
    for length in PREFIXES:
        activity = activities(tables, queries, settings, diagnostics, length)
        for adc in (ADC_PRICES if length == LENGTHS else (1.,)):
            for name in SAMPLED + ('word',):
                yield bill(activity, name, adc)
            for drive in ((1., 0.) if length == LENGTHS else (1.,)):
                for name in RESONANT:
                    yield bill(activity, name, adc, drive)


def matched(bills):
    for row in bills:
        if row['name'] not in GLASS:
            continue
        group = [item for item in bills if item['length'] == row['length'] and item['adc_pj'] == row['adc_pj']]
        sampled = min((item for item in group if item['name'] in SAMPLED), key=lambda item: item['total_nj'])
        circuit, = [item for item in group if item['name'] == 'circuit' and item['drive_uw'] == row['drive_uw']]
        direct = min(sampled, circuit, key=lambda item: item['total_nj'])
        budget = 1 + (sampled['total_nj'] - row['total_nj']) / row['reads']
        yield dict(design=row['name'], length=row['length'], adc_pj=row['adc_pj'], drive_uw=row['drive_uw'],
                   physical_nj=row['per_word_nj'], sampled=sampled['name'], sampled_nj=sampled['per_word_nj'],
                   circuit_nj=circuit['per_word_nj'], direct=direct['name'], direct_nj=direct['per_word_nj'],
                   extra_nj=row['per_word_nj'] - direct['per_word_nj'], meter_budget_nj=budget)