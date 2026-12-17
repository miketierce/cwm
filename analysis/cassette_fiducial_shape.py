"""R405. Separate force peak, duration and impulse on the unchanged R402 reader."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial as fid
from analysis.cassette_cyclefold_running import ALLOWANCE
from simulations.cassette_cyclefold import PERIOD, STEPS
from simulations.cassette_fiducial import AREA, ENERGY, kernel, profile, truncation
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


WIDTHS = (.5, .75, .9, .95, 1., 1.05, 1.1, 1.25, 1.5)
SINGLE = tuple(product(AREA, WIDTHS))
MIXED = tuple(product(AREA, (.95, 1., 1.05)))
MATCHED = tuple((name, .5 / fraction) for name, fraction in AREA.items())
SHAPES = tuple(dict.fromkeys(SINGLE + MATCHED))
DELAYS = np.array([-2., 0., 2.]) * 1e-6


def groups():
    for name, ratio in SINGLE:
        yield name, ratio, (SHAPES.index((name, ratio)) * 3 + 1,)
    for label, settings in (('mixed', MIXED), ('matched', MATCHED)):
        for indices in ((1,), (0, 1, 2)):
            yield label, None, tuple(3 * SHAPES.index(item) + index for item in settings for index in indices)


def contacts(steps=STEPS):
    guide = kernel(fid.GUIDE, steps=steps)
    bank, peaks, settings = [], [], []
    for name, ratio in SHAPES:
        width = ratio * SLOT
        wave = guide.impulse(name, width)
        for delay in DELAYS:
            start = (SLOT - width) / 2 + delay
            bank.append(fid.GAIN * wave.sample(-fid.HISTORY * PERIOD + start))
            peaks.append(float(profile(name, -2 * delay / width)) / fid.SPAN)
            settings.append(dict(index=len(settings), profile=name, width=ratio, shift_us=delay * 1e6,
                                 area=AREA[name] * ratio, energy=width * ENERGY[name], end=start + width))
    return settings, np.stack(bank), np.broadcast_to(np.asarray(peaks)[:, None], (len(peaks), 4))


def compare(settings, bank, peaks):
    for group, (name, ratio, indices) in enumerate(groups()):
        members = [settings[index] for index in indices]
        last = max(item['end'] for item in members)
        energy = max(item['energy'] for item in members)
        extra = fid.GAIN * (truncation(fid.GUIDE, last, energy) + ALLOWANCE)
        info = dict(group=group, profile=name, width=ratio, options=' '.join(map(str, indices)),
                    shift_us=max(abs(item['shift_us']) for item in members),
                    area_min=min(item['area'] for item in members), area_max=max(item['area'] for item in members))
        subset = np.asarray(indices)
        row, proof = fid.evaluate(bank[subset], extra)
        yield dict(**info, reader='guide', extra=extra, **row), proof
        for tau in fid.HOLDS:
            item, example = fid.direct(peaks[subset], SLOT / 2 - PERIOD * fid.AGES, WAKE + SAMPLES[:4], tau)
            yield dict(**info, reader=f'direct{int(tau)}', extra=0., **item), example


def refine(settings, bank, peaks):
    _, fine, _ = contacts(2 * STEPS)
    for (row, _), (other, _) in zip(compare(settings, bank, peaks), compare(settings, fine, peaks)):
        if row['reader'] != 'guide':
            continue
        options = np.fromstring(row['options'], sep=' ', dtype=int)
        change = abs(fine[options] - bank[options]).max(axis=0).sum(axis=1).max()
        if change > fid.GAIN * ALLOWANCE or any(row[key] != other[key] for key in ('passed', 'failed', 'overload')):
            raise ValueError('profile decision changed on refinement')
        yield dict(group=row['group'], aggregate=change, margin_codes=row['margin_codes'],
                   refined=other['margin_codes'], change=abs(other['margin_codes'] - row['margin_codes']))