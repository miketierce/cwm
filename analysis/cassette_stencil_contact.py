"""R354. Control for the inertia and leakage introduced by acquiring the wave."""

from itertools import product

import numpy as np

from analysis.cassette_flight import TOLERANCE
from analysis.cassette_rendezvous import solve
from analysis.cassette_stencil_echo import TARGET
from analysis.cassette_stencil_layout import errors, ordinary
from analysis.cassette_stencil_shape import LENGTHS, layout
from simulations.cassette_stencil import LOADED


FACTORS = (0., .25, .5, 1.)
SPRINGS = ((0., 1.), (0., 2.), (.5, .5), (1., 1.), (1., 2.), (2., 2.))
LOADS = dict(light=.25, half=.5, heavy=1.)


def guide(length, mass, drag, supports=(0., 0.)):
    line = LOADED._replace(mass_us=(mass, mass), drag=(drag * .02, drag * .02))
    return layout(length, 0., 0.)._replace(line=line, compliance_us=supports, end_drag=(.05, .05))


def evaluate(length, mass, drag, supports=(0., 0.)):
    segment = guide(length, mass, drag, supports)
    span, matrix, _ = ordinary(segment)
    fit = solve(matrix, TARGET)
    quality = errors(matrix, fit.inverse)
    load = 2 * segment.line.impedance
    return dict(length=length, mass=mass, drag=drag, mass_ng=load * mass * 1e6, drag_ns_m=load * drag * .02,
                left_us=supports[0], right_us=supports[1], span=span, lower=fit.lower.max(),
                passed=int(quality['upper'] <= TOLERANCE), **quality), matrix, fit


def sweep():
    for length, mass, drag in product(LENGTHS, FACTORS, FACTORS):
        yield evaluate(length, mass, drag)
    for length, factor, springs in product(LENGTHS, LOADS.values(), SPRINGS):
        yield evaluate(length, factor, factor, springs)


def nominate(records):
    for name, mass in (*LOADS.items(), ('spring', 1.)):
        entries = [(row, matrix, fit) for row, matrix, fit in records
                   if row['mass'] == row['drag'] == mass and bool(row['right_us']) == (name == 'spring')]
        row, matrix, fit = min(entries, key=lambda entry: (entry[0]['upper'], entry[0]['length']))
        segment = guide(row['length'], mass, mass, (row['left_us'], row['right_us']))
        if not np.isfinite(fit.inverse).all():
            raise ValueError('invalid fixed readout')
        yield name, segment, row['span'], matrix, fit