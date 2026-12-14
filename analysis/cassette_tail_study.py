"""R30. Test a clocked three-sign computation without a switchable mechanical link."""

from __future__ import annotations

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gate_study import gate_sources, plans
from analysis.cassette_mixer_challenge import copies, file_hash
from analysis.cassette_mixer_geometry import from_design
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_release_study import electronic, front, triple
from analysis.cassette_port_roles import TARGET
from simulations.cassette_gate import HISTORY, RMS, SYMBOLS, contributions, decision
from simulations.cassette_operands import Structure, channel_maps
from simulations.cassette_relational import phasor_noise
from simulations.cassette_release import DELAY_US, WAITS
from simulations.cassette_tail import PHASES, clock, nominate, tail_maps
from simulations.coupled_cassette import load_evidence


PROTOCOL = ROOT / 'docs/CASSETTE_TAIL_PROTOCOL.md'
SEEDS = (20264214, 20264215, 20264216)
LAYOUTS = ('ends', 'ends_faces', 'pole')
NULLS = ('replay', 'erased', 'electrical_only', 'incoherent')


def region(anchor, design, displacement=0.):
    if design['layout'] == 'pole':
        return Structure(np.zeros(1), np.ones((1, 4)), np.empty((0, 1)), np.zeros(0), np.zeros(0))
    return from_design(anchor, design, displacement)


def scenarios(anchor, design):
    model = region(anchor, design)
    base = (model.ports, model.oscillator(anchor), 0, 0., 1.)
    yield 'nominal', 0, DELAY_US, 0, base
    for wait in WAITS:
        yield 'delay', wait, wait, 0, base
    random = np.random.default_rng(SEEDS[0] + 800)
    pickup = list(copies())
    for index in range(1, 17):
        moved = region(anchor, design, random.uniform(-.02, .02, 4))
        shifts = random.uniform(-.1, .1, 3)
        strengths = random.uniform(.95, 1.05, 2)
        offsets = shifts[:len(moved.offsets)]
        settings = dict(offsets=offsets, strengths=strengths[:len(moved.springs)])
        yield 'build', index, DELAY_US, 0, (moved.ports, moved.oscillator(anchor, **settings), 0, 0., 1.)
        shifted = moved.oscillator(anchor, detune=random.choice([-1, 1]) * 141e-6, **settings)
        skew = random.choice([-1, 1])
        gain = 1 + random.choice([-1, 1]) * .08
        yield 'joint', index, random.choice([150, 250]), index, (moved.ports, shifted, skew,
                                                               pickup[(index - 1) % len(pickup)], gain)


def excitation(anchor, trial):
    random = np.random.default_rng(trial.seed + 1000)
    shape = (2, HISTORY + SYMBOLS)
    scatter = random.uniform(.9, 1.1, shape) * np.exp(1j * np.pi * anchor['frequency_hz'] * 1e-6
                                                      * random.standard_normal(shape))
    scatter[0] *= np.r_[random.choice([-1, 1], HISTORY), trial.signs]
    scatter[1, :HISTORY] *= random.choice([-1, 1], HISTORY)
    noise = phasor_noise(random, (2, 2, shape[1]), RMS / np.sqrt(2))
    return scatter, noise


def signals(excitation_pair, action, probe):
    inputs = excitation_pair.copy()
    inputs[1] *= probe
    inputs[1, HISTORY:] *= np.where(action, 1., -1.)
    return inputs


