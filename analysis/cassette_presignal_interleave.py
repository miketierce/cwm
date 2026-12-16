"""R300. Partition each dense read into four coherent interleaves."""

import numpy as np

from analysis.cassette_innovation_drift import quantized
from analysis.cassette_presignal_aperture import banks
from analysis.cassette_presignal_forecast import cycles
from analysis.cassette_presignal_mirror import PAIRS, compare


def identity(samples, other, raw):
    groups = dict(nominal=raw[0], primary=samples.observed[:, :, 0], secondary=other.observed,
                  primary_calibration=samples.calibration[:, 0], secondary_calibration=other.calibration)
    for name, values in groups.items():
        for bits in (0, 12):
            measured, clipped = quantized(values, bits)
            dense = cycles(measured)
            sparse = np.stack([cycles(measured[..., offset::4], stride=4, offset=offset) for offset in range(4)])
            residual = abs(dense - sparse.mean(axis=0)).max()
            if residual > 1e-11:
                raise ValueError('the four phases do not reconstruct the full aperture')
            yield dict(source=name, bits=bits, clipped=clipped, phasors=dense.size, residual=residual,
                       peak=abs(dense).max(), departure=abs(sparse - dense).max(),
                       rms=np.sqrt(np.mean(abs(sparse - dense) ** 2)))


def sweep(samples, other, raw):
    shifted = other._replace(observed=other.observed[:, ::-1])
    for offset in range(4):
        bank = banks(raw, 4, offset)[0]
        for matched, pair in ((True, other), (False, shifted)):
            for row in compare(samples, pair, (12,), ('phase',), bank, 4, {'bridge9': PAIRS['bridge9']}, offset):
                delay = row.pop('delay_us')
                if matched and not delay:
                    continue
                clock = 'shared' if matched else ('first' if delay else 'second')
                yield dict(offset=offset, clock=clock, **row)