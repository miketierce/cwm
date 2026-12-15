"""R183. Read spatial decisions as analog levels before digitization."""

from fractions import Fraction
from itertools import combinations, product

import numpy as np
from scipy.spatial import cKDTree

from analysis.cassette_chord import STRESSES
from analysis.cassette_exception import SIZE
from analysis.cassette_spatial import columns, layout, truth_columns
from simulations.cassette_chord import SCALE, power_terms, work
from simulations.cassette_delay_compare import HIGH, LOW, motion
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, TONES, WINDOW
from simulations.cassette_level import (
    enclosure, extrema, lag_terms, midpoint, noisy_taps, pickup, projected, quantized, term_bounds,
)
from simulations.cassette_lifetimes import TAP
from simulations.cassette_spatial import hub


ENDING = 12
ANCHOR = 13
VARIABLE = (29, 19, 0)
WEIGHTS = (1., 2., 4.)


def alternatives(code):
    return [ANCHOR] + [tone for index, tone in enumerate(VARIABLE) if code & (1 << index)]


def example():
    table = truth_columns()[ENDING]
    patches = list(layout(columns()[ENDING], 'question'))
    if [tuple(patches[index]) for index in (0, 1, 4)] != [(tone,) for tone in VARIABLE]:
        raise ValueError('changed R182 illustration')
    words = np.array([np.bitwise_or.reduce(table[alternatives(code)]) for code in range(8)])
    if len(np.unique(words)) != 8:
        raise ValueError('three decisions no longer independent')
    return patches, words


def combined(tile, weights):
    """A single weighted velocity, with the common hub division restored before error."""
    return pickup(tile, VARIABLE, weights)


def from_rest(model, code, gain=1.):
    drives = np.zeros(SIZE, complex)
    drives[alternatives(code)] = SCALE * gain
    return work(power_terms(model), drives, np.zeros_like(model[0]))


def scalar_screen():
    patches, words = example()
    model = combined(hub(patches), WEIGHTS)
    levels = []
    for code, word in enumerate(words):
        center = from_rest(model, code)
        low, high = sorted([center * LOW ** 2, center * HIGH ** 2])
        levels.append(dict(code=code, word=word, center=center, low=low, high=high,
                           lower=low - ALLOWANCE, upper=high + ALLOWANCE))
    pairs = []
    for first, second in combinations(levels, 2):
        lo = max(first['lower'], second['lower'])
        hi = min(first['upper'], second['upper'])
        common = (lo + hi) / 2
        detail = dict(first=first['code'], second=second['code'], nominal_gap=abs(first['center'] - second['center']),
                      overlap=lo <= hi, gap=lo - hi, common=common if lo <= hi else None)
        for label, level in (('first', first), ('second', second)):
            gain, observed, offset = None, None, None
            if lo <= hi:
                clean = np.clip(common, level['low'], level['high'])
                gain = np.sqrt(clean / level['center']) if level['center'] else 1.
                observed = from_rest(model, level['code'], gain)
                offset = common - observed
                if not LOW - 1e-12 <= gain <= HIGH + 1e-12 or abs(offset) > ALLOWANCE + 1e-12:
                    raise ValueError('collision outside the input or meter allowance')
            detail.update({label + '_gain': gain, label + '_clean': observed, label + '_offset': offset})
        pairs.append(detail)
    return levels, pairs


def power_ratio():
    low, high = (Fraction(str(round(value, 12))) for value in (LOW, HIGH))
    ratio = (high / low) ** 2
    obstruction = ratio ** 2 - ratio - 1
    return dict(numerator=ratio.numerator, denominator=ratio.denominator, ratio=float(ratio),
                golden=(1 + np.sqrt(5.)) / 2, upper=float(1 / (ratio - 1)),
                obstruction=obstruction.numerator, blocked=obstruction >= 0)


def incomparable(table):
    """Find a two- or three-column certificate, not a full enumeration of antichains."""
    distinct = {}
    for tone, word in enumerate(table):
        if word:
            distinct.setdefault(int(word), tone)
    ids = list(distinct.values())
    links = {tone: set() for tone in ids}
    pair = ()
    for first, second in combinations(ids, 2):
        union = table[first] | table[second]
        if union in (table[first], table[second]):
            continue
        pair = (first, second)
        shared = links[first] & links[second]
        if shared:
            return (min(shared), first, second)
        links[first].add(second)
        links[second].add(first)
    return pair


