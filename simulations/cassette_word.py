"""Polarity-invariant eight-slot correlator. Index zero is the most recent slot."""

from __future__ import annotations

import numpy as np

from simulations.cassette_history import WARMUP, project, sign_table
from simulations.cassette_relational import phasor_noise


WORD = np.array([1., 1., -1., 1., -1., -1., -1., 1.])[::-1]
GROUPS = ('target', 'flip', 'permutation', 'rest')
SCENARIOS = ('quiet', 'variable', 'tx_error', 'gain_low', 'gain_high')


def vocabulary():
    words = sign_table(len(WORD))
    distance = np.sum(words != WORD, axis=1)
    labels = np.select([np.isin(distance, [0, 8]), np.isin(distance, [1, 7]), words.sum(axis=1) == 0],
                       GROUPS[:3], default='rest')
    return words, labels


def patterns(response):
    """Time-reverse the sampled phase and equalize to the weakest launch, never the input."""
    weights = {}
    for name, allowed in [('both', [1., 1.]), ('first', [1., 0.]), ('second', [0., 1.])]:
        active = response * allowed
        norms = np.linalg.norm(active, axis=1)
        if np.min(norms) < 1e-12:
            raise ValueError('unobservable symbol')
        weights[name] = active.conj() * (WORD * np.min(norms) / norms ** 2)[:, None]
    weights['sign_only'] = np.column_stack([WORD, np.zeros_like(WORD)]).astype(complex)
    weights['uncoded'] = np.column_stack([np.ones_like(WORD), np.zeros_like(WORD)]).astype(complex)
    weights['null'] = weights['both'] * np.exp(2j * np.pi * np.arange(len(WORD)) / len(WORD))[:, None]
    return weights


def detector(taps, null=False):
    words, labels = vocabulary()
    level = abs(words @ taps) ** 2
    sign = -1 if null else 1
    positive = np.min(sign * level[labels == 'target'])
    negative = np.max(sign * level[labels != 'target'])
    threshold = (positive + negative) * .5
    return sign, threshold, float(positive - negative)


def sequence(seed):
    """Equal group allocations, exhaustive within each group, shuffled in time."""
    words, labels = vocabulary()
    random = np.random.default_rng(seed)
    indices = np.concatenate([np.tile(np.flatnonzero(labels == name), 1360 // np.sum(labels == name))
                              for name in GROUPS])
    indices = random.permutation(indices)
    truth = np.vstack([random.choice([-1., 1.], size=(WARMUP, len(WORD))), words[indices]])
    return truth, labels[indices]


def errors(accepted, labels, signs):
    sensitivity, flip, permutation, rest = [np.mean(accepted[labels == name]) for name in GROUPS]
    positives = np.sum(accepted[labels == 'target'])
    orientation = np.sign(signs @ WORD)
    different = signs * orientation[:, None] != WORD
    per_slot = [np.mean(accepted[(labels == 'flip') & column]) for column in different.T]
    false = (16 * flip + 68 * permutation + 170 * rest) / 254
    return dict(hits=int(positives), sensitivity=sensitivity, flip=flip, permutation=permutation,
                rest=rest, worst_slot=max(per_slot), uniform_fpr=false,
                precision=sensitivity / (sensitivity + 127 * false) if sensitivity + false > 0 else 0.,
                balanced=(1 + sensitivity - false) / 2)


def binary_score(accepted, labels):
    mask = labels == 'target'
    return (np.mean(accepted[mask]) + np.mean(~accepted[~mask])) / 2


def stream(training, testing, weights, name, template, seed, scenario):
    nominal = project(training, weights)
    stressed = scenario in ('tx_error', 'gain_low', 'gain_high')
    taps = project(testing, weights, error=stressed)
    polarity, threshold, margin = detector(nominal[0], name == 'null')
    truth, labels = sequence(seed)
    signs = truth[WARMUP:]
    random = np.random.default_rng(seed + 777)
    gains = random.uniform(.9, 1.1, truth.shape)
    phases = random.standard_normal(truth.shape) * 2 * np.pi * template['frequency'] * .5e-6
    inputs = truth if scenario == 'quiet' else truth * gains * np.exp(1j * phases)
    gain = {'gain_low': .92, 'gain_high': 1.08}.get(scenario, 1.)
    noise = phasor_noise(random, len(labels), template['noise'])
    active = np.zeros_like(noise)
    power = np.zeros(len(labels))
    for age, row in enumerate(taps):
        terms = inputs[WARMUP - age:len(inputs) - age] * row
        active += terms.sum(axis=1)
        power += np.sum(abs(terms) ** 2, axis=1)

    def detect(signal):
        return polarity * abs(gain * signal + noise) ** 2 >= threshold

    result = errors(detect(active), labels, signs)
    direct = sum(np.convolve(inputs[:, index], taps[:, index])[WARMUP:len(inputs)]
                 for index in range(len(WORD)))
    ideal = inputs[WARMUP:] @ WORD
    matched_signs = inputs[WARMUP:] * taps[0] + phasor_noise(random, signs.shape, template['noise'])
    sign_estimate = np.where((matched_signs * nominal[0].conj()).real > 0, 1., -1.)
    stored = abs(sign_estimate @ WORD) == len(WORD)
    controls = dict(incoherent=binary_score(detect(np.sqrt(power)), labels),
                    absent=binary_score(detect(0), labels), stored=binary_score(stored, labels),
                    matched_error_mv=np.max(abs(direct - active)),
                    source_dot=binary_score(abs(ideal) ** 2 >= 50, labels))
    if controls['matched_error_mv'] > 1e-8:
        raise ValueError('matched electronic filter differs from explicit field sum')
    passed = (result['sensitivity'] >= .95 and max(result[key] for key in GROUPS[1:]) <= .01
              and result['worst_slot'] <= .05 and abs(controls['incoherent'] - .5) <= .05
              and abs(controls['absent'] - .5) <= .05)
    return dict(**result, **controls, passed=passed, threshold_mv2=polarity * threshold,
                ideal_margin_mv2=margin, drive_sq=np.sum(abs(weights) ** 2))