"""R164. One exact veto bit from a set of simultaneous precursor tones."""

import numpy as np

from analysis.cassette_exception import SIZE
from analysis.cassette_native import BINS, RATE, SAMPLES
from analysis.cassette_run_gate import ROWS, WIDTH
from analysis.cassette_run_study import OUTPUT as PRIOR
from simulations.cassette_chord import (
    COMMON_GATE, LIMIT, SCALE, combined_guard, electrical_history, electrical_modes, guard, integrate,
    junction_model, largest, meter,
    parts, power_guard, power_history, power_terms, work,
)
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, TONES


LSB = 4 / 128
THRESHOLD = .22
GRID = np.arange(SAMPLES) / RATE
ARITHMETIC = .005
QUALITIES = (300, 150, 600)
LANES = (4, 2, 8)
CIRCUITS = (4, 1, 8)
STRESSES = dict(larger=dict(offset=1.), smaller=dict(offset=-1.), mass=dict(added_mass=.001))


def masks():
    """Lift 64-bit exception ranks back onto the 65 physical ID frequencies."""
    with np.load(PRIOR / 'images.npz', allow_pickle=False) as data:
        bits = data['mask'][:, None] >> np.arange(WIDTH, dtype=np.uint64) & 1
        answers = data['dense'][SIZE:].reshape(ROWS, WIDTH)
        np.testing.assert_array_equal(bits, answers != data['default'][:, None])
    rows = np.arange(ROWS)[:, None]
    ranks = np.arange(WIDTH)[None, :]
    selected = np.zeros((ROWS, SIZE), bool)
    selected[rows, ranks + (ranks >= rows % SIZE)] = bits
    return selected


def voltage(ids, gain=1., phase=0., time=GRID, offset=0.):
    """Stimulus only. The final input axis lists the components of one real signal."""
    ids, gain, phase = np.broadcast_arrays(ids, gain, phase)
    angles = 2 * np.pi * (TONES[ids] + offset)[..., None] * time + phase[..., None]
    return SCALE * (gain[..., None] * np.cos(angles)).sum(axis=-2)


def quantize(waves):
    return np.clip(np.rint(waves / LSB), -128, 127) * LSB


def folded(waves, mask):
    """Test only the selected Fourier coefficients of the paid sample buffer."""
    if waves.shape[-1] != SAMPLES or mask.shape != (SIZE,) or mask.dtype != bool:
        raise ValueError('expected one aperture and one physical ID mask')
    selected = BINS[mask]
    if not len(selected):
        return np.zeros(waves.shape[:-1], bool)
    roots = np.exp(-2j * np.pi * selected[:, None] * np.arange(SAMPLES) / SAMPLES)
    magnitudes = 2 * np.abs(quantize(waves) @ roots.T) / SAMPLES
    return (magnitudes > THRESHOLD).any(axis=-1)


def limits():
    peak = LIMIT * SCALE * HIGH + ALLOWANCE * np.sqrt(SAMPLES / 2)
    error = ALLOWANCE + LSB / np.sqrt(2.)
    return dict(peak=peak, rail=127 * LSB, absent_upper=error, present_lower=SCALE * LOW - error,
                threshold=THRESHOLD)


def projection_limits(bits):
    steps = 2 ** (bits - 1)
    step = 4 / steps
    error = ALLOWANCE + step / np.sqrt(2.) + ARITHMETIC
    peak = limits()['peak']
    rail = (steps - 1) * step
    return dict(bits=bits, step=step, peak=peak, rail=rail, absent_upper=error, present_lower=SCALE * LOW - error,
                threshold=THRESHOLD, certified=peak < rail and error < THRESHOLD < SCALE * LOW - error)


def pooled(waves, mask):
    if waves.shape[-1] != SAMPLES or mask.shape != (SIZE,) or mask.dtype != bool:
        raise ValueError('expected one aperture and one physical ID mask')
    if not mask.any():
        return np.zeros(waves.shape[:-1], bool)
    samples = np.clip(np.rint(waves / .25), -16, 15) * .25
    values = np.fft.rfft(samples, axis=-1)[..., BINS[mask]]
    return np.sum(abs(values) ** 2, axis=-1) > (SAMPLES * THRESHOLD / 2) ** 2


