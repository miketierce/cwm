"""R348. A level and a null pilot choose one fixed sampling phase before service."""

from collections import defaultdict

import numpy as np

from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_pilot import TRAINING
from analysis.cassette_stencil import CENTER, SHIFTS, preferable
from simulations.cassette_rendezvous import COMMON


NULL = (2 * COMMON).sum(axis=0)
OPTIONS = dict(fixed=(CENTER,), three=(6, 8, 10), five=(4, 6, 8, 10, 12), sweep=tuple(range(len(SHIFTS))))


def ratios(installation):
    level = installation @ TRAINING[0]
    common = installation @ NULL
    signed = np.sign(common)
    scores = []
    for sign in (-1, 0, 1):
        amplitude = adc(level - sign * NOISE).mean(axis=-1)
        leakage = abs(adc(common + sign * NOISE * signed)).max(axis=-1)
        if (amplitude <= 0.).any():
            raise ValueError('nonpositive level pilot')
        scores.append(leakage / amplitude)
    return np.stack(scores, axis=-1)


def choose(scores, indices):
    def priority(index, column):
        return scores[index, column], abs(SHIFTS[index]), SHIFTS[index]

    selected = min(indices, key=lambda index: priority(index, 1))
    possible = [index for index in indices if all(
        index == other or priority(index, 0) < priority(other, 2) for other in indices)]
    if selected not in possible:
        raise ValueError('excluded nominal calibration')
    return selected, possible


def selections(records, installation, options=OPTIONS):
    scores = ratios(installation)
    for name, indices in options.items():
        selected, possible = choose(scores, indices)
        nominal = records[selected]
        worst = max(records[index]['upper'] for index in possible)
        trials = 1 if name == 'fixed' else 2 * len(indices)
        yield dict(plan=name, pilots=trials, conversions=4 * trials, phase=selected,
                   shift_us=SHIFTS[selected], possible=' '.join(map(str, possible)),
                   choices=len(possible), nominal=nominal['upper'], worst=worst,
                   nominal_pass=nominal['served'], served=int(all(records[index]['served'] for index in possible)),
                   correct=nominal['correct'], realized=nominal['realized'])


def diagnostic(replayed):
    groups = defaultdict(list)
    for row, installed, _ in replayed:
        groups[row['level'], row['fixture']].append((row, installed))
    for (level, fixture), entries in groups.items():
        ordered = sorted(entries, key=lambda item: item[0]['phase'])
        rows = [entry[0] for entry in ordered]
        if [row['phase'] for row in rows] != list(range(len(SHIFTS))):
            raise ValueError('missing calibration phase')
        oracle = preferable(rows)
        for result in selections(rows, np.stack([entry[1] for entry in ordered])):
            yield dict(level=level, fixture=fixture, oracle_us=oracle['shift_us'],
                       oracle=oracle['upper'], oracle_pass=oracle['served'], **result)