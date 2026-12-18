"""R433-R434. Which operations share one motion, and which require electronics?"""

from itertools import combinations

import numpy as np

from analysis.cassette_learning_capacity import NEURON, NOISE
from analysis.cassette_learning_neuron import ROWS
from analysis.cassette_learning_run import ROOT, run, verify
from simulations import cassette_learning as model


OPEN = dict(detune=np.r_[0., 0., 0., .083], loading=np.r_[1., 1., 1., 1 / 1.062])
DELAYS = np.r_[np.arange(16) / 16, [base + quarter / 4 for base in (23, 46, 93) for quarter in range(4)]]
TASKS = dict(line0=ROWS[0], line1=ROWS[1], slab=ROWS[0], sum=np.ones(3))


def observations(positions, draw):
    device = model.plant(positions, draw)
    opened = model.plant(positions, draw, **OPEN)
    _, initial = device.drive(model.LONG)
    rows = list(initial.real[:4] * device.receive)
    for time in DELAYS[1:]:
        rows.append((device.coast(time) @ initial.real)[3] * device.receive)
    for time in (23., 46., 93.):
        rows.append((opened.coast(time) @ initial.real)[3] * device.receive)
    for shift in (-1., 1.):
        ratio = 1 + shift / model.QUALITY
        rows.append(device.drive(model.LONG / ratio, ratio)[1][3].real * device.receive)
    return np.array(rows)


def readers():
    phases = list(range(3, 19))
    release = list(range(3, 3 + len(DELAYS)))
    now = list(range(4))
    yield 'hub', [[3]]
    yield 'port', [[index] for index in now]
    yield 'phase', [[index] for index in phases]
    yield 'time', [[index] for index in release]
    yield 'differential', list(combinations(now, 2))
    yield 'selected', [[index] for index in now[:3] + release]
    yield 'two', list(combinations(now, 2))
    yield 'all', [now]
    yield 'termination', [[3], [31], [32], [33]]
    yield 'frequency', [[3], [34], [35]]


def decision(task, values):
    return np.abs(values) < .55 if task == 'slab' else values >= 0


def balanced(task, answers, values):
    correct = decision(task, values) == answers
    return .5 * (correct[..., answers].mean(axis=-1) + correct[..., ~answers].mean(axis=-1))


def choose(task, target, signals, family, choices):
    best = -1.
    result = None
    for selection in choices:
        sample = signals[:, selection]
        if family == 'differential':
            difference = sample[:, 0] - sample[:, 1]
            gain = np.linalg.lstsq(difference[:, None], target, rcond=None)[0][0]
            weights = np.array([gain, -gain])
        else:
            weights = np.linalg.lstsq(sample, target, rcond=None)[0]
        if task != 'slab' and family not in ('two', 'all'):
            weights = np.sign(weights)
        value = balanced(task, decision(task, target), sample @ weights)
        if value > best:
            best = value
            result = (list(selection), weights, value)
    return result


def shared(records, data):
    positions = records['line0_positions']
    train = np.random.default_rng(20261388).uniform(-1, 1, (2048, 3))
    test = np.random.default_rng(20261389).uniform(-1, 1, (4096, 3))
    draws = model.population(20261390, 32)
    rng = np.random.default_rng(20261391)
    maps = np.array([observations(positions, draw) for draw in draws])
    ideal = observations(positions, model.EMPTY)
    learning = train @ ideal.T
    noise = rng.normal(0., NOISE, (len(test), len(ideal)))
    voltage = test @ maps.transpose(0, 2, 1) + noise
    times = np.r_[np.zeros(3), DELAYS, 23, 46, 93, 0, 0]
    data.update(shared_train=train, shared_test=test, shared_builds=draws, shared_maps=maps, shared_ideal=ideal,
                shared_noise=noise, phase_cycles=times)
    scores, plans = [], []
    for task, row in TASKS.items():
        target = train @ row
        labels = decision(task, test @ row)
        dedicated = records[task + '_positions'] if task != 'sum' else np.full(3, .4)
        taps = np.stack([model.plant(dedicated, draw).taps().real for draw in draws])
        scale = .16 if task == 'slab' else 1.
        separately = (taps @ test.T + noise[:, 3]) / scale
        reference = balanced(task, labels, separately)
        data[task + '_dedicated'] = taps
        for family, options in readers():
            selection, weights, training = choose(task, target, learning, family, options)
            name = task + '_' + family
            data[name + '_indices'] = np.array(selection)
            data[name + '_weights'] = weights
            estimates = voltage[:, :, selection] @ weights
            accuracy = balanced(task, labels, estimates)
            equivalent = (test @ ideal[selection].T) @ weights
            plans.append(dict(task=task, reader=family, selected=' '.join(map(str, selection)),
                              positions=3, channels=len(selection), choices=len(options),
                              learned_scalars=len(weights) if family in ('two', 'all') else int(task == 'slab'),
                              polarity=int(weights[0] < 0), max_gain=np.max(abs(weights)),
                              wait_cycles=times[selection].max(), paired_preparation=int(max(selection) <= 30),
                              training=training, direct=balanced(task, labels, equivalent),
                              mean=accuracy.mean(), dedicated=reference.mean(), passes=(accuracy >= .90).sum()))
            for index, value in enumerate(accuracy):
                scores.append(dict(task=task, reader=family, device=index, balanced=value, dedicated=reference[index],
                                   loss=reference[index] - value, passed=int(value >= .90)))
    for family, _ in readers():
        passing = np.array([row['passed'] for row in scores if row['reader'] == family]).reshape(4, 32)
        print(family, passing.sum(axis=1), 'two or more', np.sum(passing.sum(axis=0) >= 2))
    return plans, scores


