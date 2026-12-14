"""R26. What can the existing symmetric four-site model do before detection?"""

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_port_roles import MIN_GAIN, ROLES, TARGET
from simulations.cassette_mixer import (
    CONTRAST, DRIVE_TIME, ERROR, FREE_TIME, block, choose, envelope, exact_pulse, metrics, schedules,
)
from simulations.cassette_preflight import COUPLINGS, LOSSES, ROOT, chain_for
from simulations.coupled_cassette import load_evidence


OUTPUT = ROOT / 'data/results/coupled_cassette/mixer_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_MIXER_PROTOCOL.md'
REGIMES = dict(steady=np.array([0]), step=np.flatnonzero((FREE_TIME == 0) & np.isfinite(DRIVE_TIME)),
               coast=np.flatnonzero(FREE_TIME > 0))


def parity(transfer):
    output = transfer @ TARGET
    product_real = (output[0] * output[1].conj()).real
    return dict(visible=np.linalg.svd(transfer, compute_uv=False)[1] >= MIN_GAIN,
                largest_power_difference=max(abs(abs(output[0]) ** 2 - abs(output[1]) ** 2)),
                sign_ok=product_real[0] > 0 and product_real[1] < 0)


def evaluate(chain, quality, scores, indices, roles, phase):
    visible = scores['gain'][indices] >= MIN_GAIN
    qualified = visible & (scores['margin'][indices] >= CONTRAST)
    nominal = qualified & (scores['error'][indices] <= ERROR)
    row = dict(schedules=len(indices), visible=int(visible.sum()), routes=int(qualified.sum()),
               nominal=int(nominal.sum()),
               best_margin=max(scores['margin'][indices[visible]], default=None),
               best_error=min(scores['error'][indices[visible]], default=None),
               duration=None, coast=None, gain=None, margin=None, error=None, scale_re=None,
               scale_im=None, exact_gain=None, exact_margin=None, exact_error=None, confirmed=False)
    choice = choose(scores, indices)
    if choice is None:
        return row
    duration, coast = DRIVE_TIME[choice], FREE_TIME[choice]
    raw, _ = exact_pulse(chain, quality, duration, coast, np.eye(chain.size))
    scale = scores['scale'][choice]
    exact = metrics(block(raw, *roles, phase), scale)
    ok = exact['gain'] >= MIN_GAIN and exact['margin'] >= CONTRAST and exact['error'] <= ERROR
    row.update(duration=duration, coast=coast, gain=scores['gain'][choice], margin=scores['margin'][choice],
               error=scores['error'][choice], scale_re=scale.real, scale_im=scale.imag, exact_gain=exact['gain'],
               exact_margin=exact['margin'], exact_error=exact['error'], confirmed=bool(ok and nominal.any()))
    return row


def sweep(anchors):
    checks, rows = [], []
    for anchor, coupling, loss in product(anchors, COUPLINGS, LOSSES):
        if coupling == loss == 0:
            continue
        labels = dict(window=anchor['window'], coupling=coupling, loss=loss)
        chain = chain_for(anchor, 4, coupling, loss, 0.)
        quality = anchor['quality']
        maps = schedules(envelope(chain, quality))
        np.testing.assert_allclose(maps[0], 1j * chain.response([anchor['frequency_hz']])[0] / quality,
                                   atol=1e-11)
        checks.append(dict(**labels, **parity(block(maps[0], *ROLES['AD->BC']))))
        for (name, roles), phase in product(ROLES.items(), (False, True)):
            scores = metrics(block(maps, *roles, phase))
            for regime, indices in REGIMES.items():
                result = evaluate(chain, quality, scores, indices, roles, phase)
                rows.append(dict(**labels, ports=name, quarter_turn=phase, regime=regime, **result))
    return checks, rows


def summarize(rows):
    for name, phase, regime in product(ROLES, (False, True), REGIMES):
        cases = [row for row in rows if (row['ports'], row['quarter_turn'], row['regime']) == (name, phase, regime)]
        yield dict(ports=name, quarter_turn=phase, regime=regime, cases=len(cases),
                   visible=sum(bool(row['visible']) for row in cases), routes=sum(bool(row['routes']) for row in cases),
                   nominal=sum(bool(row['nominal']) for row in cases), confirmed=sum(row['confirmed'] for row in cases),
                   min_error=min((row['best_error'] for row in cases if row['visible']), default=None))


def save_run(folder, tables, sources, **settings):
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources}
    folder.mkdir(parents=True, exist_ok=False)
    for filename, records in tables.items():
        write_table(folder / filename, records)
    manifest = dict(hashes=hashes, files={name: len(rows) for name, rows in tables.items()},
                    numpy=np.__version__, **settings)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')


def sources():
    return [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_port_roles.py',
            ROOT / 'simulations/cassette_mixer.py', ROOT / 'simulations/cassette_preflight.py',
            ROOT / 'simulations/coupled_cassette.py', ROOT / 'data/results/k_eff/termination_20261029/confirm_result.json']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT / 'timing')
    output = parser.parse_args().output
    checks, rows = sweep(load_evidence(ROOT)['termination']['gates'])
    summary = list(summarize(rows))
    identity = parity(np.eye(2))
    print('Correct parity from cross product:', sum(row['sign_ok'] for row in checks), '/', len(checks),
          'visible', sum(row['visible'] for row in checks), 'identity', identity['sign_ok'])
    save_run(output, {'parity.csv': checks, 'timing.csv': rows, 'summary.csv': summary}, sources(),
             identity_parity=bool(identity['sign_ok']), min_gain=MIN_GAIN, margin=CONTRAST, error=ERROR)
    for entry in summary:
        print(*entry.values())


if __name__ == '__main__':
    main()