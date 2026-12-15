"""R171-R173. Fixed cadence and a single answer bit per simultaneous query."""

import numpy as np

from analysis.cassette_chord_replay import PER_ROW
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_native import SAMPLES
from analysis.cassette_native_service import READ_MS
from simulations.cassette_fixed_rom import DRIVE, SLOT, TONES, WINDOW


ADC_PRICES = (1., 10., 100., 1000.)
DIRECT = ('folded8', 'pooled5', 'digital', 'switch', 'direct', 'word')
BUFFER = dict(folded8=708, pooled5=908, digital=968, switch=130, direct=1098, word=0)


def direct_costs(selected, adc_pj):
    width = selected.sum(axis=1)
    live = width > 0
    capture = live * (1000 * WINDOW + SAMPLES * adc_pj * .001)
    folded = capture + .001 * width * (SAMPLES + 2)
    pooled = capture + .001 * (live * (SAMPLES * 8 + 1) + 2 * width)
    switches = 4 * np.rint(TONES * WINDOW)
    analog = 1000 * WINDOW * (live + 2 * width) + .001 * (2 * (selected @ switches) + 4 * width)
    digital = np.minimum(folded, pooled)
    return dict(folded8=folded, pooled5=pooled, digital=digital, switch=analog,
                direct=np.minimum(digital, analog), word=live * .128)


def bank(selected, name, records, pickups=None):
    """Rows with no full certificate are sent to the digital receiver before sampling."""
    count = len(selected)
    live = np.zeros(count, int)
    taps = np.zeros(count, int)
    built = {}
    gates = {}
    copies = 2 if name == 'work2' else 1
    lanes = int(name[-1]) if name.startswith('lane') else 1
    for record in records:
        if not record['certified']:
            continue
        row = record['row']
        if pickups is None:
            ports = [record['group']]
            built[ports[0]] = record['plates']
            threshold = gates.setdefault(ports[0], record['threshold'])
            if not record['absent_upper'] < threshold < record['present_lower']:
                raise ValueError('shared pickup needs incompatible thresholds')
        else:
            ports = np.fromstring(record['ports'], sep=' ', dtype=int)
            for port in ports:
                built[port] = pickups[port]['plates']
        live[row] = len(ports)
        taps[row] = record['plates'] // copies
    if (live > lanes).any() or (live[~selected.any(axis=1)] != 0).any():
        raise ValueError('invalid physical routing')
    return dict(live=live, taps=taps, ports=len(built) * copies, plates=sum(built.values()),
                lanes=lanes, parity=copies - 1)


def circuit_bank(selected, lanes, records):
    active = np.zeros(len(selected), int)
    for record in records:
        if record['certified']:
            active[record['row']] = record['active']
    return dict(live=active, taps=selected.sum(axis=1) * (active > 0), ports=lanes, plates=0,
                branches=selected.shape[1], lanes=lanes, parity=0)


def shared_banks(banks, merged):
    result = {}
    for kind, base in (('glass', 'lane4'), ('circuit', 'rlc4')):
        installation = banks[base]
        combine = np.zeros_like(installation['live'], bool)
        result[kind + '_common'] = dict(**installation, combine=combine.copy())
        for record in merged:
            combine[record['row']] = record[kind]
        result[kind + '_sum'] = dict(**installation, combine=combine)
    result['circuit_node'] = dict(**result['circuit_sum'], shared_source=True)
    return result


def parity_bank(selected, copies, records):
    installation = circuit_bank(selected, 1, records)
    installation.update(ports=copies, branches=copies * selected.shape[1], parity=copies - 1)
    return installation


