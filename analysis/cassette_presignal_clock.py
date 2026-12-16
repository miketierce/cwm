"""R293. Use a common sample-time direction and compare early sampling apertures."""

import numpy as np

from analysis.cassette_innovation_null import complement
from analysis.cassette_presignal import EARLY, POST, PREFIX, PRIOR, SENSORS, times
from analysis.cassette_presignal_challenge import CLOCKS, converted
from analysis.cassette_presignal_forecast import Bank, archived_bank, cycles, model_columns, regression, score
from simulations.cassette_frame_null import basis
from simulations.cassette_presignal import coast


LAYOUTS = dict(tail48=PREFIX, tail16=PREFIX[-16:], **{
    'span' + str(count): np.rint(np.linspace(EARLY[0], EARLY[-1], count)).astype(int)
    for count in (48, 24, 12, 6)
})
PENALTIES = dict(physical=1., strong=100., clock=1., clock_strong=100.)


def clock_columns():
    field = basis(sources=SENSORS)
    seconds = times(np.r_[EARLY, POST])
    columns = model_columns(field, seconds)
    shifted = (coast(field, seconds + 1e-7) - coast(field, seconds - 1e-7)).real
    return np.column_stack((columns, shifted / (.2 * np.sqrt(3.))))


def clock_operators(columns, ticks, penalties=PENALTIES, stride=1):
    early = columns[ticks - EARLY[0]]
    late = cycles(columns[len(EARLY)::stride].T, stride=stride).T
    result = {}
    for name, ridge in penalties.items():
        stop = None if name.startswith('clock') else -1
        result[name] = regression(early[:, :stop], late[:, :stop], ridge)
    return result


def reject_clock(columns):
    timing = cycles(columns[len(EARLY):, -1])
    with np.load(PRIOR / 'one_cycle.npz', allow_pickle=False) as archive:
        axes = np.column_stack((archive['derivatives_before'].T, timing))
        return Bank(archive['nominal_before'], complement(axes))


def timing(samples, columns, layouts=LAYOUTS, penalties=PENALTIES):
    regular = archived_bank()
    for layout, ticks in layouts.items():
        reject = layout == 'reject'
        bank = reject_clock(columns) if reject else regular
        predictors = {'static': np.zeros((9, len(ticks)))} if reject else clock_operators(columns, ticks, penalties)
        for prior, delay in CLOCKS:
            for bits in ((0, 12) if prior == delay else (0,)):
                data, early, late = converted(samples.select(prior, delay), bits, ticks)
                for record in score(data, bank, predictors, ticks, tuple(predictors)):
                    index = record['fixture']
                    clipped = late[index] + (early[index] if not reject else 0)
                    yield dict(layout=layout, prior_us=prior, delay_us=delay, bits=bits, clipped=int(clipped), **record)


def sweep(samples, columns):
    yield from timing(samples, columns, dict(reject=PREFIX, **LAYOUTS))