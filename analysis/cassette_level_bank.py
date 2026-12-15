"""R189. Replace pairs of strictly nested output masks with calibrated three-way reads."""

from itertools import combinations

import networkx as nx
import numpy as np

from analysis.cassette_exception import SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_level import converter
from analysis.cassette_spatial_study import OUTPUT as PRIOR
from simulations.cassette_chord import electrical_history, electrical_modes
from simulations.cassette_fixed_rom import TONES
from simulations.cassette_level import class_ranges, contributions, midpoint
from simulations.cassette_spatial import hub, patch_model


DESIGNS = ('glass65', 'glass260', 'electrical')
CAPS = dict(glass65=65, glass260=260)


def source_groups(tables, design):
    groups = [[] for _ in tables]
    for item in rows(PRIOR / 'divided.csv', design=design):
        last = int(item['last'])
        if last >= len(tables):
            continue
        ids = np.fromstring(item['ids'], sep=' ', dtype=int)
        output = int(item['output'])
        if not (tables[last, ids] == output).all() or item['qualified'] != 'True':
            raise ValueError('unverified input group')
        groups[last].append(dict(ids=ids, output=output, gate=float(item['gate']), margin=float(item['margin'])))
    for last, group in enumerate(groups):
        actual = np.sort(np.concatenate([part['ids'] for part in group]))
        np.testing.assert_array_equal(actual, np.flatnonzero(tables[last]))
    return groups


def bounds_for(group, legal, history):
    tile = hub([part['ids'] for part in group]) if history is None else None
    for part in group:
        ids = part['ids']
        part['mask'] = np.isin(np.arange(SIZE), ids)
        if tile is None:
            model = electrical_modes(TONES[ids])
            part['bands'] = contributions(model, legal, history[ids].sum(axis=0))
        else:
            model = patch_model(tile, ids, tile[1] * len(ids))
            part['bands'] = contributions(model, legal)


def candidate(small, large, legal, leaves, design):
    required = leaves * (len(small['ids']) + 3 * len(large['ids']))
    scale = min(1., CAPS[design] / required) if design in CAPS else 1.
    options = []
    for sign in (1, -1):
        upper = large['bands'] if sign > 0 else -large['bands'][::-1]
        levels = class_ranges(scale * (small['bands'] + 3 * upper), small['mask'], large['mask'], legal)
        order = [0, 1, 2] if sign > 0 else [2, 0, 1]
        ordered = levels[order]
        gates = midpoint(ordered[:-1, 1], ordered[1:, 0])
        margin = min((gates - ordered[:-1, 1]).min(), (ordered[1:, 0] - gates).min())
        options.append(dict(sign=sign, scale=scale, gate=gates[0], second=gates[1], margin=margin,
                            gain=scale * required if design in CAPS else 1., levels=levels))
    return max(options, key=lambda item: item['margin'])


def compile_tile(group, last, design):
    legal = np.arange(SIZE) != last
    leaves = sum(len(part['ids']) for part in group)
    graph = nx.Graph()
    graph.add_nodes_from(range(len(group)))
    possible = 0
    for left, right in combinations(range(len(group)), 2):
        first, second = sorted((left, right), key=lambda index: group[index]['output'])
        small, large = group[first], group[second]
        if small['output'] == large['output'] or small['output'] | large['output'] != large['output']:
            continue
        possible += 1
        choice = candidate(small, large, legal, leaves, design)
        if choice['margin'] > 1e-12:
            graph.add_edge(first, second, weight=int(1e6 * choice['margin']), first=first, second=second, choice=choice)
    matching = nx.max_weight_matching(graph, maxcardinality=True)
    used = {node for edge in matching for node in edge}
    plan = []
    for left, right in sorted(tuple(sorted(edge)) for edge in matching):
        edge = graph[left][right]
        plan.append((edge['first'], edge['second'], edge['choice']))
    for index, part in enumerate(group):
        if index not in used:
            scale = SIZE / (leaves * len(part['ids'])) if design in CAPS else 1.
            single = dict(sign=0, scale=scale, gate=part['gate'], second=None, margin=part['margin'],
                          gain=SIZE if design in CAPS else 1., levels=None)
            plan.append((index, None, single))
    inventory = dict(design=design, last=last, leaves=leaves, original=len(group), possible=possible,
                     safe=graph.number_of_edges(), pairs=len(matching), meters=len(plan),
                     negative=sum(choice['sign'] < 0 for _, _, choice in plan),
                     margin=min(choice['margin'] for _, _, choice in plan))
    return inventory, plan


def compile_bank(tables):
    summaries, channels = [], []
    for source in ('split', 'circuit'):
        history = None if source == 'split' else electrical_history(TONES)
        for last, group in enumerate(source_groups(tables, source)):
            bounds_for(group, np.arange(SIZE) != last, history)
            for design in (('glass65', 'glass260') if source == 'split' else ('electrical',)):
                summary, plan = compile_tile(group, last, design)
                summaries.append(summary)
                for meter, (first, second, choice) in enumerate(plan):
                    intervals = choice['levels']
                    bits = None
                    if second is not None:
                        bits = next((row['bits'] for row in converter(intervals, (0, 1, 2)) if row['certified']), None)
                    member = group[first]
                    partner = group[second] if second is not None else None
                    record = dict(design=design, last=last, meter=meter, first=first, partner=second,
                                  ids=' '.join(map(str, member['ids'])), output=member['output'],
                                  other_ids=' '.join(map(str, partner['ids'])) if partner else '',
                                  other_output=partner['output'] if partner else 0, bits=bits)
                    record.update({key: value for key, value in choice.items() if key != 'levels'})
                    for index, label in enumerate(('neither', 'small', 'large')):
                        record[label + '_low'] = intervals[index, 0] if partner else None
                        record[label + '_high'] = intervals[index, 1] if partner else None
                    channels.append(record)
    return summaries, channels