"""R135. One clock, one velocity aperture, four fixed reference codes."""

import numpy as np

from analysis.cassette_clock_envelope import STEPS
from analysis.cassette_event_bank import owners, ports
from analysis.cassette_exception import COUNT
from analysis.cassette_execution_report import rows
from analysis.cassette_joint_rom import FOLLOWUP
from analysis.cassette_opposed import CASES
from analysis.cassette_phase_plane import BLOCKED, PRIOR, saved_launch
from analysis.cassette_phase_window import CENTERS
from analysis.cassette_rom_service import address
from simulations.cassette_crossing import RISING, WINDOW, evaluate, history_bound, sample, wrong_at_each_time
from simulations.cassette_fixed_rom import ALLOWANCE, recognition
from simulations.cassette_joint_rom import firing, relative_scores
from simulations.cassette_phase_plane import aperture, observe, plane


TIME = CENTERS[32]
CODES = {3: 1577, 4: 1194, 6: 783}
OPPOSITE = 838
JITTER = 15.625e-9


def lines(width, rule='early'):
    yield -1, FOLLOWUP * (3 / width) if rule == 'symmetric' else CODES[width] / STEPS
    if width == 6 and rule != 'single':
        yield 1, FOLLOWUP / 2 if rule == 'symmetric' else OPPOSITE / STEPS


def meter(parts, **conditions):
    terms = plane(parts, *ports(parts), **conditions)
    averaged = aperture(terms)[1]
    offsets = TIME + np.array([-JITTER, 0., JITTER])
    field = evaluate(averaged, offsets, WINDOW) * RISING[:, None, None]
    _, _, full_pad = sample(averaged, RISING, 1)
    return field, history_bound(terms[1], RISING), full_pad * (JITTER / WINDOW) ** 2


def bound(field, members, threshold, memory, settings, pad=None):
    loss, bias = settings
    if pad is None:
        field = field[:, :, 1:2]
        pad = 0.
    noise = ALLOWANCE + (memory + 1.1 * pad) * (1 + loss)
    levels = np.full(field.shape[-1], threshold)
    low, high = (relative_scores(field.transpose(2, 0, 1), levels, .25, loss, bias, sense).transpose(1, 2, 0)
                 for sense in (False, True))
    hits = low[np.arange(3), members].sum(axis=1).min(axis=1)
    wrong, ids = wrong_at_each_time(high, members)
    return hits.min() - noise, -wrong.max() - noise, int(address(members[hits.argmin()])), int(address(ids[wrong.argmax()]))


def examine(layout, base, expected, rule='early', audited=True, **conditions):
    counts = np.zeros(COUNT, int)
    output = np.zeros(COUNT, int)
    retained = np.zeros(COUNT, int)
    straps = np.zeros(COUNT, int)
    reports, selected = [], []
    misses = extras = 0
    for index, (parts, value) in enumerate(layout):
        field, memory, pad = meter(parts, **conditions)
        members = owners(parts)
        observations = []
        safe = True
        for branch, (sign, level) in enumerate(lines(len(parts), rule)):
            ids = members[branch:branch + 1] if len(parts) == 6 else members
            sense = sign * field
            fired = firing(sense[:, :, 1].real, level)
            observations.append(fired)
            if not audited:
                continue
            record = dict(row=index, width=len(parts), branch=branch, keys=len(ids), polarity=sign,
                          threshold=level, memory=memory, interpolation=pad,
                          misses=' '.join(map(str, np.setdiff1d(address(ids), fired))),
                          extras=len(np.setdiff1d(fired, address(ids))))
            for stage in ('guarded', 'jitter', 'loss5'):
                settings = CASES['guarded' if stage == 'jitter' else stage]
                hit, reject, weakest, other = bound(sense, ids, level, memory, settings, pad if stage == 'jitter' else None)
                record.update({stage + '_hit': hit, stage + '_reject': reject, stage + '_weakest': weakest,
                               stage + '_rival': other, stage + '_margin': min(hit, reject)})
            reports.append(record)
            safe &= record['guarded_margin'] > 0
        hits = np.concatenate(observations)
        targets = address(members)
        counts[hits] += 1
        output[hits] = value
        misses += len(np.setdiff1d(targets, hits))
        extras += len(np.setdiff1d(hits, targets))
        if audited and safe and not (len(parts) == 6 and rule == 'single'):
            np.testing.assert_array_equal(np.sort(hits), np.sort(targets))
            selected.append(index)
            retained[hits] += 1
            straps[hits] = value
    actual = recognition(counts, output, base)
    if retained.max() > 1:
        raise ValueError('two retained rows fired')
    accepted = recognition(retained, straps, base)
    audit = base.copy()
    for index in selected:
        parts, value = layout[index]
        audit[address(owners(parts))] = value
    np.testing.assert_array_equal(accepted, audit)
    summary = dict(rule=rule, missed=misses, false=extras, conflicts=(counts > 1).sum(), wrong=(actual != expected).sum())
    return summary, reports, selected, accepted


def replay_trials(layout, matches):
    for index in BLOCKED:
        parts = layout[index][0]
        field = observe(aperture(plane(parts, *ports(parts))), [TIME])
        cases = [('R130', record) for record in rows(PRIOR / 'witnesses.csv', test='rising', row=index)]
        cases.extend(('R132', record) for record in rows(PRIOR / 'intervals.csv', row=index))
        for pair in matches:
            if pair['row'] == index and pair['mode'] == 'mean':
                cases.append(('R133', dict(pair, offset=pair['offset_v'])))
        for source, record in cases:
            query = int(record.get('query', record.get('rival')))
            state, _ = saved_launch(record, field)
            velocity = state[1, 0]
            score = max(sign * velocity - level for sign, level in lines(len(parts)))
            wanted = query in address(owners(parts))
            yield dict(row=index, source=source, interval=record.get('interval'), query=query, wanted=wanted,
                       velocity=velocity, fired=score > 0, margin=score if wanted else -score)


def coverage(layout, records):
    clock = {int(item['row']) for item in rows(PRIOR / 'clock_rows.csv') if float(item['rounded_min']) > 0}
    for index, (parts, _) in enumerate(layout):
        channels = [row for row in records if row['row'] == index]
        margins = {stage: min(row[stage + '_margin'] for row in channels) for stage in ('guarded', 'jitter', 'loss5')}
        yield dict(row=index, width=len(parts), keys=len(owners(parts)), clock=index in clock,
                   retained=margins['guarded'] > 0, **margins)