def screen(selected, quality):
    """Group only physically identical masks; the public excluded ID still varies by row."""
    groups, inverse = np.unique(selected, axis=0, return_inverse=True)
    for group, mask in enumerate(groups):
        if not mask.any():
            continue
        model = junction_model(mask, quality)
        for row in np.flatnonzero(inverse == group):
            legal = np.arange(SIZE) != row % SIZE
            bound, wanted, rivals = guard(model, mask, legal)
            on = meter(model, np.array([wanted]), np.array([SCALE * LOW]))
            off = meter(model, rivals, np.full(len(rivals), SCALE * HIGH))
            conflict = off + ALLOWANCE >= on - ALLOWANCE
            if conflict and bound['certified']:
                raise ValueError('contradictory meter certificate')
            yield dict(quality=quality, row=row, group=group, last=row % SIZE, trailing=1 + row // SIZE,
                       width=mask.sum(), plates=len(parts(mask)), **bound, wanted=wanted,
                       rivals=' '.join(map(str, rivals)), on=on, off=off, conflict=conflict)


def audit_screen(records, selected):
    certified = [row for row in records if row['certified']]
    conflict = [row for row in records if row['conflict']]
    quality = records[0]['quality']
    if conflict:
        worst = max(conflict, key=lambda row: row['off'] - row['on'])
        model = junction_model(selected[worst['row']], quality)
        rivals = np.fromstring(worst['rivals'], sep=' ', dtype=int)
        for name, ids, gain in (('on', np.array([worst['wanted']]), LOW), ('off', rivals, HIGH)):
            observed = integrate(model, ids, np.full(len(ids), SCALE * gain))
            np.testing.assert_allclose(observed, worst[name], rtol=0, atol=1e-10)
    def count_parts(group):
        return sum({row['group']: row['plates'] for row in group}.values())

    return dict(quality=quality, nonempty=len(records), pickups=len({row['group'] for row in records}),
                plates=count_parts(records), forced=sum(row['forced_lower'] > row['forced_upper'] + 2 * ALLOWANCE
                                                        for row in records),
                certified=len(certified), certified_pickups=len({row['group'] for row in certified}),
                certified_plates=count_parts(certified), conflicts=len(conflict),
                unresolved=len(records) - len(certified) - len(conflict),
                witness=worst['row'] if conflict else None,
                largest_safe=max((row['width'] for row in certified), default=0))


def power_probes(model, wanted, rivals):
    prior = np.zeros_like(model[0])
    terms = power_terms(model)
    drives = np.zeros(SIZE, complex)
    drives[wanted] = SCALE * LOW
    on = work(terms, drives, prior)
    drives.fill(0.)
    drives[rivals] = SCALE * HIGH
    return on, work(terms, drives, prior)


def power_screen(selected, velocity):
    """Compile at nominal dimensions, then keep the nominal threshold under stress."""
    by_group = {}
    for record in velocity:
        by_group.setdefault((record['quality'], record['group']), []).append(record)
    for (quality, group), records in by_group.items():
        mask = selected[records[0]['row']]
        model = junction_model(mask, quality)
        changed = {}
        if quality == 300:
            changed = {name: junction_model(mask, quality, **scenario) for name, scenario in STRESSES.items()}
        for record in records:
            row = record['row']
            legal = np.arange(SIZE) != row % SIZE
            rivals = np.fromstring(record['rivals'], sep=' ', dtype=int)
            on, off = power_probes(model, record['wanted'], rivals)
            for copies in ((1, 2) if quality == 300 else (1,)):
                info = dict(quality=quality, copies=copies, row=row, group=group, width=record['width'],
                            plates=record['plates'] * copies)
                nominal = power_guard(model, mask, legal, copies)
                gate = nominal['threshold']
                yield dict(**info, **nominal, on=on, off=off, condition='nominal')
                for name, plant in changed.items():
                    test = power_guard(plant, mask, legal, copies)
                    wanted = np.flatnonzero(mask)[plant[1].real[mask].argmin()]
                    opponents = largest(plant[1].real, legal & ~mask)
                    positive, negative = power_probes(plant, wanted, opponents)
                    margin = min(test['present_lower'] - gate, gate - test['absent_upper'])
                    yield dict(**info, condition=name, threshold=gate, qualified=nominal['certified'],
                               margin=margin, certified=margin > 0, wanted=wanted,
                               rivals=' '.join(map(str, opponents)), on=positive, off=negative,
                               missed=positive - ALLOWANCE <= gate, false=negative + ALLOWANCE > gate)


