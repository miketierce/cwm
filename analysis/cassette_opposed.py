"""R127. Pair fixed exceptions on opposite sides of one passive junction."""

import numpy as np

from analysis.cassette_exception import SIZE
from analysis.cassette_fixed_rom import rows
from analysis.cassette_joint_rom import (
    FOLLOWUP, OUTPUT as PRIOR, STRESSES, bank, cold_map, incompatible, ownership, read_drawing,
)
from analysis.cassette_rom_service import address
from simulations.cassette_fixed_rom import drawings, recognition
from simulations.cassette_joint_rom import extreme, firing, separation, tracked
from simulations.cassette_magnitude import mean_read, opposed


CASES = {'cold': None, 'ideal_monitor': (0., 0.), 'guarded': (.02, .01), 'loss5': (.05, .01)}
CUTOFF = FOLLOWUP / 2


def candidates(entries):
    addresses, values = entries.T
    symbols = np.column_stack(np.unravel_index(addresses, (SIZE,) * 3))
    first, second = np.triu_indices(len(entries), k=1)
    allowed = (values[first] == values[second]) & (symbols[first] != symbols[second]).all(axis=1)
    return symbols, np.column_stack((first[allowed], second[allowed]))


def margins(field, carry, targets, threshold, settings):
    if settings is None:
        low, high, _, _ = separation(field, carry, targets)
        return np.minimum(low - threshold, threshold - high)
    allowed = targets[..., None] == np.arange(SIZE) if targets.ndim == 2 else targets
    on, off, _, _ = tracked((field, carry, None), allowed, threshold, *settings)
    return np.minimum(on, off)


def screen(pairs):
    field, memory = opposed(pairs)
    thresholds = np.full(len(pairs), CUTOFF)
    return {name: np.minimum(margins(field, memory, pairs[:, 0], thresholds, settings),
                             margins(-field, memory, pairs[:, 1], thresholds, settings))
            for name, settings in CASES.items()}


def edge_table(entries, batch_size=128):
    symbols, edges = candidates(entries)
    scores = {name: np.empty(len(edges)) for name in CASES}
    for start in range(0, len(edges), batch_size):
        batch = slice(start, start + batch_size)
        result = screen(symbols[edges[batch]])
        for name, values in result.items():
            scores[name][batch] = values
    return edges, scores


def pairing(entries, edges, slack, eligible):
    import networkx as nx

    selected = (slack > 0) & eligible[edges].all(axis=1)
    pairs = []
    for value in np.unique(entries[:, 1]):
        group = selected & (entries[edges[:, 0], 1] == value)
        graph = nx.Graph()
        graph.add_weighted_edges_from((int(left), int(right), int(round(quality * 1e8)))
                                      for (left, right), quality in zip(edges[group], slack[group]))
        matched = nx.max_weight_matching(graph, maxcardinality=True)
        pairs.extend(tuple(sorted(pair)) for pair in matched)
    return np.array(sorted(pairs), dtype=int).reshape(-1, 2)


def edge_summary(entries, edges, scores):
    symbols = [tuple(ids) for ids in np.column_stack(np.unravel_index(entries[:, 0], (SIZE,) * 3))]
    classes = {value: set() for value in entries[:, 1]}
    for key, value in zip(symbols, entries[:, 1]):
        classes[value].add(key)
    forbidden = np.array([incompatible(symbols[left], symbols[right], classes[entries[left, 1]]) is not None
                          for left, right in edges])
    for name, slack in scores.items():
        matches = pairing(entries, edges, slack, np.ones(len(entries), bool))
        yield dict(case=name, candidates=len(edges), crossed=forbidden.sum(), eligible=(slack > 0).sum(),
                   eligible_crossed=((slack > 0) & forbidden).sum(), paired=len(matches),
                   pickups=len(entries) - len(matches), minimum=slack.min(), maximum=slack.max())


def compile_bank(entries, edges, slack, retain=()):
    """Keep existing four-plate positive groups. Only singleton keys can change partners."""
    fixed = [(ports, value) for ports, value in retain if len(ports) == 4]
    triples = np.column_stack(np.unravel_index(entries[:, 0], (SIZE,) * 3))
    parts = drawings()[triples]
    reserved = {(first, *ports[-2:]) for ports, _ in fixed for first in ports[:-2]}
    available = np.array([tuple(row) not in reserved for row in parts])
    matches = pairing(entries, edges, slack, available)
    available[matches.ravel()] = False
    singles = [(tuple(parts[index]), entries[index, 1]) for index in np.flatnonzero(available)]
    opposed_rows = [(tuple(parts[left]) + tuple(parts[right]), entries[left, 1]) for left, right in matches]
    return fixed + singles + opposed_rows