def compute(anchor, config, scenario, wait, stimuli, choice, replay):
    ports, chain, skew, pickup, gain = scenario
    timing = clock(anchor, config['length'], wait)
    direct, image = channel_maps(*tail_maps(chain, anchor['quality'], ports, timing), False, skew)
    empty = np.zeros((2, 2))
    leak, _ = channel_maps(empty, empty, False, skew, pickup)
    leak[:, 0] = 0.
    direct[0] += leak
    maps = (gain * direct, gain * image)
    probe = config['amplitude'] * PHASES[config['degrees'] // 90]
    threshold = config['threshold']
    scatter, noise = stimuli
    actual = signals(scatter, choice, probe)
    wrong = signals(scatter, replay, probe)
    response = contributions(maps, actual)
    erased = response.copy()
    erased[:, 0] = 0.
    reset = contributions((maps[0][:1], maps[1][:1]), actual)
    return dict(live=decision(response + noise, threshold), reset=decision(reset + noise, threshold),
                replay=decision(contributions(maps, wrong) + noise, threshold),
                erased=decision(erased + noise, threshold),
                electrical_only=decision(gain * leak[:, :, None] * actual + noise, threshold),
                incoherent=decision(response + noise, threshold, False))


def measure(trial, predicted):
    first, second = trial.gate.signs[:, HISTORY:]
    groups = 4 * (first > 0) + 2 * (second > 0) + (trial.signs > 0)
    truth = first * second * trial.signs > 0
    correct = truth == predicted
    counts = np.bincount(groups, minlength=8)
    hits = np.bincount(groups[correct], minlength=8)
    weakest = np.argmin(hits / counts)
    balanced = .5 * (correct[truth].mean() + correct[~truth].mean())
    least = hits[weakest] / counts[weakest]
    return dict(balanced=balanced, least=least, errors=int((~correct).sum()), weakest=weakest,
                hits=hits[weakest], count=counts[weakest], passed=bool(balanced >= .99 and least >= .95))


def evaluate(anchor, design, config, streams, actions):
    stimuli = [excitation(anchor, trial) for trial in streams]
    for family, number, wait, build, scenario in scenarios(anchor, design):
        for index, trial in enumerate(streams):
            live = actions[build][index]
            replay = actions[build][(index + 1) % len(streams)]
            result = compute(anchor, config, scenario, wait, stimuli[index], live, replay)
            for arm, predicted in result.items():
                yield dict(family=family, case=number, wait_us=wait, seed=trial.seed, arm=arm,
                           first_errors=int((live != trial.gate.truth).sum()), **measure(trial, predicted))


def summarize(cases):
    for family in ('nominal', 'delay', 'build', 'joint'):
        group = [row for row in cases if row['family'] == family]
        live = [row for row in group if row['arm'] == 'live']
        deviation = max(abs(row['balanced'] - .5) for row in group if row['arm'] in NULLS)
        yield dict(family=family, cases=len(live), passed=sum(row['passed'] for row in live),
                   reset=sum(row['passed'] for row in group if row['arm'] == 'reset'),
                   worst_balanced=min(row['balanced'] for row in live), worst_triple=min(row['least'] for row in live),
                   worst_errors=max(row['errors'] for row in live), null_deviation=deviation,
                   qualified=all(row['passed'] for row in live) and deviation <= .05)


def sweep(base):
    fixed, = [design for design in plans(base) if design['support'] == 'fixed']
    tables = {name + '.csv': [] for name in ('timing', 'cases', 'summary', 'electronic')}
    for anchor in load_evidence(ROOT)['termination']['gates']:
        streams = [triple(anchor, seed) for seed in SEEDS]
        _, actions = front(anchor, fixed, 2., streams)
        for trial in streams:
            simple = decision(TARGET[:, :, None] * trial.gate.inputs + trial.gate.noise)
            held = electronic(trial, simple, RMS)
            payload = excitation(anchor, trial)[0][0, HISTORY:]
            digital = np.prod(np.sign(trial.gate.inputs[:, HISTORY:].real), axis=0) * np.sign(payload.real)
            for name, row in [('retained', held), ('digital', measure(trial, digital > 0))]:
                tables['electronic.csv'].append(dict(window=anchor['window'], seed=trial.seed, arm=name,
                                                     **{key: row[key] for key in ('balanced', 'least', 'errors')}))
        for layout in LAYOUTS:
            design = dict(fixed, layout=layout)
            labels = dict(window=anchor['window'], layout=layout)
            config = nominate(anchor, region(anchor, design), layout != 'ends')
            if config is None:
                print('No nomination:', labels)
                continue
            tables['timing.csv'].append(dict(**labels, **config))
            cases = list(evaluate(anchor, design, config, streams, actions))
            tables['cases.csv'].extend(dict(**labels, **row) for row in cases)
            tables['summary.csv'].extend(dict(**labels, **row) for row in summarize(cases))
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    tables = sweep(base)
    paths = gate_sources() + [PROTOCOL, Path(__file__), ROOT / 'analysis/cassette_release_study.py',
                              ROOT / 'simulations/cassette_release.py', ROOT / 'simulations/cassette_tail.py']
    save_run(base / 'tail', {name: rows for name, rows in tables.items() if rows}, paths,
             seeds=SEEDS, designs_sha256=file_hash(base / 'geometry/designs.csv'))
    print('window, layout, [nominal, delay, build, joint] passes, worst BA / triple, all controls')
    for timing in tables['timing.csv']:
        local = [row for row in tables['summary.csv'] if row['window'] == timing['window']
                 and row['layout'] == timing['layout']]
        print(timing['window'], timing['layout'], [row['passed'] for row in local],
              round(min(row['worst_balanced'] for row in local), 5),
              round(min(row['worst_triple'] for row in local), 5),
              max(row['null_deviation'] for row in local) <= .05)


if __name__ == '__main__':
    main()