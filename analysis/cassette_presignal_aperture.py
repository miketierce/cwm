"""R296. Keep the temporal aperture and reduce the point count in each period."""

import numpy as np

from analysis.cassette_frame_sampling import WINDOWS
from analysis.cassette_innovation import MASSES, SENSORS, episode
from analysis.cassette_innovation_null import complement
from analysis.cassette_innovation_pulse import simulate
from analysis.cassette_presignal_challenge import converted
from analysis.cassette_presignal_clock import LAYOUTS, clock_operators
from analysis.cassette_presignal_forecast import Bank, cycles, score
from analysis.cassette_presignal_mirror import PAIRS, compare
from simulations.cassette_frame_null import basis


STRIDES = (1, 2, 4)
SINGLE = ('static', 'span12', 'span48', 'after')
FIELDS = ('fixture', 'cases', 'correct', 'certified', 'false', 'missed', 'wrong', 'ties',
          'lower', 'gain', 'answers', 'passed')


def nominal_samples():
    field = basis(sources=SENSORS)

    def record(masses, quality, ppm):
        panel = simulate(field, masses, quality, ppm, cycles=1)
        return np.stack((episode(panel, 2, 'silent')[0], panel.early)).real[..., WINDOWS.ravel()]

    nominal = record(MASSES, 300., 0.)
    derivatives = np.stack([(record((), 300. + quality, ppm) - record((), 300. - quality, -ppm))[:, 0] / 2
                            for quality, ppm in ((3., 0.), (0., 5.))])
    return nominal, derivatives


def banks(raw, stride, offset=0):
    nominal, derivatives = (cycles(values[..., offset::stride], stride=stride, offset=offset) for values in raw)
    return tuple(Bank(reference, complement(derivatives[:, index].T)) for index, reference in enumerate(nominal))


def single(samples, models, columns, stride, bits_list, methods=SINGLE):
    for name in methods:
        after = int(name == 'after')
        ticks = LAYOUTS.get(name, LAYOUTS['span12'])
        kind = 'clock_strong' if name in LAYOUTS else 'static'
        predictors = (clock_operators(columns, ticks, {kind: 100.}, stride) if kind != 'static'
                      else {kind: np.zeros((9, len(ticks)))})
        for delay in (0, 1):
            for bits in bits_list:
                data, early, late = converted(samples.select(delay, delay, after), bits, ticks, stride)
                for row in score(data, models[after], predictors, ticks, (kind,), stride):
                    index = row['fixture']
                    clipped = late[index] + (early[index] if row['samples'] else 0)
                    yield dict(method=name, delay_us=delay, bits=bits, stride=stride, sites=1,
                               samples=144 // stride + row['samples'], clipped=int(clipped),
                               **{key: row[key] for key in FIELDS})


def sweep(samples, other, raw, columns, bits_list=(0, 12), strides=STRIDES):
    for stride in strides:
        models = banks(raw, stride)
        yield from single(samples, models, columns, stride, bits_list)
        for name, rule in (('stacked', 'split'), ('bridge9', 'phase')):
            for row in compare(samples, other, bits_list, (rule,), models[0], stride, {name: PAIRS[name]}):
                yield dict(method=name, delay_us=row['delay_us'], bits=row['bits'], stride=stride, sites=2,
                           samples=row['samples'], clipped=row['clipped'], **{key: row[key] for key in FIELDS})