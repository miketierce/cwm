"""R61. Test a nominated KEEP window, at fixed launch spacing, on later responses."""

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_timed_programs import execution_sources, service, summarize, trials
from analysis.cassette_unread import BASE, BITS, LIMITS, METHOD, SHORT, all_slots, check, labels, load, save
from analysis.cassette_window_logic import (
    EARLY, FAST, LATER, PROTOCOL, ROOT, TERM_DIRECTORY, file_hash, fixed_program, rows, run_entries, taps_at,
)
from simulations.cassette_timed_logic import MAJORITY, TRIPLES, Timing, intervals, witness


SEEDS = (20267914, 20267915, 20267916)


def nomination(folder):
    manifest = folder / 'manifest.json'
    record = json.loads(manifest.read_text())
    if record['run'] != EARLY or record['band'] != FAST:
        raise ValueError('wrong nomination archive')
    for name, digest in {**record['captures'], **record['hashes']}.items():
        if file_hash(ROOT / name) != digest:
            raise ValueError(f'changed nomination source: {name}')
    choice, = rows(folder / 'ranking.csv', selected=True)
    if int(choice['center']) != record['center']:
        raise ValueError('inconsistent nomination')
    return record['center'], file_hash(manifest)


def later(center):
    paths, hashes = load()
    (bank, samples, methods), = [args for args in paths if args[0].window == FAST]
    entry, = [item for item in run_entries(ROOT, TERM_DIRECTORY) if item['run_id'] == LATER]
    frequency, phasors, starts, ends = fixed_program()
    np.testing.assert_allclose(frequency, bank.frequency, atol=1e-9)
    taps = list(all_slots(bank, samples, methods))
    grid = np.arange(0, center + 2 * SHORT, SHORT)
    frame = bank.timing['frame']
    nominal = next(item.decay for item, sample in zip(taps, samples) if sample.tail == 1.)
    offsets = np.concatenate((grid, frame + grid[-1] + grid, 2 * frame + grid[-1] + grid))
    data = {edge: taps_at(entry, frequency, starts, ends, offsets, edge) for edge in ('up', 'down')}
    groups = {}
    for sample, tap in zip(samples, taps):
        if sample.edge == 'filter':
            current = tap.last[0] * (nominal ** (grid / frame))[:, None, None, None]
            past = np.full((2, len(grid), 3), np.nan, complex)
        else:
            raw, *past = np.split(data[sample.edge][sample.capture], 3)
            if not np.isfinite(raw).all():
                raise ValueError('nominated read lacks recorded endpoints')
            current = raw[:, None, :, None] * phasors
        np.testing.assert_allclose(current[:BITS + 1], tap.last, atol=1e-9)
        for idle in (0, 1):
            ratio = tap.decay ** (1 + idle + grid[-1] / frame)
            fitted = tap.echo * (tap.decay ** (idle + (grid[-1] + grid) / frame))[:, None, None, None]
            supported = np.isfinite(past[idle])
            first = np.where(supported[:, None, :, None], past[idle][:, None, :, None] * phasors, fitted)
            for delay in grid[-3:]:
                indices = np.r_[np.arange(BITS), delay // SHORT]
                clock = Timing(current[indices], first[indices], fitted[indices], ratio)
                coverage = supported[[0, delay // SHORT]].sum(axis=1)
                groups.setdefault((idle, int(delay)), []).append((clock, coverage))
    return bank, samples, methods, hashes, groups


def corner(bank, sample, clock, limit):
    params = clock, bank.frequency, limit, bank.quiet, sample.lane.cutoff
    scores, absolute = intervals(*params, 2)
    early, late = scores[0, 0], scores[1, BITS]
    keep = late.min() < early.min()
    target = late if keep else early
    turn, code = np.unravel_index(target.argmin(), target.shape)
    expected = TRIPLES[code, 2] if keep else MAJORITY[code]
    _, _, raw, shift = witness(*params, BITS if keep else 0, turn, code, expected)
    realized = (raw + shift) * (2 * int(expected) - 1)
    np.testing.assert_allclose(realized, target.min(), atol=1e-8)
    return dict(early_mv=early.min(), late_mv=late.min(), minimum_mv=target.min(),
                absolute_mv=min(absolute[0, 0].min(), absolute[1, BITS].min()), keep=bool(keep),
                turn=turn, triple=code, wrong=bool((raw + shift > 0) != expected), realized_mv=realized)


def screen(bank, samples, methods, groups):
    gates = {(path, limit): check(methods[path][METHOD], bank.timing['wait'], True, 32, limit)
             for path, limit in product(methods, LIMITS)}
    for (idle, delay), tests in groups.items():
        for sample, (clock, coverage) in zip(samples, tests):
            path = 'filter' if sample.edge == 'filter' else 'plate'
            for limit in LIMITS:
                result = corner(bank, sample, clock, limit)
                gate = gates[path, limit]
                yield dict(path=path, **labels(sample), idle=idle, delay=delay, limit_us=limit,
                           early_supported=coverage[0], late_supported=coverage[1], **result,
                           shared_ok=gate['shared_ok'], eligible=bool(gate['shared_ok'] and result['minimum_mv'] > 0))


def ledger(bank, center, idle):
    previous = service(bank, idle)
    cycles = bank.timing['frame'] * (1 + idle) + center + SHORT
    stage_ms = cycles * 1000 / bank.frequency
    return dict(previous, center=center, cycles=cycles, stage_ms=stage_ms, program_ms=BITS * stage_ms,
                counter_ticks=cycles * round(126e6 / bank.frequency),
                late_to_slot_us=previous['late_to_slot_us'] + SHORT * 1e6 / bank.frequency)


def window_sources():
    return execution_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_window_logic.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    center, digest = nomination(base / 'nomination')
    bank, samples, methods, hashes, groups = later(center)
    bounds = list(screen(bank, samples, methods, groups))
    cases, costs = [], []
    for idle in (0, 1):
        clocks = [clock for clock, _ in groups[idle, center]]
        costs.append(ledger(bank, center, idle))
        for seed in SEEDS:
            cases.extend(trials(bank, samples, clocks, seed, idle))
    summary = list(summarize(cases))
    files = {'bounds.csv': bounds, 'cases.csv': cases, 'summary.csv': summary, 'costs.csv': costs}
    save(base / 'window', files, hashes, window_sources(), seeds=SEEDS, center=center, nomination_sha256=digest)
    for idle, delay in groups:
        subset = [row for row in bounds if row['path'] == 'plate' and row['idle'] == idle
                  and row['delay'] == delay and row['limit_us'] == .25]
        print('idle', idle, 'delay', delay, 'eligible', sum(row['eligible'] for row in subset),
              'of', len(subset), 'min mV', round(min(row['minimum_mv'] for row in subset), 3))
    for row in summary:
        if row['arm'] == 'timed' and row['path'] == 'plate':
            print(row['idle'], row['rms_us'], row['task'], 'errors', row['errors'], 'final', row['final_errors'])


if __name__ == '__main__':
    main()