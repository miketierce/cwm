"""R31. Post-hoc rotating-clock experiment, specified before this replay.

Freeze R30 timing, thresholds, drive effort, 16 build conditions and first-stage
gate. Use fresh sign streams. Cross fixed or quarter-turn excitation with total
power or one synchronous quadrature. Calibrate the quadrature only on the
nominal bright probe from rest. Keep all R30 binary and control gates; a result
must pass all families. No host access to the third operand at decision time.
"""

from __future__ import annotations

import argparse
import csv
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_gate_study import gate_sources, plans
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run
from analysis.cassette_release_study import front, triple
from analysis.cassette_tail_study import (
    NULLS, PROTOCOL, excitation, measure, region, scenarios, signals, summarize,
)
from simulations.cassette_gate import HISTORY, contributions, decision
from simulations.cassette_operands import channel_maps
from simulations.cassette_tail import PHASES, clock, tail_maps
from simulations.coupled_cassette import load_evidence


SEEDS = (20264314, 20264315, 20264316)


def programs(base):
    with (base / 'tail/timing.csv').open(newline='') as stream:
        for row in csv.DictReader(stream):
            yield dict(window=row['window'], layout=row['layout'], length=float(row['length']),
                       threshold=float(row['threshold']) if row['threshold'] else None,
                       probe=float(row['amplitude']) * PHASES[int(row['degrees']) // 90])


def reference(anchor, design, program):
    model = region(anchor, design)
    timing = clock(anchor, program['length'])
    direct, image = tail_maps(model.oscillator(anchor), anchor['quality'], model.ports, timing)
    pulse = np.array([[1., 1.], [program['probe'], -program['probe']]])
    bright = np.diag(direct[0] @ pulse + image[0] @ pulse.conj())
    return np.exp(-1j * np.angle(bright))


def assemble(anchor, program, scenario, wait):
    ports, chain, skew, pickup, gain = scenario
    raw = tail_maps(chain, anchor['quality'], ports, clock(anchor, program['length'], wait))
    direct, image = channel_maps(*raw, False, skew)
    zero = np.zeros((2, 2))
    leak, _ = channel_maps(zero, zero, False, skew, pickup)
    leak[:, 0] = 0.
    direct[0] += leak
    return (gain * direct, gain * image), gain * leak


def axis(fields, rotation, reference_phase):
    return (fields * rotation.conj() * reference_phase[:, None, None]).real


def decisions(program, maps, leak, calibration, stimuli, action, replay):
    scatter, noise = stimuli
    threshold = program['threshold']
    for rotate in (False, True):
        rotation = (1j if rotate else 1.) ** (np.arange(scatter.shape[1]) % 4)
        inputs = rotation * signals(scatter, action, program['probe'])
        other = rotation * signals(scatter, replay, program['probe'])
        live = contributions(maps, inputs)
        erased = live.copy()
        erased[:, 0] = 0.
        fields = dict(live=live, reset=contributions((maps[0][:1], maps[1][:1]), inputs),
                      replay=contributions(maps, other), erased=erased,
                      electrical_only=leak[:, :, None] * inputs)
        for project in (False, True):
            decoded = {}
            for name, value in fields.items():
                received = value + noise
                if project:
                    received = axis(received, rotation, calibration)
                decoded[name] = decision(received, threshold)
                if name == 'live':
                    decoded['incoherent'] = decision(received, threshold, False)
            yield rotate, project, decoded


def impulse(maps, program, calibration):
    """Compare old and current signed contributions on the fixed bright axis."""
    count = 1 if program['threshold'] is not None else 2
    for rotate in (False, True):
        norms = []
        for phase in range(4):
            rotation = (1j if rotate else 1.) ** ((phase - np.arange(HISTORY + 1)) % 4)
            drive = rotation[:, None] * np.array([1., program['probe']])
            fields = maps[0] * drive[:, None, :] + maps[1] * drive[:, None, :].conj()
            projected = (fields * calibration[None, :, None] * rotation[0].conj()).real
            norms.append((projected[:, :count] ** 2).sum(axis=(1, 2)))
        power = np.mean(norms, axis=0)
        yield dict(rotate=rotate, prompt=np.sqrt(power[0]), first=np.sqrt(power[1]),
                   second=np.sqrt(power[2]), history=np.sqrt(power[1:].sum()))


def sweep(base):
    fixed, = [row for row in plans(base) if row['support'] == 'fixed']
    choices = list(programs(base))
    cases, summary, taps = [], [], []
    for anchor in load_evidence(ROOT)['termination']['gates']:
        streams = [triple(anchor, seed) for seed in SEEDS]
        stimuli = [excitation(anchor, trial) for trial in streams]
        _, actions = front(anchor, fixed, 2., streams)
        for program in choices:
            if program['window'] != anchor['window']:
                continue
            labels = dict(window=anchor['window'], layout=program['layout'])
            design = dict(fixed, layout=program['layout'])
            calibration = reference(anchor, design, program)
            groups = {key: [] for key in product((False, True), repeat=2)}
            for family, number, delay, build, scenario in scenarios(anchor, design):
                maps, leak = assemble(anchor, program, scenario, delay)
                if family == 'nominal':
                    taps.extend(dict(**labels, **row) for row in impulse(maps, program, calibration))
                for index, trial in enumerate(streams):
                    action = actions[build][index]
                    replay = actions[build][(index + 1) % len(streams)]
                    for rotate, project, decoded in decisions(program, maps, leak, calibration, stimuli[index],
                                                              action, replay):
                        record = dict(**labels, rotate=rotate, project=project, family=family, case=number,
                                      wait_us=delay, seed=trial.seed)
                        scores = {name: measure(trial, prediction) for name, prediction in decoded.items()}
                        groups[rotate, project].extend(dict(family=family, arm=name, **values)
                                                       for name, values in scores.items())
                        controls = {name: scores[name]['balanced'] for name in NULLS}
                        cases.append(dict(**record, **scores['live'], reset=scores['reset']['balanced'], **controls))
            for (rotate, project), records in groups.items():
                summary.extend(dict(**labels, rotate=rotate, project=project, **row) for row in summarize(records))
    return {'cases.csv': cases, 'summary.csv': summary, 'taps.csv': taps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    tables = sweep(base)
    paths = gate_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_release_study.py',
                              ROOT / 'analysis/cassette_tail_study.py', ROOT / 'simulations/cassette_release.py',
                              ROOT / 'simulations/cassette_tail.py']
    save_run(base / 'rotation', tables, paths, seeds=SEEDS, protocol=__doc__,
             designs_sha256=file_hash(base / 'geometry/designs.csv'), timing_sha256=file_hash(base / 'tail/timing.csv'))
    for program in programs(base):
        outcomes = []
        for rotate, project in product((False, True), repeat=2):
            group = [row for row in tables['summary.csv'] if row['window'] == program['window']
                     and row['layout'] == program['layout'] and row['rotate'] == rotate and row['project'] == project]
            outcomes.append((sum(row['passed'] for row in group), round(min(row['worst_balanced'] for row in group), 4),
                             all(row['qualified'] for row in group)))
        print(program['window'], program['layout'], outcomes)


if __name__ == '__main__':
    main()