def scalar_objections(tables):
    for last, table in enumerate(tables):
        witness = incomparable(table)
        yield dict(last=last, nonnegative=len(witness) >= 2, signed=len(witness) == 3,
                   ids=' '.join(map(str, witness)), words=' '.join(str(table[tone]) for tone in witness),
                   unions=' '.join(str(table[left] | table[right]) for left, right in combinations(witness, 2)))


def square(table, last):
    """An anchored four-answer face forbids a signed scalar even with only two optional IDs."""
    valid = [index for index in range(len(table)) if index != last]
    for first, second in combinations(valid, 2):
        left, right = int(table[first]), int(table[second])
        if left | right in (left, right):
            continue
        for anchor in valid:
            if anchor in (first, second):
                continue
            base = int(table[anchor])
            answers = (base, base | left, base | right, base | left | right)
            if len(set(answers)) == 4:
                return (anchor, first, second), answers
    return (), ()


def nested_pairs(table):
    words = sorted(set(map(int, table)) - {0})
    return [(small, large) for small, large in combinations(words, 2) if small | large == large]


def signed_screen(tables):
    for last, table in enumerate(tables):
        ids, answers = square(table, last)
        yield dict(last=last, square=bool(ids), ids=' '.join(map(str, ids)), words=' '.join(map(str, answers)),
                   triple=len(incomparable(table)) == 3, nested=len(nested_pairs(table)))


def ideal_states(first, second):
    """Intervals for two independent ideal powers, including one final read error."""
    gains = (SCALE * np.array([LOW, HIGH])) ** 2
    values = [np.sort(weight * gains) for weight in (first, second)]
    intervals = np.array([np.zeros(2), *values, values[0] + values[1]])
    return intervals + np.array([-ALLOWANCE, ALLOWANCE])


def separated(intervals):
    """Earliest finishing greedy selection is maximum for disjoint closed intervals."""
    keep = []
    for index in np.argsort(intervals[:, 1], kind='stable'):
        if not keep or intervals[index, 0] > intervals[keep[-1], 1]:
            keep.append(index)
    return keep


def anchored_levels():
    bounds = enclosure(combined(hub(example()[0]), WEIGHTS))
    intervals = np.array([extrema(bounds, alternatives(code)) for code in range(8)])
    chosen = separated(intervals)
    for code, (low, high) in enumerate(intervals):
        yield dict(code=code, low=low, high=high, selected=code in chosen)


def three_ranges(model, first, second, last):
    bounds = enclosure(model)
    rest = [tone for tone in range(SIZE) if tone not in (first, second, last)]
    return np.array([extrema(bounds, ids, rest) for ids in ((), (first,), (second,), (first, second))])


def ternary_limits(intervals, cutoffs=None):
    bottom = intervals[2:, 1].max()
    middle_low, middle_high = intervals[0]
    top = intervals[1, 0]
    if cutoffs is None:
        cutoffs = midpoint(bottom, middle_low), midpoint(middle_high, top)
    left, right = cutoffs
    margin = min(left - bottom, middle_low - left, right - middle_high, top - right)
    return left, right, margin


def ternary():
    patches, _ = example()
    outputs = truth_columns()[ENDING]
    small, large = outputs[ANCHOR], outputs[19]
    if small == large or (small | large) != large:
        raise ValueError('not a nested answer')
    for weight in (-3., 3.):
        frozen = None
        for name, conditions in dict(nominal={}, **STRESSES).items():
            model = pickup(hub(patches, **conditions), (ANCHOR, 19), (1., weight))
            intervals = three_ranges(model, ANCHOR, 19, ENDING)
            ordered = intervals
            if weight > 0:
                ordered = intervals[[1, 2, 0, 0]]
                ordered[1, 0] = intervals[2:, 0].min()
            left, right, margin = ternary_limits(ordered, frozen)
            frozen = left, right
            extra = noisy_taps(model)
            for index, (low, high) in enumerate(intervals):
                yield dict(weight=weight, condition=name, pattern=index, answer=(0, small, large, large)[index],
                           low=low, high=high, left=left, right=right, margin=margin,
                           noisy_margin=margin - extra)


