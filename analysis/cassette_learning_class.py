"""R421-R422. Matrix constraints and directly trained simultaneous decisions."""

import csv
from itertools import product

import numpy as np

from analysis import cassette_learning_fit as fit
from analysis import cassette_mixer_geometry as old
from analysis.cassette_learning_run import ROOT, run
from simulations import cassette_learning as model
from simulations.cassette_mixer import block
from simulations.cassette_operands import channel_maps, operands, ports_at_clock
from simulations.coupled_cassette import load_evidence


PRIOR = 'data/results/coupled_cassette/mixer_20261214/geometry/designs.csv'
SOURCE = ['analysis/cassette_learning_class.py', 'analysis/cassette_learning_fit.py',
          'analysis/cassette_mixer_geometry.py', 'analysis/cassette_mixer_study.py',
          'analysis/cassette_port_roles.py', 'simulations/cassette_mixer.py', 'simulations/cassette_operands.py',
          'tests/test_cassette_learning_fit.py', PRIOR]
TEACHER = np.array([[1., -.65, .30], [.5, 1., .5], [-.8, .2, -1.]])


def matrix_study(data):
    anchor = load_evidence(ROOT)['termination']['gates'][0]
    reproduction, designs = old.nominate(anchor)
    with (ROOT / PRIOR).open() as stream:
        previous = list(csv.DictReader(stream))
    if len(previous) != len(designs):
        raise ValueError('R27 choices changed')
    for row, original in zip(designs, previous):
        for key in ('position', 'pad', 'spring', 'scale_re', 'scale_im', 'gain', 'margin', 'error'):
            np.testing.assert_allclose(row[key], float(original[key]), atol=1e-9, rtol=0.)
    geometry = list(product(old.PADS, old.SPRINGS))
    solutions = []
    for pad, spring in geometry:
        chain = old.collective(anchor['quality'], 'ends', .5, pad, spring).oscillator(anchor)
        solutions.append(1j * chain.response([model.HZ])[0] / model.QUALITY)
    patches = np.stack([old.overlaps('ends', position) for position in old.POSITIONS])
    maps = block(patches.transpose(0, 2, 1) @ np.array(solutions)[:, None] @ patches, *old.PORTS, True)
    singular = np.linalg.svd(maps, compute_uv=False)
    targets = dict(mixer=np.array([[1., 1.], [1., -1.]]) / np.sqrt(2), identity=np.eye(2),
                   rotation=np.array([[np.sqrt(3), -1], [1, np.sqrt(3)]]) / 2,
                   common=np.ones((2, 2)) / np.sqrt(2))
    pairs = operands(20261351)
    rng = np.random.default_rng(20261352)
    shifts = rng.normal(size=(64, 8))
    noise = .002 / np.sqrt(2) * (rng.normal(size=(64, *pairs.shape)) + 1j * rng.normal(size=(64, *pairs.shape)))
    data.update(shifts=shifts, pairs=pairs, noise=noise, grid=maps, singular=singular)
    results = []
    for name, target in targets.items():
        scale = ((maps.conj() * target).sum(axis=(-2, -1)) / (abs(maps) ** 2).sum(axis=(-2, -1)))
        errors = np.linalg.norm(scale[..., None, None] * maps - target, axis=(-2, -1)) / np.sqrt(2.)
        visible = singular[..., 0 if name == 'common' else 1] >= .03162
        row, column = np.unravel_index(np.argmin(np.where(visible, errors, np.inf)), errors.shape)
        if not visible[row, column]:
            raise ValueError('no visible matrix')
        pad, spring = geometry[row]
        position = old.POSITIONS[column]
        gain = scale[row, column]
        trial = []
        for index, draw in enumerate(shifts):
            structure = old.collective(model.QUALITY, 'ends', position, pad, spring, displacement=.01 * draw[:4])
            raw = ports_at_clock(structure, anchor, old.PORTS, np.inf, 0., offsets=.05 * draw[4:6],
                                 strengths=1 + .04 * draw[6:])
            perturbed = channel_maps(*raw, True)[0]
            trial.append(perturbed)
            ideal = target @ pairs
            result = gain * (perturbed @ pairs + noise[index])
            error = np.linalg.norm(result - ideal) / np.linalg.norm(ideal)
            results.append(dict(target=name, build=index, nominal=errors[row, column], error=error,
                                pass10=int(error <= .10), pad=pad, spring=spring, position=position,
                                real=gain.real, imag=gain.imag))
        data[name + '_live'] = np.array(trial)
        data[name + '_target'] = target
        print(name, 'nominal', errors[row, column], 'pass10', sum(item['pass10'] for item in results[-64:]))
    return reproduction, results


