"""R56. Equal bit pairs write the carry sign. Unlike pairs consume time but no launch."""

import argparse
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_commutation import check
from analysis.cassette_continuous_study import ROOT, load, save
from analysis.cassette_field_carry import BASE, LIMITS, labels, sources
from analysis.cassette_four_slots import ages, edges
from simulations.cassette_adder import projected_range
from simulations.cassette_field_carry import BITS, METHOD, OFFSET, depth
from simulations.coupled_cassette import TERM_DIRECTORY, run_entries


PROTOCOL = ROOT / 'docs/CASSETTE_QUIET_CARRY_PROTOCOL.md'
PAIRS = {'F2:73500': (0, 1), 'F2:105000': (1, 2)}
SHORT = 4


@dataclass(frozen=True)
class Response:
    last: np.ndarray
    older: np.ndarray
    supported: np.ndarray
    echo: np.ndarray
    decay: complex
    coast: complex


def traces(bank, entry):
    frame = bank.timing['frame']
    selected = list(PAIRS[bank.window])
    widths = np.array([next(row['cycles'] for row in bank.commands if row['path'] == 'plate' and row['slot'] == slot)
                       for slot in range(3)])
    starts, ends = ages(widths, bank.timing['wait'])
    offsets = SHORT * np.arange(2 * BITS + 1)[:, None]
    results = {}
    for edge in ('up', 'down'):
        span = frame + int(starts[selected].max() + offsets.max())
        trace = edges(entry, bank.window, bank.frequency, span, edge == 'up')
        for lag in (0, frame):
            taps = trace[:, starts[selected] + offsets + lag] - trace[:, ends[selected] + offsets + lag]
            results[edge, lag] = taps if edge == 'up' else -taps
    return results


def responses(bank, samples, clocks):
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda item: item['run_id'])
    data = traces(bank, entry)
    selected = list(PAIRS[bank.window])
    frame = bank.timing['frame']
    nominal = next(item.lane.decay for item in samples if item.tail == 1.)
    ages_old = np.arange(2 * BITS + 1)
    for sample in samples:
        path = 'filter' if sample.edge == 'filter' else 'plate'
        scale = (sample.lane.axis * (-1j) ** np.arange(4))[:, None, None]
        current, echo = sample.maps[METHOD][:, :, selected] * scale
        decay = sample.lane.decay
        for cycles in (frame, SHORT):
            coast = decay ** (cycles / frame)
            older = echo * (coast ** ages_old)[:, None, None, None]
            supported = np.zeros((len(ages_old), 2), bool)
            if cycles == frame:
                last = np.concatenate((current[None], older[:BITS]))
            elif path == 'filter':
                last = current * (nominal ** (cycles * ages_old[:BITS + 1] / frame))[:, None, None, None]
            else:
                phasor = clocks[path][METHOD].phasor[:, selected] * scale
                taps = data[sample.edge, 0][sample.capture, :BITS + 1]
                if not np.isfinite(taps).all():
                    raise ValueError('unsupported last write')
                last = taps[:, None, :, None] * phasor
            np.testing.assert_allclose(last[0], current, atol=1e-9)
            if path == 'plate':
                count = 1 if cycles == frame else len(ages_old)
                recorded = data[sample.edge, frame][sample.capture, :count]
                supported[:count] = np.isfinite(recorded)
                measured = recorded[:, None, :, None] * clocks[path][METHOD].phasor[:, selected] * scale
                older[:count] = np.where(supported[:count, None, :, None], measured, older[:count])
            yield sample, path, cycles, Response(last, older, supported, echo, decay, coast)


def history_cost(response):
    """Previous writes end at least one frame apart, with 0-8 neutral commands between them."""
    magnitude = abs(response.decay)
    if magnitude >= 1 or abs(response.coast) > 1:
        raise ValueError('nondecaying field')
    maximum = 1.1 * abs(response.echo).sum(axis=-2).max()
    first = maximum * abs(response.coast) ** np.arange(BITS + 1)
    remaining = first * magnitude / (1 - magnitude)
    observed = 1.1 * abs(response.older).sum(axis=-2).max(axis=(1, 2))
    possible = np.lib.stride_tricks.sliding_window_view(observed, BITS + 1).max(axis=1)
    return first + remaining, np.maximum(first, possible) + remaining


def signed_margin(response, frequency, limit):
    low, high = projected_range(response.last, 2 * np.pi * frequency * limit * 1e-6)
    return np.stack((-high[..., 0].sum(axis=-1), low[..., 1].sum(axis=-1)), axis=-1)


def budgets(bank, samples, clocks):
    switches = {(path, limit): check(clocks[path][METHOD], bank.timing['wait'], True, 32, limit)
                for path, limit in product(clocks, LIMITS)}
    for sample, path, cycles, response in responses(bank, samples, clocks):
        nominal, stressed = history_cost(response)
        guard = 3 * bank.quiet + OFFSET * sample.lane.cutoff
        for limit in LIMITS:
            switch = switches[path, limit]
            signal = signed_margin(response, bank.frequency, limit).min(axis=(1, 2))
            margins = signal - stressed - guard
            for length, slack in enumerate(margins):
                support = response.supported[length:length + BITS + 1]
                yield dict(window=bank.window, path=path, **labels(sample), cycles=cycles, limit_us=limit,
                           length=length, signal_mv=signal[length], old_mv=nominal[length],
                           stressed_mv=stressed[length], guard_mv=guard, older_endpoints=int(support.sum()),
                           nominal_mv=signal[length] - nominal[length] - guard, slack_mv=slack,
                           shared_ok=switch['shared_ok'], spare_ticks=switch['spare_ticks'],
                           separated=bool(slack > 0), eligible=bool(slack > 0 and switch['shared_ok']))


def summarize(rows):
    groups = {}
    for row in rows:
        key = row['window'], row['path'], row['cycles'], row['limit_us']
        groups.setdefault(key, []).append(row)
    for (window, path, cycles, limit), group in groups.items():
        matrix = np.array([row['slack_mv'] for row in group]).reshape(-1, BITS + 1)
        minima = matrix.min(axis=0)
        worst = min(group, key=lambda row: row['slack_mv'])
        yield dict(window=window, path=path, cycles=cycles, limit_us=limit, models=len(matrix),
                   handoffs=int((matrix[:, :2] > 0).all(axis=1).sum()), byte=int((matrix > 0).all(axis=1).sum()),
                   depth=depth(minima), minimum_mv=worst['slack_mv'], edge=worst['edge'], capture=worst['capture'],
                   tail=worst['tail'], length=worst['length'], shared_ok=worst['shared_ok'],
                   eligible=all(row['eligible'] for row in group),
                   **{f'depth_{index}_mv': value for index, value in enumerate(minima)})


def quiet_sources():
    return sources() + [Path(__file__), PROTOCOL]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'quiet')
    output = parser.parse_args().output
    paths, hashes = load()
    rows = [row for args in paths for row in budgets(*args)]
    summary = list(summarize(rows))
    save(output, {'cases.csv': rows, 'summary.csv': summary}, hashes, quiet_sources(),
         pairs=PAIRS, short=SHORT, limits_us=LIMITS, offset=OFFSET)
    for row in summary:
        if row['limit_us'] == .25:
            print(row['window'], row['path'], row['cycles'], 'depth', row['depth'], 'one', row['handoffs'],
                  'byte', row['byte'], '/', row['models'], 'min mV', round(row['minimum_mv'], 3),
                  'at', row['edge'], row['capture'], row['tail'], row['length'], 'eligible', row['eligible'])


if __name__ == '__main__':
    main()