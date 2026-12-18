"""R436. Matched electrical dynamics versus an ordinary signed accumulator."""

import numpy as np
from scipy.linalg import expm

from analysis import cassette_learning_stream as stream
from analysis.cassette_learning_run import RESULTS, ROOT, run, verify
from simulations import cassette_learning as model


PRIOR = RESULTS / 'learning_stream_20261217'
BITS = (4, 6, 8, 10, 12)


def circuit(points, draw, temperature):
    stiffness, damping, transmit, gain = model.parameters(points, draw, temperature)
    generator = np.block([[-damping, -stiffness], [np.eye(4), np.zeros((4, 4))]])
    augmented = np.zeros((14, 14))
    augmented[:8, :8] = generator
    for index, source in enumerate(transmit * np.exp(1j * model.PHASE) / model.QUALITY):
        start = 8 + 2 * index
        augmented[index, start:start + 2] = [source.real, -source.imag]
        augmented[start:start + 2, start:start + 2] = [[0., -1.], [1., 0.]]
    step = expm(augmented * (2 * np.pi * 93))
    increment = step[:8, 8::2] - 1j * step[:8, 9::2]
    gap = expm(generator * (2 * np.pi * 9))
    idle = expm(generator * (2 * np.pi * 285))
    return (step[:8, :8] @ gap @ step[:8, :8], step[:8, :8] @ gap @ increment[:, :2],
            increment[:, 2], idle, gain)


def coefficients(positions, draws):
    banks = []
    for temp in (-.5, 0., .5):
        records = [circuit(triple, draw, temp) for triple in positions for draw in draws]
        banks.append(tuple(np.stack(items) for items in zip(*records)))
    return banks


def electrical(banks, inputs, modes, live):
    thermal, phase, noise = live
    count = len(banks[0][0])
    state = np.zeros((count, 8))
    bit = np.zeros(count, bool)
    values = np.empty((count, len(inputs)))
    for index, triple in enumerate(inputs):
        past, first, second, idle, gain = banks[thermal[index]]
        state = (past @ state[..., None])[..., 0] + (first @ (triple[:2] * phase[index, :2])).real
        signed = np.where(bit, -triple[2], triple[2])
        state += (second * phase[index, 2]).real * signed[:, None]
        values[:, index] = gain * state[:, 7] + noise[index]
        bit = (abs(values[:, index]) < .0312 if modes[index] else values[:, index] >= 0)
        state = (idle @ state[..., None])[..., 0]
    return values.reshape(2, -1, len(inputs))


def accumulator(words, modes, full_scale):
    outputs = np.zeros((2, len(words)), bool)
    last = np.zeros(2, bool)
    for index, (left, right, arriving) in enumerate(words):
        partial = np.array([20 * left - 13 * right, 20 * right - 13 * left])
        total = partial + np.where(last, -20 * arriving, 20 * arriving)
        last = (abs(total) < 13 * full_scale if modes[index] else total >= 0)
        outputs[:, index] = last
    return outputs


def study():
    verify(PRIOR)
    reports = []
    with np.load(PRIOR / 'records.npz') as previous:
        positions = previous['positions']
        banks = coefficients(positions, previous['draws'])
        old = electrical(banks, previous['inputs'], previous['band'],
                         (previous['thermal'], previous['phase'], previous['noise']))
        discrepancy = np.max(abs(old - previous['primary_voltage']))
        np.testing.assert_allclose(old, previous['primary_voltage'], atol=1e-8, rtol=0.)
        np.testing.assert_array_equal(np.packbits(stream.read(old, previous['band']), axis=-1), previous['primary_bits'])
    print('R435 maximum discrepancy', discrepancy)
    inputs = np.random.default_rng(20261402).uniform(-1., 1., (4096, 3))
    band = np.random.default_rng(20261403).integers(2, size=len(inputs)).astype(bool)
    builds = model.population(20261404, 64)
    live = model.operations(20261405, len(inputs))
    reference = stream.truth(inputs, band)
    np.testing.assert_array_equal(accumulator(inputs, band, 1), reference)
    banks = coefficients(positions, builds)
    data = dict(inputs=inputs, band=band, builds=builds, thermal=live[0], phase=live[1], noise=live[2],
                reference=reference, positions=positions)
    for bits in (0, *BITS):
        full = 2 ** (bits - 1) - 1 if bits else 1
        words = np.rint(inputs * full).astype(np.int64) if bits else inputs
        exact = accumulator(words, band, full)
        voltage = electrical(banks, words / full, band, live)
        if not bits:
            motion, _ = stream.evolve(np.repeat(positions, 64, axis=0), np.tile(builds, (2, 1, 1)),
                                      inputs, band, live, None)
            np.testing.assert_allclose(voltage, motion['intact'].reshape(voltage.shape), atol=1e-8, rtol=0.)
            data['fresh_voltage'] = voltage
        actual = stream.read(voltage, band)
        data[f'bits{bits}'] = np.packbits(actual, axis=-1)
        data[f'direct{bits}'] = np.packbits(exact, axis=-1)
        for task in range(2):
            for name, group in [('direct', exact[task:task + 1]), ('matched', actual[task])]:
                for device, result in enumerate(group):
                    reports.append(dict(bits=bits, task=task, path=name, device=device,
                                        continuous=np.mean(result == reference[task]),
                                        supplied=np.mean(result == exact[task]), errors=np.sum(result != reference[task]),
                                        partial_bits=int(np.ceil(np.log2(33 * full + 1))) + 1 if bits else 0,
                                        total_bits=int(np.ceil(np.log2(53 * full + 1))) + 1 if bits else 0))
        good = np.all((actual == reference[:, None]).mean(axis=-1) >= .90, axis=0)
        print('bits', bits, 'direct', (exact == reference).mean(axis=1), 'matched', (actual == reference[:, None]).mean(),
              'relative to supplied', (actual == exact[:, None]).mean(), 'paired stream passes', good.sum())
    return dict(scores=reports), data, dict(maximum_discrepancy=float(discrepancy), replayed=old.size,
        qbits=BITS, sensors=1, persistent_bits=1, method='augmented independent real generator, velocity first')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_stream.py', 'analysis/cassette_learning_control.py',
                         'tests/test_cassette_learning_stream.py',
                         *(str((PRIOR / key).relative_to(ROOT)) for key in ('inventory.json', 'records.npz'))],
        ['STREAM', 'CONTROL'], range(20261402, 20261406))