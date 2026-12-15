"""R139. Conservative free-velocity bound after the last complete R127 burst."""

import numpy as np

from simulations.cassette_fixed_rom import DRIVE, SLOT, TONES
from simulations.cassette_joint_rom import OMEGA, REFERENCE_HZ
from simulations.cassette_magnitude import modes


def coast_bound(parts, buses, signs, quiet, loss):
    """Bound instantaneous speed for all later times; this also bounds an aperture mean."""
    quiet = np.atleast_1d(quiet)
    if (quiet < 0).any() or loss < 0:
        raise ValueError('invalid coast interval or transfer variation')
    if not np.allclose(TONES * DRIVE, np.rint(TONES * DRIVE), rtol=0, atol=1e-10):
        raise ValueError('release assumes integer cycles')
    poles, residues = modes(parts, buses, signs)
    rates = poles[0] * OMEGA
    tone = TONES / REFERENCE_HZ
    forward = 1 / (1j * tone - poles[0, :, None])
    reverse = 1 / (-1j * tone - poles[0, :, None])
    release = abs(np.expm1(rates * DRIVE)) * (abs(forward) + abs(reverse)).max(axis=1) / 2
    envelope = release * abs(residues[0]).sum(axis=1) / -np.expm1(rates.real * SLOT)
    return 1.1 * (1 + loss) * (np.exp(quiet[:, None] * rates.real) @ envelope)