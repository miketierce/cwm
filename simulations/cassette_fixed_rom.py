"""R119. Compile symbol resonances into side lengths, with no per-key drive settings."""

import numpy as np

from simulations.chladni_plates import plate_eigenfrequency


TONES = 72000. + 1000. * np.arange(65)
THICKNESS = 100e-6
YOUNG = 72e9
DENSITY = 2200.
POISSON = .17
DRIVE = .004
WINDOW = .001
SLOT = .004568
REFERENCE_Q = 300.
THRESHOLD = .5
ALLOWANCE = .02


def fundamental(side_m, thickness_m=THICKNESS):
    rigidity = YOUNG * thickness_m ** 3 / (12 * (1 - POISSON ** 2))
    return plate_eigenfrequency(1, 1, side_m, side_m, rigidity, DENSITY * thickness_m)


def drawings():
    ideal = np.sqrt(fundamental(1.) / TONES)
    return np.rint(ideal * 1e6).astype(int)


def mode_response(omega, quality):
    """Real unit cosine to velocity, and the residual bound for any prior tone train."""
    angular = 2 * np.pi * TONES
    decay = omega / (2 * quality)
    pole = -decay + 1j * np.sqrt(omega ** 2 - decay ** 2)
    residue = pole / (pole - pole.conj())
    positive = residue / (2 * (1j * angular - pole))
    negative = residue / (2 * (-1j * angular - pole))
    transient = positive + negative
    end = np.exp(pole * DRIVE)
    difference = (end - np.exp(pole * (DRIVE - WINDOW))) / WINDOW
    upper = difference / (pole - 1j * angular)
    lower = difference.conj() / (pole.conj() - 1j * angular)
    current = 2 * (positive + negative.conj() - transient * upper - transient.conj() * lower)
    previous = abs(transient * (1 - end)).max(axis=-1, keepdims=True)
    previous *= np.exp(-decay * (SLOT - DRIVE)) / -np.expm1(-decay * SLOT)
    return current, 2 * previous * (abs(upper) + abs(lower))


def response(sides_um, thickness_um=100., quality=REFERENCE_Q, rotary=False, added_mass=0.):
    """Detector phasors and magnitude error bounds indexed by physical part, then query ID."""
    sides = np.asarray(sides_um, dtype=float).reshape(-1, 1) * 1e-6
    thickness = thickness_um * 1e-6
    if not np.isfinite(sides).all() or np.any(sides <= 0) or not (thickness > 0 and quality >= 1 and added_mass >= 0):
        raise ValueError('invalid resonator')
    natural = 2 * np.pi * fundamental(sides, thickness)
    scale = 2 * np.pi * fundamental(1.) * THICKNESS / (REFERENCE_Q * thickness * sides ** 2)
    phasor = np.zeros((len(sides), len(TONES)), complex)
    residual = np.zeros_like(phasor.real)
    inertia = (np.pi * thickness / sides) ** 2 / 6 if rotary else 0.
    modes = range(1, 10, 2)
    for horizontal in modes:
        for vertical in range(1, horizontal + 1, 2):
            ratio = (horizontal ** 2 + vertical ** 2) / 2
            mass = 1 + added_mass + ratio * inertia
            multiplicity = 1 if horizontal == vertical else 2
            overlap = multiplicity / (horizontal * vertical) ** 2
            current, memory = mode_response(natural * ratio / np.sqrt(mass), quality)
            phasor += current * (overlap / mass)
            residual += memory * (overlap / mass)
    omitted = (np.pi ** 2 / 8) ** 2 - sum(1 / index ** 2 for index in modes) ** 2
    first_missing = (11 ** 2 + 1) / 2
    minimum = natural * first_missing / np.sqrt(1 + added_mass + first_missing * inertia)
    gap = minimum * np.sqrt(1 - .25 / quality ** 2) - 2 * np.pi * TONES.max()
    if (gap <= 0).any():
        raise ValueError('unmodeled resonances in the query band')
    tail = omitted / gap * (6 + 8 / -np.expm1(-minimum * SLOT / (2 * quality)))
    return phasor * scale, (residual + tail) * scale


def levels(sides_um, **conditions):
    field, bound = response(sides_um, **conditions)
    amplitude = abs(field)
    return amplitude, .9 * (amplitude - bound) - ALLOWANCE, 1.1 * (amplitude + bound) + ALLOWANCE


def recognition(counts, straps, fallback):
    return np.where(counts == 1, straps, fallback)


def matches(wiring, straps, detectors):
    """Exhaust the three common buses. Each row sees only three threshold outputs."""
    size = len(TONES)
    counts = np.zeros((size, size, size), dtype=np.int16)
    outputs = np.zeros_like(counts, dtype=np.uint8)
    if detectors.all():
        counts.fill(len(straps))
        if len(straps) == 1:
            outputs.fill(straps[0])
    else:
        signals = [np.flatnonzero(row) for row in detectors]
        for ports, value in zip(wiring, straps):
            active = np.ix_(*(signals[port] for port in ports))
            counts[active] += 1
            outputs[active] = value
    return counts.ravel(), outputs.ravel()


def evaluate_bank(sides, straps, fallback, transfer, threshold=THRESHOLD):
    """A transfer sees dimensions only, not which commands the compiler intended."""
    if sides.shape != (len(straps), 3) or len(straps) == 0:
        raise ValueError('expected three plate drawings and one output strap per row')
    parts, inverse = np.unique(sides.ravel(), return_inverse=True)
    wiring = inverse.reshape(sides.shape)
    amplitude, low, high = transfer(parts)
    counts, outputs = matches(wiring, straps, amplitude > threshold)
    certain, stable = matches(wiring, straps, low > threshold)
    possible, _ = matches(wiring, straps, high >= threshold)
    result = recognition(counts, outputs, fallback)
    fixed = (possible == 0) | (certain >= 2) | ((certain == 1) & (possible == 1))
    guaranteed = recognition(certain, stable, fallback)
    return result, counts, guaranteed, fixed, possible