"""R195. Early and late power tests on a full-length, continuously driven burst."""

import numpy as np

from simulations.cassette_chord import GRID_STEPS, LIMIT, SCALE, electrical_modes, power_history, power_terms
from simulations.cassette_delay_compare import HIGH, LOW, average
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, REFERENCE_Q, SLOT, TONES, WINDOW, drawings
from simulations.cassette_joint_rom import OMEGA, SPRING, junction
from simulations.cassette_level import required_max


LATE = DRIVE - WINDOW
EARLY = LATE - WINDOW - 2e-6
ANGULAR = 2j * np.pi * TONES


def aperture(model, start):
    """Express the earlier aperture in R166 coordinates, including the release envelope."""
    if not 0 <= start <= LATE:
        raise ValueError('read must fit inside the drive')
    rates, forced, free = model
    shift = LATE - start
    return rates, forced, free * np.exp((ANGULAR - rates[:, None]) * shift)


def histories(start):
    limits = []
    for frequency in TONES:
        model = aperture(electrical_modes(frequency), start)
        limits.append(power_history(model, power_terms(model)))
    return np.array(limits)


def wired_bank(ids):
    rates, _, free = electrical_modes(TONES[ids])
    return ids, 1, rates, np.repeat(np.eye(len(ids)), 2, axis=1), -free


def star_response(ids):
    """Independent nodal calculation: branch voltages for a unit normalized current input."""
    sides = drawings()[ids]
    padded = np.resize(sides, max(3, len(sides)))
    mass, damping, stiffness = junction(padded[None], spring=0., quality=300.)
    rate = ANGULAR[:, None] / OMEGA
    ground = (rate * mass[0] + damping[0] + stiffness[0].diagonal() / rate)[:, :len(ids)]
    coupling = SPRING / (REFERENCE_Q * rate)
    divider = coupling / (coupling + ground)
    input_current = 1 / REFERENCE_Q
    source_voltage = input_current / (ground * divider).sum(axis=1)
    return source_voltage[:, None] * divider


def certificate(model, selected, legal, start, prior=None):
    """Separate at least one member from none, even with fewer than four legal rivals."""
    if not selected.any() or (selected & ~legal).any() or not (legal & ~selected).any():
        raise ValueError('both outcomes must be admissible')
    plant = aperture(model, start)
    terms = power_terms(plant)
    symmetric, hermitian, _, _ = terms
    carry = power_history(plant, terms) if prior is None else prior[selected].sum(axis=0)
    cross = abs(hermitian) + abs(symmetric)
    np.fill_diagonal(cross, 0.)
    center = hermitian.diagonal().real
    diagonal = abs(symmetric.diagonal())
    ordinary = legal & ~selected
    weak, strong = SCALE * LOW, SCALE * HIGH
    minimum = center - diagonal - np.sort(cross[:, legal], axis=1)[:, -(LIMIT - 1):].sum(axis=1)
    maximum = center + diagonal + np.sort(cross[:, ordinary], axis=1)[:, -(LIMIT - 1):].sum(axis=1)
    low = np.minimum(weak ** 2 * minimum, strong ** 2 * minimum) - strong * carry
    high = np.maximum(weak ** 2 * maximum, strong ** 2 * maximum) + strong * carry
    present = -required_max(-low, legal, selected) - ALLOWANCE
    absent = required_max(high, ordinary, None) + ALLOWANCE
    gate = np.rint(GRID_STEPS * (absent + present) / 2) / GRID_STEPS
    stop = (np.floor(GRID_STEPS * absent) + 1) / GRID_STEPS
    return dict(present=present, absent=absent, gate=gate, stop=stop, margin=min(gate - absent, present - gate),
                certified=absent < gate < present, prior=carry[legal].max())


def window_terms(rates, start):
    plus, minus = rates + ANGULAR[:, None], rates - ANGULAR[:, None]
    return average(plus) * np.exp(plus * (start - LATE)), average(minus) * np.exp(minus * (start - LATE))


def singleton_work(tile, start):
    """Unit cosine from rest: only the transient part depends on the window start."""
    _, count, rates, residues, response = tile
    positive, negative = window_terms(rates, start)
    return ((response.T * (1 - positive - negative)) @ residues.T).real / count


def trajectory(tile, time, slots, waves, enabled=None):
    """Retain launch states once; a later read never conditions the release on a decision."""
    ids, count, rates, residues, response = tile
    if waves.shape != (len(slots), len(time)) or (np.diff(slots) <= 0).any():
        raise ValueError('expected one real voltage record per chronological launch')
    if enabled is not None and (enabled.shape != (len(slots), len(ids)) or count != 1 or len(ids) != len(TONES)):
        raise ValueError('can switch only individual electrical branches')
    interpolation = 2 * np.exp(-ANGULAR[:, None] * time) / len(time)
    drive = waves @ interpolation.T
    forced = drive @ response.T
    if enabled is not None:
        forced *= np.repeat(enabled, 2, axis=1)
    coast = np.exp(rates * SLOT)
    release = -np.expm1(rates * DRIVE) * np.exp(rates * (SLOT - DRIVE))
    initial = np.empty_like(forced)
    state = np.zeros_like(rates)
    for tick, slot in enumerate(slots):
        if tick:
            state *= coast ** (slot - slots[tick - 1] - 1)
        initial[tick] = state
        state = coast * state + release * forced[tick]

    def measure(start, active, weights):
        if not 0 <= start <= LATE:
            raise ValueError('aperture outside burst')
        voltage = drive[active]
        harmonic = abs(voltage) ** 2 @ response.T
        positive, negative = window_terms(rates, start)
        terminal = voltage @ positive + voltage.conj() @ negative
        signal = harmonic + (initial[active] - forced[active]) * terminal
        if enabled is not None:
            signal *= np.repeat(enabled[active], 2, axis=1)
        return (signal @ (weights @ residues).T).real / count

    return measure