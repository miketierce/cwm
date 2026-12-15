"""R151. A past burst coasts in a slow region while a new tone drives a fast one."""

import numpy as np

from simulations.cassette_delay_compare import HIGH, LEVEL, LOW, average, tails
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW
from simulations.cassette_joint_rom import REFERENCE_HZ


SLOW = 600.
FAST = 150.
LAG = 9
CALL = .001
TAP = 1 / (4 * REFERENCE_HZ)


def release(model):
    """Free modal amplitudes immediately after a unit, integer-cycle burst."""
    if not np.allclose(TONES * DRIVE, np.rint(TONES * DRIVE), atol=1e-10, rtol=0):
        raise ValueError('integer cycles required')
    rates, _, free = model
    return free * np.expm1(rates[:, None] * DRIVE)


def retained(model, separation):
    """Modal state at the start of the *new* drive, not at the observation aperture."""
    if separation < DRIVE:
        raise ValueError('overlapping reference and query bursts')
    rates = model[0]
    return release(model) * np.exp(rates[:, None] * (separation - DRIVE))


def reference_motion(model, separation, times):
    return retained(model, separation).T @ np.exp(model[0][:, None] * times)


def evidence(model, separation):
    """Upper bound on the old tone's sqrt(2) RMS for any phase, now or at any later read."""
    state = retained(model, separation)
    envelope = np.exp(model[0].real * (DRIVE - WINDOW))
    return np.sqrt(2.) * HIGH * (envelope @ abs(state))


def inner(left_rates, left, right_rates, right):
    """Twice the aperture mean of products of real velocity waveforms."""
    plus = average(left_rates[:, None] + right_rates)
    minus = average(left_rates[:, None] + right_rates.conj())
    return (left.T @ (plus @ right + minus @ right.conj())).real


def driven(model):
    rates, forced, free = model
    return np.r_[2j * np.pi * TONES, rates], np.vstack((np.diag(forced), free))


def pair_terms(slow, fast, separation):
    """Old tone on rows, current tone on columns. Never reconstruct a reference from an ID."""
    rates = slow[0]
    state = retained(slow, separation)
    spectrum, active = driven(fast)
    old = inner(rates, state, rates, state).diagonal()
    new = inner(spectrum, active, spectrum, active).diagonal()
    overlap = inner(rates, state, spectrum, active)
    return old, new, overlap


def residual(terms, weight=1.):
    old, new, overlap = terms
    power = weight ** 2 * old[:, None] + new - 2 * weight * overlap
    return np.sqrt(np.maximum(0., power))


def swap(terms):
    """Half of the crossed-minus-matched power difference at unit reference gain."""
    overlap = terms[2]
    return overlap.diagonal()[:, None] + overlap.diagonal() - overlap - overlap.T


class Regions:
    """Independent copies of one mechanical layout, in parallel across cold streams."""

    def __init__(self, model, stores, batch):
        rates, self.forced, self.free = model
        self.state = np.zeros((stores, batch, len(rates)), complex)
        self.coast = np.exp(rates * SLOT)
        self.stopped = (release(model) * np.exp(rates[:, None] * (SLOT - DRIVE))).T
        self.wait = np.exp(rates * CALL)

    def active(self, symbols, amplitudes):
        result = np.zeros((len(symbols), len(TONES) + self.state.shape[-1]), complex)
        result[np.arange(len(symbols)), symbols] = amplitudes * self.forced[symbols]
        result[:, len(TONES):] = self.state[0] + amplitudes[:, None] * self.free[:, symbols].T
        return result

    def advance(self, port, symbols, amplitudes, waiting):
        self.state *= self.coast
        self.state[port] += amplitudes[:, None] * self.stopped[symbols]
        self.state[:, waiting] *= self.wait


def stream_basis(model, symbols, width, amplitudes, stores=1, lag=LAG, waits=None):
    """One shared driven region, or isolated coasting reads from a rotating set."""
    if lag < 1 or (stores != 1 and stores <= lag):
        raise ValueError('old read must not overlap a write to the same region')
    if waits is None:
        waits = np.arange(len(symbols)) + 1 >= width
    if len(waits) != len(symbols):
        raise ValueError('missing service slots')
    bank = Regions(model, stores, 1)
    results = np.zeros((len(symbols), len(TONES) + len(model[0])), complex)
    for tick in range(len(symbols)):
        ids = symbols[tick:tick + 1]
        drives = amplitudes[ids]
        if stores == 1:
            results[tick] = bank.active(ids, drives)[0]
        elif tick >= lag:
            results[tick, len(TONES):] = bank.state[(tick - lag) % stores, 0]
        bank.advance(tick % stores, ids, drives, waits[tick:tick + 1])
    return results


