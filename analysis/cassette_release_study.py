"""R29. Does the first gate control a stored third operand without knowing its value?"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
from scipy.linalg import expm

from analysis.cassette_gate_study import builds, circuit, gate_sources, plans, threshold_for
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_port_roles import MIN_GAIN, TARGET
from simulations.cassette_gate import HISTORY, SYMBOLS, contributions, decision, sequence
from simulations.cassette_mixer import ERROR
from simulations.cassette_relational import phasor_noise
from simulations.cassette_release import (
    ACTUATORS, DELAY_US, SPAN, SPRINGS, WAITS, calibrate, chamber, propagate_payload, release,
)
from simulations.coupled_cassette import load_evidence


PROTOCOL = ROOT / 'docs/CASSETTE_RELEASE_PROTOCOL.md'
SEEDS = (20264114, 20264115, 20264116)
FRONTS = {'ends': 2., 'ends_faces': 1.}
FLOORS = (.01, .001)


@dataclass(frozen=True)
class Triple:
    seed: int
    gate: object
    signs: np.ndarray
    analog: np.ndarray
    noise: np.ndarray


def triple(anchor, seed):
    random = np.random.default_rng(seed + 500)
    gate = sequence(anchor['frequency_hz'], seed)
    signs = random.permutation(np.tile([1., -1.], SYMBOLS // 2))
    analog = np.sqrt(random.random(SYMBOLS)) * np.exp(2j * np.pi * random.random(SYMBOLS))
    noise = phasor_noise(random, (4, SYMBOLS), 1.)
    return Triple(seed, gate, signs, analog, noise)


def front(anchor, design, tick, streams):
    threshold = threshold_for(anchor, design)
    actions = []
    for build in builds(anchor, design):
        cycles, maps, _ = circuit(anchor, build, tick, threshold is None)
        actions.append([decision(contributions(maps, trial.gate.inputs) + trial.gate.noise, threshold)
                        for trial in streams])
    return cycles, actions


def measure(trial, sign_output, complex_output, scale, rms):
    signs = trial.gate.signs[:, HISTORY:]
    target = np.where(trial.gate.truth, 1., -1.)
    predicted = (scale * (sign_output + rms * trial.noise[0])).real > 0
    truth = target * trial.signs > 0
    correct = predicted == truth
    groups = 4 * (signs[0] > 0) + 2 * (signs[1] > 0) + (trial.signs > 0)
    totals = np.bincount(groups, minlength=8)
    hits = np.bincount(groups[correct], minlength=8)
    weakest = np.argmin(hits / totals)
    balanced = .5 * (correct[truth].mean() + correct[~truth].mean())
    recovered = scale * (complex_output + rms * trial.noise[1])
    error = np.linalg.norm(recovered - target * trial.analog) / np.linalg.norm(trial.analog)
    return dict(balanced=balanced, errors=int((~correct).sum()), least=hits[weakest] / totals[weakest],
                weakest=int(weakest), hits=int(hits[weakest]), count=int(totals[weakest]), error=error)


def electronic(trial, action, rms):
    polarity = np.where(action, 1., -1.)
    retained_sign = trial.signs + rms * trial.noise[2]
    retained_analog = trial.analog + rms * trial.noise[3]
    return measure(trial, polarity * retained_sign, polarity * retained_analog, 1., rms)


def corners(anchor, spring):
    base = chamber(anchor, spring)
    yield 'nominal', 0, base, DELAY_US, 0, 0
    for delay in WAITS:
        yield 'delay', delay, base, delay, 0, 0
    random = np.random.default_rng(SEEDS[0] + 800)
    for index in range(1, 17):
        settings = dict(offsets=random.uniform(-.1, .1, 4), strengths=random.uniform(.95, 1.05, 3))
        yield 'build', index, chamber(anchor, spring, **settings), DELAY_US, 0, 0
        drift = 141e-6 * random.choice([-1, 1])
        shifted = chamber(anchor, spring, **settings, detune=drift)
        yield 'joint', index, shifted, random.choice([150, 250]), random.choice([-1, 1]), index


def controls(anchor, spring, actuator, cycles, coast, nominal, actions, streams, scale):
    common, _ = release(chamber(anchor, spring), anchor, cycles, 'center', coast)
    disconnected, _ = release(chamber(anchor, spring, connected=False), anchor, cycles, actuator, coast)
    for index, trial in enumerate(streams):
        live = actions[index]
        replay = actions[(index + 1) % len(streams)]
        for name, mapping, select in [('common_B', common, live), ('always_left', nominal, np.ones_like(live)),
                                      ('replay', nominal, replay), ('erased', np.zeros_like(nominal), live),
                                      ('disconnected', disconnected, live)]:
            binary = propagate_payload(mapping, select, trial.signs)
            analog = propagate_payload(mapping, select, trial.analog)
            for rms in FLOORS:
                stats = measure(trial, binary, analog, scale, rms)
                yield dict(control=name, seed=trial.seed, rms=rms, **stats)


def evaluate(anchor, spring, actuator, cycles, actions, streams):
    coast, scale = calibrate(chamber(anchor, spring), anchor, cycles, actuator)
    cases, budgets, negative = [], [], []
    for family, case, chain, wait, skew, gate_build in corners(anchor, spring):
        mapping, budget = release(chain, anchor, cycles, actuator, coast, wait, skew)
        labels = dict(family=family, case=case, wait_us=wait)
        budgets.append(dict(**labels, **budget))
        if family == 'nominal':
            negative = list(controls(anchor, spring, actuator, cycles, coast, mapping, actions[0], streams, scale))
        for trial, action in zip(streams, actions[gate_build]):
            binary = propagate_payload(mapping, action, trial.signs)
            analog = propagate_payload(mapping, action, trial.analog)
            for rms in FLOORS:
                stats = measure(trial, binary, analog, scale, rms)
                cases.append(dict(**labels, seed=trial.seed, rms=rms, gain=budget['gain'],
                                  first_errors=int((action != trial.gate.truth).sum()), **stats))
    span = (cycles + SPAN / (4 * np.pi)) / anchor['frequency_hz']
    timing = dict(cycles=cycles, coast=coast, scale_re=scale.real, scale_im=scale.imag,
                  latency_us=DELAY_US + 1e6 * (span + coast * anchor['tau_s']))
    return timing, cases, budgets, negative


def summarize(cases, negative):
    for rms in FLOORS:
        deviation = max(abs(row['balanced'] - .5) for row in negative if row['rms'] == rms)
        for family in ('nominal', 'delay', 'build', 'joint'):
            selected = [row for row in cases if row['rms'] == rms and row['family'] == family]
            gain = min(row['gain'] for row in selected)
            balanced = min(row['balanced'] for row in selected)
            least = min(row['least'] for row in selected)
            error = max(row['error'] for row in selected)
            valid = deviation <= .05 and gain >= MIN_GAIN
            yield dict(family=family, rms=rms, cases=len(selected), min_gain=gain, worst_balanced=balanced,
                       weakest=least, max_error=error, null_deviation=deviation,
                       binary=bool(valid and balanced >= .99 and least >= .95), analog=bool(valid and error <= ERROR))


def decay(anchor, spring):
    for loss in (0., 10.):
        model = chamber(anchor, spring)
        model.damping[2, 2] += loss / anchor['quality']
        for name, sign in [('bright', 1.), ('dark', -1.)]:
            initial = np.r_[1., sign, np.zeros(6)] / np.sqrt(2)
            for duration in (.25, .5, 1., 2.):
                state = expm(model.state_matrix * 2 * anchor['quality'] * duration) @ initial
                motion = (state.reshape(2, 4) ** 2).sum(axis=0)
                yield dict(extra_loss=loss, mode=name, duration=duration, remaining=model.energy(state) / model.energy(initial),
                           left=motion[0], right=motion[1], chamber=motion[2], destination=motion[3])


def sweep(base):
    design, = [choice for choice in plans(base) if choice['support'] == 'fixed']
    tables = {name + '.csv': [] for name in ('timing', 'cases', 'work', 'controls', 'summary', 'electronic', 'decay')}
    for anchor in load_evidence(ROOT)['termination']['gates']:
        window = anchor['window']
        streams = [triple(anchor, seed) for seed in SEEDS]
        for spring in SPRINGS:
            tables['decay.csv'].extend(dict(window=window, spring=spring, **row) for row in decay(anchor, spring))
        for layout, tick in FRONTS.items():
            cycles, actions = front(anchor, dict(design, layout=layout), tick, streams)
            for index, trial in enumerate(streams):
                simple = decision(TARGET[:, :, None] * trial.gate.inputs + trial.gate.noise)
                for rms in FLOORS:
                    for name, selected in [('electrical', simple), ('retention', actions[0][index])]:
                        measured = electronic(trial, selected, rms)
                        tables['electronic.csv'].append(dict(window=window, layout=layout, arm=name, seed=trial.seed,
                                                             rms=rms, **measured))
            for spring, actuator in product(SPRINGS, ACTUATORS):
                labels = dict(window=window, layout=layout, spring=spring, actuator=actuator)
                timing, cases, work, negative = evaluate(anchor, spring, actuator, cycles, actions, streams)
                tables['timing.csv'].append(dict(**labels, **timing))
                for key, rows in [('cases', cases), ('work', work), ('controls', negative),
                                  ('summary', summarize(cases, negative))]:
                    tables[key + '.csv'].extend(dict(**labels, **row) for row in rows)
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    tables = sweep(base)
    save_run(base / 'release', tables, gate_sources() + [PROTOCOL, Path(__file__), ROOT / 'simulations/cassette_release.py'],
             seeds=SEEDS, designs_sha256=file_hash(base / 'geometry/designs.csv'))
    print('actuator, rms: nominal / delay / build / joint, out of 32 each')
    for actuator, rms in product(ACTUATORS, FLOORS):
        selected = [row for row in tables['summary.csv'] if row['actuator'] == actuator and row['rms'] == rms]
        print(actuator, rms, {key: [sum(row[key] for row in selected if row['family'] == family)
                                    for family in ('nominal', 'delay', 'build', 'joint')] for key in ('binary', 'analog')},
              'best nominal gain', round(max(row['min_gain'] for row in selected if row['family'] == 'nominal'), 4))
    print('Worst control departure from chance', max(row['null_deviation'] for row in tables['summary.csv']))


if __name__ == '__main__':
    main()