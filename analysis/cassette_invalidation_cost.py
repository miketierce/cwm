"""R219. Conditional prices of exact dirty masks and conservative recomputation."""

from math import ceil, log2

from analysis.cassette_chord_cost import ADC_PRICES, BUFFER
from analysis.cassette_exception_cost import DEADLINE_MS
from analysis.cassette_invalidation import CONTEXT
from analysis.cassette_invalidation_reader import FRAMES
from analysis.cassette_invalidation_wave import FULL, POSITIONS
from analysis.cassette_native import SAMPLES
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, WINDOW


TARGET_NJ = 1000.
RESULTS = CONTEXT * (CONTEXT + 1) // 2
ENCODER = len(POSITIONS) + 60 * 6 + 2 * CONTEXT * 6 + CONTEXT


def price(plan, trace, adc=1., drive=1.):
    if trace['cases'] != FRAMES or trace['missing'] or (plan['exact'] and trace['extra']):
        raise ValueError('incorrect or incomplete service')
    policy = plan['policy']
    all_dirty = policy == 'all' or (not plan['meters'] and plan['constant'] == FULL)
    digital = policy == 'locations'
    meters, taps = plan['meters'], plan['taps']
    storage = 2
    base = 3 + .001 * (16 + CONTEXT) + (0 if digital else 1 + DRIVE * 1000)
    sensor = route = local = 0.
    conversions = 0
    time = .001
    if all_dirty:
        base = storage = 0
    elif policy == 'fft':
        storage += BUFFER['pooled5']
        time += WINDOW * 1000
        conversions = SAMPLES
        sensor = WINDOW * 1000 + .001 * adc * SAMPLES
        local = .001 * (SAMPLES * 8 + 2 * 65 + ENCODER)
    elif digital:
        local = .001 * ENCODER
    elif meters:
        storage += 4 + 6 * meters
        time += DRIVE * 1000
        route = 1 + drive * DRIVE * 1000
        sensor = (meters + 1) * WINDOW * 1000
        local = .001 * (taps + 32 + (16 + 5 + 32 + 32) * meters)
    else:
        raise ValueError('no reader')
    if time > DEADLINE_MS:
        raise ValueError('late mask')
    idle = 0 if all_dirty else SLOT * 1000 * (1 + storage * 8e-6) + 1000 / FRAMES
    frontend = base + route + sensor + local + idle
    paid = trace['dirty'] + trace['extra']
    return dict(design=plan['design'], policy=policy, width=plan['width'], exact=plan['exact'],
                adc_pj=adc, drive_uw=drive, cases=FRAMES, meters=meters, taps=taps, samples=conversions,
                storage=storage, ms=time, base_nj=base, route_nj=route, sensor_nj=sensor, local_nj=local,
                idle_nj=idle, mask_nj=frontend, dirty=trace['dirty'], extra=trace['extra'], windows=paid,
                with_model_nj=frontend + paid * TARGET_NJ / FRAMES)


def ledger(plans, trials):
    active = [row for row in trials if row['stressed'] and row['stage'] == 'balanced' and row['offset'] >= 0]
    reference, = [row for row in active if row['design'] == 'direct']
    direct = dict(design='direct', width=0, meters=0, taps=0, constant=0, exact=True)
    for adc in ADC_PRICES:
        for drive in (1., 0.):
            for name in ('fft', 'locations', 'all'):
                plan = dict(direct, policy=name, exact=name != 'all')
                trace = reference if name != 'all' else dict(reference, extra=CONTEXT * FRAMES - reference['dirty'])
                yield price(plan, trace, adc, drive)
            for plan in plans:
                trace, = [row for row in active if row['offset'] == ALLOWANCE and all(
                    plan[key] == row[key] for key in ('design', 'policy', 'width'))]
                yield price(plan, trace, adc, drive)


def comparison(bills):
    for row in bills:
        options = [item for item in bills if item['adc_pj'] == row['adc_pj'] and item['drive_uw'] == row['drive_uw']
                   and item['exact'] and item['policy'] != 'locations' and item['design'] in ('direct', 'wired')]
        control = min(options, key=lambda item: item['mask_nj'])
        difference = row['mask_nj'] - control['mask_nj']
        tie = -difference * FRAMES / row['extra'] if row['extra'] and difference < 0 else None
        yield dict(design=row['design'], policy=row['policy'], width=row['width'], adc_pj=row['adc_pj'],
                   drive_uw=row['drive_uw'], control=control['design'] + '_' + control['policy'],
                   exact_nj=control['mask_nj'], mask_delta_nj=difference, per_extra_tie_nj=tie,
                   total_delta_nj=row['with_model_nj'] - control['with_model_nj'])


def floors():
    common = 4 + DRIVE * 1000 + .001 * (16 + CONTEXT) + 1000 / FRAMES + SLOT * 1000
    for rule, meters in (('binary', ceil(log2(RESULTS))), ('or', CONTEXT)):
        yield dict(rule=rule, outcomes=RESULTS, meters=meters, common_nj=common,
                   floor_nj=common + meters * WINDOW * 1000)


def guard_costs(plans, challenges, envelope):
    for stage, records in (('common', challenges), ('envelope', envelope)):
        for row in records:
            if row.get('stage', 'balanced') != 'balanced' or row.get('mode', 'guarded') != 'guarded' or row['offset'] < 0:
                continue
            settings, = [plan for plan in plans if (plan['design'], plan['policy']) == (row['design'], row['policy'])]
            service = price(dict(settings, exact=False), row)
            bound = row.get('bound')
            yield dict(stage=stage, design=row['design'], condition=row['condition'], extra=row['extra'],
                       mask_nj=service['mask_nj'], with_model_nj=service['with_model_nj'], bound=bound,
                       upper_nj=service['mask_nj'] + (row['dirty'] + bound) * TARGET_NJ / FRAMES
                       if bound is not None else None)