def read_matrices(fast, slow):
    rates = np.r_[2j * np.pi * TONES, fast[0], slow[0]]
    return kernel(rates, rates)


def difference(matrices, active, reference):
    """Subtract the actual simultaneous fields, with distinct modal frequencies."""
    size = len(TONES)
    basis = np.column_stack((active[:, :size] - reference[:, :size], active[:, size:], -reference[:, size:]))
    power = dot(basis, apply_kernel(matrices, basis))
    return np.sqrt(np.maximum(power, 0.))


def projection(old_power, first_power, second_power, between, first, second):
    """Old-wave fraction in the measured two-tap subspace. NaN means no usable reading."""
    small = (first_power + second_power - np.hypot(first_power - second_power, 2 * between)) / 2
    valid = (old_power > ALLOWANCE ** 2) & (small > 2 * ALLOWANCE ** 2)
    numerator = second_power * first ** 2 - 2 * between * first * second + first_power * second ** 2
    denominator = old_power * (first_power * second_power - between ** 2)
    ratio = np.divide(numerator, denominator, where=valid, out=np.full_like(numerator, np.nan, dtype=float))
    return np.sqrt(np.clip(ratio, 0., 1.))


def current_basis(fast):
    if fast is None:
        spectrum, active = 2j * np.pi * TONES, np.eye(len(TONES))
    else:
        spectrum, active = driven(fast)
        active *= len(TONES)
    return spectrum, active, active * np.exp(-spectrum[:, None] * TAP)


def compare_phase(slow, fast, separation):
    rates = slow[0]
    state = len(TONES) * retained(slow, separation)
    spectrum, now, delayed = current_basis(fast)
    old_power = inner(rates, state, rates, state).diagonal()[:, None]
    first_power = inner(spectrum, now, spectrum, now).diagonal()
    second_power = inner(spectrum, delayed, spectrum, delayed).diagonal()
    between = inner(spectrum, now, spectrum, delayed).diagonal()
    first = inner(rates, state, spectrum, now)
    second = inner(rates, state, spectrum, delayed)
    score = projection(old_power, first_power, second_power, between, first, second)
    single = np.where(old_power > ALLOWANCE ** 2, abs(first) / np.sqrt(old_power * first_power), np.nan)
    return single, score


def carry_limit(model, separation, stride):
    """First prior release plus any train spaced at least stride slots apart."""
    ratio = -np.expm1(model[0].real.max() * stride * SLOT)
    return len(TONES) * evidence(model, separation).max() / ratio


def old_space(slow, separation):
    """Principal cosines between any released quadrature pair and each ideal tone plane."""
    size = len(TONES)
    witness = len(TONES) * retained(slow, separation)
    plane = np.column_stack((witness, 1j * witness))
    gram = inner(slow[0], plane, slow[0], plane)
    indices = np.arange(size)[:, None] + np.array([0, size])
    metric = gram[indices[:, :, None], indices[:, None, :]]
    source = np.eye(size)
    cross = inner(slow[0], plane, 2j * np.pi * TONES, np.column_stack((source, 1j * source)))
    cross = cross.reshape(2, size, 2, size).transpose(1, 3, 0, 2)
    whitened = np.linalg.solve(np.linalg.cholesky(metric)[:, None], cross)
    cosines = np.clip(np.linalg.svd(whitened, compute_uv=False), 0., 1.)
    return np.sqrt(np.linalg.eigvalsh(metric)[:, 0]), cosines


def geometry(slow, fast, separation, history):
    """Audit only: worst perturbation of the reference and the two-dimensional current space."""
    old_min, cosines = old_space(slow, separation)
    old_error = ALLOWANCE
    if history:
        old_error += carry_limit(slow, separation + 2 * SLOT, 2)
    old_angle = np.arcsin(np.minimum(1., old_error / (LOW * old_min)))
    old_floor = LOW * old_min - old_error

    magnitude = np.ones(len(TONES)) if fast is None else len(TONES) * abs(fast[1])
    minimum = magnitude * np.sqrt(1 - abs(np.cos(2 * np.pi * TONES * TAP)))
    errors = []
    for shift in (0., TAP):
        error = ALLOWANCE
        transient = 0.
        if fast is not None:
            rates, forced, free = fast
            shifted = (rates, forced, free * np.exp(-rates[:, None] * shift))
            transient = len(TONES) * tails(shifted)[0]
            if history:
                error += carry_limit(fast, separation - shift, 1)
        errors.append(transient + error / LOW)
    deviation = np.hypot(*errors)
    fast_angle = np.arcsin(np.minimum(1., deviation / minimum))
    fast_floor = LOW * (minimum - deviation)
    return cosines, old_error, old_angle, old_floor, fast_angle, fast_floor