def layouts(entries, edges, scores):
    split = read_drawing(rows(PRIOR / 'split_layout.csv'))
    return dict(cold=compile_bank(entries, edges, scores['cold']),
                guarded=compile_bank(entries, edges, scores['guarded']),
                hybrid=compile_bank(entries, edges, scores['guarded'], split))


def drawing(layout):
    for index, (parts, value) in enumerate(layout):
        opposed_row = len(parts) == 6
        yield dict(row=index, positive_um=' '.join(map(str, parts[:3] if opposed_row else parts)),
                   negative_um=' '.join(map(str, parts[3:])) if opposed_row else '',
                   output_bits=f'{value:07b}', threshold=FOLLOWUP * (3 / len(parts)))


def restore(records):
    layout = []
    for row in records:
        positive = tuple(map(int, row['positive_um'].split()))
        negative = tuple(map(int, row['negative_um'].split()))
        if (len(positive), len(negative)) not in ((3, 0), (4, 0), (3, 3)):
            raise ValueError('unknown orientation pattern')
        if float(row['threshold']) != FOLLOWUP * (3 / (len(positive) + len(negative))):
            raise ValueError('changed reference')
        layout.append((positive + negative, int(row['output_bits'], 2)))
    return layout


def masks(layout):
    """Validation only. Recover intended positive and negative keys from the drawings."""
    plus = [(parts[:3] if len(parts) == 6 else parts, value) for parts, value in layout]
    minus = [(parts[3:], value) for parts, value in layout if len(parts) == 6]
    return np.concatenate((ownership(plus), ownership(minus)))


class Detector:
    """Solve from dimensions alone. Two tails of the same signal are never two pickups."""

    def __init__(self, layout, control='physical', **conditions):
        sizes = np.array([len(parts) for parts, _ in layout])
        self.threshold = FOLLOWUP * (3 / sizes)
        self.straps = np.array([value for _, value in layout])
        self.opposite = sizes == 6
        self.field = np.empty((len(layout), 3, SIZE), complex)
        self.carry = np.empty(len(layout))
        if control == 'electronic':
            conditions['spring'] = 0.
        if (~self.opposite).any():
            plain = [layout[index] for index in np.flatnonzero(~self.opposite)]
            self.field[~self.opposite], self.carry[~self.opposite], _ = bank(plain, **conditions)
        if self.opposite.any():
            paired = np.array([layout[index][0] for index in np.flatnonzero(self.opposite)])
            self.field[self.opposite], self.carry[self.opposite] = mean_read(
                paired, [0, 1, 2] * 2, [1, 1, 1, -1, -1, -1], disconnect_negative=control == 'disconnected', **conditions)
        if control == 'signed':
            self.opposite[:] = False

    def signals(self):
        indices = np.r_[np.arange(len(self.field)), np.flatnonzero(self.opposite)]
        sense = np.r_[np.ones(len(self.field)), -np.ones(self.opposite.sum())]
        return self.field[indices] * sense[:, None, None], self.carry[indices], indices, sense

    def truth(self, base):
        field, _, indices, _ = self.signals()
        return cold_map(field, self.threshold[indices], self.straps[indices], base)

    def read(self, triples, base):
        readings = sum(self.field.real[:, port, ids] for port, ids in enumerate(triples.T))
        readings[self.opposite] = abs(readings[self.opposite])
        passed = readings > self.threshold[:, None]
        default = base[SIZE * triples[:, 1] + triples[:, 2]]
        return recognition(passed.sum(axis=0), self.straps[passed.argmax(axis=0)], default)

    def screen(self, layout, settings):
        field, carry, indices, _ = self.signals()
        slack = margins(field, carry, masks(layout), self.threshold[indices], settings)
        minimum = np.full(len(layout), np.inf)
        np.minimum.at(minimum, indices, slack)
        counts = np.array([1 if len(parts) == 3 else 2 for parts, _ in layout])
        return dict(passed=(minimum > 0).sum(), guaranteed_keys=counts[minimum > 0].sum(),
                    weakest=minimum.argmin(), minimum=minimum.min())


