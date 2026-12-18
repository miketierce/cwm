"""R432. Cost of preserving a flat coherent quadratic transform through a hub."""

import numpy as np
import torch

from analysis.cassette_factor_wave import CYCLES, SAMPLES, WINDOW, detector
from analysis.cassette_learning_capacity import NEURON
from analysis.cassette_learning_run import ROOT, run, verify
from analysis.cassette_logit import FROZEN, frozen_model
from simulations.cassette_learning import HZ, QUALITY, plant


FREQUENCIES = CYCLES / WINDOW
PHASES = np.exp(2j * np.pi * CYCLES[:, None] * np.arange(SAMPLES) / SAMPLES) * np.sqrt(2 / len(CYCLES))


def channels(positions):
    device = plant(positions)
    angular = 2j * np.pi * FREQUENCIES
    electronics = 1 / ((1 + angular * 220 * 4.1e-9) * (1 + angular / (2 * np.pi * 150000)))
    yield 'direct', np.ones((len(FREQUENCIES), 2), complex)
    yield 'bypass', np.broadcast_to(electronics[:, None], (len(FREQUENCIES), 2))
    yield 'hub', device.chain.response(FREQUENCIES)[:, -1, :2] * electronics[:, None] / QUALITY


def powers(token, position, transfer, delay_ns, noise):
    skew = np.exp(-2j * np.pi * FREQUENCIES * delay_ns * 1e-9)
    first = (token @ (transfer[:, :1] * PHASES)).real
    second = (position @ ((transfer[:, 1] * skew)[:, None] * PHASES)).real
    signals = first[None, :, None, :] + np.array([1., -1.])[:, None, None, None] * second[None, None, :, :]
    if noise is None:
        return np.mean(signals ** 2, axis=-1), 0
    codes = np.rint((signals + noise) * 128)
    clips = np.count_nonzero((codes < -2048) | (codes >= 2048))
    return np.mean((np.clip(codes, -2048, 2047) / 128) ** 2, axis=-1), clips


def score(name, values, truth, clips, gain, delay, settings, mismatch, method, epsilon):
    error = values - truth
    rms = np.linalg.norm(error) / np.linalg.norm(truth)
    relative = abs(error) / truth
    worst = np.unravel_index(relative.argmax(), truth.shape)
    positive = values + epsilon > 0
    inverse = np.sqrt((truth[positive] + epsilon) / (values[positive] + epsilon))
    return dict(path=name, method=method, delay_ns=delay, parameters=settings, mismatch=mismatch,
                gain_square=gain, clips=clips, relative_rms=rms, worst=relative.max(), token=worst[0], position=worst[1],
                invalid=np.sum(~positive), max_inverse_error=np.max(abs(inverse - 1)) if inverse.size else '',
                passed=int(not clips and rms <= .01 and relative.max() <= .05))


def study():
    verify(NEURON)
    with np.load(NEURON / 'records.npz') as archive:
        positions = archive['delay_positions']
    transformer = frozen_model()
    token = transformer.token.weight.numpy().astype(float)
    position = transformer.position.weight.numpy().astype(float)
    token -= token.mean(axis=1, keepdims=True)
    position -= position.mean(axis=1, keepdims=True)
    epsilon = transformer.layers[0].norm1.eps
    reference = np.mean((token[:, None, :] + position[None, :, :]) ** 2, axis=-1)
    self_energy = np.mean(token ** 2, axis=1)[:, None] + np.mean(position ** 2, axis=1)
    energy, sampled = detector(token, position, 0.)
    np.testing.assert_allclose(sampled, reference, atol=1e-10, rtol=0.)
    np.testing.assert_allclose(energy, reference, atol=1e-10, rtol=0.)
    noise = np.random.default_rng(20261387).normal(0., .002, (2, *reference.shape, SAMPLES))
    data = dict(token=token, position=position, reference=reference, self_energy=self_energy, frequencies=FREQUENCIES)
    scores = [score('digital', self_energy, reference, 0, 1., 0, 0, 0., 'missing', epsilon)]
    for name, transfer in channels(positions):
        data[name + '_transfer'] = transfer
        minimum = abs(transfer).min()
        print(name, 'gain', minimum, abs(transfer).max())
        for settings in ([0] if name == 'direct' else [1, 128]):
            mask = minimum / transfer if settings == 128 else np.ones_like(transfer)
            data[f'{name}_{settings}_mask'] = mask
            actual = transfer * mask
            gain = np.mean(abs(actual) ** 2)
            for delay in (0, 100, 1000):
                if name == 'direct' and delay == 0:
                    ideal, _ = powers(token, position, actual, delay, None)
                    np.testing.assert_allclose(ideal[0], reference, atol=1e-10, rtol=0.)
                    np.testing.assert_allclose(self_energy + (ideal[0] - ideal[1]) / 2, reference,
                                               atol=1e-10, rtol=0.)
                measured, clips = powers(token, position, actual, delay, noise)
                data[f'{name}_{settings}_{delay}_powers'] = measured
                for mismatch in (0., .02):
                    plus, minus = measured / gain
                    for method, values in [('sum', plus), ('difference', self_energy + (plus - (1 + mismatch) * minus) / 2)]:
                        if mismatch and method == 'sum':
                            continue
                        row = score(name, values, reference, clips, gain, delay, settings, mismatch, method, epsilon)
                        scores.append(row)
                        if delay == 0:
                            print(settings, method, mismatch, 'error %.6g peak %.6g clips %d' %
                                  (row['relative_rms'], row['worst'], clips))
    return dict(scores=scores), data, dict(rate=SAMPLES / WINDOW, calibration='one RMS power scale or attenuating complex inverse',
        torch=torch.__version__, epsilon=epsilon, anchor=HZ, ideal_error=float(abs(sampled - reference).max()),
        noise_rms=.002, adc_bits=12, extent=16., gain_reference='full isolated resonant displacement')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_covariance.py', 'analysis/cassette_learning_capacity.py',
                         'analysis/cassette_factor_wave.py', 'analysis/cassette_logit.py', 'analysis/cassette_draft_target.py',
                         str((FROZEN / 'target/weights.npz').relative_to(ROOT)),
                         *(str((NEURON / key).relative_to(ROOT)) for key in ('records.npz', 'inventory.json'))],
        ['COVARIANCE', 'DELAY'], [20261387])