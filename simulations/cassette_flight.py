"""R313. Propagation scales of the same thin plate used in the sensing studies."""

import numpy as np

from analysis.cassette_frame_sampling import RATE
from analysis.cassette_innovation import SENSORS
from simulations.cassette_fixed_rom import DENSITY, REFERENCE_Q, THICKNESS
from simulations.cassette_frame_null import FREQUENCY, basis
from simulations.cassette_frame_plate import CENTER, RIGIDITY, SIDE, orbit
from simulations.cassette_frame_transient import filter_modes


BETA = np.sqrt(RIGIDITY / (DENSITY * THICKNESS))
FAST = 2e8
NEAR = np.array([.021, .009])
FAR = SIDE - NEAR
PATHS = dict(pickup=np.linalg.norm(SENSORS[0] - CENTER[0]), mirror=np.linalg.norm(SENSORS[1] - SENSORS[0]),
             chord=np.linalg.norm(FAR - NEAR), edge=SIDE[1])
FREQUENCIES = (1500., 3000., 6000., 9000., 12000.)
OMEGA = 2 * np.pi * FREQUENCY
SLOT = 4. / RATE
LOBE = SLOT * OMEGA
END = 4 * SLOT
WAKE = END + 2. / RATE
READS = 30
DISTANCES = (6, 36, 72)


def dispersion(frequency):
    frequency = np.asarray(frequency, dtype=float)
    if not np.isfinite(frequency).all() or (frequency <= 0.).any():
        raise ValueError('positive finite frequencies required')
    angular = 2 * np.pi * frequency
    wavenumber = np.sqrt(angular / BETA)
    return wavenumber, angular / wavenumber, 2 * BETA * wavenumber


def scales():
    for path, length in PATHS.items():
        for frequency in FREQUENCIES:
            wavenumber, phase, group = dispersion(frequency)
            delay = length / group
            yield dict(path=path, mm=length * 1000., hz=frequency, wavelength_mm=2000. * np.pi / wavenumber,
                       phase_m_s=phase, group_m_s=group, delay_us=delay * 1e6, fast_ns=length / FAST * 1e9,
                       fast_km=delay * FAST / 1000., amplitude=np.exp(-np.pi * frequency * delay / REFERENCE_Q))


def plate(distance_mm, order=2, driver=NEAR, offset=(0., 0.)):
    pickup = NEAR + np.array([0., distance_mm * .001]) + offset
    return basis(order, receiver=np.asarray(driver)[None], sources=orbit(pickup))


def released(field, quality=REFERENCE_Q, scale=1.):
    ratio = field.frequencies * scale / FREQUENCY
    damping = ratio / (2 * quality)
    poles = -damping + 1j * np.sqrt(ratio ** 2 - damping ** 2)
    angular = 2 * np.pi / LOBE
    integral = angular ** 2 * np.expm1(poles * LOBE) / (2 * poles * (poles ** 2 + angular ** 2))
    amplitudes = field.center * field.sources[0] * integral / (2j * poles.imag)
    return np.r_[poles, poles.conj()], np.r_[amplitudes, amplitudes.conj()]


def late_matrix(field, wake=WAKE, quality=REFERENCE_Q, scale=1., filtered=True, velocity=False):
    if not np.isfinite(wake) or wake < END:
        raise ValueError('wake must be after the four inputs')
    rates, amplitudes = released(field, quality, scale)
    elapsed = wake * OMEGA - np.arange(1, 5) * LOBE
    terms = amplitudes[:, None] * np.exp(np.outer(rates, elapsed))
    if velocity:
        terms *= rates[:, None]
    if filtered:
        rates, terms, _ = filter_modes(rates, terms, np.zeros(4))
    return rates, terms


def read(response, seconds=(np.arange(READS) + .5) / RATE):
    rates, terms = response
    if np.any(np.asarray(seconds) < 0.):
        raise ValueError('no pre-wake readout')
    return (np.exp(np.outer(np.asarray(seconds) * OMEGA, rates)) @ terms).real