def phase_bounds(slow, fast, separation, history):
    cosines, _, old_angle, old_floor, fast_angle, fast_floor = geometry(slow, fast, separation, history)
    readable = (old_floor[:, None] > ALLOWANCE) & (fast_floor > np.sqrt(2.) * ALLOWANCE)
    angles = old_angle[:, None] + fast_angle
    lower = np.cos(np.minimum(np.pi / 2, np.arccos(cosines[:, :, 1]) + angles)) - ALLOWANCE
    upper = np.cos(np.maximum(0., np.arccos(cosines[:, :, 0]) - angles)) + ALLOWANCE
    return lower, upper, readable, old_floor, fast_floor


def strength_gate(slow, fast):
    """One threshold for either spacing. Only a strong slow trace can authorize reuse."""
    wrong = ~np.eye(len(TONES), dtype=bool)
    cases = []
    for separation in (SLOT, SLOT + CALL):
        cosines, disturbance, _, _, tilt, minimum = geometry(slow, fast, separation, True)
        angle = (np.arccos(cosines[:, :, 0]) - tilt)[wrong].min()
        room = angle - np.arccos(LEVEL - ALLOWANCE)
        if room <= 0 or minimum.min() <= np.sqrt(2.) * ALLOWANCE:
            raise ValueError('no guaranteed strength threshold')
        cases.append(dict(separation_ms=separation * 1000, disturbance=disturbance, angle=angle,
                          room=room, required=disturbance / np.sin(room)))
    threshold = np.ceil(2048 * (max(item['required'] for item in cases) + ALLOWANCE)) / 2048
    if threshold >= 2.:
        raise ValueError('threshold exceeds the reference range')
    safe = np.ones(len(TONES), bool)
    for case, separation in zip(cases, (SLOT, SLOT + CALL)):
        lower, _, valid, old, _ = phase_bounds(slow, fast, separation, True)
        guaranteed = valid.diagonal() & (lower.diagonal() > LEVEL) & (old - ALLOWANCE > threshold)
        safe &= guaranteed
        worst_angle = case['angle'] - np.arcsin(case['disturbance'] / (threshold - ALLOWANCE))
        case.update(level=threshold, worst_wrong=np.cos(worst_angle) + ALLOWANCE, guaranteed=guaranteed.sum())
        if case['worst_wrong'] > LEVEL:
            raise ValueError('nonmember can clear the read enable')
    return threshold, safe, cases


def kernel(left, right):
    return average(left[:, None] + right), average(left[:, None] + right.conj())


def apply_kernel(matrices, basis):
    plus, minus = matrices
    return basis @ plus.T + basis.conj() @ minus.T


def dot(left, right):
    return (left * right).sum(axis=1).real


def paired_projection(matrices, old, now, delayed, minimum=ALLOWANCE):
    slow, current, mixed = matrices
    fast_now = apply_kernel(current, now)
    fast_delayed = apply_kernel(current, delayed)
    prior = apply_kernel(mixed, old)
    power = dot(old, apply_kernel(slow, old))
    scores = projection(power, dot(now, fast_now), dot(delayed, fast_delayed),
                        dot(now, fast_delayed), dot(now, prior), dot(delayed, prior))
    return np.where(power > minimum ** 2, scores, np.nan)


def writer(slow, fast, symbols, width, first, second, error=0., gate=None):
    """Advance each block by one observed ID. Only a target call inserts the additional wait."""
    count, length = symbols.shape
    store = Regions(slow, 2, count)
    reader = Regions(fast, 1, count) if fast is not None else None
    spectrum, direct, _ = current_basis(fast)
    delay = np.exp(-spectrum * TAP)
    matrices = kernel(slow[0], slow[0]), kernel(spectrum, spectrum), kernel(spectrum, slow[0])
    scores = np.full((count, length - 1), np.nan)
    reuse = np.zeros((count, length - width + 1), bool)
    runs = np.zeros(count, int)
    minimum = ALLOWANCE if gate is None else gate - error
    for tick, ids in enumerate(symbols.T):
        if tick:
            previous = len(TONES) * store.state[(tick - 1) % 2]
            if reader is None:
                active = direct[:, ids].T * second[ids, None]
            else:
                active = len(TONES) * reader.active(ids, second[ids])
            score = paired_projection(matrices, previous, active, active * delay, minimum) + error
            scores[:, tick - 1] = score
            runs = np.where(score > LEVEL, runs + 1, 0)
        waiting = np.zeros(count, bool)
        if tick + 1 >= width:
            reuse[:, tick + 1 - width] = runs >= width
            waiting = runs < width
        store.advance(tick % 2, ids, first[ids], waiting)
        if reader is not None:
            reader.advance(0, ids, second[ids], waiting)
    return scores, reuse