def bill(selected, name, adc_pj=1., drive_uw=1., installation=None):
    active = selected.any(axis=1)
    count = len(active)
    frames = PER_ROW * count
    prices = direct_costs(selected, adc_pj)
    digit = name == 'word'
    common = 3 + active * (0. if digit else 1 + 1000 * DRIVE)
    ports = plates = live = taps = branches = 0
    resonant = np.zeros(count, bool)
    meters = loads = 0
    fallback = np.zeros(count, bool)
    if installation is None:
        descriptor = 8 if digit else 9
        storage = descriptor * count + BUFFER[name]
        route = np.full(count, .008 * descriptor)
        sensing = prices[name]
        converter = active & (name in ('folded8', 'pooled5', 'digital'))
        if name == 'direct':
            converter = active & (prices['digital'] <= prices['switch'])
    else:
        ports, plates = installation['ports'], installation['plates']
        live, taps = installation['live'], installation['taps']
        parity = installation['parity']
        resonant = live > 0
        fallback = active & ~resonant
        converter = fallback
        branches = installation.get('branches', 0)
        loads = meters = live
        switching = 0
        threshold_bits = 16 * live
        if 'combine' in installation:
            if fallback.any():
                raise ValueError('common meter cost requires a complete bank')
            merged = installation['combine']
            meters = np.where(merged, 1, live)
            descriptor = 9 if branches else 8
            storage = descriptor * count + 2
            route = np.full(count, .008 * descriptor)
            threshold_bits = 16 * resonant
            if installation.get('shared_source'):
                loads = meters
                switching = taps
            else:
                switching = live * merged
        else:
            descriptor = 2 * installation['lanes'] + (9 if branches else 0)
            storage = descriptor * count + (0 if branches else 2 * ports) + parity
            if fallback.any():
                fallback_name = installation.get('fallback', 'pooled5')
                storage += (0 if branches else 9 * count) + BUFFER[fallback_name]
            route = .008 * (descriptor + (0 if branches else 9 * fallback)) + parity * resonant
        route += loads
        sensing = 1000 * (DRIVE * drive_uw * loads + WINDOW * (resonant + meters))
        sensing += .001 * ((3 if branches else 1) * taps + threshold_bits + 5 * meters + switching)
        if fallback.any():
            sensing += fallback * prices[fallback_name]
            if fallback_name == 'direct':
                converter = fallback & (prices['digital'] <= prices['switch'])
    response = READ_MS + 1000 * np.where(resonant, DRIVE, WINDOW * active * int(not digit))
    if response.max() > DEADLINE_MS:
        raise ValueError('late decision')
    idle = 1000 * SLOT * (1 + 8e-6 * storage)
    per_row = common + route + sensing + idle + 1000 / frames
    summary = dict(name=name, adc_pj=adc_pj, drive_uw=drive_uw, frames=frames, active=active.sum() * PER_ROW,
                   resonant=resonant.sum() * PER_ROW, fallback=fallback.sum() * PER_ROW,
                   conversions=converter.sum() * PER_ROW * SAMPLES, plates=plates, ports=ports, branches=branches,
                   port_reads=np.sum(meters) * PER_ROW, loads=np.sum(loads) * PER_ROW,
                   driven_taps=np.sum(taps) * PER_ROW, storage_bytes=storage,
                   common_nj=common.sum() * PER_ROW, routing_nj=route.sum() * PER_ROW,
                   sensing_nj=sensing.sum() * PER_ROW, idle_nj=idle * frames, total_nj=per_row.sum() * PER_ROW,
                   per_bit_nj=per_row.mean(), per_active_with_bypass_nj=per_row.sum() / active.sum(),
                   mean_ms=response.mean(), worst_ms=response.max(), late=(response > DEADLINE_MS).sum() * PER_ROW)
    return summary, per_row


def costs(selected, banks):
    for adc in ADC_PRICES:
        for name in DIRECT:
            yield bill(selected, name, adc)[0]
        for name, installation in banks.items():
            for drive in (1., 0.):
                yield bill(selected, name, adc, drive, installation)[0]


def fallback_costs(selected, banks):
    for name in ('work1', 'work2', 'lane2', 'rlc1'):
        installation = dict(**banks[name], fallback='direct')
        for price in ADC_PRICES:
            for drive in (1., 0.):
                yield bill(selected, name + '_choice', price, drive, installation)[0]


def comparison(bills, alternatives):
    for expanded in (False, True):
        plans = bills + alternatives if expanded else bills
        for adc in ADC_PRICES:
            for drive in (1., 0.):
                group = [row for row in plans if row['name'] != 'word' and row['adc_pj'] == adc
                         and (not row['ports'] or row['drive_uw'] == drive)]
                direct = min((row for row in group if not row['plates']), key=lambda row: row['per_bit_nj'])
                for row in group:
                    if not row['plates']:
                        continue
                    headroom = direct['total_nj'] - row['total_nj']
                    yield dict(expanded=expanded, adc_pj=adc, drive_uw=drive, design=row['name'],
                               control=direct['name'], physical_nj=row['per_bit_nj'], direct_nj=direct['per_bit_nj'],
                               saved_nj=headroom / row['frames'], extra_uw=headroom / (row['loads'] * 1000 * DRIVE))


def crossings(selected, banks, drive):
    """Price a converter change without applying it to the passive or switched controls."""
    direct = ('folded8', 'pooled5', 'digital', 'direct', 'switch', 'rlc1', 'rlc4', 'rlc8')
    equal = direct + ('circuit_common', 'circuit_sum')
    comparisons = dict(calibrated=direct, equal_load=equal, with_node=equal + ('circuit_node',))
    for design in ('lane4', 'glass_common', 'glass_sum'):
        reference = bill(selected, design, 1., drive, banks[design])[0]
        target = reference['per_bit_nj']
        live = reference['loads'] / reference['frames']
        for name in ('pooled5', 'digital', 'direct', 'switch', 'rlc1', 'rlc4', *comparisons):
            choices = comparisons.get(name, (name,))

            def competitor(adc):
                return min((bill(selected, route, adc, drive, banks.get(route))[0]['per_bit_nj'], route)
                           for route in choices)

            low, high = 1., 1000.
            minimum, start = competitor(low)
            maximum, end = competitor(high)
            tie = None
            if minimum < target <= maximum:
                for _ in range(40):
                    middle = (low + high) / 2
                    if competitor(middle)[0] < target:
                        low = middle
                    else:
                        high = middle
                tie = high
            yield dict(design=design, control=name, drive_uw=drive, first=start, last=end, lane_nj=target,
                       base_nj=minimum, high_nj=maximum, tie_pj=tie, headroom_nj=minimum - target,
                       high_headroom_nj=maximum - target,
                       high_extra_uw_per_port=(maximum - target) / (1000 * DRIVE * live))