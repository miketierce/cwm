"""R362. Common arrival, different end exposure: isolate the two middle paths."""

import numpy as np

from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_design import basis_waves
from analysis.cassette_stencil_drive import Plan, SIGNS, verify
from analysis.cassette_stencil_layout import instants
from analysis.cassette_stencil_shape import compile_drives
from analysis.cassette_stencil_validation import LIMIT
from simulations.cassette_flight import RATE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_stencil_rail import returns


KNOTS = np.array([0., 1., 2.])
PHASES = np.arange(56, 81) / 16.
PROBES = instants(22, 3.)[0] + np.array([0., 2.]) / RATE
MIDDLE = np.flatnonzero(INDICES == -13).item()
NAMES = ('zero', 'one', 'two')


def score(signed):
    if (signed <= 0.).any():
        raise ValueError('missing middle arrival')
    ratios = (signed[..., 1] - signed[..., 0]) / signed.sum(axis=-1)
    return ratios[..., 0] - ratios[..., 1]


def bounds(signed):
    shifts = NOISE * np.array([[-1., 1.], [1., -1.]])
    rounded = adc(signed + np.arange(-1, 2)[:, None, None] * shifts)
    return score(rounded), rounded


def decisions(knots, scores):
    if len(knots) != len(KNOTS) or not np.all(np.diff(knots) > 0.) or not np.all(np.diff(scores) >= 0.):
        raise ValueError('non-monotone reference')
    thresholds = (knots[:-1] + knots[1:]) / 2
    minimum, nominal, maximum = np.searchsorted(thresholds, scores, side='left')
    return int(nominal), tuple(range(minimum, maximum + 1))


def presets(original):
    plans, references, records = {}, [], []
    if not np.allclose(original.rail.sites * 1000, [74.52, 137.88, 287.64], atol=1e-9, rtol=0.):
        raise ValueError('unexpected R356 balance layout')
    for name, compliance in zip(NAMES, KNOTS):
        rail = original.rail._replace(compliance_us=compliance)
        wave = next(returns(rail, ['ordinary']))
        signals = wave.sample(np.r_[PROBES, instants(22, PHASES).ravel()]) / (2 * original.span)
        signed = signals[:, :2, MIDDLE] * np.array([-1., 1.])[:, None]
        references.append(score(signed))
        grouped = signals[:, 2:].reshape(2, len(PHASES), 4, -1)
        candidates = []
        for phase, channels in zip(PHASES, grouped.transpose(1, 0, 2, 3)):
            quality, scales, gain = compile_drives((channels * np.sign(SIGNS)[:, None, None])[:, None])
            weights = np.zeros((2, len(basis_waves())))
            weights[:, :1] = scales
            plan = Plan(rail, phase, weights, original.span, gain * np.eye(4))
            row = dict(family=name, phase=phase, move=-.125, offset=0., compliance_us=compliance,
                       near=scales[0, 0], far=scales[1, 0], gain=gain, score=references[-1],
                       first_early=signed[0, 0], first_late=signed[0, 1], last_early=signed[1, 0],
                       last_late=signed[1, 1], span=plan.span, **quality)
            candidates.append((row, plan))
        chosen, plan = min(candidates, key=lambda entry: (entry[0]['upper'], entry[0]['phase']))
        verify(chosen, plan)
        if np.max(abs(signed)) + NOISE >= LIMIT or np.linalg.norm(plan.weights, ord=np.inf) > 1.000001:
            raise ValueError('invalid reference amplitudes')
        plans[name] = plan._replace(rail=original.rail)
        records.extend(dict(**row, selected=int(row is chosen)) for row, _ in candidates)
    references = np.asarray(references)
    decisions(references, references)
    return records, references, dict(**plans, original=original)