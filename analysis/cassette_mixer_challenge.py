"""R26 follow-up and shared frozen operand challenge for geometric mixers."""

import argparse
import csv
from pathlib import Path

import numpy as np

from analysis.cassette_mixer_study import OUTPUT, ROOT, save_run, sources
from analysis.cassette_port_roles import ROLES, TARGET
from simulations.cassette_operands import challenge, line, operands, ports_at_clock
from simulations.cassette_relational import phasor_noise
from simulations.coupled_cassette import load_evidence


SEED = 20261214
PROTOCOL = ROOT / 'docs/CASSETTE_MIXER_CHALLENGE.md'


def copies():
    for wiring in (np.eye(2), np.eye(2)[::-1]):
        for phase in (1, 1j, -1, -1j):
            yield .01 * phase * wiring


def run_challenge(structure, anchor, roles, duration, coast, scale, quarter_turn):
    random = np.random.default_rng(SEED + 1)
    inputs = operands(SEED)
    noise = phasor_noise(np.random.default_rng(SEED + 2), inputs.shape, 1.)
    pulsed = np.isfinite(duration)

    def measure(family, corner, maps, **kwargs):
        result = challenge(maps, scale, inputs, quarter_turn=quarter_turn, **kwargs)
        return dict(family=family, corner=corner, **result)

    def transfer(**kwargs):
        return ports_at_clock(structure, anchor, roles, duration, coast, **kwargs)

    nominal = transfer()
    yield measure('nominal', 0, nominal)
    yield measure('load_B', 0, transfer(load=True))
    for sign in (-1, 1):
        yield measure('drift', sign, transfer(detune=sign * 141e-6))
        yield measure('ports', sign, nominal, skew=sign)
        if pulsed:
            for delay in (5, 50):
                yield measure(f'timing_{delay}us', sign, transfer(jitter_us=sign * delay))
    for rms in (.001, .01):
        yield measure(f'noise_{rms}', 0, nominal, noise=noise * rms)
    broken = (np.zeros((2, 2)), np.zeros((2, 2)))
    pickup = list(copies())
    for index, pattern in enumerate(pickup):
        yield measure('pickup', index, nominal, pickup=pattern)
        yield measure('broken', index, broken, pickup=pattern)
    for repeat in range(16):
        build = dict(offsets=random.uniform(-.1, .1, len(structure.offsets)),
                     strengths=random.uniform(.95, 1.05, len(structure.springs)))
        yield measure('build', repeat, transfer(**build))
        changes = dict(**build, detune=random.choice([-1, 1]) * 141e-6,
                       jitter_us=random.choice([-5, 5]) if pulsed else 0.)
        yield measure('joint', repeat, transfer(**changes), skew=random.choice([-1, 1]),
                      pickup=pickup[repeat % len(pickup)], noise=noise * .01)


def family_scores(records):
    for family in dict.fromkeys(row['family'] for row in records):
        group = [row for row in records if row['family'] == family]
        yield dict(family=family, corners=len(group), routes=all(row['routes'] for row in group),
                   passed=all(row['passed'] for row in group), max_error=max(row['error'] for row in group),
                   least_gain=min(row['gain'] for row in group), least_margin=min(row['margin'] for row in group))


def electrical_control():
    inputs = operands(SEED)
    noise = phasor_noise(np.random.default_rng(SEED + 2), inputs.shape, 1.)
    return [dict(rms=rms, **challenge((TARGET, np.zeros_like(TARGET)), 1., inputs,
                                      noise=noise * rms, quarter_turn=False)) for rms in (0., .001, .01)]


def challenge_sources():
    return sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_operands.py',
                        ROOT / 'simulations/cassette_relational.py',
                        ROOT / 'data/results/k_eff/termination_20261029/term_result.json']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    base = parser.parse_args().base
    source = base / 'timing/timing.csv'
    with source.open(newline='') as stream:
        selected = [row for row in csv.DictReader(stream) if row['confirmed'] == 'True']
    if len(selected) != 12:
        raise ValueError('unexpected selection from the timing study')
    anchors = {anchor['window']: anchor for anchor in load_evidence(ROOT)['termination']['gates']}
    cases, summary = [], []
    for row in selected:
        labels = {key: row[key] for key in ('window', 'coupling', 'loss', 'ports', 'quarter_turn', 'duration', 'coast')}
        scale = complex(float(row['scale_re']), float(row['scale_im']))
        structure = line(float(row['coupling']), float(row['loss']))
        trials = list(run_challenge(structure, anchors[row['window']], ROLES[row['ports']],
                                    float(row['duration']), float(row['coast']), scale, row['quarter_turn'] == 'True'))
        cases.extend(dict(**labels, **trial) for trial in trials)
        summary.extend(dict(**labels, **scores) for scores in family_scores(trials))

    control = electrical_control()
    save_run(base / 'challenge', {'cases.csv': cases, 'families.csv': summary, 'electronic.csv': control},
             challenge_sources(), seed=SEED, input_pairs=1024, timing_sha256=file_hash(source))
    print('family | routes, full passes / 12 | range of worst RMS errors')
    for name in dict.fromkeys(row['family'] for row in summary):
        group = [row for row in summary if row['family'] == name]
        errors = [row['max_error'] for row in group]
        print(name, sum(row['routes'] for row in group), sum(row['passed'] for row in group),
              round(min(errors), 4), round(max(errors), 4))
    print('Electrical RMS errors', [round(row['error'], 5) for row in control])


def file_hash(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == '__main__':
    main()