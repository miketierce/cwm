"""R425. Separately measure useful maps, reachable motion and program directions."""

import numpy as np

from analysis import cassette_learning_fit as fit
from analysis.cassette_learning_neuron import TASKS
from analysis.cassette_learning_run import RESULTS, ROOT, run, verify
from simulations import cassette_learning as model


SIZES = (2, 3, 4, 8, 16)
NOISE = np.hypot(.002, .001)
NEURON = RESULTS / 'learning_neuron_20261217'
DIGITS = RESULTS / 'learning_digits_20261217'


def spectrum(matrix, name, channel, data):
    singular = np.linalg.svd(matrix, compute_uv=False)
    rank = np.count_nonzero(singular > singular[0] * 1e-9)
    data[name + '_' + channel] = matrix
    data[name + '_' + channel + '_sigma'] = singular
    return dict(name=name, channel=channel, rows=matrix.shape[0], columns=matrix.shape[1], rank=rank,
                usable=np.count_nonzero(singular > 6 * NOISE), leading=singular[0],
                condition=singular[0] / singular[rank - 1] if rank else '', redundant=matrix.shape[1] - rank)


def maps(device):
    size = device.chain.size
    _, increment = device.drive(model.LONG)
    yield 'one', increment.real[size - 1:size] * device.receive
    yield 'all', increment.real[:size] * device.receive
    carrier = []
    for offset in (0., -1., 1.):
        ratio = 1 + offset / model.QUALITY
        steady = device.chain.response([model.HZ * ratio])[0, -1, :-1] / model.QUALITY
        carrier.append((steady * device.transmit * device.receive * np.exp(1j * model.PHASE)).real)
    yield 'bands', np.array(carrier)
    transition = device.coast(23.25)
    current = device.coast(.25) @ device.drive(23)[1].real
    observe = np.eye(2 * size)[size - 1] * device.receive
    reach, reads = [], []
    for _ in range(32):
        reads.append(observe)
        reach.append(current)
        observe = observe @ transition
        current = transition @ current
    outputs = np.array(reads)
    controllable = np.hstack(reach)
    for count in (4, 16, 32):
        yield 'looks' + str(count), outputs[:count] @ increment.real
    yield 'reach', controllable
    yield 'observe', outputs
    yield 'history', outputs @ controllable


def designs(neuron, digits):
    for size in SIZES:
        yield 'n' + str(size), size - 1, np.linspace(.32, .68, size - 1), 'A'
    for task in TASKS:
        yield task, 3, neuron[task + '_positions'], 'A'
    for key in ('average', 'nominal', 'inverse', 'population', 'stress', 'B', 'C', 'D', 'E'):
        yield 'image_' + key, 15, digits[key + '_design'], key if len(key) == 1 else 'A'


def program(name, size, vector, variant, data, spectra):
    empty = np.zeros((1, size + 1, 13))
    positions, options, _ = fit.unpack(vector, size, variant)
    device = model.plant(positions, empty[0], **options)
    for channel, transfer in maps(device):
        spectra.append(spectrum(transfer, name, channel, data))
    delayed = name == 'delay'

    def response(current, draws=empty, broad=False):
        points, settings, _ = fit.unpack(current, size, variant)
        if delayed:
            return np.array([model.plant(points, draw, broad=broad, **settings).taps(True).real for draw in draws])
        return model.steady(points, draws, broad=broad, **settings).real

    baseline = response(vector)[0]
    if delayed:
        basis = np.eye(size)[:2] * 1e-5
        jacobian = np.stack([((response(vector + axis) - response(vector - axis)) / 2e-5)[0]
                             for axis in basis], axis=1)
    else:
        jacobian = fit.differential(vector, empty, variant)[1][0]
    spectra.append(spectrum(jacobian, name, 'jacobian', data))
    left, singular, right = np.linalg.svd(jacobian, full_matrices=False)
    data[name + '_right'] = right
    data[name + '_left'] = left
    bounds = np.array([fit.BOUNDS[key] for key in fit.VARIANTS[variant] for _ in range(size) if key != 'b'])
    draws = model.population([20261365, size], 128, size)
    for family in ('trim', 'broad'):
        deviations = response(vector, draws, family == 'broad') - baseline
        data[name + '_' + family] = deviations
        for index, (direction, projected) in enumerate(zip(right, left.T)):
            step = np.pad(direction, (0, vector.size - direction.size)) * .02
            both = np.stack([vector - step, vector + step])[:, :len(bounds)]
            feasible = (both >= bounds[:, 0]).all() and (both <= bounds[:, 1]).all()
            rms = np.sqrt(NOISE ** 2 + np.mean((deviations @ projected) ** 2))
            smaller = 0.
            if feasible:
                smaller = min(sign * ((response(vector + sign * step)[0] - baseline) @ projected)
                              for sign in (-1, 1))
            yield dict(name=name, family=family, index=index, singular=singular[index], rms=rms,
                       step=.02, in_bounds=int(feasible), smaller=smaller, pass3=int(smaller >= 3 * rms))


