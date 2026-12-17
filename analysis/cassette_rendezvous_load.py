"""R334. Separate the roles of guide dispersion, first-tap loading and calibration."""

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS
from analysis.cassette_rendezvous import Reader, mix, schedule, solve
from analysis.cassette_rendezvous_phase import grid, records, select
from analysis.cassette_rendezvous_shape import SPAN, audit, scalar
from simulations.cassette_flight import RATE
from simulations.cassette_rendezvous import COMMON, DIFFERENCE, KEPT
from simulations.cassette_rendezvous_causal import trace
from simulations.cassette_rendezvous_filament import DIAMETERS, Filament, Ports, mobility


LOADS = ('free', 'loss', 'first', 'both')
PULSES = ('ordinary', 'reset')


def assembly(diameter, condition):
    if condition not in LOADS:
        raise ValueError('unknown loading condition')
    first = float(condition in ('first', 'both'))
    second = float(condition == 'both')
    return Filament(diameter, damping=0. if condition == 'free' else 30.,
                    mass_us=(first, second), drag=(first * .02, second * .02))


def deployment(channels, mode, indices, inverse=None):
    matrix = mix(channels, mode)[indices] / SPAN
    fit = solve(matrix)
    reader = Reader(mode, SPAN, indices, fit.inverse if inverse is None else inverse)
    return reader, fit


def assess(reader, channels, fit, grid_peak):
    matrix = reader.measure(channels)
    calibrated = reader.inverse @ matrix
    common = np.linalg.norm(calibrated @ (2 * COMMON.T), ord=np.inf)
    paired = np.linalg.norm(calibrated @ (2 * DIFFERENCE.T) - np.eye(4), ord=np.inf)
    outcome = audit(reader, channels)
    if grid_peak / SPAN + NOISE >= 1. - 2. ** -BITS:
        outcome.update(overload=1, passed=0)
    return dict(reads=len(reader.indices), indices=' '.join(map(str, reader.indices)),
                common=common, contrast=paired, analog_peak=grid_peak, lower=fit.lower.max(),
                impossible=int(fit.lower.max() > TOLERANCE), **outcome)


def survey(phases, diameters=DIAMETERS, loads=LOADS):
    for shape in PULSES:
        position = select(phases, shape, 'scalar')
        times = grid(position)
        ideal = scalar(mix(records(shape, times), 'difference') / SPAN)
        for diameter in diameters:
            for load in loads:
                line = assembly(diameter, load)
                wave = trace(line, shape)
                standard = wave.sample()
                selected = wave.sample(times)
                for name, mode, count in (('ideal', 'difference', 4), ('fit', 'difference', 4),
                                          ('qr8', 'difference', 8), ('full', 'difference', KEPT),
                                          ('pair8', 'separate', 8), ('pair_full', 'separate', KEPT)):
                    if count == 4:
                        channels, indices = selected, np.arange(4)
                    else:
                        channels, indices = standard, schedule(standard, mode, count)
                    reader, fit = deployment(channels, mode, indices, ideal if name == 'ideal' else None)
                    peak = np.linalg.norm(mix(standard, mode), ord=np.inf)
                    record = assess(reader, channels, fit, peak)
                    yield dict(shape=shape, diameter_um=diameter, load=load, plan=name,
                               streams=2 if mode == 'separate' else 1, phase=position if count == 4 else None,
                               last_us=1e6 * (times[-1] if count == 4 else ((indices % KEPT).max() + 1) / RATE),
                               **record)


def port_survey(phases):
    rates = 600. + 2j * np.pi * np.linspace(0., 120000., 257)
    for diameter in (5., 10., 25.):
        for delay in (0., .1, 1., 5.):
            line = Filament(diameter, damping=30., mass_us=(delay, delay), drag=(.02 * delay,) * 2)
            for opposed in (False, True):
                instrument = Ports(line, opposed=opposed)
                response = mobility(instrument, rates)
                transpose = response.transpose(0, 2, 1)
                reciprocal = abs(response - transpose).max()
                power = np.linalg.eigvalsh((response + transpose.conj()) / 2).min()
                if reciprocal > 1e-10 or power < -1e-10:
                    raise ValueError('nonreciprocal or active ports')
                for shape in PULSES:
                    time = grid(select(phases, shape, 'scalar'))
                    ideal = scalar(mix(records(shape, time), 'difference') / SPAN)
                    wave = trace(instrument, shape)
                    standard, selected = wave.sample(), wave.sample(time)
                    for name, count in (('ideal', 4), ('fit', 4), ('qr8', 8), ('full', KEPT)):
                        channels = selected if count == 4 else standard
                        indices = np.arange(4) if count == 4 else schedule(standard, 'difference', count)
                        reader, fit = deployment(channels, 'difference', indices, ideal if name == 'ideal' else None)
                        peak = np.linalg.norm(mix(standard, 'difference'), ord=np.inf)
                        yield dict(diameter_um=diameter, launcher_us=delay, opposed=int(opposed), shape=shape,
                                   plan=name, reciprocal=reciprocal, passive=power, **assess(reader, channels, fit, peak))