"""R435. Continuous motion, two incompatible drawings, one late bit and real feedback."""

import numpy as np
from scipy.optimize import minimize

from analysis.cassette_learning_run import run
from simulations import cassette_learning as model


RULES = np.array([[1., -.65], [-.65, 1.]])
LEVEL = .0312
IDLE = 285


def read(values, band, level=LEVEL):
    return np.where(band, np.abs(values) < level, values >= 0.)


def truth(inputs, band):
    answer = np.zeros((2, len(inputs)), bool)
    previous = np.zeros(2, bool)
    for index, row in enumerate(inputs):
        value = RULES @ row[:2] + np.where(previous, -row[2], row[2])
        previous = read(value, band[index], .65)
        answer[:, index] = previous
    return answer


def steps(device, idle=IDLE):
    advance, drive = device.drive(model.BURST)
    gap = device.coast(model.GAP)
    return gap @ advance, gap @ drive[:, :2], advance, drive[:, 2], device.coast(idle), device.receive


def cold(positions):
    _, first, advance, second, _, gain = steps(model.plant(positions))
    return gain * np.column_stack((advance @ first, second))[3].real


def train(inputs):
    designs, trace = [], []
    for task, rule in enumerate(RULES):
        target = inputs @ np.r_[rule, 1.]
        signs = np.where(target >= 0, 1., -1.)
        slab = np.where(abs(target) < .65, 1., -1.)

        def objective(positions):
            values = inputs @ cold(positions)
            loss = (np.logaddexp(0., -signs * values / .004).mean() +
                    np.logaddexp(0., -slab * (LEVEL - abs(values)) / .004).mean()) / 2
            trace.append(dict(task=task, call=len(trace), loss=loss, first=positions[0], second=positions[1],
                              third=positions[2]))
            return loss

        result = minimize(objective, .5 - .12 * np.r_[rule, 1.], method='Powell', bounds=[(.28, .72)] * 3,
                          options=dict(xtol=1e-7, ftol=1e-9))
        if not result.success:
            raise ValueError(result.message)
        designs.append(result.x)
    return np.stack(designs), trace


def evolve(positions, builds, inputs, band, live, donor, broad=False, idle=IDLE, feedback=True, surgery=False):
    """State at entry is post-idle. No earlier operand is an argument of the second launch."""
    count = len(builds)
    if positions.shape != (count, 3):
        raise ValueError('one geometry per device')
    banks = []
    for temperature in (-.5, 0., .5):
        draws = [steps(model.plant(points, draw, temperature=temperature, broad=broad), idle)
                 for points, draw in zip(positions, builds)]
        banks.append(tuple(np.stack(values) for values in zip(*draws)))
    thermal, phase, noise = live
    state = np.zeros((count, 8))
    previous = np.zeros(count, bool)
    names = ['intact', 'erase', 'reverse', 'exchange', 'replace'] if surgery else ['intact']
    traces = {key: np.zeros((count, len(inputs))) for key in names}
    old = np.zeros_like(state)
    example = np.empty((len(inputs), 3, 8))
    for index, (first, second, last) in enumerate(inputs):
        carry, write, advance, update, wait, gain = banks[thermal[index]]
        sources = phase[index, :2] * [first, second]
        prepared = (carry @ state[..., None])[..., 0] + (write @ sources).real
        signed = np.where(previous, -last, last)
        new = (update * phase[index, 2]).real * signed[:, None]
        final = (advance @ prepared[..., None])[..., 0] + new
        values = final[:, 3] * gain + noise[index]
        traces['intact'][:, index] = values
        if surgery:
            replacement = prepared + (write @ (phase[index, :2] * (donor[index] - inputs[index, :2]))).real
            for name, change in [('erase', 0. * prepared), ('reverse', -prepared),
                                 ('exchange', old), ('replace', replacement)]:
                signal = np.einsum('nd,nd->n', advance[:, 3], change) + new[:, 3]
                traces[name][:, index] = gain * signal + noise[index]
            old = prepared
        example[index] = state[0], prepared[0], final[0]
        if feedback:
            previous = read(values, band[index])
        state = (wait @ final[..., None])[..., 0]
    return traces, example


