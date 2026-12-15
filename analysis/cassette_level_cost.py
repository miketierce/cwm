"""R191. Matched, full-word cost of an analog level, its thresholds and decoding."""

from analysis.cassette_chord_cost import ADC_PRICES
from analysis.cassette_execution_report import rows
from analysis.cassette_level_bank import DESIGNS, PRIOR
from analysis.cassette_level_decoder import STATES, TICKS
from analysis.cassette_level_service import MODES
from analysis.cassette_spatial import LENGTHS, SIZE
from analysis.cassette_spatial_cost import FRAMES, SAMPLED, SLOTS
from simulations.cassette_fixed_rom import DRIVE, SLOT, WINDOW
from simulations.cassette_lifetimes import TAP


def digits(states, base):
    if not states or base < 2:
        raise ValueError('need positive support and nontrivial alphabet')
    count, capacity = 0, 1
    while capacity < states:
        capacity *= base
        count += 1
    return count


def floors(reference):
    domain = rows(PRIOR / 'domain.csv')
    for base in (2, 3, 4, 8):
        reads = sum(digits(int(row['words']), base) for row in domain) * SLOTS
        total = 1000 + float(reference['common_nj']) + FRAMES * 1000 * SLOT + reads
        yield dict(levels=base, reads=reads, mean=reads / FRAMES, per_word_nj=total / FRAMES,
               with_reference_nj=total / FRAMES + 1 + 1000 * WINDOW)


def restricted_costs(reference):
    pairs = STATES * (STATES - 1) // 2
    for reader in ('delayed', 'selected'):
        common = 1000 / FRAMES + float(reference['common_nj']) / FRAMES + .001 * (32 + 3)
        storage = 2 + 4 * STATES
        if reader == 'delayed':
            storage += 12 * pairs
            sensor = 1 + 1000 * (DRIVE + 4 * WINDOW + TICKS * TAP) + .002
            local = .001 * (pairs * (96 + 4 + 1) + STATES + 9 + 10)
        else:
            storage += 708
            sensor = 1000 * WINDOW + .14
            local = .001 * 142 * 3
        idle = 1000 * SLOT * (1 + 8e-6 * storage)
        yield dict(reader=reader, states=STATES, storage_bytes=storage, common=common, sensor=sensor,
                   local=local, idle=idle, per_word_nj=common + sensor + local + idle)


def price(reference, installed, design, mode):
    """Keep both physical taps, both masks and both cutoff settings on a paired read."""
    if len(installed) != SIZE or any(row['readers'] + row['ternary'] != row['original'] for row in installed):
        raise ValueError('one complete installation required')
    original = sum(row['original'] for row in installed)
    baseline = float(reference['total_nj'])
    if original * SLOTS != int(reference['reads']) or int(reference['words']) != FRAMES:
        raise ValueError('different R180 workload')
    pairs = sum(row['ternary'] for row in installed)
    reads = (original - pairs) * SLOTS
    uses = pairs * SLOTS
    storage = int(reference['storage_bytes']) + pairs
    idle = FRAMES * SLOT * 1000 * (1 + 8e-6 * storage)
    adc = float(reference['adc_pj'])
    local = float(reference['local_nj']) + .001 * uses * (12 + 8 * (mode == 'adc8'))
    conversion = uses * (.001 * adc if mode == 'adc8' else .1 * 1000 * WINDOW)
    sensor = float(reference['sensor_nj']) - uses * 1000 * WINDOW
    fixed = 1000 + float(reference['common_nj']) + float(reference['route_nj'])
    total = fixed + idle + local + sensor + conversion
    return dict(design=design, mode=mode, adc_pj=adc, drive_uw=float(reference['drive_uw']), words=FRAMES,
                original=original, ternary=pairs, installed=original - pairs, reads=reads,
                mean_reads=reads / FRAMES, peak=max(row['readers'] for row in installed),
                near=sum(row['close'] for row in installed), storage_bytes=storage,
                fixed_nj=fixed, sensor_nj=sensor, precision_nj=conversion, local_nj=local, idle_nj=idle,
                total_nj=total, per_word_nj=total / FRAMES, binary_nj=baseline / FRAMES,
                saved_nj=(baseline - total) / FRAMES, worst_ms=float(reference['worst_ms']))


def ledger(installations):
    baseline = rows(PRIOR / 'costs.csv', length=LENGTHS)
    reference = {(row['name'], float(row['adc_pj']), float(row['drive_uw'])): row for row in baseline}
    schedules = {(name, mode): [row for row in installations if row['design'] == name and row['mode'] == mode]
                 for name in DESIGNS for mode in MODES}
    for adc in ADC_PRICES:
        sampled = min((reference[name, adc, 1.] for name in SAMPLED), key=lambda item: float(item['total_nj']))
        for drive in (1., 0.):
            bills = []
            for (name, mode), group in schedules.items():
                source = 'circuit' if name == 'electrical' else 'split'
                bills.append(price(reference[source, adc, drive], group, name, mode))
            direct = {item['mode']: item['per_word_nj'] for item in bills if item['design'] == 'electrical'}
            direct['binary'] = float(reference['circuit', adc, drive]['per_word_nj'])
            direct[sampled['name']] = float(sampled['per_word_nj'])
            cheapest = min(direct, key=direct.get)
            for item in bills:
                budget = 1 + (direct[cheapest] - item['per_word_nj']) / item['mean_reads']
                yield dict(**item, best_direct=cheapest, direct_nj=direct[cheapest],
                           sampled_nj=direct[sampled['name']], prior_quarter_nj=float(reference['quarter', adc, drive]['per_word_nj']),
                           penalty_nj=item['per_word_nj'] - direct[cheapest], meter_budget_nj=budget)