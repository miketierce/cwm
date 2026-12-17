"""R330. One scalar read per signed change versus a calibrated linear decoder."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, adc
from analysis.cassette_rendezvous import DIFFERENCE, Reader, bound, mix, schedule, solve
from simulations.cassette_flight import RATE, WAKE
from simulations.cassette_rendezvous_causal import PERIODS, STEPS, trace
from simulations.cassette_rendezvous_filament import Filament
from simulations.cassette_rendezvous_shape import SHAPES, shaped_pair


SPAN = 1.05
STARTS = (23, 22)


def slots(near, shape):
    phase = 2 if shape == 'reset' else 3
    return near - int(round(WAKE * RATE)) + phase + np.arange(4) * 4


def scalar(matrix):
    coupling = 2 * np.diag(matrix @ DIFFERENCE.T)
    if np.min(abs(coupling)) < 1e-9:
        raise ValueError('missing target response')
    return np.eye(4) / coupling.mean()


def audit(reader, channels):
    matrix = reader.measure(channels)
    errors = bound(matrix, reader.inverse)
    peak = np.linalg.norm(mix(channels, reader.mode), ord=np.inf) / reader.span + NOISE
    overload = peak >= 1. - 2. ** -BITS
    corner = None
    if not overload:
        inputs = np.sign(reader.inverse @ matrix - DIFFERENCE).T
        signal = matrix @ inputs + NOISE * np.sign(reader.inverse.T)
        corner = abs(reader.inverse @ adc(signal) - DIFFERENCE @ inputs).max()
        if corner > errors.max() + 1e-9:
            raise ValueError('sample outside bound')
    return dict(upper=errors.max(), peak=peak, overload=int(overload), corner=corner,
                passed=int(not overload and errors.max() <= TOLERANCE),
                failed_example=int(corner is not None and corner > TOLERANCE))


def shapes():
    for near in STARTS:
        for shape in SHAPES:
            channels = shaped_pair(near, shape)
            for method in ('scalar', 'four', 'eight'):
                indices = schedule(channels, 'difference', 8) if method == 'eight' else slots(near, shape)
                matrix = mix(channels, 'difference')[indices] / SPAN
                fit = solve(matrix)
                inverse = scalar(matrix) if method == 'scalar' else fit.inverse
                reader = Reader('difference', SPAN, indices, inverse)
                yield dict(near=near, shape=shape, method=method, reads=len(indices), lower=fit.lower.max(),
                           indices=' '.join(map(str, indices)), **audit(reader, channels)), channels, reader


def loaded(diameter):
    return Filament(diameter, damping=30., mass_us=(1., 1.), drag=(.02, .02))


def convergence():
    for diameter in (0., 1., 10., 50.):
        line = loaded(diameter) if diameter else Filament()
        for shape in ('ordinary', 'reset'):
            standard = trace(line, shape)
            values = standard.sample()
            reference = shaped_pair(22, shape) if not diameter else None
            differences = {}
            for name, steps, periods in (('coarse', STEPS // 2, PERIODS), ('fine', 2 * STEPS, PERIODS),
                                         ('longer', STEPS, 2 * PERIODS)):
                other = trace(line, shape, steps=steps, periods=periods).sample()
                differences[name] = abs(values - other).max()
            if max(differences['fine'], differences['longer']) >= 1e-5:
                raise ValueError(f'unconverged response {diameter} {shape}: {differences}')
            yield dict(diameter_um=diameter, shape=shape, **differences,
                       ideal=abs(values - reference).max() if reference is not None else None,
                       wake=abs(standard.sample(np.array([0.]))).max(),
                       warm_error=abs(values - standard.sample(cold=False)).max())