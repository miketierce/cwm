"""R28. Continuous sign multiplication via differential power or a deliberate null."""

from __future__ import annotations

import argparse
import csv
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_mixer_challenge import challenge_sources, copies, file_hash
from analysis.cassette_mixer_geometry import PORTS, PROTOCOL as GEOMETRY, from_design
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_port_roles import TARGET
from simulations.cassette_gate import SEEDS, TICKS, clock_taps, contributions, decision, score, sequence
from simulations.cassette_operands import channel_maps, ports_at_clock
from simulations.coupled_cassette import load_evidence


PROTOCOL = ROOT / 'docs/CASSETTE_GATE_PROTOCOL.md'
LAYOUTS = ('ends', 'ends_faces')


def plans(base):
    with (base / 'geometry/designs.csv').open(newline='') as stream:
        return list(csv.DictReader(stream))


def builds(anchor, design):
    original = from_design(anchor, design)
    yield 0, original, original.oscillator(anchor), 0, 0., 1.
    random = np.random.default_rng(SEEDS[0] + 100)
    pickup = list(copies())
    for index in range(16):
        structure = from_design(anchor, design, random.uniform(-.02, .02, 4))
        chain = structure.oscillator(anchor, detune=random.choice([-1, 1]) * 141e-6,
                                     offsets=random.uniform(-.1, .1, len(structure.offsets)),
                                     strengths=random.uniform(.95, 1.05, len(structure.springs)))
        skew = random.choice([-1, 1])
        gain = 1 + .08 * random.choice([-1, 1])
        yield index + 1, structure, chain, skew, pickup[index % len(pickup)], gain


def threshold_for(anchor, design):
    if design['layout'] == 'ends':
        return None
    nominal, _ = ports_at_clock(from_design(anchor, design), anchor, PORTS, np.inf, 0.)
    return .5 * abs(nominal[0] @ TARGET[:, 0]) ** 2


def circuit(anchor, build, tick, differential):
    _, structure, chain, skew, pickup, gain = build
    cycles = int(np.ceil(tick * anchor['quality'] / np.pi))
    raw = clock_taps(chain, anchor['quality'], structure.ports, PORTS, cycles)
    direct, mirror = channel_maps(*raw, differential, skew)
    zero = np.zeros((2, 2))
    leak, _ = channel_maps(zero, zero, differential, skew, pickup)
    direct[0] += leak
    return cycles, (gain * direct, gain * mirror), gain * leak


def decide(stream, maps, leak, threshold):
    fields = contributions(maps, stream.inputs) + stream.noise
    direct, mirror = maps
    reset = direct[0, :, :, None] * stream.inputs + mirror[0, :, :, None] * stream.inputs.conj()
    broken = leak[:, :, None] * stream.inputs
    return dict(live=decision(fields, threshold), reset=decision(reset + stream.noise, threshold),
                broken=decision(broken + stream.noise, threshold), incoherent=decision(fields, threshold, False))


def sweep(anchors, designs):
    cases, electronics = [], []
    for anchor in anchors:
        streams = {seed: sequence(anchor['frequency_hz'], seed) for seed in SEEDS}
        for seed, stream in streams.items():
            fields = TARGET[:, :, None] * stream.inputs + stream.noise
            for label, threshold in [('dual', None), ('single', .5)]:
                electronics.append(dict(window=anchor['window'], seed=seed, arm=label,
                                        **score(stream, decision(fields, threshold))))
        for winner, layout in product(designs, LAYOUTS):
            design = dict(winner, layout=layout)
            threshold = threshold_for(anchor, design)
            for build, tick in product(builds(anchor, design), TICKS):
                cycles, maps, leak = circuit(anchor, build, tick, threshold is None)
                labels = dict(window=anchor['window'], support=design['support'], layout=layout,
                              build=build[0], tick=tick, cycles=cycles, us=1e6 * cycles / anchor['frequency_hz'])
                for seed, stream in streams.items():
                    for arm, outputs in decide(stream, maps, leak, threshold).items():
                        cases.append(dict(**labels, seed=seed, arm=arm, **score(stream, outputs)))
    return cases, electronics


def summarize(cases):
    groups = {}
    for row in cases:
        key = tuple(row[field] for field in ('window', 'support', 'layout', 'tick', 'cycles', 'us'))
        groups.setdefault(key, {}).setdefault(row['arm'], []).append(row)
    for (window, support, layout, tick, cycles, duration), arms in groups.items():
        live = arms['live']
        if len(live) != 17 * len(SEEDS):
            raise ValueError('missing gate cases')
        controls = max(abs(row['balanced'] - .5) for arm in ('incoherent', 'broken') for row in arms[arm])
        passed = sum(row['passed'] for row in live)
        yield dict(window=window, support=support, layout=layout, tick=tick, cycles=cycles, us=duration,
                   cases=len(live), nominal=sum(row['passed'] for row in live if not row['build']),
                   live=passed, reset=sum(row['passed'] for row in arms['reset']),
                   worst_balanced=min(row['balanced'] for row in live),
                   worst_transition=min(row['minimum'] for row in live),
                   worst_errors=max(row['errors'] for row in live), control_deviation=controls,
                   qualified=passed == len(live) and controls <= .05)


def gate_sources():
    return challenge_sources() + [Path(__file__), PROTOCOL, GEOMETRY, ROOT / 'analysis/cassette_mixer_geometry.py',
                                  ROOT / 'simulations/cassette_gate.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    anchors = load_evidence(ROOT)['termination']['gates']
    designs = plans(base)
    cases, electronic = sweep(anchors, designs)
    summary = list(summarize(cases))
    save_run(base / 'logic', {'cases.csv': cases, 'summary.csv': summary, 'electronic.csv': electronic},
             gate_sources(), seeds=SEEDS, designs_sha256=file_hash(base / 'geometry/designs.csv'))
    print('Primary: support/layout, tick, nominal /3, live and reset /51, worst BA and transition, qualified')
    for row in summary:
        if row['window'] == anchors[0]['window']:
            print(row['support'], row['layout'], row['tick'], row['nominal'], row['live'], row['reset'],
                  round(row['worst_balanced'], 4), round(row['worst_transition'], 4), row['qualified'])
    for anchor in anchors:
        selected = [row for row in summary if row['window'] == anchor['window'] and row['qualified']]
        print(anchor['window'], 'qualifying settings', len(selected),
              'fastest us', min((row['us'] for row in selected), default=None))
    print('Largest null deviation', max(row['control_deviation'] for row in summary))


if __name__ == '__main__':
    main()