"""Internal carry state with two signed writes and a timed quiet command."""

import numpy as np

from simulations.cassette_field_carry import BITS


HOLD = -1


def encode(left, right, initial):
    left, right, initial = np.broadcast_arrays(left, right, initial)
    for column, maximum in ((left, 255), (right, 255), (initial, 1)):
        if column.dtype.kind not in 'iub' or np.any((column < 0) | (column > maximum)):
            raise ValueError('expected two bytes and a carry-in bit')
    positions = np.arange(BITS)
    first = left[..., None] >> positions & 1
    second = right[..., None] >> positions & 1
    codes = np.where(first == second, first, HOLD)
    return np.concatenate((initial[..., None], codes), axis=-1).astype(np.int8)


class QuietField:
    """Superpose the two recent launches and the older pole continuation. No bit feedback."""

    def __init__(self, responses, lanes, turn=0):
        self.last = np.stack([item.last[:, turn] for item in responses], axis=-1)
        self.older = np.stack([item.older[:, turn] for item in responses], axis=-1)
        self.echo = np.stack([item.echo[turn] for item in responses], axis=-1)
        self.decay = np.array([item.decay for item in responses])
        coast = np.array([item.coast for item in responses])
        self.fade = coast ** np.arange(2 * BITS + 1)[:, None]
        self.memory = np.zeros((lanes, len(responses)), complex)
        self.drive = np.zeros((lanes, 2), complex)
        self.prior_drive = np.zeros_like(self.drive)
        self.sign = self.prior_sign = 0
        self.pause = self.gap = 0

    def advance(self, command, drive):
        if command == HOLD:
            if self.pause == BITS:
                raise ValueError('quiet interval exceeds the measured command window')
            self.pause += 1
            return
        if command not in (0, 1) or drive.shape != self.drive.shape:
            raise ValueError('invalid launch')
        self.memory = (self.memory * self.decay + self.drive @ self.echo[:, self.sign]) * self.fade[self.pause]
        self.prior_sign, self.prior_drive, self.gap = self.sign, self.drive, self.pause
        self.sign, self.drive, self.pause = int(command), drive.copy(), 0

    def read(self):
        """Replace only the first older train's fitted contribution at its actual age."""
        age = self.pause + self.gap
        correction = self.older[age, :, self.prior_sign] - self.echo[:, self.prior_sign] * self.fade[age]
        history = self.memory * self.fade[self.pause] + self.prior_drive @ correction
        newest = self.drive @ self.last[self.pause, :, self.sign]
        return (newest + history).real