"""R292. Paired clocks, gains and contact profiles for an independent plate cohort."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_innovation import PHASES, episode
from analysis.cassette_innovation_drift import DRIFTS, quantized
from analysis.cassette_innovation_pulse import simulate
from analysis.cassette_innovation_window import before_after, setup
from analysis.cassette_presignal import EARLY, POST, PREFIX, WINDOWS, Data, coast, prefix, times
from analysis.cassette_presignal_forecast import METHODS, archived_bank, operators, score
from simulations.cassette_frame_null import FREQUENCY
from simulations.cassette_innovation import contact_and_step


SEED = 20261239
FIXTURES = 96
CLOCKS = ((0, 0), (1, 1), (0, 1), (1, 0))


class Cohort(NamedTuple):
    installed: np.ndarray
    early: np.ndarray
    calibration: np.ndarray
    observed: np.ndarray

    def select(self, prior, delay, placement=0):
        return Data(self.installed, self.early[:, prior:prior + 1], self.calibration[:, placement],
                    self.observed[:, delay:delay + 1, placement])


def specimen(generator, stress=DRIFTS[-1]):
    field, settings = setup(generator)
    offsets = generator.uniform(-1., 1., size=(2, len(field.frequencies)))
    changed = dict(settings, ppm=settings['ppm'] + stress[0] * offsets[0],
                   quality=settings['quality'] * (1 + stress[1] * offsets[1]))
    return field, settings, changed


def shifted(field, changed, delay_us):
    if not np.isfinite(delay_us) or abs(delay_us) > 1.:
        raise ValueError('clock outside the validation envelope')
    phases = np.r_[PHASES, PHASES + 2 * np.pi * FREQUENCY * delay_us * 1e-6]
    states = []
    for mass in (0., changed['mass']):
        passive, active = contact_and_step(field, mass, phases, [changed['lead']], changed['quality'],
                                           changed['ppm'] * 1e-6)
        states.append(np.stack((*passive[0], active.pulse(phases, 0.))))
    responses = np.concatenate((states[0][:, :1], states[1]), axis=1)
    return (responses * changed['gain']).real.reshape(3, 5, 2, -1).transpose(2, 0, 1, 3)


def simulate_fixture(field, settings, changed, delay_us=1.):
    installation = simulate(field, (), cycles=1)
    empty = np.stack((episode(installation, 2, 'silent')[0][0], installation.early[0]))
    calibration = (empty * settings['installed']).real[:, WINDOWS.ravel()]
    baseline = (coast(field, times(EARLY)) * settings['installed']).real
    signals = before_after(field, changed) if delay_us == 1. else shifted(field, changed, delay_us)
    still, moving, after = np.moveaxis(signals, 1, 0)
    mixed = still + settings['fraction'] * (moving - still)
    observed = np.stack((mixed, after), axis=1)[..., WINDOWS.ravel()]
    ticks = times(np.r_[EARLY, POST])
    clock = np.r_[ticks, ticks + delay_us * 1e-6]
    predicted = (coast(field, clock, changed['quality'], changed['ppm']) * settings['gain']).real.reshape(2, -1)
    np.testing.assert_allclose(predicted[:, len(EARLY):], observed[:, 0, 0], atol=1e-7, rtol=0.)
    return Cohort(baseline, predicted[:, :len(EARLY)], calibration, observed)


def cohort(count=FIXTURES, seed=SEED, delays=None):
    generator = np.random.default_rng(seed)
    fixtures, records = [], []
    for index in range(count):
        field, settings, changed = specimen(generator)
        fixtures.append(dict(fixture=index, **settings))
        records.append(simulate_fixture(field, settings, changed, 1. if delays is None else delays[index]))
        if (index + 1) % 16 == 0:
            print('new reference fixtures', index + 1, flush=True)
    return fixtures, Cohort(*(np.stack(group) for group in zip(*records)))


def converted(data, bits, ticks, stride=1):
    arrays, counts = [], []
    for index, field in enumerate(data):
        if index >= 2:
            field = field[..., ::stride]
        result, _ = quantized(field, bits)
        measured = prefix(field, ticks) if index < 2 else field
        if bits:
            limit = 1 << (bits - 1)
            codes = np.rint(measured * (limit / 16.))
            counts.append(np.sum((codes < -limit) | (codes >= limit), axis=tuple(range(1, field.ndim))))
        else:
            counts.append(np.zeros(len(field), dtype=int))
        arrays.append(result)
    return Data(*arrays), counts[0] + counts[1], counts[2] + counts[3]


def comparison(samples):
    predictors = operators()
    before, after = archived_bank(), archived_bank('after')
    for prior, delay in CLOCKS:
        for bits in ((0, 12, 14, 16) if prior == delay else (0,)):
            plans = METHODS if not bits else ('static', 'physical', 'strong')
            for placement, bank in enumerate((before, after)):
                data, early, late = converted(samples.select(prior, delay, placement), bits, PREFIX)
                for record in score(data, bank, predictors, methods=('static',) if placement else plans):
                    index = record['fixture']
                    clipped = late[index] + (early[index] if record['samples'] else 0)
                    yield dict(prior_us=prior, delay_us=delay, bits=bits, placement='after' if placement else 'before',
                               clipped=int(clipped), **record)