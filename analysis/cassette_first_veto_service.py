"""R196. Only a decision made before the next aperture can save a measurement."""

import numpy as np

from analysis.cassette_chord import GRID, STRESSES, voltage
from analysis.cassette_exception import SIZE
from analysis.cassette_first_veto import CLEAR, DESIGNS, first_veto, groups, resolve
from analysis.cassette_spatial import capture, selected_capture
from analysis.cassette_spatial_replay import stimulus
from simulations.cassette_chord import SCALE, electrical_modes
from simulations.cassette_first_veto import EARLY, LATE, aperture, histories, singleton_work, trajectory, wired_bank
from simulations.cassette_fixed_rom import ALLOWANCE, TONES, WINDOW
from simulations.cassette_level import enclosure, extrema
from simulations.cassette_spatial import circuit, hub, patch_model, singletons


DIRECT = ('rank', 'first', 'select', 'word')
ANALOG = ('hybrid', 'staged', 'defer', 'parallel')
LATCH_US = 1
CAPTURE_US = round(WINDOW * 1e6)
EARLY_US = round(EARLY * 1e6) + CAPTURE_US + LATCH_US
LATE_US = round(LATE * 1e6) + CAPTURE_US + LATCH_US


def events(count):
    record = {key: np.zeros(count, int) for key in ('answer', 'early', 'late', 'visited', 'finish_us')}
    record.update({key: np.zeros(count, bool) for key in ('stop', 'capture', 'secondary')})
    return record


