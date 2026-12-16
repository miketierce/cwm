"""R286. Compare an equal cycle before or after an event on independent moving fixtures."""

import numpy as np

from analysis.cassette_frame_band import demodulate
from analysis.cassette_frame_sampling import WINDOWS
from analysis.cassette_innovation import PHASES, SITE, correction, episode
from analysis.cassette_innovation_challenge import TRUTH, assembly
from analysis.cassette_innovation_contact import fixture
from analysis.cassette_innovation_null import transforms
from analysis.cassette_innovation_pulse import readings, simulate
from analysis.cassette_innovation_timing import evaluate_record, readout
from simulations.cassette_frame_null import CONTACTS, FREQUENCY
from simulations.cassette_frame_plate import CENTER, orbit
from simulations.cassette_innovation import contact_and_step


SEED = 20261237
FIXTURES = 96
PLANS = (('current', 'joint'), ('dark2', 'all'))


def setup(generator):
    _, metadata = assembly(generator)
    lead = generator.uniform(0., 250.)
    width = generator.uniform(0., 3.)
    fraction = generator.uniform()
    center = CENTER + np.array([metadata['center_x'], metadata['center_y']]) * 1e-6
    pickup = SITE + np.array([metadata['pickup_x'], metadata['pickup_y']]) * 1e-6
    contact = CONTACTS[0] + np.array([metadata['contact_x'], metadata['contact_y']]) * 1e-6
    return fixture(2, width, center, orbit(pickup), orbit(contact)), dict(**metadata, lead=lead, width=width, fraction=fraction)


def before_after(field, settings):
    phases = np.r_[PHASES, PHASES + 2 * np.pi * FREQUENCY * 1e-6]
    mass, quality, ppm = (settings[key] for key in ('mass', 'quality', 'ppm'))
    signals = []
    for fraction in (0., mass):
        passive, step = contact_and_step(field, fraction, phases, [settings['lead']], quality, ppm * 1e-6)
        signals.append(np.stack((*passive[0], step.pulse(phases, 0.))))
    combined = np.concatenate((signals[0][:, :1], signals[1]), axis=1)
    return (combined * settings['gain']).real.reshape(3, 5, 2, -1).transpose(2, 0, 1, 3)


def direct_model(nominal, calibration, axes, method):
    if method == 'current':
        bank = nominal.early
        mapping = correction(bank[0], calibration.early[0])
        return bank, mapping, np.sqrt(3.) * np.linalg.norm(mapping, ord=2)
    operator, mapping, gain = transforms(nominal, calibration, axes, 1, 'early', method)
    return nominal.early @ operator.T, mapping, gain


def challenge(nominal, axes, count=FIXTURES):
    generator = np.random.default_rng(SEED)
    conditions, trials, blanks, samples = [], [], [], []
    for index in range(count):
        field, settings = setup(generator)
        conditions.append(dict(fixture=index, **settings))
        signals = before_after(field, settings)
        empty = simulate(field, (), cycles=1)
        calibration = readings(empty, settings['installed'])
        blank = np.stack((episode(empty, 2, 'silent')[0][0], empty.early[0]))
        blanks.append((blank * settings['installed']).real[:, WINDOWS.ravel()])
        samples.append(signals[..., WINDOWS.ravel()])
        fraction = settings['fraction']
        for method, rule in PLANS:
            models = dict(before=readout(nominal, calibration, axes, method),
                          after=direct_model(nominal, calibration, axes, method))
            for delay, (still, moving, active) in enumerate(signals):
                mixed = still + fraction * (moving - still)
                for law, measurement in (('zero', still), ('comoving', moving), ('mixed', mixed), ('rest', active)):
                    placement = 'after' if law == 'rest' else 'before'
                    values = demodulate(measurement, 9)[None]
                    record = evaluate_record(values, None, method, rule, models[placement], TRUTH)
                    trials.append(dict(fixture=index, placement=placement, delay_us=delay, incoming=law,
                                       reader=method, rule=rule, **record))
        if (index + 1) % 12 == 0:
            print('window fixtures', index + 1, flush=True)
    archive = dict(ticks=WINDOWS.ravel(), labels=TRUTH, trials=np.stack(samples), empty=np.stack(blanks),
                   nominal_before=episode(nominal, 2, 'silent')[0], nominal_after=nominal.early,
                   derivatives_before=np.stack([episode(axis, 2, 'silent')[0][0] for axis in axes]),
                   derivatives_after=np.stack([axis.early[0] for axis in axes]))
    return conditions, trials, archive