"""Stable electronic envelope modes driven by a single fixed-width rectangular command."""

from dataclasses import dataclass

import numpy as np

from simulations.cassette_return_stress import PERIOD, Packet


BEAT = 120
DIP = 176
APERTURE = 4
WIDTH = 39


@dataclass(frozen=True)
class ModalBank:
    poles: np.ndarray
    residues: np.ndarray

    def __post_init__(self):
        if not np.all(self.poles.real < 0) or self.poles.shape != self.residues.shape:
            raise ValueError('expected one stable pole per residue')

    def response(self, age):
        """Average the causal on-minus-off step response over the trailing aperture."""
        def integral(elapsed):
            phase = self.poles * np.maximum(elapsed, 0.)[..., None]
            return (np.expm1(phase) - phase) / self.poles ** 2

        def step(elapsed):
            return integral(elapsed) - integral(elapsed - APERTURE)

        end = np.asarray(age, dtype=float)
        return (step(end + WIDTH) - step(end)) @ self.residues / APERTURE

    def peak(self):
        """After age four each beat repeats at lower amplitude. Bound between grid points too."""
        ratio = np.exp(self.poles * BEAT)
        np.testing.assert_allclose(ratio, ratio[0], rtol=0, atol=1e-12)
        grid = np.linspace(-WIDTH, APERTURE + BEAT, 32769)
        values = abs(self.response(grid))
        correction = (grid[1] - grid[0]) * abs(self.residues).sum()
        return values.max(), values.max() + correction

    def packet(self, command, seconds, frequency):
        ratios = np.exp(self.poles * PERIOD)
        np.testing.assert_allclose(ratios, ratios[0], rtol=0, atol=1e-12)
        newest = self.response(seconds * frequency)[:, :, None, :, None] * command[:, None]
        prior = self.response(seconds * frequency + PERIOD)[:, :, None, :, None] * command[:, None]
        np.testing.assert_allclose(prior, newest * ratios[0], rtol=0, atol=1e-8)
        return Packet(newest, prior, ratios[0])


def design(lifetime, level):
    if not lifetime > 0 or not level > 0:
        raise ValueError('a positive lifetime and level are required')
    omega = 2 * np.pi / BEAT
    poles = -1 / lifetime + 1j * omega * np.arange(-1, 2)
    target = np.array([-.5 * np.exp(1j * omega * DIP), 1., -.5 * np.exp(-1j * omega * DIP)])
    pulse = np.expm1(poles * WIDTH) / poles
    aperture = -np.expm1(-poles * APERTURE) / (poles * APERTURE)
    residues = target / (pulse * aperture)
    release = ModalBank(poles, residues).response(0.)
    return ModalBank(poles, residues * level / release)


def controls(lifetime, level):
    nominal = design(lifetime, level)
    peak = nominal.peak()[1]
    return dict(modal=nominal,
                capped=ModalBank(nominal.poles, nominal.residues * min(1., level / peak)),
                stretched=ModalBank(nominal.poles.real / 1.5 + 1j * nominal.poles.imag, nominal.residues),
                center_only=ModalBank(nominal.poles[1:2], nominal.residues[1:2]))