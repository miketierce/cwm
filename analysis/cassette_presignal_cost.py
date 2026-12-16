"""R301. Explicit calibration, arrays, converters and scheduled service costs."""

from analysis.cassette_frame_sampling import RATE, WINDOWS
from analysis.cassette_presignal_clock import LAYOUTS


def dimensions(method):
    if method == 'bridge9':
        return 10, 'phase'
    if method == 'stacked':
        return 14, 'split'
    if method.endswith(('_joint', '_split')):
        return (6 if '_time_' in method else 9), method.rsplit('_', 1)[1]
    if method in ('static', 'after', 'span12', 'span48'):
        return 7, 'split'
    raise ValueError('unknown cost plan')


def budget(row):
    method, stride, sites = row['method'], row['stride'], row['sites']
    dimension, rule = dimensions(method)
    early = len(LAYOUTS[method]) if method in LAYOUTS else 0
    late = len(WINDOWS.ravel()) // stride
    samples = late * sites + early
    if samples != row['samples'] or sites != 1 + int(method in ('stacked', 'bridge9')):
        raise ValueError('inconsistent receiver bill')
    after = method == 'after' or method.startswith('after_')
    deadline = (WINDOWS.ravel()[-stride] + 1) * 1000. / RATE
    templates = 13 * dimension
    mapping = 9 * sites * dimension
    predictor = 9 * early
    cached = dict(joint=0, split=12 * dimension, phase=12 * (dimension - 1))[rule]
    correlation = templates + cached + dict(joint=0, split=dimension, phase=12)[rule]
    bare = 16 * (templates + mapping + predictor + late) + 8 * early
    return dict(method=method, stride=stride, rule=rule, sites=sites, streams=sites, bits=12,
                early=early, late=sites * late, samples=samples, payload=(12 * samples + 7) // 8,
                install_cycles=1, install_samples=samples, use_cycles=1, force2_ms=1. / 6,
                drive_ms=5 if after else 0, deadline_ms=deadline, arrival_ms=deadline + .25,
                elapsed_ms=deadline if after else 5. + deadline, dimension=dimension,
                map_bytes=16 * mapping, template_bytes=16 * templates, kernel_bytes=16 * late,
                predictor_bytes=16 * predictor, installed_bytes=8 * early, bare_bytes=bare,
                cached_bytes=bare + 16 * cached, mix_real_complex=late * sites,
                forecast_real_complex=predictor, map_complex=mapping, score_complex=correlation,
                possible=row['fixtures'], correct=row['correct'], certified=row['certified'],
                arrival_off=row['windows'], read_off=0 if after else row['windows'],
                robust_arrival=row['robust'], robust_read=0 if after else row['robust'])


def costs(windows):
    for row in windows:
        if row['clock'] == 'shared' and row['bits'] == 12:
            yield budget(row)