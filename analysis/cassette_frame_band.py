"""R273. From-rest and repeated one-site reads with and without a causal analog low-pass."""

from itertools import product

import numpy as np

from analysis.cassette_frame_balance import GAINS, MASSES, NOISE
from analysis.cassette_frame_echo import HELD, TEST_LABELS, anchor_map, classify
from analysis.cassette_frame_location import POINTS, SHIFT
from analysis.cassette_frame_sampling import PHASES, WINDOWS
from simulations.cassette_frame_null import basis, unit
from simulations.cassette_frame_plate import orbit
from simulations.cassette_frame_transient import CHECKPOINTS, one_site


def series(field, masses, quality=300., drift=0.):
    values = [np.stack(list(one_site(field, mass, PHASES, quality, drift))) for mass in (0., *masses)]
    return np.concatenate((values[0][:, :, :1], *values[1:]), axis=2)


def demodulate(records, count):
    ticks = WINDOWS.reshape(count, -1)
    kernel = np.exp(-1j * PHASES[ticks]) * (2 / ticks.shape[1])
    return np.einsum('...ij,ij->...i', records[..., ticks], kernel)


def sweep():
    sensors = orbit(POINTS[9])
    field = basis(receiver=SHIFT, sources=sensors)
    template = series(basis(sources=sensors), MASSES).real
    installed = 1 + .005 * GAINS[0]
    calibration = (series(field, ())[:, :, 0] * installed).real
    trials = []
    for ppm, quality in product((-50, 0, 50), (270., 300., 330.)):
        measures = series(field, MASSES + HELD, quality, ppm * 1e-6)
        for error in (0., 1e-4):
            trials.append((measures * installed * (1 + 1j * error * GAINS[0])).real)
        print('fixed pickup', ppm, quality, flush=True)
    records = np.concatenate(trials, axis=2)
    truth = np.tile(TEST_LABELS, len(trials))
    for filtered, name in enumerate(('direct', 'filtered')):
        for count in (3, 9):
            reference = demodulate(template[filtered], count)
            empty = demodulate(calibration[filtered], count)
            values = demodulate(records[filtered], count)
            for index, checkpoint in enumerate(CHECKPOINTS):
                rays = reference[index]
                operator = anchor_map(rays[0], empty[index], int(abs(rays[0]).argmax()))
                answers, margins = classify(values[index] @ operator.T, truth, rays)
                gain = np.linalg.norm(operator, ord=2) * np.sqrt(count / 3)
                radius = float(margins.min() / gain)
                certified = (answers == truth) & (margins > gain * NOISE)
                peak = max(abs(records[filtered, index, :, WINDOWS.ravel()]).max(),
                           abs(calibration[filtered, index, WINDOWS.ravel()]).max())
                span = float(2. ** np.ceil(np.log2(peak)))
                bits = int(np.floor(np.log2(2 * span * np.sqrt(6) / radius)) + 1) if certified.all() else None
                yield dict(path=name, cycles=count, checkpoint=checkpoint, cases=len(truth),
                           correct=int((answers == truth).sum()), certified=int(certified.sum()), lower=radius,
                           rank=int(np.linalg.matrix_rank(unit(rays), tol=1e-12)), peak=peak, span=span, bits=bits)