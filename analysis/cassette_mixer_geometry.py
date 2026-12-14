"""R27. A bonded pair of collective coordinates, with or without a rocking rail."""

from __future__ import annotations

import argparse
from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_mixer_challenge import SEED, challenge_sources, family_scores, run_challenge
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_port_roles import MIN_GAIN, ROLES
from simulations.cassette_mixer import CONTRAST, ERROR, block, metrics
from simulations.cassette_operands import Structure, challenge, operands, ports_at_clock
from simulations.coupled_cassette import load_evidence


PROTOCOL = ROOT / 'docs/CASSETTE_GEOMETRY_PROTOCOL.md'
LAYOUTS = ('aligned', 'ends', 'ends_faces')
POSITIONS = np.arange(12, 29) / 40
PADS = np.arange(1, 10) / 10
SPRINGS = np.arange(4, 41) / 4
SUPPORTS = {'fixed': (None,), 'rocking': (-2., -1., 0., 1., 2.)}
PORTS = ROLES['AD->BC']


def overlaps(layout, position, displacement=0.):
    if layout not in LAYOUTS:
        raise ValueError('unknown patch layout')
    alternating = np.array([1., -1., 1., -1.])
    ends = np.ones(4) if layout == 'aligned' else alternating
    faces = alternating if layout == 'ends_faces' else np.ones(4)
    angle = (-position * ends + displacement) * np.pi / 2
    return .5 * np.array([np.cos(angle), faces * np.sin(angle)])


def collective(quality, layout, position, pad, spring, rail=None, displacement=0.):
    angles = np.array([-pad, pad]) * np.pi / 2
    bonds = np.column_stack((np.cos(angles), np.sin(angles)))
    ports = overlaps(layout, position, displacement)
    offsets = np.full(2, quality * (np.sqrt(1 - spring / (2 * quality)) - 1))
    if rail is not None:
        offsets = np.r_[offsets, rail]
        ports = np.vstack((ports, np.zeros(4)))
        bonds = np.column_stack((bonds, [1., -1.]))
    return Structure(offsets, ports, bonds / np.sqrt(2.), np.full(2, spring), np.full(2, .1))


def nominate(anchor):
    quality = anchor['quality']
    records, winners = [], []
    for support, rails in SUPPORTS.items():
        geometry = list(product(PADS, SPRINGS, rails))
        response = []
        for pad, spring, rail in geometry:
            structure = collective(quality, 'ends', .5, pad, spring, rail)
            transfer = structure.oscillator(anchor).response([anchor['frequency_hz']])[0]
            response.append(1j * transfer[:2, :2] / quality)
        for layout in LAYOUTS:
            patches = np.stack([overlaps(layout, position) for position in POSITIONS])
            matrices = patches.transpose(0, 2, 1) @ np.array(response)[:, None] @ patches
            score = metrics(block(matrices, *PORTS, True))
            visible = score['gain'] >= MIN_GAIN
            routed = visible & (score['margin'] >= CONTRAST)
            passed = routed & (score['error'] <= ERROR)
            labels = dict(support=support, layout=layout)
            records.append(dict(**labels, cases=passed.size, visible=int(visible.sum()),
                                routes=int(routed.sum()), passed=int(passed.sum())))
            if not np.any(passed):
                continue
            choices = np.argwhere(passed)
            order = np.lexsort((-score['gain'][passed], score['error'][passed]))
            row, column = choices[order[0]]
            pad, spring, rail = geometry[row]
            scale = score['scale'][row, column]
            winners.append(dict(**labels, position=POSITIONS[column], pad=pad, spring=spring, rail=rail,
                                scale_re=scale.real, scale_im=scale.imag, gain=score['gain'][row, column],
                                margin=score['margin'][row, column], error=score['error'][row, column]))
    return records, winners


def from_design(anchor, design, displacement=0.):
    rail = design['rail']
    return collective(anchor['quality'], design['layout'], float(design['position']), float(design['pad']),
                      float(design['spring']), None if rail in (None, '') else float(rail), displacement)


def controls(structure, anchor, scale, inputs):
    def response(model):
        return ports_at_clock(model, anchor, PORTS, np.inf, 0.)

    zero = np.zeros((2, 2))
    degenerate = replace(structure, springs=np.zeros(2), losses=np.zeros(2))
    yield 'no_split', challenge(response(degenerate), scale, inputs)
    for index, label in enumerate(('no_even', 'no_odd')):
        ports = structure.ports.copy()
        ports[index] = 0.
        yield label, challenge(response(replace(structure, ports=ports)), scale, inputs)
    yield 'no_mechanics', challenge((zero, zero), scale, inputs)
    yield 'identity', challenge((np.eye(2), zero), scale, inputs)
    yield 'no_quadrature', challenge(response(structure), scale, inputs, quarter_turn=False)


def holdout(anchors, winners):
    cases, summary, ablations = [], [], []
    inputs = operands(SEED)
    for anchor, design in product(anchors, winners):
        labels = dict(window=anchor['window'], support=design['support'], layout=design['layout'])
        structure = from_design(anchor, design)
        scale = complex(design['scale_re'], design['scale_im'])
        trials = list(run_challenge(structure, anchor, PORTS, np.inf, 0., scale, True))
        for index, displacement in enumerate(np.vstack((np.eye(4), -np.eye(4))) * .02):
            moved = from_design(anchor, design, displacement)
            maps = ports_at_clock(moved, anchor, PORTS, np.inf, 0.)
            trials.append(dict(family='position', corner=index, **challenge(maps, scale, inputs)))
        cases.extend(dict(**labels, **trial) for trial in trials)
        summary.extend(dict(**labels, **scores) for scores in family_scores(trials))
        ablations.extend(dict(**labels, control=label, **scores)
                         for label, scores in controls(structure, anchor, scale, inputs))
    return cases, summary, ablations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT / 'geometry')
    output = parser.parse_args().output
    anchors = load_evidence(ROOT)['termination']['gates']
    training, designs = nominate(anchors[0])
    cases, summary, ablations = holdout(anchors, designs)
    tables = {'training.csv': training, 'designs.csv': designs, 'cases.csv': cases,
              'families.csv': summary, 'controls.csv': ablations}
    save_run(output, {name: rows for name, rows in tables.items() if rows},
             challenge_sources() + [Path(__file__), PROTOCOL], primary=anchors[0]['window'], seed=SEED)
    for record in training + designs:
        print(*record.values())
    for row in summary:
        if row['window'] == anchors[0]['window']:
            print(row['support'], row['family'], row['routes'], row['passed'],
                  round(row['max_error'], 5), round(row['least_margin'], 5))
    print('Control passes:', sum(row['passed'] for row in ablations), '/', len(ablations))


if __name__ == '__main__':
    main()