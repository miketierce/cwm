"""R290. Veto based only on uncontaminated pre-contact samples."""

from itertools import product

import numpy as np

from analysis.cassette_presignal import (
    BOUND, DRIFTS, PREFIX, SENSORS, baseline_errors, basis, coast, prefix, times,
)


def residual(installation, directions, observations):
    design = np.column_stack((installation, directions))
    left, singular, _ = np.linalg.svd(design, full_matrices=False)
    rank = int((singular > singular[0] * 1e-12).sum())
    projection = left[:, :rank]
    remainder = observations - (observations @ projection) @ projection.T
    return np.linalg.norm(remainder, axis=-1)


def calibration(ticks=PREFIX):
    field = basis(sources=SENSORS)
    seconds = times(ticks)
    reference = coast(field, seconds)
    quality = (coast(field, seconds, 303.) - coast(field, seconds, 297.)).real / 2
    drift = (coast(field, seconds, ppm=5.) - coast(field, seconds, ppm=-5.)).real / 2
    directions = np.column_stack((-reference.imag, quality, drift))
    training = []
    for ppm, loss in product((-50., 0., 50.), (270., 300., 330.)):
        trace = coast(field, seconds, loss, ppm)
        for real, imaginary in product((-.0001, .0001), repeat=2):
            training.append((trace * (1 + real) * (1 + 1j * imaginary)).real)
    for name, axes in (('scale', directions[:, :0]), ('physical', directions)):
        maximum = float(residual(reference.real, axes, np.stack(training)).max())
        yield name, axes, maximum + 2 * BOUND


def veto(data):
    errors = np.stack(list(baseline_errors()), axis=1)
    for name, axes, threshold in calibration():
        for index, (installed, measured) in enumerate(zip(prefix(data.before), prefix(data.current))):
            scores = residual(installed, axes, measured)
            for condition, score in enumerate(scores):
                ppm, loss = DRIFTS[condition]
                failed = errors[index, condition]
                yield dict(method=name, fixture=index, condition=condition, ppm=ppm, loss=loss,
                           threshold=threshold, residual=score, accepted=int(score < threshold),
                           stable=int(abs(score - threshold) > BOUND), false=int(failed[0]),
                           other=int(failed[1:].sum()))


def summary(records):
    for method, condition in product(('scale', 'physical'), range(len(DRIFTS))):
        group = [row for row in records if row['method'] == method and row['condition'] == condition]
        unsafe = [row for row in group if row['false'] or row['other']]
        ceiling = min((row['residual'] for row in unsafe), default=np.inf)
        passed = [row for row in group if row['accepted']]
        yield dict(method=method, condition=condition, fixtures=len(group), unsafe=len(unsafe),
                   accepted=len(passed), stable_pass=sum(row['stable'] for row in passed),
                   safe_refused=sum(not row['accepted'] and not (row['false'] or row['other']) for row in group),
                   refused=5 * (len(group) - len(passed)), false=sum(row['false'] for row in passed),
                   other=sum(row['other'] for row in passed), hindsight=sum(row['residual'] < ceiling for row in group))