def sampled(waves, stressed):
    values = waves.copy()
    if stressed:
        values[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
    return values


def first_mask(present, patches, implicit):
    first = present[:, patches[1]].any(axis=1)
    need = ~first & (len(patches) > 1)
    answer = np.where(first, 1, implicit)
    if need.any():
        remaining = present[need]
        for value, ids in patches.items():
            if value != 1:
                hit = remaining[:, ids].any(axis=1)
                answer[need] = np.minimum(answer[need], np.where(hit, value, CLEAR))
    return answer % CLEAR, first, need


def direct(waves, last, table, name, stressed=False, occupancy=None):
    """Public schedule, then one paid acquisition or a separate digital-set boundary."""
    implicit, patches = groups(table, last)
    trace = events(len(waves))
    if name == 'word':
        if occupancy is None:
            raise ValueError('an already digital input is a separate service')
        present = occupancy
        trace['finish_us'].fill(LATCH_US)
    else:
        values = sampled(waves, stressed)
        trace['capture'].fill(True)
        trace['finish_us'].fill(CAPTURE_US + LATCH_US)
        if name == 'select':
            pending = np.arange(len(values))
            trace['answer'].fill(implicit % CLEAR)
            for value, ids in patches.items():
                for tone in ids:
                    if not len(pending):
                        break
                    hit = selected_capture(values[pending], np.arange(SIZE) == tone)[:, tone]
                    trace['visited'][pending] += 1
                    trace['answer'][pending[hit]] = value
                    trace['stop'][pending[hit]] = value == 1
                    pending = pending[~hit]
            trace['finish_us'] += LATCH_US * trace['visited']
            return trace
        present = capture(values)
    if name == 'rank':
        trace['answer'][:] = resolve(present, table)
    elif name in ('first', 'word'):
        trace['answer'][:], trace['stop'][:], trace['secondary'][:] = first_mask(present, patches, implicit)
        trace['finish_us'] += LATCH_US * trace['secondary']
    else:
        raise ValueError('unknown direct path')
    return trace


def weights(tile, channels):
    matrix = np.zeros((len(channels), len(tile[0])))
    for index, row in enumerate(channels):
        ids = np.fromstring(row['ids'], sep=' ', dtype=int)
        positions = np.searchsorted(tile[0], ids)
        np.testing.assert_array_equal(tile[0][positions], ids)
        matrix[index, positions] = 1. if row['design'] in ('current', 'wired') else row['gain'] / len(ids)
    return matrix


def resonant(waves, last, table, tile, measure, slots, policy, early, late, stressed, optimistic=False):
    """Only high is a decision on the hybrid and defer paths. Never infer absence from it."""
    implicit, _ = groups(table, last)
    trace = events(len(waves))
    trace['answer'].fill(implicit % CLEAR)
    trace['finish_us'].fill(EARLY_US)
    one_sided = policy in ('hybrid', 'defer')
    if early:
        signal = measure(EARLY, slots, weights(tile, early))
        gates = np.array([row['stop' if one_sided else 'gate'] for row in early])
        low = signal - ALLOWANCE > gates
        high = signal + ALLOWANCE > gates
        if not one_sided:
            np.testing.assert_array_equal(low, high)
        trace['stop'][:] = (high if optimistic else low).any(axis=1)
        trace['early'].fill(len(early))
        trace['answer'][trace['stop']] = 1
    need = ~trace['stop']
    if need.any() and policy == 'hybrid':
        fallback = direct(waves[need], last, table, 'first', stressed)
        for field in ('capture', 'secondary', 'answer'):
            trace[field][need] = fallback[field]
        trace['finish_us'][need] = round(1e6 * LATE) + fallback['finish_us']
    elif need.any() and late:
        signal = measure(LATE, slots[need], weights(tile, late))
        gates = np.array([row['gate'] for row in late])
        hits = signal - ALLOWANCE > gates
        np.testing.assert_array_equal(hits, signal + ALLOWANCE > gates)
        priorities = np.array([row['priority'] for row in late])
        trace['answer'][need] = np.where(hits, priorities, implicit).min(axis=1) % CLEAR
        trace['late'][need] = len(late)
        trace['finish_us'][need] = LATE_US
    return trace


def guaranteed(tables, queries, channels):
    """Offline lower/upper envelopes for known supports. Never used in a controller."""
    branch = histories(EARLY)
    for row in channels:
        if row['policy'] != 'hybrid':
            continue
        last = row['last']
        active = (queries.last == last) & (queries.stage == 'balanced')
        inputs = queries.ids[active]
        ids = np.flatnonzero(tables[last] == 1)
        if row['design'] in ('current', 'wired'):
            model = electrical_modes(TONES[ids])
        else:
            _, patches = groups(tables[last], last)
            model = patch_model(hub(list(patches.values())), ids, row['gain'])
        bounds = enclosure(aperture(model, EARLY))
        if row['design'] == 'current':
            bounds = (*bounds[:3], branch[ids].sum(axis=0))
        first = (queries.truth[active] & 1) != 0
        stop, ruled_out = 0, 0
        for support in inputs[first]:
            low, high = extrema(bounds, support[support >= 0])
            stop += int(low > row['stop'])
            ruled_out += int(high <= row['stop'])
        yield dict(design=row['design'], last=last, cases=len(inputs), first=first.sum(),
                   guaranteed=stop, impossible=ruled_out, unresolved=first.sum() - stop - ruled_out)


def tolerance(tables, channels):
    """Singletons from rest: decide early and resolve only the outstanding cases."""
    for last, table in enumerate(tables):
        implicit, patches = groups(table, last)
        ids = np.delete(np.arange(SIZE), last)
        expected = table[ids]
        fallback = direct(voltage(ids[:, None]), last, table, 'first')['answer']
        np.testing.assert_array_equal(fallback, expected % CLEAR)
        fallback = np.where(fallback, fallback, CLEAR)
        for condition, change in dict(nominal={}, **STRESSES).items():
            tile = hub(list(patches.values()), **change)
            early = singleton_work(tile, EARLY)
            late = singletons(tile)
            for design in ('glass', 'capped'):
                group = [row for row in channels if row['last'] == last and row['design'] == design]
                first, = [row for row in group if row['policy'] == 'hybrid']
                parallel = [row for row in group if row['policy'] == 'parallel']
                leading = SCALE ** 2 * (early[ids] @ weights(tile, [first])[0]) - first['stop']
                scores = SCALE ** 2 * (late[ids] @ weights(tile, parallel).T) - [row['gate'] for row in parallel]
                priorities = np.array([row['priority'] for row in parallel])
                for offset in (-ALLOWANCE, 0., ALLOWANCE):
                    stop = leading + offset > 0
                    delayed = np.where(scores + offset > 0, priorities, implicit).min(axis=1)
                    outcomes = dict(hybrid=np.where(stop, 1, fallback), defer=np.where(stop, 1, delayed),
                                    parallel=delayed)
                    for policy, result in outcomes.items():
                        active = stop & (policy != 'parallel')
                        wrong = np.flatnonzero(result != expected)
                        if condition == 'nominal' and len(wrong):
                            raise ValueError('nominal singleton failed')
                        yield dict(last=last, design=design, policy=policy, condition=condition, offset=offset,
                                   cases=len(ids), first=(expected == 1).sum(), true_stop=(active & (expected == 1)).sum(),
                                   missed=(~active & (expected == 1)).sum(), false_stop=(active & (expected != 1)).sum(),
                                   wrong=len(wrong), tone=ids[wrong[0]] if len(wrong) else None,
                                   expected=int(expected[wrong[0]]) % CLEAR if len(wrong) else None,
                                   actual=int(result[wrong[0]]) % CLEAR if len(wrong) else None)


def evaluate(tables, queries, waves, settings, channels, stressed):
    """Return independent service traces. The digital-word path alone has the original set."""
    plans = {(row['design'], row['policy'], row['last']): row for row in settings}
    routes = {key: [] for key in plans}
    for row in channels:
        routes[row['design'], row['policy'], row['last']].append(row)
    positions = [np.flatnonzero(queries.last == last) for last in range(len(tables))]
    for name in DIRECT:
        trace = events(len(waves))
        for last, slots in enumerate(positions):
            occupancy = None
            if name == 'word':
                occupancy = np.zeros((len(slots), SIZE), bool)
                index, component = np.nonzero(queries.ids[slots] >= 0)
                occupancy[index, queries.ids[slots][index, component]] = True
            result = direct(waves[slots], last, tables[last], name, stressed, occupancy)
            for key in trace:
                trace[key][slots] = result[key]
        yield 'direct', name, 'fixed', trace

    tiles = [hub(list(groups(table, last)[1].values())) for last, table in enumerate(tables)]
    electrical = circuit()
    connected = np.zeros(tables.shape, bool)
    for last, tile in enumerate(tiles):
        connected[last, tile[0]] = True
    if not all(row['enabled'] for row in settings):
        raise ValueError('unqualified plan: advance rerouting required before launch')
    shared = trajectory(electrical, GRID, np.arange(len(waves)), waves, connected[queries.last])
    for design in DESIGNS:
        traces = {(policy, side): events(len(waves)) for policy in ANALOG
                  for side in (('low', 'high') if policy in ('hybrid', 'defer') else ('fixed',))}
        for last, frames in enumerate(positions):
            if design == 'current':
                tile, measure, slots = electrical, shared, frames
            else:
                tile = wired_bank(tiles[last][0]) if design == 'wired' else tiles[last]
                measure = trajectory(tile, GRID, frames, waves[frames])
                slots = np.arange(len(frames))
            for (policy, side), trace in traces.items():
                early_key, late_key = ('hybrid', 'parallel') if policy == 'defer' else (policy, policy)
                early = [row for row in routes[design, early_key, last] if row['early']]
                late = [row for row in routes[design, late_key, last] if not row['early']]
                result = resonant(waves[frames], last, tables[last], tile, measure, slots, policy, early, late,
                                  stressed, optimistic=side == 'high')
                for key in trace:
                    trace[key][frames] = result[key]
        for (policy, side), trace in traces.items():
            yield design, policy, side, trace


def replay(tables, queries, settings, channels):
    expected = first_veto(queries.truth) % CLEAR
    balanced = queries.stage == 'balanced'
    trials, activity = [], []
    for stressed in (False, True):
        waves = stimulus(queries, stressed)
        for design, policy, side, trace in evaluate(tables, queries, waves, settings, channels, stressed):
            np.testing.assert_array_equal(trace['answer'], expected)
            if (trace['stop'] & (expected != 1)).any() or not trace['finish_us'].all():
                raise ValueError('invalid early decision or missing response')
            label = dict(design=design, policy=policy, side=side, stressed=stressed)
            for stage in ('balanced', 'reachable', 'pivot'):
                active = queries.stage == stage
                times = trace['finish_us'][active]
                counts = {key: values[active].sum() for key, values in trace.items() if key not in ('answer', 'finish_us')}
                trials.append(dict(**label, stage=stage, cases=active.sum(), first=(expected[active] == 1).sum(),
                                   clear=(expected[active] == 0).sum(), errors=(trace['answer'][active] != expected[active]).sum(),
                                   **counts, mean_us=times.mean(), p95_us=np.quantile(times, .95), worst_us=times.max()))
            for last in range(len(tables)):
                active = balanced & (queries.last == last)
                counts = {key: values[active].sum() for key, values in trace.items() if key not in ('answer', 'finish_us')}
                activity.append(dict(**label, last=last, cases=active.sum(), first=(expected[active] == 1).sum(),
                                     **counts, late_windows=(trace['late'][active] > 0).sum()))
    return trials, activity