"""R285. A fixed-clock observation with unknown attachment time after one earlier cycle."""

from itertools import product

import numpy as np

from analysis.cassette_frame_band import demodulate
from analysis.cassette_innovation import (
    HELD, MASSES, PHASES, SENSORS, SHIFT, TEST_LABELS, correction, episode, evaluate,
)
from analysis.cassette_innovation_cone import split
from analysis.cassette_innovation_null import transforms
from simulations.cassette_frame_null import basis
from simulations.cassette_innovation import free_contact


LEADS = (0, 1, 10, 25, 50, 100, 250, 500, 1000)
PLANS = (('current', 'joint'), ('dark2', 'all'), ('difference2', 'light'))


def records(field, masses, leads, quality=300., ppm=0.):
    results = [free_contact(field, mass, PHASES, leads, quality, ppm * 1e-6) for mass in (0., *masses)]
    blank = results[0][:, :, :1]
    np.testing.assert_allclose(blank, np.broadcast_to(blank[:1], blank.shape), atol=1e-7, rtol=0.)
    return np.concatenate((blank, *results[1:]), axis=2)


def readout(nominal, calibration, axes, method):
    current, prior = episode(nominal, 2, 'silent')
    if method == 'current':
        mapping = correction(current[0], episode(calibration, 2, 'silent')[0][0])
        return current, mapping, np.sqrt(3.) * np.linalg.norm(mapping, ord=2)
    encoder, mapping, gain = transforms(nominal, calibration, axes, 2, 'silent', method)
    if method == 'difference2':
        current = np.column_stack((current, np.broadcast_to(prior, current.shape)))
    return current @ encoder.T, mapping, gain


def evaluate_record(record, previous, method, rule, model, labels):
    bank, mapping, gain = model
    if method == 'difference2':
        record = np.concatenate((record, np.broadcast_to(previous[:, None], record.shape)), axis=-1)
    values = record @ mapping.T
    result = evaluate(values, bank, gain, labels) if rule == 'joint' else split(values, bank, gain, rule, labels)
    return {key: result[key] for key in ('cases', 'correct', 'certified', 'false', 'missed', 'wrong', 'ties', 'lower',
                                         'answers', 'passed')}


def sweep(panels, axes):
    field = basis(receiver=SHIFT, sources=SENSORS)
    measurements = []
    for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
        inputs = records(field, MASSES + HELD, LEADS, quality, ppm)
        for error in (0., 1e-4):
            measurements.append(demodulate((inputs * 1.005 * (1 + 1j * error)).real, 9))
        print('timing', ppm, quality, flush=True)
    signals = np.stack(measurements)
    previous = episode(panels[2], 2, 'silent')[1]
    for moving in (0, 1):
        expected = episode(panels[2], 2, 'silent', moving)[0]
        np.testing.assert_allclose(signals[:, 0, moving], expected, atol=1e-7, rtol=0.)
        for method, rule in PLANS:
            model = readout(*panels[:2], axes, method)
            for index, lead in enumerate(LEADS):
                result = evaluate_record(signals[:, index, moving], previous, method, rule, model, TEST_LABELS)
                yield dict(lead_us=lead, comoving=moving, reader=method, rule=rule, **result)