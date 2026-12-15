"""R130. Apply one common time gate to the frozen 567-pickup layout."""

import numpy as np

from analysis.cassette_exception import COUNT, SIZE
from analysis.cassette_joint_rom import FOLLOWUP
from analysis.cassette_opposed import CASES
from analysis.cassette_rom_service import address
from simulations.cassette_crossing import DWELL, RISING, WINDOW, candidates, certified, components, history_bound, maxima, sample
from simulations.cassette_fixed_rom import DRIVE, TONES, drawings, recognition
from simulations.cassette_joint_rom import extreme, relative_scores


SHORT = 5e-6


def ports(parts):
    if len(parts) == 6:
        return (0, 1, 2, 0, 1, 2), (1, 1, 1, -1, -1, -1)
    if len(parts) in (3, 4):
        return (0,) * (len(parts) - 2) + (1, 2), (1,) * len(parts)
    raise ValueError('unknown drawing')


def owners(parts):
    """Only for auditing intended hits, never used by the latch."""
    sizes = drawings()
    labels = abs(np.asarray(parts)[:, None] - sizes).argmin(axis=1)
    np.testing.assert_array_equal(sizes[labels], parts)
    if len(parts) == 6:
        return labels.reshape(2, 3)
    return np.array([[first, *labels[-2:]] for first in labels[:-2]])


def row_events(terms, drives, threshold, window, intervals=128):
    field, _, pad = sample(terms, drives, intervals, window)
    hits, unresolved = candidates(field, pad, threshold)
    count = len(hits)
    while len(unresolved) and intervals < 4096:
        intervals *= 2
        refined, _, error = sample(terms, drives, intervals, window)
        keys = np.column_stack(np.unravel_index(unresolved, (SIZE,) * 3))
        peaks = maxima(refined.real, keys)
        hits = np.r_[hits, unresolved[peaks > threshold]]
        unresolved = unresolved[(peaks <= threshold) & (peaks + error > threshold)]
    if len(unresolved):
        raise ValueError('unresolved continuous crossing')
    if len(hits) != count:
        hits.sort()
    return hits, field, pad


def examine(layout, base, expected, label, drives=RISING, window=WINDOW, checks=CASES, **conditions):
    records = []
    counts = np.zeros(COUNT, dtype=np.int32)
    answers = np.zeros(COUNT, int)
    for index, (parts, strap) in enumerate(layout):
        coupled = components(parts, *ports(parts), window, **conditions)
        threshold = FOLLOWUP * (3 / len(parts))
        hits, field, pad = row_events(coupled, drives, threshold, window)
        if label == 'center':
            center = field.shape[2] // 2
            hits, _ = candidates(field[:, :, center:center + 1], 0., threshold)
        answers[hits] = strap
        counts[hits] += 1
        members = owners(parts)
        targets = address(members)
        memory = history_bound(coupled, drives, window)
        item = dict(test=label, row=index, width=len(parts), keys=len(members), threshold=threshold,
                    misses=len(np.setdiff1d(targets, hits)), false=len(np.setdiff1d(hits, targets)),
                    memory=memory, interpolation=pad)
        for stage, limits in checks.items():
            result = certified(field, members, threshold, pad, memory, limits, window)
            item.update({f'{stage}_{key}': result[key] for key in ('hit', 'dwell', 'reject', 'passing')})
            item[stage + '_rival'] = int(address(result['rival']))
            item[stage + '_miss_key'] = int(address(result['miss_key']))
            item[stage + '_tick'] = result['tick']
        records.append(item)
    output = recognition(counts, answers, base)
    different = output != expected
    identity = dict(test=label, rows=len(layout), keys=sum(item['keys'] for item in records),
                    misses=sum(item['misses'] for item in records), false=sum(item['false'] for item in records),
                    conflicts=(counts > 1).sum(), wrong=different.sum(), first_bad=different.argmax() if different.any() else None)
    summary = []
    for stage in checks:
        good = [item for item in records if item[stage + '_passing'] == item['keys']]
        summary.append(dict(**identity, stage=stage, passing=len(good), covered=sum(item['keys'] for item in good),
                            all_hits=sum(item[stage + '_dwell'] > 0 for item in records),
                            all_reject=sum(item[stage + '_reject'] > 0 for item in records),
                            min_hit=min(item[stage + '_hit'] for item in records),
                            min_dwell=min(item[stage + '_dwell'] for item in records),
                            min_reject=min(item[stage + '_reject'] for item in records)))
    return records, summary, output, identity