def evaluate(name, traces, inputs, band, donor, reference, data, scores, feedback=True):
    ndev = len(traces['intact']) // 2
    voltage = traces['intact'].reshape(2, ndev, -1)
    outputs = read(voltage, band)
    prior = np.zeros_like(outputs)
    if feedback:
        prior[..., 1:] = outputs[..., :-1]
    signed = np.where(prior, -inputs[:, 2], inputs[:, 2])
    first = RULES @ inputs[:, :2].T
    local = read(first[:, None, :] + signed, band, .65)
    crossed = read(first[::-1, None, :] + signed, band, .65)
    data[name + '_errors'] = np.packbits(outputs != reference[:, None], axis=-1)
    data[name + '_bits'] = np.packbits(outputs, axis=-1)
    if name in ('primary', 'broad'):
        data[name + '_voltage'] = voltage
    for arm, raw in traces.items():
        values = raw.reshape(voltage.shape)
        actual = read(values, band)
        transplants = {'reverse': -first, 'replace': RULES @ donor.T, 'exchange': np.roll(first, 1, axis=1)}
        new_truth = read(transplants.get(arm, first)[:, None, :] + signed, band, .65)
        start = 1 if arm == 'exchange' else 0
        sample = np.arange(len(band)) >= start
        margin = np.where(band, LEVEL - np.abs(values), values) * np.where(local, 1, -1)
        for task, device in np.ndindex(actual.shape[:2]):
            result = actual[task, device]
            errors = result != reference[task]
            wrong = np.flatnonzero(errors & sample)
            correct = result == local[task, device]
            scores.append(dict(plan=name, arm=arm, task=task, device=device,
                               local=correct[sample].mean(), stream=1 - errors[sample].mean(),
                               crossed=np.mean(result[sample] == crossed[task, device, sample]),
                               donor=np.mean(result[sample] == new_truth[task, device, sample]),
                               sign=correct[sample & ~band].mean(), band=correct[sample & band].mean(),
                               margin=margin[task, device, sample].min(), first_error=wrong[0] if len(wrong) else -1,
                               total_errors=len(wrong)))
        if name == 'primary':
            data['intervention_' + arm] = np.packbits(actual, axis=-1)


def gates(scores):
    lookup = {(row['plan'], row['arm'], row['task'], row['device']): row for row in scores}
    for device in range(64):
        checks = []
        for task in (0, 1):
            base = lookup['primary', 'intact', task, device]
            erase = lookup['primary', 'erase', task, device]
            disabled = lookup['no_feedback', 'intact', task, device]
            checks.append([base['local'] >= .90, base['stream'] >= .90, base['sign'] >= .90,
                           base['band'] >= .90, base['crossed'] <= .78, base['local'] - erase['local'] >= .15,
                           base['stream'] - disabled['stream'] >= .10])
        result = np.all(checks, axis=0)
        yield dict(device=device, passed=int(result.all()), **dict(zip(
            ('local', 'stream', 'sign', 'band', 'cross', 'history', 'feedback'), result.astype(int))))


def study():
    training = np.random.default_rng(20261395).uniform(-1, 1, (2048, 3))
    positions, trace = train(training)
    taps = np.stack([cold(points) for points in positions])
    print('trained', positions, 'signed rows', taps)
    inputs = np.random.default_rng(20261396).uniform(-1, 1, (4096, 3))
    band = np.random.default_rng(20261397).integers(2, size=len(inputs)).astype(bool)
    draws = model.population(20261398, 64)
    live = model.operations(20261399, len(inputs))
    donor = np.random.default_rng(20261400).uniform(-1., 1., (len(inputs), 2))
    random = np.random.default_rng(20261401).uniform(.28, .72, (128, 3))
    reference = truth(inputs, band)
    paired = np.tile(draws, (2, 1, 1))
    settings = np.repeat(positions, len(draws), axis=0)
    data = dict(training=training, positions=positions, taps=taps, inputs=inputs, band=band, draws=draws,
                thermal=live[0], phase=live[1], noise=live[2], donor=donor, random=random, truth=reference)
    scores = []
    for name in ('primary', 'broad', 'no_feedback', 'no_idle', 'uniform', 'random', 'broken'):
        if name == 'broken':
            traces = dict(intact=np.tile(live[2], (len(settings), 1)))
        else:
            points = {'uniform': np.full_like(settings, .4), 'random': random}.get(name, settings)
            traces, example = evolve(points, paired, inputs, band, live, donor, broad=name == 'broad',
                                     idle=0 if name == 'no_idle' else IDLE, feedback=name != 'no_feedback',
                                     surgery=name == 'primary')
            data[name + '_example'] = example
        evaluate(name, traces, inputs, band, donor, reference, data, scores, name != 'no_feedback')
        for arm in traces:
            rows = [row for row in scores if row['plan'] == name and row['arm'] == arm]
            print(name, arm, 'local stream crossed sign band donor', np.round([
                np.mean([row[key] for row in rows]) for key in ('local', 'stream', 'crossed', 'sign', 'band', 'donor')], 5))
    rules = list(gates(scores))
    print('paired checks', {key: sum(row[key] for row in rules) for key in list(rules[0])[1:]})
    return dict(training=trace, scores=scores, gates=rules), data, dict(
        cutoff=LEVEL, idle=IDLE, cycles=2 * model.BURST + model.GAP + IDLE, rules=RULES.tolist(),
        initial_state='zero once', persistent_controller_bits=1, reference='independent recursive truth',
        exchange='exclude first frame, counterfactual state, intact incoming latch')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_stream.py', 'tests/test_cassette_learning_stream.py'],
        ['NEURON', 'STREAM'], range(20261395, 20261402))