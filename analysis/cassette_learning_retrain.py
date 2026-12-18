"""R429. Train on the passive distributed model, preserving the R427 failure."""

import numpy as np
from scipy.optimize import minimize

from analysis.cassette_learning_capacity import NEURON, NOISE
from analysis.cassette_learning_neuron import ROWS
from analysis.cassette_learning_run import ROOT, run, verify
from simulations import cassette_learning_pack as pack
from simulations.cassette_learning import PHASE


RATIO = pack.SLIDE.carrier()
ZERO = np.zeros((1, 14))


def transfers(positions, draws, loose=False, order=12):
    frequency, placement, spring, mass = (.002, .01, .1, .05) if loose else (60e-6, .0025, .025, .002)
    output = []
    for draw in draws:
        field = pack.response(pack.SLIDE, 4, order, RATIO, network='hub', positions=positions + placement * draw[:3],
                              offsets=frequency * draw[3:7], masses=1 + mass * draw[7:11],
                              strength=.30 * (1 + spring * draw[11:14]))
        output.append(field[-1, :-1] * np.exp(1j * PHASE))
    return np.array(output)


def study():
    verify(NEURON)
    with np.load(NEURON / 'records.npz') as records:
        original = np.stack([records['line0_positions'], records['line1_positions']])
    train = np.random.default_rng(20261374).uniform(-1., 1., (2048, 3))
    training = np.random.default_rng(20261375).normal(size=(8, 14))
    data = dict(train=train, training=training, original=original)
    history, drawings, scores = [], [], []
    for name, draws in [('nominal', ZERO), ('trained', training)]:
        chosen = []
        for task, start in enumerate(original):
            labels = np.where(train @ ROWS[task] > 0, 1., -1.)

            def objective(positions):
                voltage = transfers(positions, draws).real @ train.T
                loss = np.logaddexp(0., -voltage * labels / .01).mean()
                history.append(dict(method=name, task=task, step=len(history), first=positions[0], second=positions[1],
                                    third=positions[2], loss=loss))
                return loss

            result = minimize(objective, start, method='Powell', bounds=[(.28, .72)] * 3,
                              options=dict(ftol=1e-8, xtol=1e-6))
            if not result.success:
                raise ValueError(result.message)
            chosen.append(result.x)
        data[name] = np.stack(chosen)
    data['rounded'] = np.round(data['trained'] * 750) / 750
    data['shuffle'] = np.roll(data['trained'], 1, axis=1)
    test = np.random.default_rng(20261376).uniform(-1., 1., (4096, 3))
    rng = np.random.default_rng(20261377)
    builds = rng.normal(size=(64, 14))
    random = rng.uniform(.28, .72, (64, 2, 3))
    noise = np.random.default_rng(20261378).normal(0., NOISE, len(test))
    data.update(test=test, builds=builds, random=random, noise=noise)
    targets = test @ ROWS[:2].T > 0.
    for name in ('original', 'nominal', 'trained', 'rounded', 'shuffle', 'fine', 'random', 'broken', 'copy'):
        positions = data.get(name, data['trained'])
        order = 24 if name == 'fine' else 12
        if name not in ('random', 'broken', 'copy'):
            for task, triple in enumerate(positions):
                tap = transfers(triple, ZERO, order=order)[0].real
                drawings.append(dict(plan=name, task=task, first=triple[0], second=triple[1], third=triple[2],
                                     coefficient1=tap[0], coefficient2=tap[1], coefficient3=tap[2],
                                     training=np.mean((train @ tap > 0) == (train @ ROWS[task] > 0)),
                                     ideal=np.mean((test @ tap > 0) == targets[:, task])))
        for family in ('trim', 'loose'):
            loose = family == 'loose'
            passed = np.ones(len(builds), bool)
            for task in range(2):
                if name == 'random':
                    maps = np.vstack([transfers(triple, draw[None], loose) for triple, draw in zip(random[:, task], builds)])
                elif name in ('copy', 'broken'):
                    tap = transfers(positions[task], ZERO)[0] * (name == 'copy')
                    maps = np.tile(tap, (len(builds), 1))
                else:
                    maps = transfers(positions[task], builds, loose, order)
                data[f'{name}_{family}_{task}'] = maps
                outputs = maps.real @ test.T + noise
                own = np.mean((outputs >= 0) == targets[:, task], axis=1)
                other = np.mean((outputs >= 0) == targets[:, 1 - task], axis=1)
                qualified = (own >= .93) & (other <= .65)
                passed &= qualified
                for index, values in enumerate(outputs):
                    margins = values * np.where(targets[:, task], 1., -1.)
                    scores.append(dict(plan=name, family=family, task=task, device=index, accuracy=own[index],
                                       crossed=other[index], margin=margins.min(), worst=margins.argmin(),
                                       passed=int(qualified[index])))
            print(name, family, int(passed.sum()), np.round(np.mean([row['accuracy'] for row in scores[-128:]]), 6))
    print('trained contact mm', data['trained'] * 75)
    return dict(designs=drawings, training=history, decisions=scores), data, dict(
        ratio=RATIO, frequency=RATIO * pack.SLIDE.frequency(2, 1), labels=ROWS[:2].tolist(),
        contacts=3, electrical_fit=0, phase=PHASE, spread='R427', normalization='modal force / Q')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_retrain.py', 'analysis/cassette_learning_capacity.py',
                         'analysis/cassette_learning_neuron.py', 'simulations/cassette_learning_pack.py',
                         'simulations/chladni_plates.py', 'tests/test_cassette_learning_pack.py',
                         *(str((NEURON / key).relative_to(ROOT)) for key in ('records.npz', 'inventory.json'))],
        ['NEURON', 'PACK', 'RETRAIN'], range(20261374, 20261379))