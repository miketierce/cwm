"""R294. Observe reflected loads using an odd channel and one even coordinate."""

from typing import NamedTuple

import numpy as np
from scipy.linalg import block_diag

from analysis.cassette_innovation import LABEL_EMPTY, LABELS, SENSORS, correction, counts, evaluate
from analysis.cassette_innovation_challenge import TRUTH
from analysis.cassette_innovation_cone import binary
from analysis.cassette_innovation_drift import quantized
from analysis.cassette_presignal_challenge import FIXTURES, SEED, simulate_fixture, specimen
from analysis.cassette_presignal_forecast import archived_bank, cycles, decision
from simulations.cassette_frame_null import basis, unit
from simulations.cassette_frame_plate import orbit


SECOND_SEED = 20261240
REFLECTED = np.r_[0, 1 + (np.arange(12) ^ 1)]
PAIRS = dict(stacked=np.arange(9), bridge9=np.arange(9), bridge4=np.array([0, 2, 5, 8]),
             bridge3=np.array([1, 4, 7]))


class Second(NamedTuple):
    calibration: np.ndarray
    observed: np.ndarray


def mirror(field, generator):
    offset = generator.uniform(-50., 50., 2)
    installed = 1 + complex(*generator.uniform(-.005, .005, 2))
    gain = installed * (1 + complex(*generator.uniform(-.0001, .0001, 2)))
    sources = basis(sources=orbit(SENSORS[1] + offset * 1e-6)).sources
    return field._replace(sources=sources), dict(pickup_x=offset[0], pickup_y=offset[1], installed=installed, gain=gain)


def second(count=FIXTURES, seed=SEED, receiver_seed=SECOND_SEED, delays=None):
    primary = np.random.default_rng(seed)
    secondary = np.random.default_rng(receiver_seed)
    fixtures, records = [], []
    for index in range(count):
        field, settings, changed = specimen(primary)
        receiver, parameters = mirror(field, secondary)
        result = simulate_fixture(receiver, dict(settings, **parameters), dict(changed, **parameters),
                      1. if delays is None else delays[index])
        fixtures.append(dict(fixture=index, **parameters))
        records.append(Second(result.calibration[0], result.observed[:, 0]))
        if (index + 1) % 16 == 0:
            print('mirror fixtures', index + 1, flush=True)
    return fixtures, Second(*(np.stack(group) for group in zip(*records)))


def bridge(reference):
    normal = unit(reference).conj()
    identity = np.eye(len(normal))
    return np.block([[normal[None], normal[None]], [identity, -identity]]) / np.sqrt(2.)


def pair_model(bank, name, indices):
    reference = bank.reference[:, indices]
    operator = block_diag(bank.encoder, bank.encoder) if name == 'stacked' else bridge(reference[0])
    bank_pair = np.column_stack((reference, reference[REFLECTED]))
    return reference[0], operator, bank_pair @ operator.T


def readings(values, indices, bits, stride=1, offset=0):
    packed = values.reshape(*values.shape[:-1], 9, 16)[..., indices, offset::stride]
    samples, clipped = quantized(packed.reshape(*values.shape[:-1], -1), bits)
    return cycles(samples, indices, stride, offset), clipped


def signed_location(values, templates, truth=TRUTH):
    anchor = templates[1:, 0]
    if np.any(abs(anchor) == 0.):
        raise ValueError('missing template phase')
    directions = unit(templates[1:, 1:]) * (anchor.conj() / abs(anchor))[:, None]
    common, odd = values[:, 0], values[:, 1:]
    scores = (common.conj()[:, None] * (odd @ directions.conj().T)).real
    labels = LABELS[1:]
    best = np.column_stack([scores[:, labels == site].max(axis=1) for site in range(4)])
    tolerance = 1e-10 * abs(common) * np.linalg.norm(odd, axis=1)
    ties = (best >= best.max(axis=1, keepdims=True) - tolerance[:, None]).sum(axis=1) > 1
    answers = np.where(ties, -1, best.argmax(axis=1))
    margins = np.full(len(values), np.inf)
    for index, site in enumerate(truth):
        if site == LABEL_EMPTY:
            continue
        chosen = np.argmax(np.where(labels == site, scores[index], -np.inf))
        difference = directions[chosen] - directions[labels != site]
        length = np.linalg.norm(difference, axis=1)
        projected = difference.conj() @ odd[index] / np.where(length > 0, length, 1.)
        margins[index] = .5 * (abs(common[index] + projected) - abs(common[index] - projected)).min()
    return answers, margins


def phase_read(values, templates, cost):
    detected, presence = binary(values, TRUTH, templates)
    sites, location = signed_location(values, templates)
    answers = np.where(detected == 1, sites, np.where(detected == 0, LABEL_EMPTY, -1))
    return counts(answers, np.minimum(presence, location), TRUTH, cost)


def compare(samples, other, bits_list=(0, 12), rules=('split',), bank=None, stride=1, plans=PAIRS, offset=0):
    if bank is None:
        bank = archived_bank()
    for name, indices in plans.items():
        blank, operator, templates = pair_model(bank, name, indices)
        for bits in bits_list:
            for fixture in range(len(samples.observed)):
                installed = np.stack((samples.calibration[fixture, 0], other.calibration[fixture]))
                reference, clipped = readings(installed, indices, bits, stride, offset)
                mapping = operator @ block_diag(*(correction(blank, record) for record in reference))
                cost = np.sqrt(6. * stride) * np.linalg.norm(mapping, ord=2)
                for delay in (0, 1):
                    late = np.stack((samples.observed[fixture, delay, 0], other.observed[fixture, delay]))
                    pair, overloaded = readings(late, indices, bits, stride, offset)
                    joint = np.column_stack(pair) @ mapping.T
                    for rule in rules:
                        if rule == 'split':
                            result = decision(templates, joint, cost)
                        elif name == 'stacked':
                            continue
                        elif rule == 'joint':
                            result = evaluate(joint[None], templates, cost, TRUTH)
                        elif rule == 'phase':
                            result = phase_read(joint, templates, cost)
                        else:
                            raise ValueError('unknown bridge reader')
                        yield dict(method=name, rule=rule, fixture=fixture, delay_us=delay, bits=bits,
                                   samples=32 * len(indices) // stride, clipped=clipped + overloaded, dimension=len(mapping),
                                   **{key: result[key] for key in ('cases', 'correct', 'certified', 'false', 'missed',
                                                                   'wrong', 'ties', 'lower', 'gain', 'answers', 'passed')})