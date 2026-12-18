"""R426-R427. Conditional mode, layout and manufactured transfer screens."""

from dataclasses import replace

import numpy as np

from analysis.cassette_learning_capacity import NEURON, NOISE, SIZES
from analysis.cassette_learning_neuron import ROWS
from analysis.cassette_learning_run import ROOT, run, verify
from simulations import cassette_learning_pack as pack
from simulations.cassette_learning import PHASE


def configurations(count):
    alternate = (-1.) ** np.arange(count)
    for layout in ('aligned', 'ends', 'faces', 'both'):
        yield layout, pack.SLIDE, dict(layout=layout)
    for network in ('twin', 'hub', 'opposed', 'guide'):
        yield network, pack.SLIDE, dict(network=network)
    yield 'soft', pack.SLIDE, dict(strength=.08)
    yield 'strong', pack.SLIDE, dict(strength=.8)
    yield 'adhesive', pack.SLIDE, dict(strength=.30 + .12 * alternate[:-1],
                                      positions=.34 + .03 * alternate[:-1])
    yield 'detune', pack.SLIDE, dict(offsets=.001 * alternate)
    yield 'mass', pack.SLIDE, dict(masses=1 + .03 * alternate)
    yield 'loss', pack.SLIDE, dict(drag=1 + .55 * alternate, loss=.04 + .035 * alternate[:-1])
    yield 'thin', replace(pack.SLIDE, thickness=.0008), {}
    yield 'thick', replace(pack.SLIDE, thickness=.0012), {}
    yield 'silica25', pack.SILICA, {}
    yield 'silica100', replace(pack.SILICA, length=.1, width=.1), {}


def layout_screen(data):
    for count in SIZES:
        for name, plate, options in configurations(count):
            for carrier, ratio in [('bare', 1.), ('loaded', plate.carrier())]:
                field = pack.response(plate, count, 12, ratio, **options)
                transfer = field[1::2, ::2] * np.exp(1j * PHASE)
                key = f'{name}_{carrier}_{count}'
                data[key] = field
                for kind, output in [('real', transfer.real), ('complex', transfer)]:
                    singular = np.linalg.svd(output, compute_uv=False)
                    data[key + '_' + kind] = singular
                    yield dict(slides=count, layout=name, carrier=carrier, frequency=plate.frequency(2, 1) * ratio,
                               kind=kind, drives=output.shape[1], receivers=output.shape[0],
                               rank=np.count_nonzero(singular > 1e-9 * singular[0]),
                               usable=np.count_nonzero(singular >= 6 * NOISE),
                               largest=singular[0], weakest=singular[-1])


def handoff(data):
    verify(NEURON)
    with np.load(NEURON / 'records.npz') as records:
        learned = np.array([records[f'line{index}_positions'] for index in range(2)])
    ratio = pack.SLIDE.carrier()
    test = np.random.default_rng(20261369).uniform(-1., 1., (4096, 3))
    builds = np.random.default_rng(20261370).normal(size=(48, 15))
    noise = np.random.default_rng(20261371).normal(0., NOISE, len(test))
    truth = test @ ROWS[:2].T >= 0
    data.update(positions=learned, test=test, builds=builds, noise=noise)

    def predict(positions, order=12, **options):
        matrix = pack.response(pack.SLIDE, 4, order, ratio, network='hub', positions=positions, **options)
        return matrix[-1, :-1] * np.exp(1j * PHASE)

    convergence, scores = [], []
    for index, positions in enumerate(learned):
        reference = predict(positions, 24)
        for order in (1, 3, 6, 12, 24):
            row = predict(positions, order)
            data[f'order{order}_{index}'] = row
            accuracy = np.mean((test @ row.real >= 0) == truth[:, index])
            convergence.append(dict(task=index, order=order, relative=np.linalg.norm(row - reference)
                                    / np.linalg.norm(reference), ideal=accuracy, norm=np.linalg.norm(row.real)))
        for family, scales in [('ideal', (0., 0., 0., 0.)), ('trim', (60e-6, .0025, .025, .002)),
                               ('loose', (.002, .01, .1, .05))]:
            frequency, placement, spring, mass = scales
            for number, draw in enumerate(builds):
                row = predict(positions + placement * draw[:3], offsets=frequency * draw[3:7],
                              masses=1 + mass * draw[7:11], strength=.30 * (1 + spring * draw[11:14]))
                data[f'{family}_{index}_{number}'] = row
                values = test @ row.real + noise
                accuracy = np.mean((values >= 0) == truth[:, index])
                cross = np.mean((values >= 0) == truth[:, 1 - index])
                signed = values * np.where(truth[:, index], 1, -1)
                scores.append(dict(task=index, family=family, build=number, accuracy=accuracy, crossed=cross,
                                   margin=signed.min(), worst=signed.argmin(), passed=int(accuracy >= .93 and cross <= .65)))
    return convergence, scores


def study():
    data = {}
    layouts = list(layout_screen(data))
    convergence, scores = handoff(data)
    for row in convergence:
        print(row['task'], row['order'], 'error %.6g accuracy %.5f' % (row['relative'], row['ideal']))
    for family in ('ideal', 'trim', 'loose'):
        group = [row for row in scores if row['family'] == family]
        print(family, 'paired passes', np.array([row['passed'] for row in group]).reshape(2, -1).prod(axis=0).sum(),
              'means', np.mean([row['accuracy'] for row in group]), np.mean([row['crossed'] for row in group]))
    print('carrier', pack.SLIDE.frequency(2, 1), pack.SLIDE.frequency(2, 1) * pack.SLIDE.carrier())
    return dict(layouts=layouts, convergence=convergence, decisions=scores), data, dict(
        floor=6 * NOISE, order=12, slide=vars(pack.SLIDE), silica=vars(pack.SILICA),
        ideal='single geometry repeated; same noise, not 48 specimens', phase=PHASE)


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_pack.py', 'simulations/cassette_learning_pack.py',
                         'simulations/chladni_plates.py', 'tests/test_cassette_learning_pack.py',
                         'analysis/cassette_learning_capacity.py', 'analysis/cassette_learning_neuron.py',
                         *(str((NEURON / file).relative_to(ROOT)) for file in ('inventory.json', 'records.npz'))],
        ['NEURON', 'CAPACITY', 'PACK'], range(20261369, 20261372))