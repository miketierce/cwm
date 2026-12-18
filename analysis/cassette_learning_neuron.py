"""R417-R420: train passive contacts, exchange geometries and intervene on history."""

from itertools import product

import numpy as np
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression
import sklearn

from analysis.cassette_learning_run import run
from simulations import cassette_learning as model


SCALE = .16
ROWS = np.array([[1., -.65, .30], [.5, 1., .5], [0., -1., .4]])
CUTOFF = dict(xor=SCALE, slab=.088, delay=.052)
TASKS = ('sum0', 'sum1', 'sum2', 'line0', 'line1', 'xor', 'slab', 'delay')
LIMIT = dict(sum0=.10, sum1=.10, sum2=.10, line0=.93, line1=.93, xor=.99, slab=.90, delay=.99)


def example(task, inputs):
    if task in ('xor', 'delay'):
        signs = np.where(inputs >= 0., 1., -1.)
        return np.column_stack((signs[:, :2], inputs[:, 2])), -signs[:, 0] * signs[:, 1]
    if task == 'slab':
        return inputs, np.where(np.abs(inputs @ ROWS[0]) < .55, 1., -1.)
    response = inputs @ ROWS[int(task[-1])]
    return inputs, SCALE * response if task.startswith('sum') else np.where(response >= 0., 1., -1.)


def margin(task, values, labels):
    score = CUTOFF[task] - np.abs(values) if task in CUTOFF else values
    return labels * score


def metrics(task, values, labels):
    if task.startswith('sum'):
        residual = values - labels
        errors = np.abs(residual)
        relative = np.sqrt(np.mean(residual ** 2) / np.mean(labels ** 2))
        return dict(score=relative, accuracy='', balanced='', margin='', peak=errors.max(),
                    worst=int(errors.argmax()), passed=int(relative <= LIMIT[task]))
    signed = margin(task, values, labels)
    decisions = np.abs(values) < CUTOFF[task] if task in CUTOFF else values >= 0
    correct = decisions == (labels > 0)
    balanced = .5 * (correct[labels > 0].mean() + correct[labels < 0].mean())
    score = correct.mean() if task.startswith('line') else balanced
    return dict(score=score, accuracy=correct.mean(), balanced=balanced, margin=signed.min(), peak='',
                worst=int(signed.argmin()), passed=int(score >= LIMIT[task]))


def optimize(task, train, training, trace):
    inputs, labels = example(task, train)
    if task == 'delay':
        best = -np.inf
        chosen = None
        pairs = np.array(list(product((-1., 1.), repeat=2)))
        for left, right in product(np.arange(28, 51) / 100, repeat=2):
            positions = np.array([left, right, .5])
            row = model.plant(positions).taps(True).real[:2]
            clearance = margin(task, pairs @ row, -pairs.prod(axis=1)).min()
            if np.all(row > 0.) and clearance > best:
                best, chosen = clearance, positions
            trace.append(dict(task=task, call=len(trace), loss=-clearance, first=left, second=right, third=.5))
        if chosen is None:
            raise ValueError('no positive delayed taps')
        return chosen
    if task in CUTOFF:
        direction = np.linalg.eigh(inputs.T @ (labels[:, None] * inputs))[1][:, 0]
        direction *= np.sign(direction[0])
    else:
        direction = inputs.T @ labels
    start = .5 - .12 * direction / np.max(np.abs(direction))

    def objective(positions):
        if task.startswith('sum'):
            residual = model.steady(positions).real - SCALE * ROWS[int(task[-1])]
            loss = residual @ residual
        else:
            output = model.steady(positions, training).real @ inputs.T
            loss = np.logaddexp(0., -margin(task, output, labels) / .01).mean()
        trace.append(dict(task=task, call=len(trace), loss=loss, first=positions[0], second=positions[1],
                          third=positions[2]))
        return loss

    result = minimize(objective, start, method='Powell', bounds=[(.28, .72)] * 3,
                      options=dict(xtol=1e-7, ftol=1e-9, maxiter=100))
    if not result.success:
        raise ValueError(result.message)
    return result.x


def controls(task, inputs, train, positions, random):
    delay = task == 'delay'
    yield 'broken', np.zeros(len(inputs))
    yield 'wire', SCALE * inputs[:, 1 if delay else 0]
    yield 'sum', SCALE * inputs[:, :2].sum(axis=1) if not delay else SCALE * inputs[:, 1]
    yield 'uniform', inputs @ model.plant(np.full(3, .4)).taps(delay).real
    yield 'shuffle', inputs @ model.plant(np.roll(positions, 1)).taps(delay).real
    for index, design in enumerate(random):
        yield f'random{index}', inputs @ model.plant(design).taps(delay).real
    if task in ('xor', 'delay'):
        yield 'direct', CUTOFF[task] * inputs[:, :2].sum(axis=1)
    else:
        yield 'direct', SCALE * (inputs @ ROWS[0 if task == 'slab' else int(task[-1])])
    if not task.startswith('sum'):
        features, labels = example(task, train)
        classifier = LogisticRegression(C=1000., max_iter=500).fit(features, labels)
        votes = classifier.decision_function(inputs)
        yield 'digital_threshold', np.where(votes > 0, 0., 1.) if task in CUTOFF else votes
    if task in CUTOFF:
        samples = inputs @ model.plant(positions).taps(delay).real
        yield 'square', np.sqrt(samples ** 2)
        yield 'signed', np.where(samples >= 0., 0., 1.)


