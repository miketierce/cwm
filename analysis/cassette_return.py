"""R99. Does the weak interval of one sign make room to read the other?"""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_coast import (
    BASE, LIMIT, METHOD, ROOT, SHIFTS, TERM_DIRECTORY, archived, experiment, gates, labels, packet_sources,
    run_entries, save,
)
from analysis.cassette_coast import PROTOCOL as COAST_PROTOCOL
from simulations.cassette_residual import OFFSET, PAIRS, PORTS, Packet, adverse_factors, arc, projected_range


PROTOCOL = ROOT / 'docs/CASSETTE_RETURN_PROTOCOL.md'
DELAYS = np.arange(4, 225, 4)
WINDOWS = {'newer': (124, 1), 'older': (184, 0)}
SEEDS = (20269714, 20269715, 20269716)


def sources():
    return packet_sources() + [Path(__file__), PROTOCOL, COAST_PROTOCOL, ROOT / 'analysis/cassette_coast.py']


def responses(bank, samples, methods, clocks, entry, delays, spacing=61):
    rate = entry['settings']['sample_rate_hz']
    width, frame = bank.timing['probe'], bank.timing['frame']
    age = np.asarray(delays)[:, None] + np.array([spacing, 0])
    cycles = np.stack((age + width, age), axis=1)
    offsets = np.array(SHIFTS) / rate
    raw = archived(entry, bank, cycles, offsets)
    nominal = next(sample.lane.decay for sample in samples if sample.tail == 1.)
    for sample, clock in zip(samples, clocks):
        if sample.edge == 'filter':
            shifted = age[:, None, :] + (offsets * bank.frequency)[None, :, None]
            response = nominal ** (shifted / frame)
            current = response[:, :, None, :, None] * clock.current[1, 0, :, 2, None, :]
        else:
            terms = raw[sample.edge, sample.capture].transpose(1, 0, 2)
            axis = sample.lane.axis * (-1j) ** np.arange(4)
            command = methods['plate'][METHOD].phasor[:, 2] * axis[:, None]
            current = terms[:, :, None, :, None] * command[:, None, :]
        if not np.isfinite(current).all():
            raise ValueError('missing target projection')
        decay = sample.lane.decay ** (age / frame)
        older = decay[:, None, None, :, None] * clock.fitted[None, :, 0, :, 2, None, :]
        yield Packet(current, older, clock.ratio)


def clearance(model, angle, guard, port, rotations=arc(2.), prefix=True):
    axes = np.asarray(rotations)[:, None, None, None, None, None]
    def limits(terms):
        return [values[..., PORTS, PAIRS].sum(axis=-1) for values in projected_range(axes * terms, angle)]

    low, high = limits(model.current)
    bottom, top = limits(model.previous)
    ratio = abs(model.ratio)
    if prefix:
        remainder = 1.1 * abs(axes * model.previous).max(axis=-1).sum(axis=-1) * ratio / (1 - ratio)
        bottom -= remainder[..., None]
        top += remainder[..., None]
    zero = np.zeros_like(bottom[..., :1])
    low = low[..., None, :] + np.concatenate((bottom, zero), axis=-1)[..., None]
    high = high[..., None, :] + np.concatenate((top, zero), axis=-1)[..., None]
    return np.where(PAIRS[:, port], low, -high) - guard


def replay(model, index, port, angle, guard):
    phases = np.array([-2., 0., 2.])
    axes = np.exp(1j * np.deg2rad(phases))
    data = Packet(model.current[index:index + 1], model.previous[index:index + 1], model.ratio)
    values = clearance(data, angle, guard, port, axes, False)[:, 0]
    ref, shift, turn, prior, code = np.unravel_index(values.argmin(), values.shape)
    direction = 2 * PAIRS[code, port] - 1
    terms = [data.current[0, shift, turn, PORTS, PAIRS[code]]]
    if prior < 4:
        terms.insert(0, data.previous[0, shift, turn, PORTS, PAIRS[prior]])
    projected = np.stack(terms) * axes[ref]
    drive = adverse_factors(-direction * projected, angle)
    parts = (projected * drive).real
    actual = direction * parts.sum() - guard
    np.testing.assert_allclose(actual, values.min(), rtol=0, atol=1e-8)
    return dict(phase_deg=phases[ref], shift=SHIFTS[shift], turn=turn, previous=prior, current=code,
                earlier_mv=parts[-1, 0], later_mv=parts[-1, 1], old_mv=parts[:-1].sum(), target=PAIRS[code, port],
                replay_mv=actual, wrong=bool((direction * actual > 0) != PAIRS[code, port]),
                gains=' '.join(str(float(abs(value))) for value in drive.ravel()),
                phases=' '.join(str(float(np.angle(value))) for value in drive.ravel()))


