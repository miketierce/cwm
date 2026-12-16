"""R312. Fixed layouts and the complete-window service supplied by each schedule."""

from analysis.cassette_frame_sampling import RATE
from analysis.cassette_presignal import POST
from simulations.cassette_synchrony import DOSES


def layout(method, sites, points, hybrid=False):
    if sites == 1:
        return (6 if '_time_' in method else 7), ('joint' if method.endswith('joint') else 'split')
    if method == 'stacked':
        return 14, 'split'
    return (9 if hybrid or method == 'late_null' else 10), 'phase'


def bill(study, row, sites, points, slots):
    method = row['method']
    if method in ('known_rate', 'oracle'):
        raise ValueError('a true clock is not a deployed reader')
    hybrid = study == 'R311'
    dimension, rule = layout(method, sites, points, hybrid)
    late = 9 * sites * points
    early = {'span12': 12, 'affine12': 12, 'span48': 48, 'affine48': 48}.get(method, 0)
    samples = early * sites + late
    if samples != row['samples'] or len(slots) != 9:
        raise ValueError('inconsistent sample schedule')
    last = slots[-1] + {1: 0, 2: 4, 4: 12}[points]
    if not 0 <= last < 16:
        raise ValueError('outside final cycle')
    deadline = (POST[128 + last] + 1 - 240) * 1000. / RATE
    active = method.startswith('after_')
    width = 8 if points == 1 else 16
    kernel = {1: 0, 2: 9, 4: 36}[points]
    rank = (2 if method.startswith('affine') else 1) if sites == 2 and early else 0
    correction = (10 if hybrid else dimension) * rank if sites == 2 else 9 * early
    maps = 9 * sites * (dimension + (10 if hybrid else 0))
    templates = 13 * dimension
    extra = 9 if method == 'scalar' else 0
    directions = {'joint': 0, 'split': 12 * dimension, 'phase': 12 * (dimension - 1)}[rule]
    if hybrid:
        directions = 12 * 9
    coefficients = templates + maps + extra + correction + kernel + (directions if hybrid else 0)
    installed = early * sites * 8
    taps = rank * early
    bare = width * coefficients + installed + 8 * taps + 9 + early
    cached = bare if hybrid else bare + width * directions
    return dict(study=study, method=method, rule=row.get('rule', 'stride4'), points=points,
                slots=' '.join(map(str, slots)), sites=sites, streams=sites, samples=samples, early=sites * early,
                late=late, bytes_in=(12 * samples + 7) // 8, installation=samples, install_cycles=1,
                use_cycles=1, force2_ms=1. / 6, gate_ms=deadline, from_contact_ms=deadline + .25,
                from_drive_ms=deadline if active else 5. + deadline, dimension=dimension, coefficient_bytes=width,
                kernel_bytes=width * kernel, template_bytes=width * templates, map_bytes=width * maps,
                correction_bytes=width * (correction + extra), installed_bytes=installed, slots_bytes=9 + early,
                tap_bytes=8 * taps, location_bytes=width * directions if hybrid else 0,
                bare_bytes=bare, cached_bytes=cached, real_tap_products=taps, mix_products=sites * kernel,
                map_products=maps, correction_products=correction, score_products=templates + directions +
                dict(joint=0, split=dimension, phase=12)[rule], scalar_projection_terms=2 * extra,
                fixtures=row['fixtures'], correct=row['correct'], certified=row['certified'],
                complete=row['windows'], robust=row['robust'], served=0 if active else row['windows'],
                robust_served=0 if active else row['robust'])


def costs(pairs, singles, validation, hybrids):
    for row in pairs:
        if row['dose'] == DOSES[-1] and row['clock'] == 'drifting' and row['method'] != 'known_rate':
            yield bill('R307', row, 2, 4, [row['offset']] * 9)
    for row in singles:
        if row['dose'] == DOSES[-1] and row['clock'] == 'drifting':
            yield bill('R307', row, 1, 4, [0] * 9)
    schedules = {}
    for row in validation:
        if row['clock'] != 'drifting':
            continue
        slots = list(map(int, row['slots'].split()))
        if row['points'] == 1 and row['sites'] == 2:
            schedules[row['rule']] = slots
        yield bill('R310', row, row['sites'], row['points'], slots)
    for row in hybrids:
        if row['clock'] == 'drifting':
            yield bill('R311', row, 2, 1, schedules[row['rule']])