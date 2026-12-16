"""R281. Independent installations, loads, and incoming normal velocity controls."""

import numpy as np

from analysis.cassette_frame_location import POINTS
from analysis.cassette_frame_sampling import PHASES, WINDOWS
from analysis.cassette_innovation import LAUNCHES, PRIMARY, Panel, episode, evaluate, fields, measure
from analysis.cassette_innovation_cone import split
from analysis.cassette_innovation_null import project
from simulations.cassette_frame_null import CONTACTS, basis
from simulations.cassette_frame_plate import CENTER, orbit
from simulations.cassette_frame_transient import CHECKPOINTS


SEED = 20261236
FIXTURES = 64
TRUTH = np.array([4, 0, 1, 2, 3])
PLANS = (('current', 'joint', 0), ('dark2', 'light', 0), ('dark2', 'all', 0), ('dark2', 'all', 1),
         ('difference2', 'joint', 0), ('difference2', 'light', 0))


def assembly(generator):
    center = generator.uniform(-20., 20., 2)
    pickup = generator.uniform(-50., 50., 2)
    contact = generator.uniform(-100., 100., 2)
    mass = np.exp(generator.uniform(np.log(.001), np.log(.05)))
    quality = generator.uniform(270., 330.)
    ppm = generator.uniform(-50., 50.)
    real, imaginary = generator.uniform(-.005, .005, 2)
    installed = 1 + real + 1j * imaginary
    real, imaginary = generator.uniform(-.0001, .0001, 2)
    gain = installed * (1 + real + 1j * imaginary)
    metadata = dict(center_x=center[0], center_y=center[1], pickup_x=pickup[0], pickup_y=pickup[1],
                    contact_x=contact[0], contact_y=contact[1], mass=mass, quality=quality, ppm=ppm,
                    installed=installed, gain=gain)
    field = basis(receiver=CENTER + center * 1e-6, sources=orbit(POINTS[9] + pickup * 1e-6),
                  contacts=orbit(CONTACTS[0] + contact * 1e-6))
    return field, metadata


def batch(values):
    return Panel(*(entry[None] for entry in values))


def samples(panel, gain):
    index = CHECKPOINTS.index(PRIMARY)
    records = [panel.ringing[index - 1, 0] + panel.cold[0], *panel.cold,
               *panel.ringing[index], *panel.comoving[index]]
    return (np.stack(records)[:, WINDOWS.ravel()] * gain).real


def decisions(panels, axes, launch, plan, comoving, truth=TRUTH):
    method, rule, drive = plan
    signals, templates, gain = project(panels, axes, launch, drive, method, comoving)
    if rule == 'joint':
        result = evaluate(signals, templates, gain, labels=truth)
    else:
        result = split(signals, templates, gain, rule, labels=truth)
    return dict(launch=launch, drive_ms=4 * drive, reader=method, rule=rule, comoving=int(comoving),
                **{name: result[name] for name in ('cases', 'correct', 'certified', 'false', 'missed', 'wrong',
                                                    'ties', 'lower', 'gain', 'answers', 'passed')})


def challenge(nominal, axes, count=FIXTURES):
    generator = np.random.default_rng(SEED)
    fixtures, rows, calibration, records = [], [], [], []
    for index in range(count):
        field, setup = assembly(generator)
        fixtures.append(dict(fixture=index, **setup))
        empty = fields(field, ())
        observed = fields(field, (setup['mass'],), setup['quality'], setup['ppm'])
        calibration.append(samples(empty, setup['installed']))
        records.append(samples(observed, setup['gain']))
        panels = nominal, measure(empty, setup['installed']), batch(measure(observed, setup['gain']))
        rows.append(dict(fixture=index, **decisions(panels, axes, 1, ('current', 'joint', 1), False)))
        for launch in LAUNCHES:
            for plan in PLANS:
                for comoving in (False, True):
                    result = decisions(panels, axes, launch, plan, comoving)
                    rows.append(dict(fixture=index, **result))
        if (index + 1) % 8 == 0:
            print('new moving fixtures', index + 1, flush=True)
    archive = dict(ticks=WINDOWS.ravel(), phases=PHASES[WINDOWS.ravel()], labels=TRUTH,
                   calibration=np.stack(calibration), records=np.stack(records))
    return fixtures, rows, archive