def launch(parts, record, window, maximize):
    """Keep the chosen adverse setting constant even when a different time becomes decisive."""
    field, _, _ = sample(components(parts, *ports(parts), window), RISING, 128, window)
    threshold = FOLLOWUP * (3 / len(parts))
    key = record['guarded_rival' if maximize else 'guarded_miss_key']
    ids = np.array(np.unravel_index(key, (SIZE,) * 3))
    loss, bias = CASES['guarded']
    if maximize:
        tick = record['guarded_tick']
    else:
        lower = relative_scores(field.transpose(2, 0, 1), np.full(field.shape[-1], threshold), .25, loss, bias, False)
        tick = lower[:, np.arange(3), ids].sum(axis=1).argmax()
    instant = field[:, :, tick]
    sense = 1 if maximize else -1
    _, phase, offset = extreme(instant, ids, .25, maximize)
    projected = (instant[np.arange(3), ids] * np.exp(1j * phase)).real
    transfer = 1 + sense * loss * np.sign(projected)
    bias_factor = 1 - sense * bias
    gains = 1 + sense * .1 * np.sign(projected * transfer - threshold * bias_factor / 3)
    return ids, gains, phase, transfer, offset, bias_factor


def replay_launch(layout, record, base, expected, window, maximize):
    index = record['row']
    ids, gains, phase, transfer, offset, bias = launch(layout[index][0], record, window, maximize)
    source = RISING * gains * np.exp(1j * phase)
    monitor = gains.mean() * bias
    hits, long_hits, uncertain = [], [], []
    intervals = 256
    for row, (parts, value) in enumerate(layout):
        terms = components(parts, *ports(parts), window)
        reduced = (terms[0], terms[1][np.arange(3), ids], terms[2][np.arange(3), ids])
        drive = source * transfer if row == index else source
        noise = offset if row == index else 0.
        threshold = FOLLOWUP * (3 / len(parts)) * monitor
        trace, error = query_motion(reduced, ids, drive, window, intervals)
        trace += noise
        length = int(np.ceil(DWELL * intervals / window)) + 1
        sustained = np.lib.stride_tricks.sliding_window_view(trace, length).min(axis=1).max() - error
        if sustained > threshold:
            long_hits.append(row)
        if trace.max() > threshold:
            hits.append(row)
        elif trace.max() + error > threshold:
            uncertain.append(row)
        if row == index:
            limiting = dict(peak=trace.max(), peak_upper=trace.max() + error, sustained_lower=sustained, threshold=threshold)
    key = int(address(ids))
    output = layout[hits[0]][1] if len(hits) == 1 else base[key]
    return dict(test=record['test'], row=index, width=record['width'], goal='false' if maximize else 'miss',
                query=key, **{f'gain_{bus}': gains[bus] for bus in range(3)},
                **{f'phase_{bus}': phase[bus] for bus in range(3)},
                **{f'transfer_{bus}': transfer[bus] for bus in range(3)},
                offset=offset, bias=bias, **limiting, hits=len(hits), sustained=len(long_hits), unresolved=len(uncertain),
                base=base[key], expected=expected[key], actual=output, wrong=bool(output != expected[key]) if not uncertain else None)


def query_motion(terms, ids, drive, window, intervals):
    """Time history of one requested triple without generating the other 62 tone responses."""
    poles, steady, free = terms
    times = np.linspace(-window / 2, window / 2, intervals + 1)
    angular = 2 * np.pi * TONES[ids]
    forced = (drive * steady) @ np.exp(1j * angular[:, None] * times)
    motion = (drive @ free) @ np.exp(poles[:, None] * (DRIVE - window / 2 + times))
    curvature = abs(drive * steady) @ (angular ** 2)
    curvature += abs(drive @ free) @ (abs(poles) ** 2 * np.exp(poles.real * (DRIVE - window)))
    return (forced + motion).real, curvature * (window / intervals) ** 2 / 8


def curve_map(layout, clocks, selected, base):
    """Replay the signed drive without using target addresses to choose candidates."""
    counts = np.zeros(COUNT, int)
    values = np.zeros(COUNT, int)
    crossings = []
    for index in selected:
        parts, value = layout[index]
        reference = clocks[len(parts)]
        field, _, pad = sample(components(parts, *ports(parts), WINDOW), RISING, len(reference) - 1)
        adjusted = field.real - reference / 3
        hits, unknown = candidates(adjusted, pad, 0.)
        if len(unknown):
            raise ValueError('ambiguous event at rounded reference')
        counts[hits] += 1
        values[hits] = value
        crossings.append((index, hits))
    for index, hits in crossings:
        np.testing.assert_array_equal(np.sort(address(owners(layout[index][0]))), hits)
    if counts.max() > 1:
        raise ValueError('multiple passing rows')
    return recognition(counts, values, base)