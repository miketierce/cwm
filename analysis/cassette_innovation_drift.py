"""R288. Fixed-reader tests with nonuniform modal changes and finite conversion."""

import numpy as np

from analysis.cassette_frame_sampling import WINDOWS
from analysis.cassette_innovation import episode
from analysis.cassette_innovation_prefix import ablation, project_samples
from analysis.cassette_innovation_pulse import simulate
from analysis.cassette_innovation_window import before_after, setup


SEED = 20261238
FIXTURES = 48
DRIFTS = ((0., 0.), (5., .01), (25., .05))
BITS = (0, 12, 14, 16)
SPAN = 16.


def quantized(values, bits):
    if not bits:
        return values, 0
    limit = 1 << (bits - 1)
    step = SPAN / limit
    codes = np.rint(values / step)
    clipped = int(np.count_nonzero((codes < -limit) | (codes >= limit)))
    return np.clip(codes, -limit, limit - 1) * step, clipped


def challenge(archive, count=FIXTURES):
    generator = np.random.default_rng(SEED)
    fixtures, results = [], []
    references, observations = [], []
    for index in range(count):
        field, settings = setup(generator)
        fixtures.append(dict(fixture=index, **settings))
        offsets = generator.uniform(-1., 1., size=(2, len(field.frequencies)))
        empty = simulate(field, (), cycles=1)
        reference = np.stack((episode(empty, 2, 'silent')[0][0], empty.early[0]))
        references.append((reference * settings['installed']).real[:, WINDOWS.ravel()])
        cases = []
        for ppm, loss in DRIFTS:
            changed = dict(settings, ppm=settings['ppm'] + ppm * offsets[0],
                           quality=settings['quality'] * (1 + loss * offsets[1]))
            still, moving, post = before_after(field, changed)[0]
            mixture = still + settings['fraction'] * (moving - still)
            cases.append(np.stack((mixture, post))[:, :, WINDOWS.ravel()])
        observations.append(cases)
        if (index + 1) % 8 == 0:
            print('modal fixtures', index + 1, flush=True)
    values = np.stack(observations)
    calibration = np.stack(references)
    for drift, (ppm, loss) in enumerate(DRIFTS):
        for channel, placement in enumerate(('before', 'after')):
            for number in (8, 9):
                for bits in BITS:
                    data, overloaded = quantized(values[:, drift, channel, :, :16 * number], bits)
                    empty, clipped = quantized(calibration[:, channel, :16 * number], bits)
                    record = ablation(archive, placement, 'null_split', number,
                                      project_samples(archive, number, data), project_samples(archive, number, empty))
                    results.append(dict(extra_ppm=ppm, extra_loss=loss, placement=placement, cycles=number,
                                        bits=bits, clipped=overloaded + clipped, **record))
    return fixtures, results, dict(trials=values, calibration=calibration)