def archives():
    entries = sorted(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    return {'earlier': entries[0], 'later': entries[-1]}


def screen(bank, samples, methods, clocks):
    angle = 2 * np.pi * bank.frequency * LIMIT * 1e-6
    checks = gates(bank, methods)
    cases, histories, curves = [], [], []
    for name, entry in archives().items():
        models = responses(bank, samples, methods, clocks, entry, DELAYS)
        for sample, model in zip(samples, models):
            path = 'filter' if sample.edge == 'filter' else 'plate'
            if path == 'filter' and name == 'earlier':
                continue
            identity = dict(archive=name, path=path, **labels(sample))
            guard = 3 * bank.quiet + OFFSET * sample.lane.cutoff
            for target, (delay, port) in WINDOWS.items():
                bounds = clearance(model, angle, guard, port)
                minima = bounds.min(axis=(0, 2, 3, 4, 5))
                rest = bounds[..., -1, :].min(axis=(0, 2, 3, 4))
                for index, offset in enumerate(DELAYS):
                    cases.append(dict(**identity, target=target, delay=offset, minimum_mv=minima[index],
                                      rest_mv=rest[index], passed=bool(checks[path]['shared_ok'] and minima[index] > 0)))
                index = int(np.flatnonzero(DELAYS == delay)[0])
                example = replay(model, index, port, angle, guard)
                if example['replay_mv'] < minima[index] - 1e-8:
                    raise ValueError('inconsistent two-sign bound')
                histories.append(dict(**identity, read=target, delay=delay, minimum_mv=minima[index], **example))
    for name, path in (('earlier', 'plate'), ('later', 'plate'), ('later', 'filter')):
        for target in WINDOWS:
            rows = [row for row in cases if (row['archive'], row['path'], row['target']) == (name, path, target)]
            for delay in DELAYS:
                group = [row for row in rows if row['delay'] == delay]
                curves.append(dict(archive=name, path=path, target=target, delay=delay, models=len(group),
                                   passed=sum(row['passed'] for row in group), minimum_mv=min(row['minimum_mv'] for row in group),
                                   rest_mv=min(row['rest_mv'] for row in group)))
    return cases, histories, curves


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'return')
    output = parser.parse_args().output
    bank, samples, methods, hashes, _, clocks, _ = experiment()
    cases, histories, curves = screen(bank, samples, methods, clocks)
    files = {'cases.csv': cases, 'histories.csv': histories, 'curves.csv': curves}
    save(output, files, hashes, sources(), windows=WINDOWS, spacing=61, launch_limit_us=LIMIT,
         records={key: value['run_id'] for key, value in archives().items()})
    for name, path in (('earlier', 'plate'), ('later', 'plate'), ('later', 'filter')):
        for target, (delay, _) in WINDOWS.items():
            group = [row for row in curves if (row['archive'], row['path'], row['target']) == (name, path, target)]
            selected, = [row for row in group if row['delay'] == delay]
            best = max(group, key=lambda row: row['minimum_mv'])
            wrong = sum(row['wrong'] for row in histories if (row['archive'], row['path'], row['read']) == (name, path, target))
            print(name, path, target, delay, selected['passed'], '/', selected['models'], 'min mV', round(selected['minimum_mv'], 3),
                  'wrong', wrong, 'best diagnostic', best['delay'], round(best['minimum_mv'], 3))


if __name__ == '__main__':
    main()