"""R134. One finite, simultaneous observation anywhere in the old armed gate."""

import numpy as np

from analysis.cassette_clock_envelope import INTERVALS, LOSS, envelope
from analysis.cassette_event_bank import owners, ports
from simulations.cassette_crossing import DWELL, RISING, WINDOW, history_bound
from simulations.cassette_fixed_rom import ALLOWANCE
from simulations.cassette_phase_plane import aperture, observe, plane


ANGLES = 256
CENTERS = np.linspace(-(WINDOW - DWELL) / 2, (WINDOW - DWELL) / 2, INTERVALS + 1)


def support(field, members, allowance):
    """Extremize real projections, including the two independent meter offsets."""
    angles = np.arange(ANGLES) * (2 * np.pi / ANGLES)
    axes = np.stack((np.cos(angles), np.sin(angles)))
    axes[:, ::ANGLES // 4] = [[1., 0., -1., 0.], [0., 1., 0., -1.]]
    signals = field.transpose(1, 2, 3, 0) @ axes
    noise = np.broadcast_to(allowance @ abs(axes), signals.shape[2:])
    high, low, _, _ = envelope(signals.reshape(3, signals.shape[1], -1), members, noise.ravel())
    return high.reshape(-1, ANGLES), low.reshape(len(members), -1, ANGLES)


def margins(high, low, opposed):
    """The time is shared by the row. Fixed polarity branches can use distinct lines."""
    clearance = low - high
    branches = clearance if opposed else clearance.min(axis=0, keepdims=True)
    for name, shift in (('displacement', 0), ('velocity', ANGLES // 4), ('projection', None)):
        if shift is None:
            winners = branches.argmax(axis=2)
        else:
            subset = branches[:, :, shift::ANGLES // 2]
            winners = shift + (ANGLES // 2) * subset.argmax(axis=2)
        score = np.take_along_axis(branches, winners[..., None], axis=2)[:, :, 0].min(axis=0)
        tick = score.argmax()
        yield name, tick, score, winners[:, tick]
    radius = low.max(axis=2).min(axis=0) - high.max(axis=1) / np.cos(np.pi / ANGLES)
    yield 'radius', radius.argmax(), radius, []


def screen(index, parts, control='junction'):
    options = dict(spring=0.) if control == 'electronic' else {}
    terms = plane(parts, *ports(parts), **options)
    field = observe(aperture(terms), CENTERS)
    carry = np.array([history_bound(item, RISING) for item in terms]) * (1 + LOSS)
    for stage, residual in (('rest', np.zeros(2)), ('history', carry)):
        batches = [support(field[..., start:start + 16], owners(parts), ALLOWANCE + residual)
                   for start in range(0, len(CENTERS), 16)]
        high = np.concatenate([upper for upper, _ in batches])
        low = np.concatenate([lower for _, lower in batches], axis=1)
        for method, tick, score, angles in margins(high, low, len(parts) == 6):
            yield dict(row=index, control=control, stage=stage, method=method, center_us=CENTERS[tick] * 1e6,
                       best=score[tick], midpoint=score[len(CENTERS) // 2], passing=(score > 0).sum(),
                       angles_deg=' '.join(str(360 * angle / ANGLES) for angle in angles),
                       prior_d=residual[0], prior_v=residual[1])