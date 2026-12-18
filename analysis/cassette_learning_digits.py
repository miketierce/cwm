"""R423-R424. Fixed input reduction and a single signed handwriting decision."""

import numpy as np
from scipy.linalg import expm
import sklearn
from sklearn.datasets import load_digits
from sklearn.linear_model import LogisticRegression

from analysis import cassette_learning_fit as fit
from analysis.cassette_learning_run import RESULTS, run, verify
from simulations import cassette_learning as model


SIZE = 15
ZERO = np.zeros((1, SIZE + 1, 13))
CLASS = RESULTS / 'learning_class_20261217'
CALIBRATION = 32


def handwriting():
    digits = load_digits()
    selected = np.flatnonzero(np.isin(digits.target, [3, 8]))
    images = digits.images[selected]
    labels = np.where(digits.target[selected] == 3, 1., -1.)
    train = np.zeros(len(labels), bool)
    for label in (-1., 1.):
        indices = np.flatnonzero(labels == label)
        train[indices[:int(.6 * len(indices))]] = True
    means = images.reshape(-1, 4, 2, 4, 2).mean(axis=(2, 4)).reshape(-1, 16)
    return dict(indices=selected, images=images, labels=labels, train=train, reduced=means[:, 1:] / 8 - 1)


def linear(inputs, labels, bias=True):
    fitted = LogisticRegression(C=10., fit_intercept=bias, max_iter=1000, tol=1e-9).fit(inputs, labels)
    return fitted.coef_[0], float(fitted.intercept_[0])


def adjusted(draws, scale):
    result = draws.copy()
    result[..., :4] *= scale
    return result


def calibrate(values, labels):
    thresholds = np.unique(values)
    candidates = np.r_[thresholds[0] - 1e-6, (thresholds[1:] + thresholds[:-1]) / 2, thresholds[-1] + 1e-6, 0.]
    votes = values[None, :] >= candidates[:, None]
    errors = np.sum(votes != (labels > 0), axis=1)
    return candidates[np.lexsort((np.abs(candidates), errors))[0]]


def fields(positions, draw, broad):
    """Passive release: 16 phases at the hub and one simultaneous bank of all ports."""
    observations = []
    for temperature in (-.5, 0., .5):
        device = model.plant(positions, draw, temperature=temperature, broad=broad)
        _, state = device.drive(model.LONG)
        step = expm(device.chain.state_matrix * (2 * np.pi / 16))
        readings = []
        current = state
        for _ in range(16):
            readings.append(current[SIZE])
            current = step @ current
        observations.append(np.vstack((readings, state[:SIZE + 1])) * device.receive)
    return np.stack(observations)


def waveform(maps, inputs, live, noise):
    thermal, phase, _ = live
    return np.einsum('ijk,ik->ij', maps[thermal], inputs * phase).real + noise


def score(values, labels):
    signed = values * labels
    correct = (values >= 0.) == (labels > 0.)
    balanced = np.mean([correct[labels == label].mean() for label in (-1., 1.)])
    return dict(accuracy=correct.mean(), balanced=balanced, margin=signed.min(),
                worst=int(signed.argmin()), passed=int(balanced >= .8))


def plans(data):
    train = data['train']
    inputs, labels = data['reduced'][train], data['labels'][train]
    weight, _ = linear(inputs, labels, False)
    data['target'] = .16 * weight / np.max(np.abs(weight))
    learning = model.population(20261359, 36, SIZE)
    data['training_builds'] = learning
    groups = [('inverse', 'A', ZERO), ('nominal', 'A', ZERO), ('average', 'A', learning[:12]),
              ('population', 'A', adjusted(learning[12:], 4)), ('stress', 'A', adjusted(learning[12:], 4))]
    groups += [(key, key, learning[:12]) for key in 'BCDE']
    history, fitted, designs = [], [], {}
    for name, variant, draws in groups:
        vector, summary = fit.binary(name, variant, draws, inputs, labels, history, data,
                                     worst=name == 'stress', target=data['target'] if name == 'inverse' else None)
        positions, options, bias = designs[name] = fit.unpack(vector, SIZE, variant)
        taps = model.plant(positions, ZERO[0], **options).taps()
        data[name + '_ideal'] = taps
        fitted.append(dict(plan=name, variant=variant, devices=len(draws), physical=vector.size - int(variant == 'E'),
                           electronic=int(variant == 'E'), bias=bias, row_error=np.linalg.norm(taps.real - data['target'])
                           / np.linalg.norm(data['target']), **summary))
    return history, fitted, designs


def randomized_classes(data):
    prior = verify(CLASS)
    if prior['counts']['scores'] != 394:
        raise ValueError('unexpected R422 scores')
    with np.load(CLASS / 'records.npz') as records:
        test, teacher = records['test'], records['teacher']
    truth = (test @ teacher.T).argmax(axis=1)
    draws = np.random.default_rng(20261364).uniform(.28, .72, (256, 3, 3))
    maps = np.array([[model.plant(row).taps().real for row in positions] for positions in draws])
    data.update(extra_random=draws, extra_maps=maps)
    return [dict(index=index, accuracy=np.mean((test @ transfer.T).argmax(axis=1) == truth))
            for index, transfer in enumerate(maps)]


