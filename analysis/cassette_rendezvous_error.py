"""R338. Inspect the worst signed input cube, not just typical events."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import ERROR, adc
from analysis.cassette_flight_two import POSITIONS
from analysis.cassette_rendezvous import Reader, bound
from analysis.cassette_rendezvous_challenge import Errors, motion, physical
from analysis.cassette_rendezvous_phase import grid
from analysis.cassette_rendezvous_shape import audit
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import DIFFERENCE
from simulations.cassette_rendezvous_causal import trace


GROUPS = dict(input=('input_us',), timing=('jitter_us', 'wake_us', 'skew_us'),
              gain=('gains', 'gain'), material=('speed_ppm', 'position_um', 'diameter', 'damping', 'mass', 'drag', 'cutoff'))


def setting(raw, index):
    return Errors(*(raw[key][index] for key in Errors._fields))


def without(errors, keys):
    return errors._replace(**{key: np.zeros_like(getattr(errors, key)) for key in keys})


def received(program, errors):
    ports, positions, ratio = physical(errors)
    wave = trace(ports, program.pulses(), positions, LOWPASS * (1 + errors.cutoff))
    seconds = grid(program.phase) + errors.jitter_us[:4] * 1e-6
    return motion(wave, seconds, errors, ratio)


def corners(matrix, inverse):
    contrast = inverse @ matrix - DIFFERENCE
    inputs = np.sign(contrast)
    errors = NOISE * np.sign(inverse)
    capture = adc(inputs @ matrix.T + errors)
    difference = capture @ inverse.T - inputs @ DIFFERENCE.T
    return inputs, errors, capture, difference


def decomposition(programs, raw):
    for name, program in programs.items():
        inverse = program.reader().inverse
        for index, matrix in enumerate(raw[name + '_matrix']):
            row = int(bound(matrix, inverse).argmax())
            contrast = (inverse @ matrix - DIFFERENCE)[row]
            current = abs(contrast[POSITIONS[[row, row + 4]]]).sum()
            other = abs(contrast).sum() - current
            noise = ERROR * abs(inverse[row]).sum()
            example = corners(matrix, inverse)
            signed = abs(example[-1]).max()
            yield dict(plan=name, fixture=index, worst=row, current=current, other=other, noise=noise,
                       total=current + other + noise, corner=signed, failure=int(signed > TOLERANCE)), example


def counterfactuals(program, indices, raw):
    for index in indices:
        errors = setting(raw, index)
        reader = program.reader()
        for name, keys in dict(observed=(), **GROUPS, nominal=Errors._fields).items():
            channels = received(program, without(errors, keys))
            if name == 'observed':
                np.testing.assert_allclose(reader.measure(channels), raw['two36_matrix'][index], atol=1e-9, rtol=0.)
            yield dict(fixture=index, removed=name, gain_factor=1., **audit(reader, channels))
        clean = without(errors, ('jitter_us', 'input_us'))
        pilot = received(program, clean)
        sensitivity = reader.inverse @ reader.measure(pilot) @ (2 * DIFFERENCE.T)
        factor = 1. / np.diag(sensitivity).mean()
        corrected = Reader(reader.mode, reader.span, reader.indices, reader.inverse * factor)
        yield dict(fixture=index, removed='pilot', gain_factor=factor, **audit(corrected, received(program, errors)))