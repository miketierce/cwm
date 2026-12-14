"""R118. Counts and explicit sensitivity prices per correctly verified greedy output."""

from analysis.cassette_exception import RATE, SAMPLES, SIZE


BASE_BYTES = SIZE ** 2
APERTURE_MS = 1000 * SAMPLES / RATE
DEADLINE_MS = 4.568


def events(row, cold=False, copy=False):
    path = 'bitset' if copy else row['path']
    e3 = path in ('nominal', 'enrolled')
    wire = path in ('filter', 'flat')
    attempts = row['attempts']
    tokens = row['tokens']
    if row['wrong'] or row['windows'] != tokens + row['discarded']:
        raise ValueError('not a verified service')
    issued = attempts if e3 or wire else 0
    calibration = selections = search = 0
    if e3 and cold:
        calibration, selections, search = (2 * SIZE, 2, 0) if path == 'nominal' else (4 * 2 * 5 * 121, 8, 6840)
    points = issued + calibration
    samples = points * SAMPLES * (8 if e3 else 1)
    processing = samples + points * (14 * SAMPLES + 11) if e3 else 2 * samples
    settling = points * 50. if e3 else 0.
    acquisition = 1000 * samples / RATE
    drive = settling + acquisition
    setup = 100 * (int(e3) + selections)
    storage = BASE_BYTES if path != 'serial' else 0
    operations = 2 * tokens + attempts + row['discarded']
    helper = 2 * attempts
    if path == 'sparse':
        storage += 892 * 4
        helper += 3 * attempts + 2 * row['probes']
    elif row['stage'] >= 0:
        storage += 3
        helper += 3 * attempts
        if e3:
            storage += 11 + 6 * SAMPLES
        elif wire:
            storage += 13 + 8
        else:
            storage += 9 if copy else 1
    helper += 2 * points + calibration + 2 * SIZE * search
    candidate_ms = (50 + 8 * APERTURE_MS) if e3 else (APERTURE_MS if wire else 0.)
    return dict(helper_bytes=storage, issued=issued, unused=issued - row['enabled'] if issued else 0,
                calibration=calibration, setup_ms=setup, settle_ms=settling, drive_ms=drive,
                acquire_ms=acquisition, samples=samples, processing=processing, operations=operations + helper,
                candidate_aperture_ms=candidate_ms, aperture_fits=candidate_ms <= DEADLINE_MS)


def price(row, counts):
    duration = row['singles'] + 1.5 * row['attempts'] + counts['setup_ms'] + counts['drive_ms']
    duration += counts['operations'] * 1e-6
    idle_nj = duration * (1 + 8 * counts['helper_bytes'] * 1e-6)
    front_nj = counts['drive_ms'] + counts['acquire_ms'] + .001 * (counts['samples'] + counts['processing'])
    other = 1000 + counts['operations'] + idle_nj + front_nj
    single = row['singles'] * 1000
    return dict(standing_nj=idle_nj, frontend_nj=front_nj, other_nj=other,
                per_token_pair_1_5_nj=(single + 1500 * row['attempts'] + other) / row['tokens'],
                per_token_pair_2_nj=(single + 2000 * row['attempts'] + other) / row['tokens'])


def ledger(verified):
    for row in verified:
        physical = row['path'] in ('nominal', 'enrolled')
        variants = ('warm', 'cold', 'copy') if physical else ('warm',)
        for variant in variants:
            counts = events(row, cold=variant == 'cold', copy=variant == 'copy')
            yield dict(path=row['path'], stage=row['stage'], variant=variant, **counts, **price(row, counts))