def study():
    data = handwriting()
    history, fitted, designs = plans(data)
    train = data['train']
    labels = data['labels']
    features = data['reduced']
    inputs, test = features[train], features[~train]
    calibration = np.flatnonzero(train)[np.linspace(0, train.sum() - 1, CALIBRATION, dtype=int)]
    random = np.random.default_rng(20261362).uniform(.28, .72, (16, SIZE))
    devices = model.population(20261360, 48, SIZE)
    live = model.operations(20261361, len(features), SIZE)
    rng = np.random.default_rng(20261363)
    noise = np.sqrt(.002 ** 2 + .001 ** 2) * rng.normal(size=(len(labels), 32))
    noise[:, 0] = noise[:, -1] = live[2]
    data.update(devices=devices, random=random, calibration=calibration, thermal=live[0], phase=live[1],
                noise=noise)
    scores, masks = [], []

    def record(plan, family, device, values, electronic=0, readings=1, calibration_count=0, setting=0.):
        train_result = score(values[train], labels[train])
        scores.append(dict(plan=plan, family=family, device=device, learned=electronic, readings=readings,
                           calibration=calibration_count, setting=setting, training=train_result['balanced'],
                           **score(values[~train], labels[~train])))

    for name, values in [('raw', data['images'].reshape(-1, 64) / 8 - 1), ('H', features),
                         ('uncentered', (features + 1) / 2)]:
        row, bias = linear(values[train], labels[train])
        data[name + '_linear'] = np.r_[row, bias]
        record(name, 'direct', 0, values @ row + bias, row.size + 1, 0, train.sum(), bias)
    record('wire', 'direct', 0, features[:, 0])
    record('off', 'direct', 0, np.zeros(len(features)))
    record('electronic', 'direct', 0, features @ data['average_ideal'].real, SIZE)
    record('no_center', 'direct', 0, (features + 1) @ data['average_ideal'].real / 2)
    for name, (positions, options, bias) in designs.items():
        record(name, 'ideal', 0, features @ data[name + '_ideal'].real + bias, int(name == 'E'))
    designs['shuffle'] = (np.roll(designs['average'][0], 1), {}, 0.)
    for family, factor in [('trim', 1), ('broad', 30)] + [(f'freq{level}', level) for level in (2, 4, 8, 16, 30)]:
        broad = family == 'broad'
        builds = devices if broad else adjusted(devices, factor)
        for name, (positions, options, bias) in designs.items():
            if family.startswith('freq') and name not in ('nominal', 'average', 'population', 'stress'):
                continue
            taps = model.bank(positions, builds, broad=broad, **options)
            data[family + '_' + name] = taps
            observed = model.observe(taps, features, live) + bias
            for index, values in enumerate(observed):
                record(name, family, index, values, int(name == 'E'))
                if name == 'average':
                    cutoff = calibrate(values[calibration], labels[calibration])
                    record('calibrated', family, index, values - cutoff, 1, 1, len(calibration), cutoff)
        if family.startswith('freq'):
            continue
        for number, positions in enumerate(random):
            taps = model.bank(positions, builds, broad=broad)
            data[f'{family}_random{number}'] = taps
            for index, values in enumerate(model.observe(taps, features, live)):
                record(f'random{number}', family, index, values)
        for index, draw in enumerate(builds):
            maps = fields(random[0], draw, broad)
            data[f'{family}_reader{index}'] = maps
            signals = waveform(maps, features, live, noise)
            np.testing.assert_allclose(maps[:, 0], data[family + '_random0'][index], atol=1e-12)
            votes = (signals[train, :16] >= 0) == (labels[train, None] > 0)
            phase = int(votes.sum(axis=0).argmax())
            polarity = 1 if votes[:, 0].mean() >= .5 else -1
            record('polarity', family, index, polarity * signals[:, 0], 1, 1, train.sum(), polarity)
            record('phase', family, index, signals[:, phase], 1, 1, 16 * train.sum(), phase)
            cutoff = calibrate(signals[train, phase], labels[train])
            record('phase_bias', family, index, signals[:, phase] - cutoff, 2, 1, 16 * train.sum(), cutoff)
            for name, sample in [('F', signals[:, [0, 4]]), ('G', signals[:, 16:])]:
                row, bias = linear(sample[train], labels[train])
                record(name, family, index, sample @ row + bias, len(row) + 1, len(row),
                       len(row) * train.sum(), bias)
                masks.extend(dict(plan=name, family=family, device=index, channel=channel, weight=weight)
                             for channel, weight in enumerate(row))
    summary = []
    for family, name in sorted({(row['family'], row['plan']) for row in scores}):
        group = [row for row in scores if (row['family'], row['plan']) == (family, name)]
        summary.append(dict(plan=name, family=family, n=len(group), passed=sum(row['passed'] for row in group),
                            training=np.mean([row['training'] for row in group]),
                            balanced=np.mean([row['balanced'] for row in group]),
                            minimum=min(row['balanced'] for row in group), margin=min(row['margin'] for row in group)))
        if family in ('direct', 'trim', 'broad') and not name.startswith('random'):
            print(family, name, '%.4f' % summary[-1]['balanced'], summary[-1]['passed'])
    extra = randomized_classes(data)
    print('R422 post hoc nominal random median', np.median([row['accuracy'] for row in extra]))
    return dict(training=history, fits=fitted, scores=scores, summary=summary, masks=masks, extra=extra), data, dict(
        sklearn=sklearn.__version__, test=len(test), train=len(inputs), physical_input_count=SIZE,
        loss_temperature=fit.TEMPERATURE, minimum_score=.8, calibration=CALIBRATION,
        extra='post-hoc R422 random control on known inputs; no change to decisions')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_fit.py', 'analysis/cassette_learning_digits.py',
                         'tests/test_cassette_learning_fit.py', 'data/results/coupled_cassette/learning_class_20261217/inventory.json',
                         'data/results/coupled_cassette/learning_class_20261217/records.npz'],
        ['NEURON', 'DIGITS', 'ROBUST'], range(20261359, 20261365))