def split(selected, lanes):
    """Assign only the resonators to lanes. Each live port still sees the full terminal."""
    if lanes not in LANES + CIRCUITS:
        raise ValueError('unregistered frequency split')
    colors = np.arange(SIZE) % lanes == np.arange(lanes)[:, None]
    groups, inverse = np.unique((selected[:, None] & colors).reshape(-1, SIZE), axis=0, return_inverse=True)
    wiring = inverse.reshape(len(selected), lanes)
    return groups, [ports[groups[ports].any(axis=1)] for ports in wiring]


def lane_screen(selected, lanes):
    groups, wiring = split(selected, lanes)
    legal = np.ones(SIZE, bool)
    pickups = {}
    for index, mask in enumerate(groups):
        if mask.any():
            model = junction_model(mask, 300)
            bounds = power_guard(model, mask, legal)
            pickups[index] = dict(lanes=lanes, port=index, width=mask.sum(), plates=len(parts(mask)), **bounds)
    routes = []
    for row, ports in enumerate(wiring):
        if not len(ports):
            continue
        members = [pickups[index] for index in ports]
        routes.append(dict(lanes=lanes, row=row, width=selected[row].sum(), ports=' '.join(map(str, ports)),
                           active=len(ports), plates=sum(item['plates'] for item in members),
                           singletons=sum(item['width'] == 1 for item in members),
                           certified=all(item['certified'] for item in members),
                           margin=min(item['margin'] for item in members),
                           noisy_certified=all(item['noisy_certified'] for item in members)))
    fitted = [record for record in routes if record['certified']]
    used = {index for record in fitted for index in wiring[record['row']]}
    summary = dict(lanes=lanes, active_rows=len(routes), qualified=len(fitted),
                   noisy=sum(record['noisy_certified'] for record in routes),
                   total_masks=len(pickups), built=len(used), plates=sum(pickups[index]['plates'] for index in used),
                   max_live=max((record['active'] for record in fitted), default=0),
                   reads=sum(record['active'] for record in fitted),
                   singleton_reads=sum(record['singletons'] for record in fitted),
                   min_margin=min(record['margin'] for record in routes))
    return summary, routes, list(pickups.values())