def converter(intervals, labels):
    for bits in range(2, 13):
        codes = quantized(intervals, bits)
        conflicts = sum(labels[left] != labels[right] and max(codes[left, 0], codes[right, 0])
                        <= min(codes[left, 1], codes[right, 1]) for left, right in combinations(range(len(labels)), 2))
        yield dict(bits=bits, step=8 / 2 ** bits, conflicts=conflicts, certified=conflicts == 0)


def boxes(model, delay):
    bounds = (enclosure(model), term_bounds(model, lag_terms(model, delay)))
    return np.array([[extrema(axis, alternatives(code)) for axis in bounds] for code in range(8)])


def axis_gaps(rectangles):
    """Positive iff at least one axis separates the two closed rectangles."""
    low, high = rectangles[..., 0], rectangles[..., 1]
    gap = (low[:, None] - high[None, :]).max(axis=-1)
    return np.maximum(gap, gap.T)


def polar(rectangles):
    lower, upper = rectangles[..., 0], rectangles[..., 1]
    nearest = np.maximum(0., np.maximum(lower, -upper))
    farthest = np.maximum(abs(lower), abs(upper))
    minimum = np.linalg.norm(nearest, axis=1)
    radius = np.column_stack((minimum, np.linalg.norm(farthest, axis=1)))
    center = rectangles.mean(axis=-1)
    origin = np.arctan2(center[:, 1], center[:, 0])
    angles = np.arctan2(rectangles[:, 1, :, None], rectangles[:, 0, None, :])
    relative = np.angle(np.exp(1j * (angles - origin[:, None, None])))
    low = origin + relative.min(axis=(1, 2))
    high = origin + relative.max(axis=(1, 2))
    half = np.where(minimum == 0, np.pi, (high - low) / 2)
    middle = (low + high) / 2
    distance = abs(np.angle(np.exp(1j * (middle[:, None] - middle))))
    return radius, distance - half[:, None] - half


def alphabet(gaps):
    """Eight patterns: find the largest subset without any overlapping pairs."""
    for count in range(len(gaps), 0, -1):
        for chosen in combinations(range(len(gaps)), count):
            if all(gaps[first, second] > 1e-12 for first, second in combinations(chosen, 2)):
                return chosen
    return ()


def delay_screen():
    model = combined(hub(example()[0]), WEIGHTS)
    for ticks in range(1, 401):
        rect = boxes(model, ticks * TAP)
        radius, angular = polar(rect)
        gaps = axis_gaps(rect)
        chosen = alphabet(gaps)
        separation = gaps[np.triu_indices(len(rect), 1)]
        yield dict(ticks=ticks, delay_us=ticks * TAP * 1e6, signed=len(separated(rect[:, 0])),
                   magnitude=len(separated(radius)), angle=len(alphabet(angular)), joint=len(chosen),
                   subset=' '.join(map(str, chosen)), worst=separation.min(), conflicts=(separation <= 0.).sum())


def best_delay(records):
    return max(records, key=lambda row: (row['joint'], row['worst'], -row['ticks']))


def probes():
    levels = np.linspace(LOW, HIGH, 7)
    return [np.array([(1., *values) for values in product(*(levels if code & (1 << bit) else (0.,)
                                                              for bit in range(3)))]) for code in range(8)]


def sample_points(terms, samples):
    ids = [ANCHOR, *VARIABLE]
    response = (terms[0] + terms[1]).real[np.ix_(ids, ids)]
    return [SCALE ** 2 * ((gains @ response) * gains).sum(axis=1) for gains in samples]