def activation(value, name):
    if name == 'linear':
        return value
    if name == 'sign':
        return np.where(value >= 0, 1., -1.)
    if name == 'slab':
        return np.where(abs(value) < .55, 1., -1.)
    if name == 'relu':
        return np.clip(value, 0., 1.)
    if name == 'magnitude':
        return np.minimum(abs(value), 1.)
    if name == 'square':
        return np.minimum(value ** 2, 1.)
    if name == 'tanh':
        return np.tanh(value)
    raise ValueError(name)


def cascade(records, data):
    inputs = np.random.default_rng(20261392).uniform(-1, 1, (4096, 5))
    first, later = inputs[:, :3], inputs[:, 3:]
    reference = first @ ROWS[0]
    draws = model.population(20261393, 64).reshape(2, 32, 4, 13)
    first_live = model.operations(20261394, len(inputs))
    second_live = model.operations([20261394, 1], len(inputs))
    output = model.bank(records['line1_positions'], draws[1])
    alternate = model.bank(records['line1_positions'], draws[1], **OPEN)
    data.update(cascade_inputs=inputs, cascade_builds=draws, second=output, alternate=alternate)
    for name, live in [('first', first_live), ('second', second_live)]:
        for field, values in zip(('thermal', 'phase', 'noise'), live):
            data[name + '_' + field] = values
    absent = np.column_stack((np.zeros(len(later)), later))
    blocked = model.observe(output, absent, second_live)
    switched = model.observe(alternate, absent, second_live)
    thermal, phase, _ = second_live
    early = model.bank(records['line0_positions'], draws[0])
    slab = model.bank(records['slab_positions'], draws[0])
    data.update(first=early, first_slab=slab)
    scores = []
    for name in ('linear', 'sign', 'slab', 'relu', 'magnitude', 'square', 'tanh'):
        actual = (model.observe(slab, first, first_live) / .16 if name == 'slab' else
                  model.observe(early, first, first_live) / .192)
        decision_bit = activation(actual, name)
        ideal = activation(reference, name)
        labels = .5 * ideal + later @ ROWS[1, 1:] >= 0.
        injected = (output[:, thermal, 0] * phase[:, 0]).real * decision_bit
        electronic = .5 * decision_bit + later @ ROWS[1, 1:]
        for arm, values in [('cascade', blocked + injected), ('blocked', blocked), ('second_wire', electronic),
                            ('direct', np.broadcast_to(.5 * ideal + later @ ROWS[1, 1:], blocked.shape)),
                            ('boundary', np.where(decision_bit >= 0, switched, blocked))]:
            if arm == 'boundary' and name != 'sign':
                continue
            accuracy = np.mean((values >= 0) == labels, axis=1)
            if name in ('sign', 'slab'):
                print(name, arm, accuracy.mean(), np.sum(accuracy >= .9))
            for index, value in enumerate(accuracy):
                margin = values[index] * np.where(labels, 1., -1.)
                scores.append(dict(activation=name, arm=arm, device=index, accuracy=value,
                                   margin=margin.min(), worst=margin.argmin(), passed=int(value >= .90)))
    return scores


def study():
    data = {}
    verify(NEURON)
    with np.load(NEURON / 'records.npz') as records:
        readers_table, scores = shared(records, data)
        stages = cascade(records, data)
    return dict(plans=readers_table, scores=scores, stages=stages), data, dict(
        shared='one 936 cycle preparation except designated carrier or termination changes',
        classification='fixed nominal training readout', switches='assumed proxy only',
        cascade='separate from-rest regions, 1872 active cycles plus settle and reset')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_shared.py', 'analysis/cassette_learning_capacity.py',
                         'analysis/cassette_learning_neuron.py',
                         *(str((NEURON / key).relative_to(ROOT)) for key in ('inventory.json', 'records.npz'))],
        ['NEURON', 'SHARED', 'CASCADE'], range(20261388, 20261395))