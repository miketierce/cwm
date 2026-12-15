"""R197. Complete first-veto costs, with no credit for a read that already started."""

from collections import defaultdict

import numpy as np

from analysis.cassette_chord_cost import ADC_PRICES, BUFFER
from analysis.cassette_exception import SIZE
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_first_veto_service import LATE_US
from analysis.cassette_native import SAMPLES
from analysis.cassette_run_gate import WIDTH
from analysis.cassette_spatial_cost import FRAMES
from simulations.cassette_fixed_rom import DRIVE, SLOT, WINDOW


MASK_BITS = 72 + WIDTH + WIDTH - 1 + 5


def hardware(settings, design, policy):
    lookup = {(row['last'], row['policy']): row for row in settings
              if row['design'] == (design if design != 'direct' else 'glass')}
    inventory = []
    for last in range(SIZE):
        base = lookup[last, 'parallel']
        early = lookup[last, 'hybrid' if policy == 'defer' else policy]['early'] if design != 'direct' else 0
        late = lookup[last, 'parallel' if policy == 'defer' else policy]['late'] if design != 'direct' else 0
        inventory.append(dict(last=last, leaves=base['leaves'], extra=base['classes'] - 2, early=early, late=late))
    return inventory


def account(resources, group, policy):
    """Reconstruct the active work from actual per-ending traces and installed channels."""
    if len(group) != len(resources) or len({row['last'] for row in group}) != len(resources):
        raise ValueError('missing or repeated public ending')
    counts = defaultdict(int)
    for row in group:
        item = resources[row['last']]
        cases, stops, late = row['cases'], row['stop'], row['late_windows']
        if row['early'] != cases * item['early'] or row['late'] != late * item['late']:
            raise ValueError('unbilled parallel readers')
        if policy == 'hybrid' and row['capture'] + stops != cases:
            raise ValueError('missing fallback acquisition')
        if policy in ('staged', 'parallel', 'defer') and late != (cases - stops if item['late'] else 0):
            raise ValueError('missing late read')
        if policy in ('rank', 'first', 'select') and row['capture'] != cases:
            raise ValueError('incomplete direct acquisition')
        if policy in ('first', 'hybrid', 'word'):
            counts['mask_reads'] += (row['capture'] if policy != 'word' else cases) + item['extra'] * row['secondary']
        counts['early_windows'] += cases * int(item['early'] > 0)
        counts['taps'] += cases * item['leaves']
        for key in ('cases', 'capture', 'stop', 'visited', 'secondary', 'early', 'late', 'late_windows'):
            counts[key] += int(row[key])
    return counts


def bill(trial, resources, counts, adc_pj=1., drive_uw=1.):
    design, policy = trial['design'], trial['policy']
    cases = counts['cases']
    if trial['cases'] != cases or trial['errors'] or trial['worst_us'] > DEADLINE_MS * 1000:
        raise ValueError('unequal, wrong or late service')
    analog = design != 'direct'
    electric = design == 'current'
    installed = sum(item['early'] + item['late'] for item in resources)
    classes = sum(1 + item['extra'] for item in resources)
    leaves = sum(item['leaves'] for item in resources)
    storage = 2 * len(resources)
    common = cases * (3 + .021 + (0. if policy == 'word' else 1 + DRIVE * 1000))
    if policy == 'rank':
        storage += WIDTH * len(resources) + BUFFER['pooled5']
    elif policy == 'select':
        storage += 2 * leaves + BUFFER['folded8']
    elif policy in ('first', 'word', 'hybrid'):
        storage += 9 * classes + (0 if policy == 'word' else BUFFER['pooled5'])
    captures = counts['capture']
    samples = captures * SAMPLES
    conversion = .001 * adc_pj * samples
    acquisition = 1000 * WINDOW * captures
    logic = counts['mask_reads'] * MASK_BITS
    if policy == 'select':
        logic += counts['visited'] * (SAMPLES + 2 + 16 + 5)
    else:
        logic += captures * (SAMPLES * 8 + 2 * SIZE)
    if policy == 'rank':
        logic += cases * WIDTH * (8 + 1 + 5)
    control = drive = readout = 0.
    meters = counts['early'] + counts['late']
    apertures = counts['early_windows'] + counts['late_windows']
    if analog:
        storage += 3 * installed
        control = cases
        drive = drive_uw * DRIVE * 1000 * cases
        readout = 1000 * WINDOW * (meters + apertures)
        logic += counts['taps'] * (3 if electric else 1) + 34 * meters
        if electric:
            storage += SIZE * sum(int(item['early'] > 0) + int(item['late'] > 0) for item in resources)
            logic += 8 * SIZE * apertures
    idle = cases * 1000 * SLOT * (1 + 8e-6 * storage)
    total = 1000 + common + control + drive + readout + acquisition + conversion + .001 * logic + idle
    return dict(design=design, policy=policy, side=trial['side'], stressed=trial['stressed'],
                adc_pj=adc_pj, drive_uw=drive_uw, cases=cases, stops=counts['stop'], captures=captures,
                conversions=samples, masks=counts['mask_reads'], coefficients=counts['visited'],
                installed=installed, elements=(SIZE if electric else leaves) if analog else 0,
                storage_bytes=storage, windows=apertures, early_reads=counts['early'], late_reads=counts['late'],
                common_nj=common, control_nj=control, drive_nj=drive, readout_nj=readout,
                acquisition_nj=acquisition, conversion_nj=conversion, logic_nj=.001 * logic, idle_nj=idle,
                total_nj=total, per_result_nj=total / cases, mean_us=trial['mean_us'], worst_us=trial['worst_us'])


