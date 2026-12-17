"""R383. Exact simplification on the entire signed two-word receiver domain."""

import numpy as np

from analysis.cassette_cyclefold_threshold import CODES
from analysis.cassette_cyclefold_windows import LENGTH


DOMAIN = np.arange(-CODES, CODES + 1, dtype=np.int64)


def blocks():
    for start in range(0, len(DOMAIN), 64):
        first = DOMAIN[start:start + 64]
        yield np.column_stack((np.repeat(first, len(DOMAIN)), np.tile(DOMAIN, len(first))))


def rejection_masks(rule):
    if rule.directions.shape[1] != 2 or len(rule.thresholds) > 63:
        raise ValueError('expected a two-word bank of at most 63 tests')
    patterns = {}
    for codes in blocks():
        samples = codes / CODES
        mask = np.zeros(len(codes), dtype=np.int64)
        for index, (direction, threshold) in enumerate(zip(rule.directions, rule.thresholds)):
            mask |= (samples @ direction <= threshold).astype(np.int64) << index
        values, examples = np.unique(mask, return_index=True)
        for value, index in zip(values, examples):
            patterns.setdefault(int(value), tuple(map(int, codes[index])))
    return patterns


def retain(count, patterns):
    active = (1 << count) - 1
    for index in reversed(range(count)):
        bit = 1 << index
        if not any(value & active == bit for value in patterns):
            active ^= bit
    return {index: next(example for value, example in patterns.items() if value & active == 1 << index)
            for index in range(count) if active & (1 << index)}


def integer(direction, threshold):
    major = int(abs(direction).argmax())
    orient = int(np.sign(direction[major]))
    if not orient:
        raise ValueError('empty half-space')
    normal = direction[1 - major] / abs(direction[major])
    intercept = CODES * threshold / abs(direction[major])
    boundary = np.floor(intercept - normal * DOMAIN).astype(np.int64)
    boundary = np.clip(boundary, -CODES - 1, CODES)
    rejected = boundary >= -CODES
    accepted = boundary < CODES
    for bits in range(41):
        unit = 1 << bits
        factor = int(np.rint(unit * normal))
        limit = unit * boundary + factor * DOMAIN
        low = int(limit[rejected].max())
        high = int(limit[accepted].min()) + unit
        if low < high:
            pair = (orient * unit, factor) if major == 0 else (factor, orient * unit)
            width = (CODES * (unit + abs(factor))).bit_length() + 1
            return dict(major=major, bits=bits, first=pair[0], second=pair[1], threshold=low, width=width,
                        multiplies=int(factor != 0))
    raise ValueError('no exact integer representation')


def positive(codes, bank):
    decision = np.ones(len(codes), bool)
    for row in bank:
        score = row['first'] * codes[:, 0] + row['second'] * codes[:, 1]
        decision &= score > row['threshold']
    return decision


def compile_bank(name, rule):
    patterns = rejection_masks(rule)
    required = retain(len(rule.thresholds), patterns)
    bank = []
    for index, (first, second) in required.items():
        coefficients = integer(rule.directions[index], rule.thresholds[index])
        bank.append(dict(plan=name, test=index, witness0=first, witness1=second, **coefficients))
    total = passed = 0
    for codes in blocks():
        original = np.all((codes / CODES) @ rule.directions.T > rule.thresholds, axis=1)
        equivalent = positive(codes, bank)
        if not np.array_equal(original, equivalent):
            raise ValueError('changed decision on the digital input domain')
        total += len(codes)
        passed += int(equivalent.sum())
    for index, row in enumerate(bank):
        witness = np.array([[row['witness0'], row['witness1']]], dtype=np.int64)
        if positive(witness, bank)[0] or not positive(witness, bank[:index] + bank[index + 1:])[0]:
            raise ValueError('missing deletion witness')
    return dict(plan=name, length=LENGTH, inputs=total, positive=passed, patterns=len(patterns),
                original=len(rule.thresholds), retained=len(bank), multiplies=sum(row['multiplies'] for row in bank),
                width=max(row['width'] for row in bank)), bank