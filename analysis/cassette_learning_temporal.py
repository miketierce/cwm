"""R430-R431. Causal history, readout cost and digital controls on fixed motion."""

import numpy as np
from scipy.signal import fftconvolve, lfilter
import torch

from analysis.cassette_draft import CORPUS, corpus
from analysis.cassette_learning_capacity import NEURON, NOISE
from analysis.cassette_learning_run import ROOT, run, verify
from simulations import cassette_learning as model


CLOCKS = (.05, .1, .2, .5, 1., 2., 5., 10.)
WARM = 256
BINARY = ('xor', 'parity', 'order', 'recurring', 'sequence')


def delays(signal, length):
    return np.lib.stride_tricks.sliding_window_view(np.pad(signal, (length - 1, 0)), length)[:, ::-1]


def targets(signal):
    inputs = delays(signal, 11)
    signs = np.where(inputs > 0, 1., -1.)
    narma = np.zeros(len(signal))
    scaled = (signal + 1) / 4
    for index in range(10, len(narma)):
        old = narma[index - 1]
        narma[index] = (.3 * old + .05 * old * narma[index - 10:index].sum()
                        + 1.5 * scaled[index - 9] * scaled[index] + .1)
    if not np.isfinite(narma).all():
        raise ValueError('unstable NARMA sequence')
    recurrence = np.all(signs[:, :2] == signs[:, 2:4], axis=1)
    return np.column_stack((inputs[:, 1:], inputs[:, 1:] * signal[:, None], narma,
                            -signs[:, 0] * signs[:, 1], np.prod(signs[:, :3], axis=1),
                            np.sign(inputs[:, 0] - inputs[:, 1]), np.where(recurrence, 1., -1.),
                            np.sign(inputs[:, :4].sum(axis=1))))


def transition(positions, clock):
    device = model.plant(positions)
    cycles = clock * model.QUALITY / np.pi
    advance, drive = device.drive(.8 * cycles)
    coast = device.coast(.2 * cycles)
    return coast @ advance, coast @ drive.real[:, 0]


def evolve(signal, advance, injection):
    history = np.zeros((len(signal), len(injection)))
    state = np.zeros(len(injection))
    for index, sample in enumerate(signal):
        state = advance @ state + injection * sample
        history[index] = state
    return history


def matched(signal, advance, injection):
    impulse = np.empty((len(signal), len(injection)))
    impulse[0] = injection
    for index in range(1, len(impulse)):
        impulse[index] = advance @ impulse[index - 1]
    return fftconvolve(signal[:, None], impulse, axes=0)[:len(signal)]


def features(samples, mode):
    if mode == 'hub':
        return samples[:, 3:4]
    if mode == 'square':
        return np.column_stack((samples[:, 3], samples[:, 3] ** 2))
    if mode == 'linear':
        return samples
    if mode == 'local':
        return np.column_stack((samples, samples ** 2))
    if mode == 'quadratic':
        left, right = np.triu_indices(samples.shape[1])
        return np.column_stack((samples, samples[:, left] * samples[:, right]))
    raise ValueError(mode)


def ridge(samples, labels):
    spread = np.maximum(samples.std(axis=0), 1e-10)
    centered = (samples - samples.mean(axis=0)) / spread
    gram = centered.T @ centered + .01 * np.eye(samples.shape[1])
    weights = np.linalg.solve(gram, centered.T @ labels) / spread[:, None]
    return weights, labels.mean(axis=0) - samples.mean(axis=0) @ weights


def reservoir(signal, seed):
    rng = np.random.default_rng(seed)
    matrix = rng.normal(size=(8, 8))
    matrix *= .9 / np.max(abs(np.linalg.eigvals(matrix)))
    drive = rng.normal(size=8)
    bias = rng.normal(0, .2, 8)
    state = np.zeros(8)
    records = []
    for value in signal:
        state = np.tanh(matrix @ state + bias + drive * value)
        records.append(state)
    return np.array(records)


def supervised(train, test, labels, seed, text, data, trace):
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    recurrent = torch.nn.GRU(1, 8, batch_first=True)
    decoder = torch.nn.Linear(8, labels.shape[1])
    params = [*recurrent.parameters(), *decoder.parameters()]
    optimizer = torch.optim.Adam(params, lr=.008)
    center, scale = labels.mean(axis=0), labels.std(axis=0)
    signal = torch.tensor(train, dtype=torch.float32).reshape(1, -1, 1)
    target = (torch.tensor(labels.argmax(axis=1), dtype=torch.long) if text else
              torch.tensor((labels - center) / scale, dtype=torch.float32))
    for epoch in range(10):
        hidden = recurrent(signal[:, :WARM])[1].detach()
        losses = []
        for start in range(0, len(labels), 128):
            output, hidden = recurrent(signal[:, WARM + start:WARM + start + 128], hidden)
            hidden = hidden.detach()
            prediction = decoder(output[0])
            truth = target[start:start + 128]
            loss = (torch.nn.functional.cross_entropy(prediction, truth) if text else
                    torch.nn.functional.mse_loss(prediction, truth))
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            losses.append(loss.item())
        trace.append(dict(text=int(text), epoch=epoch, loss=np.mean(losses)))
    for index, parameter in enumerate(params):
        data[f'gru_{int(text)}_{index}'] = parameter.detach().numpy().copy()
    with torch.no_grad():
        sequence = torch.tensor(test, dtype=torch.float32).reshape(1, -1, 1)
        values = decoder(recurrent(sequence)[0][0, WARM:]).numpy()
    return (values if text else values * scale + center), sum(item.numel() for item in params)


