"""R342. One input, one velocity output and a real inverted return from a pin."""

import numpy as np

from analysis.cassette_flight_tolerance import KEPT
from analysis.cassette_rendezvous import mix, schedule
from analysis.cassette_rendezvous_design import choose, design
from analysis.cassette_rendezvous_load import assess, deployment
from analysis.cassette_rendezvous_phase import grid, records, select
from analysis.cassette_rendezvous_shape import SPAN, audit, scalar
from simulations.cassette_rendezvous_causal import trace
from simulations.cassette_rendezvous_filament import DIAMETERS, Filament, Pinned, half_line


def pinned(diameter=10., source_us=1.):
    return Pinned(Filament(diameter, damping=30., mass_us=(1., source_us), drag=(.02, .02 * source_us)))


def survey(phases):
    times = grid(select(phases, 'ordinary', 'scalar'))
    original = scalar(mix(records('ordinary', times), 'difference') / SPAN)
    rates = 600. + 2j * np.pi * np.linspace(0., 12e4, 257)
    for diameter in DIAMETERS[:-1]:
        for source in (0., .1, 1., 5.):
            line = pinned(diameter, source)
            gain = half_line(line, rates)
            passive = np.linalg.eigvalsh(gain.real).min()
            if passive < -1e-10:
                raise ValueError('nonpassive half line')
            wave = trace(line, 'ordinary')
            standard, selected = wave.sample(), wave.sample(times)
            peak = np.linalg.norm(mix(standard, 'difference'), ord=np.inf)
            for name, count in (('ideal', 4), ('fit', 4), ('qr8', 8), ('full', KEPT)):
                channels = selected if count == 4 else standard
                indices = np.arange(4) if count == 4 else schedule(standard, 'difference', count)
                reader, fit = deployment(channels, 'difference', indices, original if name == 'ideal' else None)
                yield dict(diameter_um=diameter, source_us=source, plan=name, passive=passive,
                           **assess(reader, channels, fit, peak))


def compile_pin(phases):
    line = pinned()
    trials = []
    for row, program in design(line, phases, ('ordinary', 'shared')):
        trials.append((row, program))
    programs = choose(trials)
    for name, program in programs.items():
        measured = trace(line, program.pulses()[0]).sample(grid(program.phase))
        score = audit(program.reader(), measured)
        expected, = [row for row, _ in trials if row['family'] == name and row['phase'] == program.phase]
        if abs(score['upper'] - expected['upper']) >= 1e-7:
            raise ValueError('inconsistent single-source program')
    return trials, programs