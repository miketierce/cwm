"""R437. Can an integrated learned mapping survive the modal approximation?"""

import numpy as np
from scipy.optimize import minimize

from analysis import cassette_learning_stream as stream
from analysis.cassette_learning_control import PRIOR
from analysis.cassette_learning_run import ROOT, run, verify
from simulations import cassette_learning_motion as motion
from simulations.cassette_learning_pack import SLIDE


def refit(original, training, order=3):
    history, designs = [], []
    for task, initial in enumerate(original):
        expected = training @ np.r_[stream.RULES[task], 1.]
        signs = np.where(expected >= 0, 1, -1)
        bands = np.where(abs(expected) < .65, 1, -1)

        def loss(points):
            taps = motion.frame(points, order).cold
            prediction = training @ taps
            result = .5 * (np.logaddexp(0., -signs * prediction / .004).mean()
                           + np.logaddexp(0., -bands * (stream.LEVEL - abs(prediction)) / .004).mean())
            history.append(dict(task=task, call=len(history), first=points[0], second=points[1], third=points[2],
                                loss=result, gain1=taps[0], gain2=taps[1], gain3=taps[2]))
            return result

        result = minimize(loss, initial, method='Powell', bounds=[(.28, .72)] * 3,
                          options=dict(ftol=1e-7, xtol=1e-5))
        if not result.success:
            raise ValueError(result.message)
        designs.append(result.x)
    return np.stack(designs), history


def evaluate(geometry, order, settings, data, name, scores):
    paired = np.ones(len(data['draws']), bool)
    inputs, modes, noise = data['inputs'], data['modes'], data['noise']
    frequency, placement, stiffness, mass = settings
    for task, points in enumerate(geometry):
        for index, draw in enumerate(data['draws']):
            operator = motion.frame(points + placement * draw[:3], order, offsets=frequency * draw[3:7],
                                    masses=1 + mass * draw[7:11], strength=.30 * (1 + stiffness * draw[11:14]))
            readings = motion.sequence(operator, inputs, modes, noise)
            values, signed, erased, earlier = readings.T
            target = stream.read(inputs[:, :2] @ stream.RULES[task] + signed, modes, .65)
            crossed = stream.read(inputs[:, :2] @ stream.RULES[1 - task] + signed, modes, .65)
            actual = stream.read(values, modes)
            local = np.mean(actual == target)
            full = np.mean(actual == data['truth'][task])
            swapped = np.mean(actual == crossed)
            deleted = np.mean(stream.read(erased, modes) == target)
            passed = full >= .90 and swapped <= .78 and local - deleted >= .15
            paired[index] &= passed
            margin = np.where(modes, .0312 - abs(values), values) * np.where(target, 1, -1)
            scores.append(dict(plan=name, order=order, task=task, device=index, local=local, stream=full,
                               crossed=swapped, erase=deleted, older_rms=np.sqrt(np.mean(earlier ** 2)),
                               errors=np.sum(actual != data['truth'][task]), margin=margin.min(),
                               worst=margin.argmin(), passed=int(passed)))
            key = f'{name}_{order}_{task}_{index}'
            data[key + '_reading'] = readings
            data[key + '_cold'] = operator.cold
    group = scores[-2 * len(paired):]
    print(name, order, 'paired', paired.sum(), 'local stream cross deleted',
          np.round([np.mean([row[key] for row in group]) for key in ('local', 'stream', 'crossed', 'erase')], 5),
          flush=True)


def study():
    verify(PRIOR)
    with np.load(PRIOR / 'records.npz') as saved:
        original = saved['positions']
    training = np.random.default_rng(20261407).uniform(-1., 1., (2048, 3))
    refitted, history = refit(original, training)
    print('loaded trained positions', refitted, flush=True)
    inputs = np.random.default_rng(20261408).uniform(-1., 1., (2048, 3))
    modes = np.random.default_rng(20261409).integers(2, size=len(inputs)).astype(bool)
    draws = np.random.default_rng(20261410).normal(size=(16, 14))
    noise = np.random.default_rng(20261411).normal(0., np.hypot(.002, .001), len(inputs))
    data = dict(inputs=inputs, modes=modes, draws=draws, noise=noise, training=training, original=original,
                refitted=refitted, truth=stream.truth(inputs, modes))
    convergence, scores = [], []
    for name, geometry in [('original', original), ('refit', refitted)]:
        for task, points in enumerate(geometry):
            reference = motion.frame(points, 12).cold
            for order in (3, 6, 9, 12):
                row = motion.frame(points, order).cold if order != 12 else reference
                error = np.linalg.norm(row - reference) / np.linalg.norm(reference)
                convergence.append(dict(plan=name, task=task, order=order, relative=error,
                                        first=row[0], second=row[1], last=row[2]))
            print(name, task, 'errors vs 12', [round(item['relative'], 6) for item in convergence[-4:]], flush=True)
        for order in (3, 6):
            evaluate(geometry, order, (60e-6, .0025, .025, .002), data, name + '_trim', scores)
            evaluate(geometry, order, (.002, .01, .1, .05), data, name + '_loose', scores)
    return dict(training=history, convergence=convergence, scores=scores), data, dict(
        carrier=motion.RATIO * SLIDE.frequency(2, 1), bursts=93, quiet=9, idle=285, detector=.0312,
        thermal=False, phase_error=False, order_train=3, states_per_order_squared=8)


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_motion.py', 'simulations/cassette_learning_motion.py',
                         'analysis/cassette_learning_stream.py', 'analysis/cassette_learning_control.py',
                         'simulations/cassette_learning_pack.py', 'simulations/chladni_plates.py',
                         'tests/test_cassette_learning_motion.py',
                         *(str((PRIOR / key).relative_to(ROOT)) for key in ('inventory.json', 'records.npz'))],
        ['PACK', 'STREAM', 'MOTION'], range(20261407, 20261412))