def codebook(size, data):
    rng = np.random.default_rng([20261366, size])
    codes = rng.choice([-1., 1.], size=(128, size))
    draws = model.population([20261367, size], len(codes), size)
    noises = rng.normal(size=(128, size)) * NOISE
    data[f'code{size}'] = codes
    data[f'noise{size}'] = noises
    for family in ('trim', 'broad'):
        signals = np.stack([model.plant(.5 - .16 * word, errors, broad=family == 'broad').taps().real
                            for word, errors in zip(codes, draws)]) + noises
        data[f'code{size}_{family}'] = signals
        margin = codes * signals
        passed = np.all(margin > 0, axis=1)
        yield dict(slides=size + 1, family=family, bits_attempted=size, probes=size, distinct=len(np.unique(codes, axis=0)),
                   count=len(codes), correct=passed.sum(), accuracy=passed.mean(), errors=(margin <= 0).sum(),
                   margin=margin.min(), sample_pass=int(passed.mean() >= .95), drawing_bits=size * np.log2(89))


def permutations(digits, data):
    test = ~digits['train']
    inputs, labels = digits['reduced'][test], digits['labels'][test]
    rng = np.random.default_rng(20261368)
    positions = digits['average_design']
    for family, arrays in [('cyclic', [np.roll(positions, offset) for offset in range(1, 15)]),
                           ('random', [rng.permutation(positions) for _ in range(256)])]:
        data['permute_' + family] = np.array(arrays)
        for index, settings in enumerate(arrays):
            transfer = model.plant(settings, np.zeros((16, 13))).taps().real
            values = inputs @ transfer
            correct = (values >= 0.) == (labels > 0.)
            yield dict(family=family, index=index, overlap=np.corrcoef(positions, settings)[0, 1],
                       balanced=np.mean([correct[labels == sign].mean() for sign in (-1, 1)]))


def study():
    data, spectra, directions, words = {}, [], [], []
    verify(NEURON)
    verify(DIGITS)
    with np.load(NEURON / 'records.npz') as neuron, np.load(DIGITS / 'records.npz') as digits:
        for name, size, vector, variant in designs(neuron, digits):
            directions.extend(program(name, size, vector, variant, data, spectra))
        shuffled = list(permutations(digits, data))
    for size in SIZES:
        words.extend(codebook(size - 1, data))
    for name in ['n' + str(size) for size in SIZES] + ['line0', 'delay', 'image_average', 'image_D']:
        print(name, [item['usable'] for item in spectra if item['name'] == name],
              [sum(item['pass3'] for item in directions if item['name'] == name and item['family'] == family)
               for family in ('trim', 'broad')])
    print('whole codes', [row['correct'] for row in words])
    for family in ('cyclic', 'random'):
        print(family, np.percentile([row['balanced'] for row in shuffled if row['family'] == family], [0, 50, 95, 100]))
    return dict(spectra=spectra, directions=directions, codes=words, shuffles=shuffled), data, dict(
        floor=6 * NOISE, normalized_state=True, step=.02, centers=89, code_trials=128)


if __name__ == '__main__':
    sources = ['analysis/cassette_learning_capacity.py', 'analysis/cassette_learning_fit.py',
               'analysis/cassette_learning_neuron.py', 'tests/test_cassette_learning_fit.py']
    for folder in (NEURON, DIGITS):
        sources.extend(str((folder / key).relative_to(ROOT)) for key in ('inventory.json', 'records.npz'))
    run(__doc__, study, sources, ['CAPACITY', 'NEURON', 'DIGITS'], range(20261365, 20261369))