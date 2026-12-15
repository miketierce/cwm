"""R165. One passive collector for a model-specific set of simultaneous tones."""

import numpy as np

from simulations.cassette_delay_compare import HIGH, LOW, average, motion, tails
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW, drawings
from simulations.cassette_joint_rom import OMEGA
from simulations.cassette_magnitude import modes


LIMIT = 4
SCALE = .5
GRID_STEPS = 2048
COMMON_GATE = 225 / GRID_STEPS


def parts(selected):
    ids = np.flatnonzero(selected)
    if not len(ids):
        raise ValueError('an empty exception set needs no pickup')
    return drawings()[np.tile(ids, (3 + len(ids) - 1) // len(ids))]


def junction_model(selected, quality, **conditions):
    sides = parts(selected)
    poles, residues = modes(sides, [0] * len(sides), [1] * len(sides), quality=quality, **conditions)
    field = selected.sum() * residues[0, :, 0, None] / (2j * np.pi * TONES / OMEGA - poles[0, :, None])
    return OMEGA * poles[0], field.sum(axis=0), -field


def largest(values, permitted):
    ids = np.flatnonzero(permitted)
    return ids[np.argsort(-values[ids], kind='stable')[:LIMIT]]


def guard(model, selected, legal):
    if not selected.any() or (selected & ~legal).any() or not (legal & ~selected).any():
        raise ValueError('need legal inputs of both polarities')
    signal = abs(model[1])
    transient, history = tails(model)
    clean = legal & ~selected
    wanted = np.flatnonzero(selected)[signal[selected].argmin()]
    rivals = largest(signal, clean)
    present = SCALE * LOW * signal[wanted]
    absent = SCALE * HIGH * np.linalg.norm(signal[rivals])
    on_tail = SCALE * HIGH * transient[largest(transient, legal)].sum()
    off_tail = SCALE * HIGH * transient[largest(transient, clean)].sum()
    carry = history * (SCALE * LIMIT / 2)
    upper = absent + off_tail + carry + ALLOWANCE
    lower = present - on_tail - carry - ALLOWANCE
    gate = np.rint(GRID_STEPS * (upper + lower) / 2) / GRID_STEPS
    return dict(forced_lower=present, forced_upper=absent, on_tail=on_tail, off_tail=off_tail, carry=carry,
                absent_upper=upper, present_lower=lower, threshold=gate, certified=upper < gate < lower,
                margin=min(gate - upper, lower - gate)), wanted, rivals


def meter(model, ids, drives):
    """Exact twice-mean-square norm including all forced/free cross terms, from rest."""
    rates, forced, free = model
    spectrum = np.r_[2j * np.pi * TONES[ids], rates]
    amplitudes = np.r_[forced[ids] * drives, free[:, ids] @ drives]
    plus = average(spectrum[:, None] + spectrum)
    minus = average(spectrum[:, None] + spectrum.conj())
    power = (amplitudes @ (plus @ amplitudes + minus @ amplitudes.conj())).real
    return np.sqrt(max(0., power))


def integrate(model, ids, drives):
    nodes, weights = np.polynomial.legendre.leggauss(16)
    fractions = np.arange(128)[:, None] + (nodes + 1) / 2
    times = DRIVE - WINDOW + fractions.ravel() * (WINDOW / len(fractions))
    waves = (drives @ motion(model, times)[ids]).real.reshape(fractions.shape)
    return np.sqrt(np.mean(waves ** 2 @ weights))


def power_terms(model):
    """Matrices for twice the mean input times velocity; retain both real-signal sidebands."""
    rates, forced, free = model
    frequencies = 2j * np.pi * TONES[:, None]
    plus = average(rates + frequencies)
    minus = average(rates - frequencies)
    bilinear = plus @ free
    sesquilinear = minus @ free + np.diag(forced)
    symmetric = (bilinear + bilinear.T) / 2
    hermitian = (sesquilinear + sesquilinear.T.conj()) / 2
    return symmetric, hermitian, plus, minus


def released(model):
    rates, _, free = model
    return free * (np.expm1(rates * DRIVE) * np.exp(rates * (SLOT - DRIVE)))[:, None]


def work(terms, drives, prior):
    symmetric, hermitian, plus, minus = terms
    return (drives @ (symmetric @ drives + plus @ prior)
            + drives.conj() @ (hermitian @ drives + minus @ prior)).real


def largest_sum(values, count):
    return np.partition(values, -count, axis=-1)[..., -count:].sum(axis=-1)


def power_history(model, terms, copies=1):
    """Include an arbitrary four-tone release on every earlier use of this port."""
    rates = model[0]
    _, _, plus, minus = terms
    previous = released(model) * np.exp(rates * ((copies - 1) * SLOT))[:, None]
    first = abs(plus @ previous) + abs(minus @ previous)
    interval = rates.real * copies * SLOT
    later = abs(previous) * (np.exp(interval) / -np.expm1(interval))[:, None]
    return SCALE * HIGH * (largest_sum(first, LIMIT) + (abs(plus) + abs(minus)) @ largest_sum(later, LIMIT))


def power_guard(model, selected, legal, copies=1, *, branch_history=None):
    if copies not in (1, 2):
        raise ValueError('use one collector or an alternating pair')
    terms = power_terms(model)
    symmetric, hermitian, _, _ = terms
    history = power_history(model, terms, copies) if branch_history is None else branch_history
    center = hermitian.diagonal().real
    cross = abs(symmetric) + abs(hermitian)
    np.fill_diagonal(cross, 0.)
    clean = legal & ~selected
    weak, strong = SCALE * LOW, SCALE * HIGH
    lower = center - abs(symmetric.diagonal()) - largest_sum(cross[:, legal], LIMIT - 1)
    upper = center + abs(symmetric.diagonal()) + largest_sum(cross[:, clean], LIMIT - 1)
    on = np.minimum(weak ** 2 * lower, strong ** 2 * lower) - strong * history
    off = np.maximum(weak ** 2 * upper, strong ** 2 * upper) + strong * history
    absent = largest_sum(np.maximum(0., off[clean]), LIMIT)
    danger = np.where(legal, np.maximum(-on, 0.), 0.)
    others = np.where(np.eye(len(legal), dtype=bool)[selected], 0., danger)
    present = (on[selected] - largest_sum(others, LIMIT - 1)).min()
    gate = np.rint(GRID_STEPS * (absent + present) / 2) / GRID_STEPS
    margin = min(gate - absent, present - gate) - ALLOWANCE
    transient, older = tails(model)
    older *= np.exp(model[0].real.max() * ((copies - 1) * SLOT))
    peak_velocity = strong * (np.linalg.norm(abs(model[1])[largest(abs(model[1]), legal)])
                              + transient[largest(transient, legal)].sum()) + older * (SCALE * LIMIT / 2)
    extra = ALLOWANCE * (strong * np.sqrt(LIMIT) + peak_velocity + ALLOWANCE)
    return dict(absent_upper=absent + ALLOWANCE, present_lower=present - ALLOWANCE, threshold=gate,
                max_prior_coefficient=history.max(), margin=margin, certified=margin > 0,
                extra_error=extra, noisy_margin=margin - extra, noisy_certified=margin > extra)


def port_trace(model, time, slots, voltage):
    """Compose ideal in-band interpolation with the plant, then act only on real voltages."""
    if voltage.shape != (len(slots), len(time)) or (np.diff(slots) <= 0).any():
        raise ValueError('expected a voltage record per strictly increasing active slot')
    harmonic = 2 * np.exp(-2j * np.pi * TONES[:, None] * time) / len(time)
    symmetric, hermitian, plus, minus = power_terms(model)
    quadratic = ((harmonic.T @ symmetric + harmonic.T.conj() @ hermitian) @ harmonic).real
    prior_map = harmonic.T @ plus + harmonic.T.conj() @ minus
    injection = released(model) @ harmonic
    values = ((voltage @ quadratic) * voltage).sum(axis=1)
    state = np.zeros_like(model[0])
    coast = np.exp(model[0] * SLOT)
    for index, slot in enumerate(slots):
        if index:
            state *= coast ** (slot - slots[index - 1] - 1)
        values[index] += (voltage[index] @ prior_map @ state).real
        state = coast * state + injection @ voltage[index]
    return values


def electrical_modes(frequencies, quality=300.):
    """Admittance of parallel, uncoupled series resonators with unit peak response."""
    angular = 2 * np.pi * np.atleast_1d(frequencies)
    loss = angular / quality
    pole = -loss / 2 + 1j * np.sqrt(angular ** 2 - (loss / 2) ** 2)
    rates = np.column_stack((pole, pole.conj())).ravel()
    residue = loss * pole / (pole - pole.conj())
    weights = np.column_stack((residue, residue.conj())).ravel()
    field = weights[:, None] / (2j * np.pi * TONES - rates[:, None])
    return rates, field.sum(axis=0), -field


def electrical_history(frequencies):
    """Bound individually switched branches before combining their prior response."""
    bounds = []
    for frequency in frequencies:
        model = electrical_modes(frequency)
        bounds.append(power_history(model, power_terms(model)))
    return np.array(bounds)


def combined_guard(models, mask):
    """Independent linear ports have different prior excitations, even on one shared read."""
    rates, forced, free = zip(*models)
    combined = np.concatenate(rates), np.sum(forced, axis=0), np.vstack(free)
    prior = sum(power_history(model, power_terms(model)) for model in models)
    return power_guard(combined, mask, np.ones(len(TONES), bool), branch_history=prior)