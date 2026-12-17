"""R395. Exact four-coordinate recovery cost with arbitrary other ages."""

from itertools import combinations

import numpy as np

from analysis.cassette_cyclefold_reader import GRID
from analysis.cassette_cyclefold_running import score
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import ERROR, adc
from analysis.cassette_thirdlook_depth import STRENGTHS, diagonal
from analysis.cassette_thirdlook_walk import AGES, compile_windows, impulse, layout
from simulations.cassette_cyclefold import LAPS


QUARTETS = np.array(list(combinations(GRID, 4)))


def quartets(matrix, extra):
    for start in range(0, len(QUARTETS), 256):
        picks = QUARTETS[start:start + 256]
        observations = matrix[picks]
        desired, earlier = observations[:, :, :4], observations[:, :, 4:]
        _, singular, right = np.linalg.svd(desired, full_matrices=False)
        direction = right[:, -1] / abs(right[:, -1]).max(axis=1)[:, None]
        null = abs((desired @ direction[..., None])[:, :, 0]).max(axis=1) <= ERROR * (1 - 1e-8)
        inverse = np.zeros_like(desired)
        inverse[~null] = np.linalg.inv(desired[~null])
        leaked = inverse @ earlier
        gain = abs(inverse).sum(axis=-1)
        cost = abs(leaked).sum(axis=-1) + ERROR * gain
        worst = cost.argmax(axis=1)
        indices = (np.arange(len(picks)), worst)
        amplitudes = np.sign(leaked[indices])
        residual = ERROR * np.sign(inverse[indices])
        recent = -(inverse @ (earlier @ amplitudes[..., None] + residual[..., None]))[:, :, 0]
        recent[null] = direction[null]
        histories = np.column_stack((recent, amplitudes))
        observed = (observations @ histories[..., None])[:, :, 0]
        normalization = np.maximum.reduce((np.ones(len(picks)), abs(histories).max(axis=1),
                                           abs(observed).max(axis=1) / ERROR))
        histories *= ((1 - 1e-8) / normalization)[:, None]
        values = (observations @ histories[..., None])[:, :, 0]
        codes = adc(values - np.clip(values, -NOISE, NOISE))
        lower = abs(histories[:, :4]).max(axis=1)
        target = np.where(null, 1., np.minimum(cost.max(axis=1), 1.))
        upper = np.where(null, 1., np.minimum((cost + extra * gain).max(axis=1), 1.))
        if (codes.any() or abs(histories).max() > 1. or not np.isfinite(upper).all()
                or abs(lower - target).max() > 1e-6):
            raise ValueError('invalid four-time ambiguity')
        for index, chosen in enumerate(picks):
            yield dict(indices=' '.join(map(str, chosen)), last=chosen[-1], null=int(null[index]),
                       smallest=singular[index, -1], lower=lower[index], numerical=target[index],
                       upper=upper[index], passed=int(upper[index] <= TOLERANCE),
                       impossible=int(lower[index] > TOLERANCE)), histories[index]


def rank(row):
    indices = tuple(map(int, row['indices'].split()))
    return row['upper'], max(indices), indices


def additions(matrix, extra, initial):
    previous = tuple(map(int, initial['indices'].split()))
    for count in (4, 5, 6, 7, 8, len(GRID)):
        if count == len(GRID):
            options = [GRID]
        elif count == 4:
            options = [previous]
        else:
            options = [tuple(sorted((*previous, index))) for index in GRID if index not in previous]
        entries = []
        for indices in options:
            values, fit = score(matrix[list(indices)], STRENGTHS, extra, 0.)
            entries.append((dict(reads=count, indices=' '.join(map(str, indices)), **values), fit))
        selected, _ = min(entries, key=lambda entry: rank(entry[0]))
        if count == 4 and abs(initial['numerical'] - selected['numerical']) > 1e-6:
            raise ValueError('square bound disagrees with full LP')
        previous = tuple(map(int, selected['indices'].split()))
        for row, fit in entries:
            yield dict(selected=int(row is selected), **row), fit


def search(matrix, extra):
    rows, examples = zip(*quartets(matrix, extra))
    best = min(rows, key=rank)
    candidates = list(additions(matrix, extra, best))
    return rows, np.stack(examples), candidates


def screen(matrix, extra):
    costs = []
    for start in range(0, len(QUARTETS), 512):
        selected = matrix[QUARTETS[start:start + 512]]
        left, older = selected[:, :, :4], selected[:, :, 4:]
        _, singular, right = np.linalg.svd(left, full_matrices=False)
        weak = singular[:, -1] <= ERROR * abs(right[:, -1]).max(axis=1) * (1 - 1e-8)
        inverse = np.linalg.inv(left[~weak])
        leakage = abs(inverse @ older[~weak]).sum(axis=2)
        values = leakage + abs(inverse).sum(axis=2) * (ERROR + extra)
        scores = np.ones(len(selected))
        scores[~weak] = np.minimum(1., values.max(axis=1))
        costs.append(scores)
    all_scores = np.concatenate(costs)
    index = np.lexsort((np.arange(len(QUARTETS)), QUARTETS[:, -1], all_scores))[0]
    return QUARTETS[index], all_scores[index], int((all_scores <= TOLERANCE).sum())


def forget(configurations):
    for index, (row, _, _, values) in enumerate(configurations):
        parameters = row['slip'], row['first'], row['loss']
        chosen, bound, passes = screen(values, row['extra'])
        if values.shape[1] == LAPS:
            matrix, span, extra = values, row['span'], row['extra']
        else:
            matrix, span, extra = impulse(layout(*parameters), full=True)
        selected = matrix[chosen]
        result, fit = score(selected, STRENGTHS, extra, 0.)
        worst = int((fit.upper + extra * abs(fit.inverse).sum(axis=1)).argmax())
        influence = fit.inverse @ selected
        recent = abs(influence[:, :4] - np.eye(4)).sum(axis=1)
        old = abs(influence[:, 4:]).sum(axis=1)
        electronics = (ERROR + extra) * abs(fit.inverse).sum(axis=1)
        if abs(result['upper'] - bound) > 1e-5:
            raise ValueError('screen disagrees with complete signed recovery')
        _, _, binary = compile_windows(matrix, span, extra)
        diagonals = list(diagonal(matrix[binary.picks], extra)) if len(np.unique(binary.picks)) == len(AGES) else []
        yield dict(index=index, slip=row['slip'], first=row['first'], loss=row['loss'],
                   indices=' '.join(map(str, chosen)), last=chosen[-1], screen=bound, count=passes,
                   span=span, extra=extra, worst=worst, recent=recent[worst], old=old[worst],
                   electronics=electronics[worst], diagonal=max((item['upper'] for item in diagonals), default=None),
                   **result), selected, fit


def nominate(entries):
    return min(entries, key=lambda row: (row['upper'], row['loss'], row['last'], row['index']))