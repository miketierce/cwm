"""R282. Test the nominal point-contact reader on finite average inertia and different modal cutoffs."""

import numpy as np

from analysis.cassette_frame_echo import HELD
from analysis.cassette_frame_location import SHIFT
from analysis.cassette_innovation import LAUNCHES, MASSES, SENSORS, TEST_LABELS, episode, fields, measure
from analysis.cassette_innovation_challenge import batch, decisions
from simulations.cassette_frame_null import CONTACTS, basis
from simulations.cassette_frame_plate import footprint


ORDERS = (1, 2, 3)
WIDTHS = (0., 1.5, 3.)
PLANS = (('current', 'joint', 0), ('dark2', 'light', 0), ('difference2', 'light', 0), ('dark2', 'all', 1))


def fixture(order, width_mm, receiver=SHIFT, sources=SENSORS, contacts=None):
    centers = CONTACTS if contacts is None else contacts
    field = basis(order, receiver=receiver, sources=sources, contacts=centers)
    if width_mm < 0 or not np.isfinite(width_mm):
        raise ValueError('invalid contact width')
    if width_mm:
        indices = [(horizontal, vertical) for horizontal in range(1, 6 * order + 1)
                   for vertical in range(1, 14 * order + 1)]
        averages = footprint(centers, indices, np.full(4, width_mm * .001))
        field = field._replace(contacts=averages)
    return field


def sweep(nominal, axes):
    for order in ORDERS:
        calibration = measure(fields(fixture(order, 0.), ()), 1.005)
        for width in WIDTHS:
            field = fixture(order, width)
            norm = float(field.contacts[0] @ field.contacts[0])
            labels = dict(order=order, modes=len(field.frequencies), width=width, contact_norm2=norm,
                          speed_ratio=1 / (1 + .01 * norm))
            trial = measure(fields(field, MASSES + HELD), 1.005)
            panels = nominal, calibration, batch(trial)
            cold = decisions(panels, axes, 1, ('current', 'joint', 1), False, TEST_LABELS)
            yield dict(**labels, change=0., **cold)
            for launch in LAUNCHES:
                for comoving in (False, True):
                    future = episode(trial, launch, 0, comoving)[0]
                    delta = np.linalg.norm(future[1:] - future[0], axis=1)
                    for plan in PLANS:
                        result = decisions(panels, axes, launch, plan, comoving, TEST_LABELS)
                        yield dict(**labels, change=float(delta.min()), **result)
            print('contact', order, width, flush=True)