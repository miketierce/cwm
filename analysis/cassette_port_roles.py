"""Post-hoc four-port check on the existing preflight grid, not a fitted device."""

from itertools import product

import numpy as np

from simulations.cassette_preflight import COUPLINGS, LOSSES, MISMATCH, ROOT, chain_for
from simulations.coupled_cassette import load_evidence


ROLES = {'AB->CD': ([0, 1], [2, 3]), 'AC->BD': ([0, 2], [1, 3]), 'AD->BC': ([0, 3], [1, 2])}
TARGET = np.array([[1., 1.], [1., -1.]]) / np.sqrt(2.)
MIN_GAIN = np.sqrt(10.) * .01


def carrier_grid():
    anchors = load_evidence(ROOT)['termination']['gates']
    for anchor, coupling, loss, spread in product(anchors, COUPLINGS, LOSSES, MISMATCH):
        if coupling == loss == 0:
            continue
        chain = chain_for(anchor, 4, coupling, loss, spread)
        yield chain.response([anchor['frequency_hz']])[0] / anchor['quality'], spread


def compare(transfer, quarter_turn=False):
    """Drive the second input in quadrature and use the same phase convention at output two."""
    reference = np.diag([1., 1j if quarter_turn else 1.])
    effective = reference @ transfer @ reference
    power = abs(effective @ TARGET) ** 2
    total = power.sum(axis=0)
    contrast = np.divide(power[0] - power[1], total, out=np.zeros(2), where=total > 0)
    margin = min(contrast[0], -contrast[1])
    norm_sq = np.vdot(effective, effective).real
    scale = np.vdot(effective, TARGET) / norm_sq if norm_sq else 0.
    error = np.linalg.norm(scale * effective - TARGET) / np.linalg.norm(TARGET)
    return margin, error


def main():
    grid = list(carrier_grid())
    for name, (drive, listen) in ROLES.items():
        blocks = [matrix[np.ix_(listen, drive)] for matrix, _ in grid]
        singular = np.linalg.svd(blocks, compute_uv=False)
        rank_two = singular[:, 1] > 1e-10 * singular[:, 0]
        visible = singular[:, 1] >= MIN_GAIN
        print(name, 'connected', len(blocks), 'rank two', rank_two.sum(), 'both visible', visible.sum())
        if not visible.any():
            continue
        for rotated in (False, True):
            margins, errors = np.array([compare(block, rotated) for block in blocks]).T
            print('  quarter turn', rotated, 'best margin', round(margins[visible].max(), 5),
                  '4:1 both', np.count_nonzero(visible & (margins >= .6)),
                  'best relative error', round(errors[visible].min(), 5),
                  'within 10%', np.count_nonzero(visible & (errors <= .1)))
            if name == 'AD->BC' and not rotated:
                matched = np.array([spread == 0 for _, spread in grid])
                np.testing.assert_allclose(margins[matched], 0., atol=1e-11)
                print('  mirror-symmetric', matched.sum(), 'both visible', np.count_nonzero(matched & visible))


if __name__ == '__main__':
    main()