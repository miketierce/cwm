"""Post-hoc R8 challenge: open-time authority and causal wire correction."""

import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from simulations.cassette_preflight import ROOT, native, select
from simulations.cassette_relational import (
    COUPLINGS, FILL, HOLD, MISMATCH, SEED, TARGETS, TICK, boundary, driven_maps,
    generator, phasor_noise,
)
from simulations.coupled_cassette import load_evidence


def levels(state, full):
    local = abs(state[..., 2]) ** 2 / abs(full[2]) ** 2
    field = np.sum(abs(state) ** 2, axis=-1) / np.sum(abs(full) ** 2)
    return local, field


def hold(level, target):
    return np.mean(abs(level - target) <= .05, axis=0) >= .9


def duty_scan(anchor, coupling, mismatch, kind):
    """Scan all 21 low-load fractions at two finite periods plus the fast limit."""
    increment = boundary(anchor, kind)
    steady, _, _ = driven_maps(generator(anchor, coupling, mismatch), increment)
    high = int(np.argmax(abs(steady[:, 2])))
    matrix = generator(anchor, coupling, mismatch, shifted=True)
    shifted, free, forced = driven_maps(matrix, increment)
    state = np.zeros(3, complex)
    for _ in range(FILL):
        state = free[high] @ state + forced[high]
    counts = np.arange(21)
    fractions = counts / 20
    for period in (0., 1., 4.):
        if period == 0:
            duty = high + (1 - 2 * high) * fractions
            averaged = np.repeat(matrix[None], len(duty), axis=0)
            averaged[:, 1, 1] += duty * increment
            equilibria = np.linalg.inv(-averaged)[:, :, 0]
            np.testing.assert_allclose(equilibria[[0, -1]], shifted[[high, 1 - high]], atol=1e-12)
            tail = equilibria[None]
        else:
            _, move, drive = driven_maps(matrix, increment, period / 20)
            field = np.tile(state, (len(duty), 1))
            trajectory = []
            for step in range(round(HOLD * TICK * 20 / period)):
                chosen = np.where(step % 20 < counts, 1 - high, high)
                field = np.einsum('bij,bj->bi', move[chosen], field) + drive[chosen]
                trajectory.append(field)
            tail = np.array(trajectory[len(trajectory) // 2:])
        local, total = levels(tail, steady[high])
        for target in TARGETS:
            local_ok, field_ok = hold(local, target), hold(total, target)
            for index, fraction in enumerate(fractions):
                yield dict(period_tau=period, target=target, low_duty=fraction,
                           local_mean=local[:, index].mean(), field_mean=total[:, index].mean(),
                           local_ok=local_ok[index], field_ok=field_ok[index],
                           both=local_ok[index] and field_ok[index])


def source_control(anchor, coupling, mismatch, seed, block):
    """Same A drive cap and fixed load. The monitor is upstream of the transducer."""
    increment = boundary(anchor, 'historical')
    steady, _, _ = driven_maps(generator(anchor, coupling, mismatch), increment)
    high = int(np.argmax(abs(steady[:, 2])))
    _, move, drive = driven_maps(generator(anchor, coupling, mismatch, shifted=True), increment)
    random = np.random.default_rng(seed)
    patterns = np.array([.85, 1.15, .9, 1.1, 1.]) * np.exp(1j * np.deg2rad([12, -12, 6, -6, 0]))
    source = np.ones(FILL + HOLD, complex)
    source[FILL:] = np.resize(np.repeat(patterns, block), HOLD)
    noise = phasor_noise(random, len(source), .002)
    arms = list(product(TARGETS, (True, False), ('fixed', 'amplitude', 'complex')))
    targets = np.array([target for target, _, _ in arms])
    prefill = np.array([full for _, full, _ in arms])
    modes = np.array([mode for _, _, mode in arms])
    state = np.zeros((len(arms), 3), complex)
    previous = np.ones(len(arms), complex)
    history, effort = [], np.zeros(len(arms))
    for step, actual in enumerate(source):
        if step < FILL:
            command = prefill.astype(complex)
        else:
            factor = np.where(modes == 'fixed', 1., np.where(modes == 'amplitude', abs(previous), previous))
            command = np.sqrt(targets) / factor
            command /= np.maximum(1., abs(command))
        delivered = command * actual
        state = state @ move[high].T + delivered[:, None] * drive[high]
        history.append(state)
        effort += TICK * abs(command) ** 2
        previous = np.divide(delivered + noise[step], command, out=np.ones_like(command), where=abs(command) > .1)
    local, total = levels(np.array(history)[-HOLD // 2:], steady[high])
    local_ok, field_ok = hold(local, targets), hold(total, targets)
    for index, (target, full, mode) in enumerate(arms):
        yield dict(seed=seed, block=block, target=target, prefill=full, mode=mode,
                   local_ok=local_ok[index], field_ok=field_ok[index], both=local_ok[index] and field_ok[index],
                   local_mae=abs(local[:, index] - target).mean(), field_mae=abs(total[:, index] - target).mean(),
                   effort=effort[index])


def challenge(anchors):
    duty, source = [], []
    for anchor, coupling, mismatch in product(anchors, COUPLINGS, MISMATCH):
        design = dict(window=anchor['window'], coupling=coupling, mismatch=mismatch)
        for kind in ('historical', 'one_linewidth'):
            duty.extend(dict(**design, kind=kind, **entry) for entry in duty_scan(anchor, coupling, mismatch, kind))
        for seed, block in product(range(SEED, SEED + 3), (10, 1)):
            source.extend(dict(**design, **row) for row in source_control(anchor, coupling, mismatch, seed, block))
    summary = {'duty': {}, 'source': {}}
    for kind, period in product(('historical', 'one_linewidth'), (0., 1., 4.)):
        subset = select(duty, kind=kind, period_tau=period)
        summary['duty'][f'{kind}/{period}'] = {
            flag: len({(row['window'], row['coupling'], row['mismatch'], row['target'])
                       for row in subset if row[flag]}) for flag in ('local_ok', 'field_ok', 'both')}
    for block, full, mode in product((10, 1), (True, False), ('fixed', 'amplitude', 'complex')):
        subset = select(source, block=block, prefill=full, mode=mode)
        summary['source'][f'{block}/{full}/{mode}'] = dict(
            cases=len(subset), both=sum(int(row['both']) for row in subset),
            local_mae=np.median([row['local_mae'] for row in subset]),
            effort=np.median([row['effort'] for row in subset]))
    return summary, {'duty': duty, 'source': source}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/results/coupled_cassette/door_20261212')
    output = parser.parse_args().output
    anchors = load_evidence(ROOT)['termination']['gates']
    summary, tables = challenge(anchors)
    summary['anchors'] = anchors
    summary['hashes'] = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (Path(__file__), ROOT / 'simulations/cassette_relational.py')}
    output.mkdir(parents=True, exist_ok=False)
    for name, records in tables.items():
        with (output / f'{name}.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
    (output / 'summary.json').write_text(json.dumps(summary, allow_nan=False, default=native, indent=2) + '\n')
    print(json.dumps({name: summary[name] for name in tables}, default=native, indent=2))


if __name__ == '__main__':
    main()