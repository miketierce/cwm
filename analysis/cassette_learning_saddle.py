"""R441-R443. Do strain, loading and a common saddle preserve the program?"""

from dataclasses import replace

import numpy as np
from scipy.optimize import minimize

from analysis.cassette_learning_digits import calibrate
from analysis.cassette_learning_neuron import ROWS
from analysis.cassette_learning_run import RESULTS, ROOT, run, verify
from simulations import cassette_learning as model
from simulations import cassette_learning_pack as pack
from simulations import cassette_learning_saddle as joint


PRIOR = RESULTS / 'learning_retrain_20261217'
RULES = ROWS[:2]
UNIT = RULES / np.linalg.norm(RULES, axis=1, keepdims=True)


def ladder(original, test, data):
    ratio = pack.SLIDE.carrier()
    rigid = joint.Config(strain=False, loading=False, series=False, saddle_mg=0., shunt=False)
    strain = replace(rigid, strain=True)
    loaded = replace(strain, loading=True)
    configs = [('displacement', rigid), ('strain', strain), ('load', loaded), ('series', replace(loaded, series=True))]
    configs += [(f'saddle{mass}', joint.Config(saddle_mg=mass)) for mass in (0, .5, 2, 5, 10, 25, 50)]
    for task, points in enumerate(original):
        target = test @ RULES[task] >= 0
        for name, config in configs:
            rows = np.stack([joint.transfer(points, ratio, order, config) for order in (24, 48, 96)])
            if name == 'displacement':
                prior = pack.response(pack.SLIDE, 4, 24, ratio, network='hub', positions=points)[-1, :-1]
                np.testing.assert_allclose(prior, rows[0], atol=1e-9, rtol=0.)
            data[f'{name}_{task}'] = rows
            relative = np.linalg.norm(rows[1] - rows[2]) / np.linalg.norm(rows[2])
            real = (rows[1] * np.exp(1j * model.PHASE)).real
            norm = np.linalg.norm(real)
            angle = np.rad2deg(np.arccos(np.clip(real @ UNIT[task] / norm, -1., 1.)))
            accuracy = ((test @ real >= 0) == target).mean()
            yield dict(task=task, step=name, relative=relative, norm=norm, angle_deg=angle,
                       accuracy=accuracy, converged=int(relative <= .01), passed=int(accuracy >= .93))


def choose(original, data):
    ratios = np.linspace(.90, 1.02, 241)
    phases = 2 * np.pi * np.arange(16) / 16
    fields = np.array([[joint.transfer(points, ratio) for points in original] for ratio in ratios])
    projections = np.einsum('rti,ti->rt', fields, UNIT)
    scores = (projections[:, None, :] * np.exp(1j * phases)[None, :, None]).real.min(axis=2)
    location, phase = np.unravel_index(scores.argmax(), scores.shape)
    data.update(clock_scores=scores, clock_transfer=fields, phases=phases, ratios=ratios)
    return ratios[location], phases[phase]


def train(original, inputs, training, ratio, phase):
    chosen, history = [], []
    for task, start in enumerate(original):
        truth = np.where(inputs @ RULES[task] >= 0, 1., -1.)

        def objective(points):
            weights = np.array([joint.transfer(points, ratio, draw=draw) for draw in training])
            voltages = (np.exp(1j * phase) * weights).real @ inputs.T
            value = np.logaddexp(0., -truth * voltages / .01).mean()
            history.append(dict(task=task, call=len(history), loss=value, first=points[0], second=points[1], third=points[2]))
            return value

        result = minimize(objective, start, method='Powell', bounds=[(.28, .72)] * 3,
                          options=dict(xtol=1e-6, ftol=1e-9))
        if not result.success:
            raise ValueError(result.message)
        chosen.append(result.x)
    return np.array(chosen), history


def lives(rng, count, frequency, phase):
    angle = np.deg2rad(rng.normal(size=(count, 3)))
    angle += phase + 2 * np.pi * frequency * 50e-9 * rng.normal(size=(count, 1))
    return np.exp(1j * angle), .002 * rng.normal(size=count) + .001 * rng.normal(size=count)