def examine(layout, base, expected):
    scenarios = [('physical', {}), ('signed', {}), ('disconnected', {}), ('electronic', {})]
    scenarios.extend(STRESSES.items())
    allowed = masks(layout)
    for label, conditions in scenarios:
        model = Detector(layout, label, **conditions)
        actual, hits = model.truth(base)
        fields, _, indices, _ = model.signals()
        false_hits = 0
        for scores, threshold, owner in zip(fields.real, model.threshold[indices], allowed):
            addresses = firing(scores, threshold)
            ids = np.column_stack(np.unravel_index(addresses, (SIZE,) * 3))
            false_hits += int((~owner[np.arange(3), ids].all(axis=1)).sum())
        wanted = base != expected
        missed = wanted & (hits != 1)
        fired = hits == 1
        different = actual != expected
        if label == 'physical':
            np.testing.assert_array_equal(hits, wanted)
            np.testing.assert_array_equal(actual, expected)
        stats = model.screen(layout, CASES['guarded']) if label not in ('signed', 'disconnected') else {}
        yield dict(condition=label, missed=missed.sum(), false=(~wanted & fired).sum(), conflicts=(hits > 1).sum(),
               unintended_tail_fires=false_hits,
                   bad_value=(wanted & fired & different).sum(), incorrect=different.sum(),
                   first_bad=int(different.argmax()) if different.any() else None,
                   guaranteed=stats.get('guaranteed_keys'), minimum=stats.get('minimum'))


def adverse_cases(layout, model, base, expected, settings):
    """Drive both comparator tails with the same actual receiver sample, including its offset."""
    field, memory, indices, senses = model.signals()
    loss, bias = settings
    levels = model.threshold[indices]
    on, off, targets, rivals = tracked((field, memory, None), masks(layout), levels, loss, bias)
    for maximize, margins_by_side, queries in ((False, on, targets), (True, off, rivals)):
        for tail in (1, -1):
            index = np.where(senses == tail, margins_by_side, np.inf).argmin()
            if senses[index] != tail:
                continue
            row = indices[index]
            query = queries[index]
            key = int(address(query))
            sense = 1 if maximize else -1
            _, angles, offset = extreme(field[index], query, .25, maximize)
            readings = (model.field[:, np.arange(3), query] * np.exp(1j * angles)).real
            transfer = 1 + sense * loss * np.sign(tail * readings[row])
            readings[row] *= transfer
            monitor = 1 - sense * bias
            gains = 1 + sense * .1 * np.sign(tail * readings[row] - model.threshold[row] * monitor / 3)
            actual = readings @ gains
            actual[row] += tail * offset
            thresholds = model.threshold * monitor * gains.mean()
            hits = np.where(model.opposite, abs(actual), actual) > thresholds
            result = model.straps[hits][0] if hits.sum() == 1 else base[key]
            margin = sense * (thresholds[row] - tail * actual[row])
            np.testing.assert_allclose(margin, margins_by_side[index] + memory[index] * (1 + loss), atol=1e-10, rtol=0)
            yield dict(goal='false' if maximize else 'miss', tail=tail, row=row, query=key, loss=loss, bias=bias,
                       **{f'gain_{port}': gains[port] for port in range(3)},
                       **{f'phase_rad_{port}': angles[port] for port in range(3)},
                       **{f'transfer_{port}': transfer[port] for port in range(3)},
                       offset=tail * offset, reading=actual[row], threshold=thresholds[row], margin=margin,
                       bound=margins_by_side[index], passing=hits.sum(), base=base[key], expected=expected[key],
                       result=result, wrong=result != expected[key])


def resources(layout, entries):
    symbols = [tuple(ids) for ids in np.column_stack(np.unravel_index(entries[:, 0], (SIZE,) * 3))]
    allowed = {value: set() for value in entries[:, 1]}
    for symbol, value in zip(symbols, entries[:, 1]):
        allowed[value].add(symbol)
    inverse = {part: index for index, part in enumerate(drawings())}
    recovered = []
    crossed = 0
    witness = ''
    for ports, value in layout:
        labels = tuple(inverse[part] for part in ports)
        if len(labels) == 6:
            left, right = labels[:3], labels[3:]
            if any(first == second for first, second in zip(left, right)):
                raise ValueError('opposing a shared coordinate')
            conflict = incompatible(left, right, allowed[value])
            if conflict:
                crossed += 1
                if not witness:
                    witness = ' '.join(map(str, address(np.asarray([left, right, *conflict]))))
            keys = [left, right]
        else:
            keys = [(first, *labels[-2:]) for first in labels[:-2]]
        recovered.extend((int(address(np.asarray(key))), int(value)) for key in keys)
    np.testing.assert_array_equal(sorted(recovered), entries)
    sizes = np.array([len(ports) for ports, _ in layout])
    opposed_count = int((sizes == 6).sum())
    return dict(keys=len(entries), pickups=len(layout), plates=int(sizes.sum()), references=len(np.unique(sizes)),
                straps=7 * len(layout), contacts=sum(bin(int(value)).count('1') for _, value in layout),
                singles=int((sizes == 3).sum()), shared=int((sizes == 4).sum()), opposed=opposed_count,
                comparisons=len(layout) + opposed_count, forbidden_signed=crossed, example=witness,
                area_mm2=sum((side / 1000.) ** 2 for ports, _ in layout for side in ports))