def joint_screen():
    model = combined(hub(example()[0]), WEIGHTS)
    angles = np.arange(64) * np.pi / 64
    normals = np.column_stack((np.cos(angles), np.sin(angles)))
    ids = np.array([ANCHOR, *VARIABLE])
    samples = probes()
    supports = [values[0] > 0 for values in samples]
    horizontal = sample_points(power_terms(model), samples)
    for ticks in range(1, 401):
        delay = ticks * TAP
        regions = projected(model, ids, supports, delay, normals)
        separation = axis_gaps(regions)
        vertical = sample_points(lag_terms(model, delay), samples)
        readings = [np.column_stack(pair) for pair in zip(horizontal, vertical)]
        trees = [cKDTree(points) for points in readings]
        freedom = np.zeros((8, 8))
        closest = []
        for first, second in combinations(range(8), 2):
            distances, neighbors = trees[second].query(readings[first], p=np.inf)
            index = distances.argmin()
            freedom[first, second] = freedom[second, first] = distances[index] - 2 * ALLOWANCE
            closest.append((distances[index], first, second, index, neighbors[index]))
        if ((freedom <= 0) & (separation > 1e-12)).any():
            raise ValueError('projected certificate contradicts a legal trace')
        distance, first, second, left, right = min(closest)
        common = (readings[first][left] + readings[second][right]) / 2
        positive_gap = separation[np.triu_indices(8, 1)].min()
        lower, upper = alphabet(separation), alphabet(freedom)
        yield dict(ticks=ticks, delay_us=delay * 1e6, lower=len(lower), upper=len(upper),
                   subset=' '.join(map(str, lower)), worst=positive_gap, distance=distance,
                   collision=distance <= 2 * ALLOWANCE, first=first, second=second,
                   gains_first=' '.join(map(str, samples[first][left])), gains_second=' '.join(map(str, samples[second][right])),
                   x_first=readings[first][left, 0], y_first=readings[first][left, 1],
                   x_second=readings[second][right, 0], y_second=readings[second][right, 1],
                   common_x=common[0], common_y=common[1], offset=distance / 2)


def integrate_witnesses(records):
    model = combined(hub(example()[0]), WEIGHTS)
    nodes, weights = np.polynomial.legendre.leggauss(16)
    time = DRIVE - WINDOW + (np.arange(128)[:, None] + (nodes + 1) / 2).ravel() * WINDOW / 128
    ids = [ANCHOR, *VARIABLE]
    velocity = motion(model, time)[ids].real
    angular = 2 * np.pi * TONES[ids, None]
    terminal = np.cos(angular * time)
    for row in records:
        delayed = np.cos(angular * (time - row['ticks'] * TAP))
        for label in ('first', 'second'):
            amplitudes = SCALE * np.fromstring(row['gains_' + label], sep=' ')
            support = np.asarray(ids)[amplitudes > 0]
            if list(support) != alternatives(row[label]) or not np.allclose(amplitudes[0], SCALE):
                raise ValueError('invalid support in collision')
            if (amplitudes > SCALE * HIGH + 1e-12).any() or (amplitudes[amplitudes > 0] < SCALE * LOW - 1e-12).any():
                raise ValueError('gain outside the contract')
            response = amplitudes @ velocity
            for key, reference in (('x', terminal), ('y', delayed)):
                product_trace = (amplitudes @ reference) * response
                exact = np.mean(product_trace.reshape(-1, len(weights)) @ weights)
                error = abs(exact - row[key + '_' + label])
                if error > 1e-10 or (row['collision'] and abs(row['common_' + key] - exact) > ALLOWANCE):
                    raise ValueError('unreproduced joint reading')
                row['error_' + label + '_' + key] = error


def precision(records, delays):
    model = combined(hub(example()[0]), WEIGHTS)
    angles = np.arange(64) * np.pi / 64
    normals = np.column_stack((np.cos(angles), np.sin(angles)))
    ids = np.array([ANCHOR, *VARIABLE])
    supports = [values[0] > 0 for values in probes()]
    targets = (1, best_delay(delays)['ticks'], max(records, key=lambda row: row['lower'])['ticks'])
    for ticks in targets:
        subset = np.fromstring(records[ticks - 1]['subset'], sep=' ', dtype=int)
        bounds = projected(model, ids, supports, ticks * TAP, normals)[subset]
        for bits in range(2, 13):
            step = 8. / 2 ** bits
            expanded = bounds + abs(normals).sum(axis=1)[:, None] * np.array([-.5, .5]) * step
            limits = bounds[:, [0, 32]]
            clear = limits[..., 0].min() >= -4 and limits[..., 1].max() <= 4 - step
            gap = axis_gaps(expanded)[np.triu_indices(len(subset), 1)].min()
            yield dict(ticks=ticks, delay_us=ticks * TAP * 1e6, states=len(subset), bits=bits,
                       rails=clear, worst_gap=gap, certified=clear and gap > 1e-12)