def study():
    verify(PRIOR)
    with np.load(PRIOR / 'records.npz') as previous:
        original, known = previous['trained'], previous['test']
    data = dict(original=original)
    stages = list(ladder(original, known, data))
    for record in stages[:len(stages) // 2]:
        step = record['step']
        print(step, 'old accuracy', [round(row['accuracy'], 5) for row in stages if row['step'] == step])
    ratio, phase = choose(original, data)
    frequency = joint.BASE * ratio
    inputs = np.random.default_rng(20261420).uniform(-1, 1, (2048, 3))
    training = np.random.default_rng(20261423).normal(size=(8, 5, 14))
    positions, history = train(original, inputs, training, ratio, phase)
    print('common carrier, phase, positions', frequency, np.rad2deg(phase), positions, flush=True)
    test = np.random.default_rng(20261421).uniform(-1, 1, (4096, 3))
    draws = np.random.default_rng(20261422).normal(size=(64, 5, 14))
    launch, noise = lives(np.random.default_rng(20261424), len(test), frequency, phase)
    random = np.random.default_rng(20261425).uniform(.28, .72, (2, 64, 3))
    calibration = np.random.default_rng(20261426)
    pilot = calibration.uniform(-1, 1, (32, 3))
    pilot_phase, pilot_noise = lives(calibration, len(pilot), frequency, phase)
    data.update(positions=positions, training=training, train=inputs, test=test, draws=draws, launch=launch,
                noise=noise, random=random, pilot=pilot, pilot_phase=pilot_phase, pilot_noise=pilot_noise)
    scores, summary, designs = [], [], []
    for task, points in enumerate(positions):
        fields = np.stack([joint.transfer(points, ratio, order) for order in (24, 48, 96)])
        data[f'trained_{task}'] = fields
        real = (fields[1] * np.exp(1j * phase)).real
        designs.append(dict(task=task, first=points[0], second=points[1], third=points[2],
                            relative=np.linalg.norm(fields[1] - fields[2]) / np.linalg.norm(fields[2]),
                            training=np.mean((inputs @ real >= 0) == (inputs @ RULES[task] >= 0)),
                            nominal=np.mean((test @ real >= 0) == (test @ RULES[task] >= 0)),
                            gain1=real[0], gain2=real[1], gain3=real[2]))
    for family in ('trim', 'broad'):
        broad = family == 'broad'
        for task, points in enumerate(positions):
            own = test @ RULES[task] >= 0
            crossed = test @ RULES[1 - task] >= 0
            truth = np.where(pilot @ RULES[task] >= 0, 1., -1.)
            for index, draw in enumerate(draws):
                candidate = np.stack([joint.transfer(points, ratio, 48, draw=draw, broad=broad, trim_mg=mass)
                                      for mass in range(11)])
                chosen = np.argmax(np.linalg.norm(candidate, axis=1))
                field = candidate[0]
                cutoff = calibrate((pilot_phase * pilot @ field).real + pilot_noise, truth)
                data[f'{family}_{task}_{index}_factory'] = candidate
                paths = dict(trained=field, factory=candidate[chosen], calibrated=field, broken=np.zeros(3),
                             direct=RULES[task])
                for label, setting in [('original', original[task]), ('rolled', np.roll(points, 1)),
                                       ('uniform', np.full(3, .40)), ('random', random[task, index])]:
                    paths[label] = joint.transfer(setting, ratio, 48, draw=draw, broad=broad)
                for name, transfer in paths.items():
                    data[f'{family}_{task}_{index}_{name}'] = transfer
                    bias = cutoff if name == 'calibrated' else 0.
                    values = test @ transfer if name == 'direct' else (launch * test @ transfer).real + noise - bias
                    result = values >= 0
                    accuracy = (result == own).mean()
                    other = (result == crossed).mean()
                    margin = values * np.where(own, 1, -1)
                    scores.append(dict(family=family, task=task, device=index, plan=name, accuracy=accuracy,
                                       crossed=other, threshold=bias, added_mg=chosen if name == 'factory' else 0,
                                       margin=margin.min(), worst=margin.argmin(), passed=int(accuracy >= .93 and other <= .65)))
        for name in ('original', 'trained', 'rolled', 'uniform', 'broken', 'random', 'factory', 'calibrated', 'direct'):
            group = [row for row in scores if row['family'] == family and row['plan'] == name]
            count = np.count_nonzero(np.array([row['passed'] for row in group]).reshape(2, 64).all(axis=0))
            summary.append(dict(family=family, plan=name, paired=count,
                                accuracy=np.mean([row['accuracy'] for row in group]),
                                crossed=np.mean([row['crossed'] for row in group]),
                                minimum=min(row['accuracy'] for row in group),
                                adjustments=np.count_nonzero([row['added_mg'] for row in group])))
            print(family, name, count, '%.6f' % summary[-1]['accuracy'], 'cross %.6f' % summary[-1]['crossed'])
    return dict(ladder=stages, training=history, designs=designs, scores=scores, summary=summary), data, dict(
        common_hz=float(frequency), phase_rad=float(phase), common_rms=joint.COMMON.tolist(),
        local_rms=joint.LOCAL.tolist(), saddle_mg=5., orders=[24, 48, 96], held_out=4096,
        status='hypothetical steady bending and capacitive port model; no measured calibration')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_saddle.py', 'simulations/cassette_learning_saddle.py',
                         'analysis/cassette_learning_digits.py', 'analysis/cassette_learning_neuron.py',
                         'simulations/cassette_learning_pack.py', 'simulations/chladni_plates.py',
                         'tests/test_cassette_learning_saddle.py',
                         *(str((PRIOR / key).relative_to(ROOT)) for key in ('inventory.json', 'records.npz'))],
        ['PACK', 'RETRAIN', 'SADDLE', 'SADDLE_FIT', 'FACTORY'], range(20261420, 20261427))