def score(truth, prediction):
    if truth.shape[1] == 65:
        return dict(next_id=np.mean(truth.argmax(axis=1) == prediction.argmax(axis=1)))
    nmse = ((truth - prediction) ** 2).mean(axis=0) / truth.var(axis=0)
    positive = np.maximum(0., 1 - nmse[:20])
    result = dict(linear_mc=positive[:10].sum(), nonlinear_mc=positive[10:].sum(), narma=nmse[20])
    for offset, name in enumerate(BINARY, start=21):
        actual = prediction[:, offset] >= 0
        labels = truth[:, offset] > 0
        result[name] = .5 * (actual[labels].mean() + (~actual[~labels]).mean())
    result.update({f'r2_{index}': 1 - value for index, value in enumerate(nmse[:20])})
    return result


def benchmark(positions, data, trace, text=False):
    if text:
        alphabet, (first, _, last) = corpus()
        if len(alphabet) != 65:
            raise ValueError('R111 alphabet changed')
        before, after = first[:WARM + 8193], last[:WARM + 4097]
        train, test = before[:-1] / 32. - 1, after[:-1] / 32. - 1
        learning, truth = np.eye(65)[before[WARM + 1:]], np.eye(65)[after[WARM + 1:]]
        clocks, seed = (.5,), 20261384
    else:
        train = np.random.default_rng(20261379).uniform(-1., 1., WARM + 4096)
        test = np.random.default_rng(20261380).uniform(-1., 1., WARM + 2048)
        learning, truth = targets(train)[WARM:], targets(test)[WARM:]
        clocks, seed = CLOCKS, 20261381
    prefix = 'text' if text else 'numbers'
    data[prefix + '_train'] = train
    data[prefix + '_test'] = test
    data[prefix + '_truth'] = truth
    rng = np.random.default_rng(seed)
    noises = [rng.normal(0., NOISE, (len(signal), 8)) for signal in (train, test)]
    rows = []

    def record(clock, name, prediction, reads, weights):
        rows.append(dict(clock=clock, plan=name, features=reads, parameters=weights, **score(truth, prediction)))

    def fit_predict(clock, name, first_set, second_set, interventions=None):
        weights, bias = ridge(first_set[WARM:], learning)
        data[f'{prefix}_{clock}_{name}'] = np.vstack((weights, bias))
        record(clock, name, second_set[WARM:] @ weights + bias, len(weights), weights.size + bias.size)
        if interventions:
            for label, samples in interventions.items():
                record(clock, name + '_' + label, samples[WARM:] @ weights + bias, len(weights), weights.size + bias.size)

    for clock in clocks:
        advance, drive = transition(positions, clock)
        data[f'advance_{clock}'] = advance
        data[f'drive_{clock}'] = drive
        old, current = [evolve(signal, advance, drive) for signal in (train, test)]
        electrical = matched(test, advance, drive)
        np.testing.assert_allclose(electrical, current, atol=1e-10, rtol=0.)
        newest = test[:, None] * drive
        previous = current - newest
        donor = old[:len(test)] - train[:len(test), None] * drive
        alternatives = dict(erase=newest, reverse=newest - previous, exchange=newest + donor, filter=electrical)
        for mode in ('hub', 'square', 'linear', 'local', 'quadratic'):
            changes = {key: features(value + noises[1], mode) for key, value in alternatives.items()}
            fit_predict(clock, mode, features(old + noises[0], mode), features(current + noises[1], mode), changes)
        retention = np.exp(-clock)
        pole = [lfilter([1 - retention], [1., -retention], signal)[:, None] for signal in (train, test)]
        fit_predict(clock, 'pole', *(np.column_stack((value, value ** 2)) for value in pole))
    fit_predict(0., 'present', train[:, None], test[:, None])
    fit_predict(0., 'delay10', *(features(delays(signal, 10), 'quadratic') for signal in (train, test)))
    fit_predict(0., 'tanh8', *(reservoir(signal, seed + 1) for signal in (train, test)))
    prediction, count = supervised(train, test, learning, seed + 2, text, data, trace)
    record(0., 'gru8', prediction, 8, count)
    if text:
        counts = np.eye(65)[before[WARM:-1]].T @ learning
        prior = learning.sum(axis=0)
        counts[counts.sum(axis=1) == 0] = prior
        record(0., 'bigram', counts[after[WARM:-1]], 1, len(counts))
        record(0., 'prior', np.broadcast_to(prior, truth.shape), 0, 1)
    else:
        record(0., 'direct_recurrence', targets(test)[WARM:], 20, 0)
    return rows


def study():
    verify(NEURON)
    with np.load(NEURON / 'records.npz') as records:
        positions = records['delay_positions']
    data, trace = dict(positions=positions), []
    numbers = benchmark(positions, data, trace)
    text = benchmark(positions, data, trace, True)
    for row in numbers:
        if row['plan'] in ('hub', 'quadratic', 'delay10', 'tanh8', 'gru8'):
            print(row['clock'], row['plan'], np.round([row[key] for key in ('linear_mc', 'nonlinear_mc', 'narma', *BINARY)], 4))
    print('text', {row['plan']: round(row['next_id'], 4) for row in text if '_' not in row['plan']})
    return dict(numbers=numbers, text=text, training=trace), data, dict(torch=torch.__version__, clocks=CLOCKS,
        warmup=WARM, noise=NOISE, matched_filter_max_error=1e-10, state=8, ridge=.01)


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_temporal.py', 'analysis/cassette_learning_capacity.py',
                         'analysis/cassette_draft.py', 'tests/test_cassette_learning_temporal.py',
                         str(CORPUS.relative_to(ROOT)), *(str((NEURON / key).relative_to(ROOT))
                                                         for key in ('inventory.json', 'records.npz'))],
        ['DELAY', 'RECURRENCE', 'TEXT'], range(20261379, 20261387))