def conservative(group, bounds):
    """Charge every hit without a sufficient stop proof as an unresolved query."""
    for row in group:
        proof = bounds[row['design'], row['last']]
        if not proof['guaranteed'] <= row['stop'] <= proof['first'] - proof['impossible']:
            raise ValueError('replay contradicts the stop bound')
        unresolved = row['cases'] - proof['guaranteed']
        if row['policy'] == 'defer':
            yield dict(row, stop=proof['guaranteed'], late_windows=unresolved, late=unresolved * row['late_ports'])
        else:
            yield dict(row, stop=proof['guaranteed'], capture=unresolved)


def ledger(settings, trials, activity, bounds):
    proof = {(row['design'], row['last']): row for row in bounds}
    filtered = defaultdict(list)
    for row in activity:
        filtered[row['design'], row['policy'], row['side'], row['stressed']].append(row)
    for trial in trials:
        if trial['stage'] != 'balanced' or not trial['stressed'] or trial['side'] == 'high':
            continue
        design, policy = trial['design'], trial['policy']
        items = filtered[design, policy, trial['side'], True]
        resources = hardware(settings, design, policy)
        variants = [(trial, items)]
        if policy in ('hybrid', 'defer'):
            if policy == 'defer':
                items = [dict(row, late_ports=resources[row['last']]['late']) for row in items]
            upper = list(conservative(items, proof))
            variants.append((dict(trial, side='bound', mean_us=None, worst_us=LATE_US + int(policy == 'hybrid')), upper))
        for service, records in variants:
            counts = account(resources, records, policy)
            if counts['cases'] != FRAMES:
                raise ValueError('expected full balanced workload')
            for adc in ADC_PRICES:
                for drive in ((1.,) if design == 'direct' else (1., 0.)):
                    yield bill(service, resources, counts, adc, drive)


def comparison(bills):
    for candidate in bills:
        if candidate['design'] not in ('glass', 'capped'):
            continue
        price = candidate['adc_pj']
        load = candidate['drive_uw']
        bound = candidate['side'] == 'bound'
        sides = ('fixed', 'bound' if bound else 'low')
        controls = [row for row in bills if row['adc_pj'] == price and row['policy'] != 'word'
                    and (row['design'] == 'direct' or (row['design'] in ('current', 'wired')
                         and row['drive_uw'] == load and row['side'] in sides))]
        fallback, = [row for row in controls if row['policy'] == 'first']
        saved = fallback['conversions'] - candidate['conversions']
        tie = None
        if candidate['policy'] == 'hybrid' and saved:
            tie = price + (candidate['total_nj'] - fallback['total_nj']) * 1000 / saved
        for wired in (False, True):
            direct = min((row for row in controls if wired or row['design'] != 'wired'),
                         key=lambda row: row['total_nj'])
            yield dict(design=candidate['design'], policy=candidate['policy'], side=candidate['side'],
                       wired=wired, adc_pj=price, drive_uw=load, physical_nj=candidate['per_result_nj'],
                       control=direct['design'] + '_' + direct['policy'], control_nj=direct['per_result_nj'],
                       penalty_nj=candidate['per_result_nj'] - direct['per_result_nj'], fallback_tie_pj=tie)