def interventions(taps, inputs, live):
    first = inputs[:, 0]
    newer = inputs[:, 1]
    donor = np.roll(first, 1)
    other = np.where(inputs[:, 2] > 0., 1., -1.)
    for name, old in [('intact', first), ('erase', 0. * first), ('reverse', -first),
                      ('replace', other), ('exchange', donor), ('opposite', -first)]:
        history = np.column_stack((old, newer, np.zeros(len(newer))))
        values = model.observe(taps, history, live)
        yield name, values, -first * newer
        if name in ('exchange', 'replace', 'opposite'):
            yield name + '_donor', values, -old * newer


def stresses(positions, delayed):
    original = model.plant(positions)
    for sign in (-1., 1.):
        yield 'phase_deg', sign * 10, original.taps(delayed) * np.exp(1j * np.deg2rad(sign * 10))
        yield 'thermal_C', sign * 5, model.plant(positions, temperature=sign * 5).taps(delayed)
        yield 'loading_fraction', sign * .2, model.plant(positions, loading=1 + sign * .2).taps(delayed)
        for index in range(3):
            moved = positions + sign * .005 * np.eye(3)[index]
            yield f'position{index}', sign * .005, model.plant(moved).taps(delayed)
    for delay in (.25, 1., 3.):
        yield 'late_us', delay, original.taps(delayed, late=delay * 1e-6 * model.HZ)


def study():
    train = np.random.default_rng(20261343).uniform(-1., 1., (2048, 3))
    training = model.population(20261344, 12)
    trace = []
    designs = {task: optimize(task, train, training, trace) for task in TASKS}
    test = np.random.default_rng(20261345).uniform(-1., 1., (4096, 3))
    devices = model.population(20261346, 64)
    live = model.operations(20261347, len(test))
    random = np.random.default_rng(20261348).uniform(.28, .72, (32, 3))
    gaussian = np.clip(np.random.default_rng(20261349).normal(0., .45, test.shape), -1., 1.)
    repeat = model.operations(20261350, len(test))
    data = dict(train=train, training=training, test=test, devices=devices, random=random, gaussian=gaussian,
                thermal=live[0], phase=live[1], noise=live[2], repeat_thermal=repeat[0], repeat_phase=repeat[1],
                repeat_noise=repeat[2])
    scores, sensitivity, plans = [], [], []
    for task, positions in designs.items():
        delayed = task == 'delay'
        taps = model.plant(positions).taps(delayed)
        inputs, labels = example(task, test)
        data[task + '_positions'] = positions
        data[task + '_taps'] = taps
        plans.append(dict(task=task, first=positions[0], second=positions[1], third=positions[2],
                          gain1=taps.real[0], gain2=taps.real[1], gain3=taps.real[2],
                          full_span=2 * np.abs(taps.real).sum(), physical=2 if delayed else 3,
                          electronic_learned=0, cycles=2 * model.BURST + model.GAP if delayed else model.LONG,
                          cutoff=CUTOFF.get(task, 0.), evaluations=sum(row['task'] == task for row in trace)))

        def record(arm, samples, truth, repeats=None):
            for index, values in enumerate(np.atleast_2d(samples)):
                repeat_rms = '' if repeats is None else np.sqrt(np.mean((repeats[index] - values) ** 2))
                scores.append(dict(task=task, arm=arm, build=index, repeat_rms=repeat_rms,
                                   **metrics(task, values, truth)))

        for name, triples in [('train', train), ('nominal', test), ('gaussian', gaussian)]:
            features, truth = example(task, triples)
            record(name, features @ taps.real, truth)
        for name, samples in controls(task, inputs, train, positions, random):
            record(name, samples, labels)
        if task.startswith('line'):
            other = designs['line1' if task == 'line0' else 'line0']
            record('cross_nominal', inputs @ model.plant(other).taps().real, labels)
            record('cross', model.observe(model.bank(other, devices), inputs, live), labels)
        for name, amount, transfer in stresses(positions, delayed):
            sensitivity.append(dict(task=task, axis=name, amount=amount,
                                    change=np.linalg.norm(transfer.real - taps.real),
                                    **metrics(task, inputs @ transfer.real, labels)))
        for family in ('trim', 'broad'):
            trial = model.bank(positions, devices, delayed, broad=family == 'broad')
            data[task + '_' + family] = trial
            voltage = model.observe(trial, inputs, live)
            record(family, voltage, labels, model.observe(trial, inputs, repeat))
            if family == 'trim' and delayed:
                for name, sample, truth in interventions(trial, inputs, live):
                    record(name, sample, truth)
            if family == 'trim' and task.startswith('line'):
                features, truth = example(task, gaussian)
                record('shift', model.observe(trial, features, live), truth)
        group = [row for row in scores if row['task'] == task]
        for arm in ['train', 'nominal', 'trim', 'broad', 'cross', 'erase', 'reverse', 'exchange', 'exchange_donor']:
            rows = [row for row in group if row['arm'] == arm]
            if rows:
                print(task, arm, sum(row['passed'] for row in rows), len(rows),
                      'mean %.6f' % np.mean([row['score'] for row in rows]))
    return dict(designs=plans, training=trace, scores=scores, stress=sensitivity), data, dict(
        limits=LIMIT, targets=ROWS.tolist(), scale=SCALE, sklearn=sklearn.__version__,
        phase_rad=model.PHASE, stiffness=.30, loss=.012, delay_gap=model.GAP)


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_neuron.py'], ['NEURON', 'NONLINEAR', 'DELAY'],
        range(20261343, 20261351))