def stress_lanes(selected, pickups, name):
    """A missed veto must fool all live ports; a false alarm must use only legal clean tones."""
    groups, wiring = split(selected, 4)
    gates = {item['port']: item['threshold'] for item in pickups}
    bounds = np.zeros(len(groups))
    single = np.zeros((len(groups), SIZE))
    ordinary = [[] for _ in selected]
    uses = [[] for _ in groups]
    for row, active in enumerate(wiring):
        for index in active:
            uses[index].append(row)
    for index, gate in gates.items():
        model = junction_model(groups[index], 300, **STRESSES[name])
        revised = power_guard(model, groups[index], np.ones(SIZE, bool))
        bounds[index] = min(gate - revised['absent_upper'], revised['present_lower'] - gate)
        symmetric, hermitian, _, _ = power_terms(model)
        response = (symmetric + hermitian).real
        single[index] = (SCALE * LOW) ** 2 * response.diagonal() - gate
        for row in uses[index]:
            legal = ~selected[row] & (np.arange(SIZE) != row % SIZE)
            ids = largest(model[1].real, legal)
            score = (SCALE * HIGH) ** 2 * response[np.ix_(ids, ids)].sum()
            ordinary[row].append((score - gate, index, ids))
    for row, active in enumerate(wiring):
        if not len(active):
            continue
        strongest = single[active].max(axis=0)
        wanted = np.where(selected[row], strongest, np.inf).argmin()
        best = active[single[active, wanted].argmax()]
        excess, worst, rivals = max(ordinary[row], key=lambda item: item[0])
        yield dict(condition=name, row=row, margin=bounds[active].min(), certified=bounds[active].min() > 0,
                   wanted=wanted, best_port=best, on_excess=strongest[wanted], missed=strongest[wanted] <= ALLOWANCE,
                   rivals=' '.join(map(str, rivals)), worst_port=worst, off_excess=excess, false=excess > -ALLOWANCE)


def circuit_screen(selected, lanes):
    groups, wiring = split(selected, lanes)
    legal = np.ones(SIZE, bool)
    margins = np.full((3, len(groups)), -np.inf)
    thresholds = np.zeros(len(groups))
    lower = np.zeros(len(groups))
    upper = np.zeros(len(groups))
    for case, scale in enumerate((1., .999, 1.001)):
        frequencies = scale * TONES
        prior = electrical_history(frequencies)
        for index, mask in enumerate(groups):
            if not mask.any():
                continue
            model = electrical_modes(frequencies[mask])
            bounds = power_guard(model, mask, legal, branch_history=prior[mask].sum(axis=0))
            if not case:
                thresholds[index] = bounds['threshold']
                lower[index] = bounds['present_lower']
                upper[index] = bounds['absent_upper']
            margins[case, index] = min(thresholds[index] - bounds['absent_upper'],
                                       bounds['present_lower'] - thresholds[index])
    for row, active in enumerate(wiring):
        if not len(active):
            continue
        nominal, slower, faster = margins[:, active].min(axis=1)
        yield dict(lanes=lanes, row=row, width=selected[row].sum(), active=len(active), margin=nominal,
                   certified=nominal > 0, slower=slower, faster=faster,
                   present_lower=lower[active].min(), absent_upper=upper[active].max(),
                   thresholds=' '.join(str(value) for value in thresholds[active]))


def common_margin(record):
    return min(COMMON_GATE - record['absent_upper'], record['present_lower'] - COMMON_GATE)


def combined_rows(selected, pickups, circuits):
    groups, wiring = split(selected, 4)
    if any(common_margin(item) <= 0 for item in pickups):
        raise ValueError('common threshold fails on an installed pickup')
    four = {item['row']: item for item in circuits if item['lanes'] == 4}
    single = {item['row']: item for item in circuits if item['lanes'] == 1}
    models = {item['port']: junction_model(groups[item['port']], 300) for item in pickups}
    for row, active in enumerate(wiring):
        if not len(active):
            continue
        if common_margin(four[row]) <= 0:
            raise ValueError('common threshold fails on the direct circuit')
        combined = combined_guard([models[index] for index in active], selected[row])
        yield dict(row=row, live=len(active), glass_margin=common_margin(combined),
                   circuit_margin=common_margin(single[row]),
                   glass=len(active) > 1 and common_margin(combined) > 0,
                   circuit=len(active) > 1 and common_margin(single[row]) > 0)


def matched_circuit(selected, copies):
    branches = [electrical_modes(value) for value in TONES]
    prior = np.array([power_history(model, power_terms(model), copies) for model in branches])
    for row in np.flatnonzero(selected.any(axis=1)):
        mask = selected[row]
        model = electrical_modes(TONES[mask])
        bounds = power_guard(model, mask, np.arange(SIZE) != row % SIZE, copies, branch_history=prior[mask].sum(0))
        yield dict(row=row, copies=copies, active=1, width=mask.sum(), **bounds)