def classification(data):
    train = np.random.default_rng(20261353).uniform(-1, 1, (2048, 3))
    labels = (train @ TEACHER.T).argmax(axis=1)
    devices = model.population(20261355, 36).reshape(3, 12, 4, 13)
    blank = np.zeros((3, 1, 4, 13))
    trace, scores, plans = [], [], []
    data.update(train=train, teacher=TEACHER, assemblies=devices)
    for name, population in [('prescribed', blank), ('nominal', blank), ('trained', devices)]:
        target = .16 * TEACHER if name == 'prescribed' else None
        vector, info = fit.multiple(name, population, train, labels, trace, data, target)
        plans.append(dict(plan=name, **info))
    data['random_design'] = np.random.default_rng(20261358).uniform(.28, .72, 9)
    test = np.random.default_rng(20261354).uniform(-1, 1, (4096, 3))
    builds = model.population(20261356, 144).reshape(3, 48, 4, 13)
    thermal, phase, noise = model.operations(20261357, len(test))
    independent = np.random.default_rng(np.random.SeedSequence([20261357, 1]))
    noises = np.vstack([noise, np.sqrt(.002 ** 2 + .001 ** 2) * independent.normal(size=(2, len(test)))])
    data.update(test=test, builds=builds, thermal=thermal, phase=phase, noises=noises)

    def record(name, family, values, features):
        expected = (features @ TEACHER.T).argmax(axis=1)
        for index, outputs in enumerate(values):
            actual = outputs.argmax(axis=1)
            best = outputs[np.arange(len(expected)), expected]
            rivals = np.where(np.arange(3) == expected[:, None], -np.inf, outputs).max(axis=1)
            accuracy = np.mean(actual == expected)
            scores.append(dict(plan=name, family=family, device=index, accuracy=accuracy,
                               margin=np.min(best - rivals), worst=np.argmin(best - rivals),
                               passed=int(accuracy >= .9)))

    for name in ('prescribed', 'nominal', 'trained', 'random'):
        positions = data[name + '_design'].reshape(3, 3)
        ideal = np.array([model.plant(row).taps().real for row in positions])
        data[name + '_transfer'] = ideal
        record(name, 'train', [train @ ideal.T], train)
        record(name, 'test', [test @ ideal.T], test)
        for family in ('trim', 'broad'):
            banks = np.array([model.bank(row, draws, broad=family == 'broad')
                              for row, draws in zip(positions, builds)])
            data[name + '_' + family] = banks
            outputs = np.stack([model.observe(taps, test, (thermal, phase, error))
                                for taps, error in zip(banks, noises)], axis=-1)
            record(name, family, outputs, test)
            print(name, family, 'mean', np.mean([item['accuracy'] for item in scores[-48:]]),
                  'passes', sum(item['passed'] for item in scores[-48:]))
    record('wire', 'test', [test], test)
    record('direct', 'test', [test @ TEACHER.T], test)
    return trace, plans, scores


def study():
    data = {}
    reproduction, matrices = matrix_study(data)
    training, fits, scores = classification(data)
    return dict(reproduction=reproduction, matrices=matrices, training=training, fits=fits, scores=scores), data, dict(
        min_gain=.03162, matrix_max=.10, classes=3, fixed_phase=model.PHASE, classifier_min=.90,
        independent_stars=3, learned_contacts=9, output_comparison='argmax')


if __name__ == '__main__':
    run(__doc__, study, SOURCE, ['NEURON', 'INVERSE', 'CLASS'], range(20261351, 20261359))