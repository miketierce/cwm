"""R58. An unread three-input field supplies the carry for eight higher pairs."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_clock_bounds import TRIPLES
from analysis.cassette_commutation import check
from analysis.cassette_quiet_study import (
    BASE, BITS, LIMITS, METHOD, OFFSET, PAIRS, ROOT, SHORT, Response, ages, edges, labels, load,
    quiet_sources, run_entries, save, TERM_DIRECTORY,
)
from simulations.cassette_adder import projected_range
from simulations.cassette_quiet_carry import HOLD, encode


PROTOCOL = ROOT / 'docs/CASSETTE_UNREAD_PROTOCOL.md'
SEEDS = (20267714, 20267715, 20267716)
JITTER = (.25, .5)
WRITES = ('both', 'first', 'second')


def digital_check():
    index = np.arange(1 << 19)
    left, right, initial = index >> 10, index >> 1 & 511, index & 1
    carry = ((left & 1) + (right & 1) + initial) >> 1
    for command in encode(left >> 1, right >> 1, 0)[:, 1:].T:
        carry = np.where(command == HOLD, carry, command)
    np.testing.assert_array_equal(carry, (left + right + initial) >> 9)
    np.testing.assert_array_equal(carry[1::2], (left >= 511 - right)[1::2])
    return len(index)


def all_slots(bank, samples, methods):
    entry = max(run_entries(ROOT, TERM_DIRECTORY), key=lambda item: item['run_id'])
    frame = bank.timing['frame']
    widths = np.array([next(row['cycles'] for row in bank.commands if row['path'] == 'plate' and row['slot'] == slot)
                       for slot in range(3)])
    starts, ends = ages(widths, bank.timing['wait'])
    offsets = SHORT * np.arange(2 * BITS + 1)[:, None]
    archive = {}
    for edge in ('up', 'down'):
        trace = edges(entry, bank.window, bank.frequency, 2 * frame + int(offsets.max()), edge == 'up')
        for lag in (0, frame):
            raw = trace[:, starts + offsets + lag] - trace[:, ends + offsets + lag]
            archive[edge, lag] = raw if edge == 'up' else -raw
    nominal = next(item.lane.decay for item in samples if item.tail == 1.)
    for sample in samples:
        scale = (sample.lane.axis * (-1j) ** np.arange(4))[:, None, None]
        current, echo = sample.maps[METHOD] * scale
        decay = sample.lane.decay
        coast = decay ** (SHORT / frame)
        older = echo * (coast ** np.arange(len(offsets)))[:, None, None, None]
        supported = np.zeros((len(offsets), 3), bool)
        if sample.edge == 'filter':
            last = current * (nominal ** (offsets[:BITS + 1, 0] / frame))[:, None, None, None]
        else:
            phasor = methods['plate'][METHOD].phasor * scale
            raw = archive[sample.edge, 0][sample.capture, :BITS + 1]
            if not np.isfinite(raw).all():
                raise ValueError('missing final projection')
            last = raw[:, None, :, None] * phasor
            raw = archive[sample.edge, frame][sample.capture]
            supported = np.isfinite(raw)
            older = np.where(supported[:, None, :, None], raw[:, None, :, None] * phasor, older)
        np.testing.assert_allclose(last[0], current, atol=1e-9)
        if sample.edge == 'down':
            if sample.supported:
                raise ValueError('expected a frame-truncated R48 release')
            np.testing.assert_allclose(older[0][:, ~supported[0]], echo[:, ~supported[0]], atol=1e-9)
        else:
            np.testing.assert_allclose(older[0], echo, atol=1e-9)
        yield Response(last, older, supported, echo, decay, coast)


def masks(window):
    first, second = PAIRS[window]
    unit = np.eye(3, dtype=int)
    return np.stack((unit[first] + unit[second], unit[first], unit[second]))


def interference(response, mask, idle):
    """Conservative absolute budget by suffix, allowing any earlier sign and turn."""
    decay, coast = abs(response.decay), abs(response.coast)
    echo = 1.1 * abs(response.echo).max(axis=(0, 2))
    maximum = echo.sum()
    old = 1.1 * abs(response.older).max(axis=(1, 3))
    challenge = np.maximum(old, echo * (coast ** np.arange(len(old)))[:, None])
    budget = np.empty(BITS + 1)
    for suffix in range(BITS):
        previous_pair = (challenge[suffix:BITS - 1] @ mask).max(initial=0.)
        previous_triple = challenge[BITS - 1].sum()
        budget[suffix] = max(previous_pair, previous_triple) + maximum * decay * coast ** suffix / (1 - decay)
    if idle:
        first = max(echo @ mask * coast ** BITS, maximum * coast ** (2 * BITS)) * decay
    else:
        first = max((challenge[BITS:2 * BITS] @ mask).max(), challenge[2 * BITS].sum())
    budget[BITS] = first + maximum * decay ** (idle + 1) * coast ** BITS / (1 - decay)
    return budget


def margins(bank, sample, response, limit):
    angle = 2 * np.pi * bank.frequency * limit * 1e-6
    low, high = projected_range(response.last, angle)
    signs = np.stack((-high[..., 0], low[..., 1]), axis=-1)
    guard = 3 * bank.quiet + OFFSET * sample.lane.cutoff
    minimum = low[BITS, :, np.arange(3), TRIPLES].sum(axis=1)
    maximum = high[BITS, :, np.arange(3), TRIPLES].sum(axis=1)
    majority = TRIPLES.sum(axis=1) >= 2
    triples = np.where(majority[:, None], minimum, -maximum)
    for (name, mask), idle in product(zip(WRITES, masks(bank.window)), (0, 1)):
        older = interference(response, mask, idle)
        writes = (signs[:BITS] * mask[None, None, :, None]).sum(axis=2)
        slack = writes - (older[:BITS] + guard)[:, None, None]
        length, turn, bit = np.unravel_index(slack.argmin(), slack.shape)
        triple, phase = np.unravel_index(triples.argmin(), triples.shape)
        tie = triples - older[BITS] - guard
        yield dict(write=name, idle=idle, triple=triple, triple_turn=phase, triple_mv=triples.min(),
                   tie_old_mv=older[BITS], tie_mv=tie.min(), suffix=length, turn=turn, sign=bit,
                   overwrite_mv=writes[length, turn, bit], write_old_mv=older[length],
                   write_mv=slack.min(), guard_mv=guard, slack_mv=min(slack.min(), tie.min()),
                   separated=bool(min(slack.min(), tie.min()) > 0))


def screen(bank, samples, methods, taps):
    for path, limit in product(methods, LIMITS):
        switch = check(methods[path][METHOD], bank.timing['wait'], True, 32, limit)
        for sample, response in zip(samples, taps):
            if (sample.edge == 'filter') != (path == 'filter'):
                continue
            for row in margins(bank, sample, response, limit):
                yield dict(window=bank.window, path=path, **labels(sample), limit_us=limit, **row,
                           extended_slots=int(response.supported[0].sum()),
                           shared_ok=switch['shared_ok'], eligible=row['separated'] and switch['shared_ok'])


def unread_sources():
    return quiet_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_quiet_carry.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'unread')
    output = parser.parse_args().output
    verified = digital_check()
    paths, hashes = load()
    cases = [row for args in paths for row in screen(*args, list(all_slots(*args)))]
    save(output, {'bounds.csv': cases}, hashes, unread_sources(), presets='three independent slots',
         digital=verified, limits_us=LIMITS)
    for (bank, _, _), write, idle in product(paths, WRITES, (0, 1)):
        group = [row for row in cases if row['window'] == bank.window and row['path'] == 'plate'
                 and row['limit_us'] == .25 and row['write'] == write and row['idle'] == idle]
        print(bank.window, write, idle, sum(row['eligible'] for row in group), '/', len(group), 'tie/write mV',
              *[round(min(row[name] for row in group), 3) for name in ('tie_mv', 'write_mv')])


if __name__ == '__main__':
    main()