"""R254. Spatially local outages versus distributed observation frames."""

import numpy as np

from analysis.cassette_frame import RECORDS, RTOL, WIDTH, frame
from simulations.cassette_frame import SECTOR, SITES as RING_SITES, complete_triplets, possible_masks, ring, wired
from simulations.cassette_frame_plate import complete, layout, pickup


SEED = 20261230
MASK_SEED = 20261231
LOSSES = (0, 1, 4, 8, 12, 16, 20, 24, 28, 30, 31, 32, 33, 34)
NOISE = .001
TOLERANCE = .01
SITES = np.arange(RECORDS)


def orders(spread):
    if not spread:
        return np.arange(1, WIDTH // 2 + 1)
    cubes = {int(site ** 3 % RECORDS) for site in SITES}
    return np.array([order for order in range(1, RECORDS // 2 + 1) if order not in cubes])


def circular(modes, angles):
    phase = np.outer(angles, modes)
    return np.stack((np.cos(phase), np.sin(phase)), axis=-1).reshape(len(angles), -1)


def layouts(data):
    norm = np.linalg.norm(data.source)
    amplitude = norm / np.sqrt(WIDTH)
    separate = np.vstack((data.source, amplitude * data.normal))
    angles = SITES * (2 * np.pi / RECORDS)
    random = np.random.default_rng(SEED).standard_normal((RECORDS, WIDTH))
    repeated = np.eye(WIDTH)[np.floor(SITES * WIDTH / RECORDS).astype(int)]
    designs = dict(dark=data.source, anchor=frame(data, 'anchor')[0], concentrated=separate,
                   opposite=frame(data)[0], repeated=repeated, random=np.linalg.qr(random, mode='reduced')[0],
                   contiguous=circular(orders(False), angles), spread=circular(orders(True), angles))
    return {name: matrix * (norm / np.linalg.norm(matrix)) for name, matrix in designs.items()}


def masks(size, lost, kind):
    if lost < 0 or lost >= size:
        raise ValueError('invalid aperture loss')
    if not lost:
        return np.arange(size)[None]
    if kind == 'arc':
        return (np.arange(size)[:, None] + np.arange(lost, size)) % size
    if kind != 'scattered':
        raise ValueError('unknown mask geometry')
    rng = np.random.default_rng(MASK_SEED + size)
    return np.stack([rng.permutation(size)[lost:] for _ in range(RECORDS)])


def inspect(design, kept):
    singular = np.linalg.svd(design[kept], compute_uv=False)
    ranks = (singular > singular[:, :1] * RTOL).sum(axis=1)
    minimum = np.where(ranks == WIDTH, singular[:, -1], 0.)
    worst = int(minimum.argmin())
    gain = np.linalg.norm(design) / np.sqrt(WIDTH)
    return dict(tests=len(kept), deficient=int((ranks < WIDTH).sum()), min_rank=int(ranks.min()),
                passing=int((minimum * TOLERANCE >= NOISE * gain).sum()), worst=worst,
                amplification=float(gain / minimum[worst]) if minimum[worst] else None)


def witness(design, indices, weight):
    active = design[indices]
    left, singular, right = np.linalg.svd(active, full_matrices=True)
    rank = int(np.count_nonzero(singular > singular[0] * RTOL))
    inverse = np.linalg.pinv(active, rcond=RTOL)
    fields = weight.T
    scales = np.linalg.norm(fields, axis=0)
    signals = active @ fields
    decoded = inverse @ signals
    clean = np.linalg.norm(decoded - fields, axis=0) / scales
    hidden = np.linalg.norm(active @ right[-1])
    achieved = None
    if rank == WIDTH:
        gain = np.linalg.norm(design) / np.sqrt(WIDTH)
        noisy = signals + NOISE * gain * np.outer(left[:, WIDTH - 1], scales)
        achieved = float((np.linalg.norm(inverse @ noisy - decoded, axis=0) / scales).max())
        np.testing.assert_allclose(achieved, NOISE * gain / singular[-1], rtol=1e-4, atol=1e-10)
    return dict(clean=float(clean.max()), weakest=float(hidden), perturbed=achieved)


def sweep(data):
    for name, design in layouts(data).items():
        size = len(design)
        for lost in LOSSES + ((35,) if size > RECORDS else ()):
            for kind in ('arc', 'scattered'):
                kept = masks(size, lost, kind)
                row = inspect(design, kept)
                details = witness(design, kept[row['worst']], data.weight) if kind == 'arc' else {}
                yield dict(layout=name, sites=size, loss=lost, kind=kind, **row,
                           clean=details.get('clean'), weakest=details.get('weakest'),
                           perturbed=details.get('perturbed'))


def ring_sweep(data):
    harmonic = ring()
    electrical = wired()
    gram = abs(harmonic @ harmonic.T - electrical @ electrical.T).max()
    response = harmonic @ data.weight.T
    for lost in range(SECTOR + 2):
        for kind in ('arc', 'scattered'):
            kept = masks(RING_SITES, lost, kind)
            missing = np.ones((len(kept), RING_SITES), bool)
            missing[np.arange(len(kept))[:, None], kept] = False
            valid = (missing.reshape(-1, 3, SECTOR).sum(axis=1) <= 1).all(axis=1)
            record = inspect(harmonic, kept)
            alternative = inspect(electrical, kept)
            if record['passing'] != int(valid.sum()) or alternative['passing'] != int(valid.sum()):
                raise ValueError('different local and global identifiability')
            peak = None
            for holes in missing[valid]:
                observed = response.copy()
                observed[holes] = np.nan
                error = abs(complete_triplets(observed, holes) - response).max()
                peak = max(peak or 0., float(error))
            yield dict(loss=lost, kind=kind, **record, local=int(valid.sum()), exact_masks=possible_masks(lost),
                       peak=peak, gram=gram, wired=alternative['amplification'])


def quadrants(data):
    for pilot in (False, True):
        design = layout(pilot)
        count = design.shape[1]
        gain = np.linalg.norm(design) / np.sqrt(count)
        values = design @ data.weight[:, :count].T
        for lost in (-1, 0, 1, 2, 3):
            for center in ((True, False) if pilot else (False,)):
                keep = np.ones(len(design), bool)
                if lost >= 0:
                    keep[21 * lost:21 * (lost + 1)] = False
                if pilot:
                    keep[-1] = center
                singular = np.linalg.svd(design[keep], compute_uv=False)
                rank = int((singular > singular[0] * RTOL).sum())
                amplification = gain / singular[-1] if rank == count else None
                peak = None
                if lost >= 0 and (not pilot or center):
                    samples = values[:84].reshape(4, 21, -1).copy()
                    samples[lost] = np.nan
                    result = complete(samples, lost, values[-1] if center else None)
                    peak = abs(result.reshape(84, -1) - values[:84]).max()
                yield dict(fields=count, quadrant=lost, center=int(center), readings=int(keep.sum()), rank=rank,
                           amplification=amplification, passing=int(amplification is not None and
                                                                  NOISE * amplification <= TOLERANCE), peak=peak)


def footprints():
    angles = np.arange(8) * (np.pi / 4)
    directions = np.column_stack((np.cos(angles), np.sin(angles)))
    keeps = [np.r_[np.arange(84) // 21 != quadrant, True] for quadrant in range(4)]
    for spatial in (True, False):
        for center_mm in (1.5, 2.25, 3., 4.):
            design, widths = pickup(center_mm, spatial)
            gain = np.linalg.norm(design) / np.sqrt(WIDTH)
            inverses = [np.linalg.inv(design[keep]) for keep in keeps]
            noise = NOISE * gain * max(np.linalg.norm(matrix, ord=2) for matrix in inverses)
            for offset in (0, 1, 10, 25, 100, 250):
                bias = calibrated = 0.
                trials = directions if offset else directions[:1]
                for displacement in trials * (offset * 1e-6):
                    actual = pickup(center_mm, spatial, displacement)[0]
                    for keep, inverse in zip(keeps, inverses):
                        difference = inverse @ (actual[keep] - design[keep])
                        bias = max(bias, np.linalg.norm(difference, ord=2))
                        smallest = np.linalg.svd(actual[keep], compute_uv=False)[-1]
                        calibrated = max(calibrated, NOISE * gain / smallest)
                yield dict(noise='spatial' if spatial else 'average', center_mm=center_mm, offset_um=offset,
                           outside_mm=widths[0] * 1000, area_mm2=widths @ widths * 1e6, tests=4 * len(trials),
                           nominal=noise, bias=bias, upper=noise + bias, calibrated=calibrated,
                           passing=int(noise + bias <= TOLERANCE), refit_pass=int(calibrated <= TOLERANCE))